"""Exercise the data-only runner without contacting a repository or loading a real order."""
import base64, json, os, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import package_contract as c
import elg_bundle

class Action(unittest.TestCase):
    def setUp(self):
        import importlib.util
        self.assertIsNotNone(importlib.util.find_spec('package_action'),'no machine package entry')
        import package_action as a
        self.a=a
        self.x=dict(schema='elg/package-dispatch@2',repo=c.REPO,repo_id=c.RID,order='a'*64,operation='b'*64,version='2.1.0',phase='finish',number=6,build='a'*40,publisher='b'*40,head='b'*40,stage='c'*40,index='d'*64,parent='e'*64,candidate='f'*64,graph='4'*64,qa='8'*64,release_id=3,asset_id=5)
    def _finish(self, fault, retry):
        import package_writer
        from test_package_writer import Service
        svc=Service();svc.draft();x=svc.ticket
        release='/releases/'+str(x['release_id']);reads=[]

        class Transport(self.a.API):
            publishing=False
            def change(self,action,path,value):
                # Arm only after the writer's checkpoint and its own guard.
                self.publishing=action=='publish'
                return super().change(action,path,value)
            def _get(self,path):
                final=self.publishing and 'publish' not in self.sent
                if path=='':
                    # A later read must invalidate the previous draft observation.
                    if final and retry and not self._epoch:raise TimeoutError()
                    return dict(id=c.RID,full_name=c.REPO,private=False,default_branch='main',
                                owner=dict(id=225951116,login='other' if final and fault=='owner' else c.OWNER))
                if path.startswith('/branches/'):
                    return dict(protected=not (final and fault=='unprotected'),
                                name='akn-stage/'+('0'*64 if final and fault=='branch' else x['order']),
                                commit=dict(sha='9'*40 if final and fault=='tip' else x['stage']))
                if path.startswith('/git/ref/heads/'):
                    stage='9'*40 if final and fault=='stage' else x['stage']
                    return dict(ref='refs/heads/akn-stage/'+('0'*64 if final and fault=='ref' else x['order']),
                                object=dict(type='commit',sha=stage))
                row=svc.get(path)
                if final and path==release:
                    reads.append(self._epoch)
                    if not retry or self._epoch:
                        if fault=='name':row['name']+='!'
                        if fault=='body':row['body']=row['body'].rstrip('\n')
                        if fault=='missing':del row['body']
                        if fault=='immutable':row['immutable']=True
                        if fault=='prerelease':row['prerelease']=0
                        if fault=='asset':row['assets'][0]['digest']='sha256:'+'0'*64
                return row
            def _download(self,aid):return svc.download(aid)
            def _send(self,req):
                svc.check()
                return svc.change(self.sent[-1],req.full_url,req.data if req.method=='POST' else c.strict(req.data))

        api=Transport(x,'offline');api.bind_draft(svc.files);error=None
        with patch.object(self.a.time,'sleep') as sleep:
            try:package_writer.run(api,x,svc.files)
            except ValueError as exc:error=exc
        self.assertEqual(reads,[0,1] if retry else [0])
        self.assertEqual(sleep.call_count,int(retry))
        expected=list(c.SENDS['finish'])
        if fault:expected.pop()
        self.assertEqual([w[0] for w in svc.writes],expected)
        self.assertEqual(api.sent,expected)
        self.assertIs(svc.release['draft'],bool(fault))
        if fault:self.assertIsInstance(error,self.a.Veto if fault in ('stage','tip') else ValueError)
        else:self.assertIsNone(error)

    def test_last_draft_read_controls_publish(self):
        for retry in (False,True):
            for fault in ('name','body','missing','immutable','prerelease','asset',None):
                with self.subTest(fault=fault,retry=retry):self._finish(fault,retry)

    def test_detached_preconditions(self):
        for fault in ('stage', 'tip', 'ref', 'branch', 'owner', 'unprotected'):
            with self.subTest(fault=fault):self._finish(fault,False)

    def test_missing_or_changed_package_and_incomplete_inventory_stop(self):
        from test_package_writer import Service
        svc=Service();svc.draft();api=self.a.API(svc.ticket,'offline')
        with patch.object(api,'_get',side_effect=AssertionError('unexpected read')), \
             patch.object(api,'_send',side_effect=AssertionError('unexpected write')):
            with self.assertRaises(ValueError):api.check()
            with self.assertRaises(ValueError):api.bind_draft(svc.files|{'changes.md':b'changed'})
            api.bind_draft(svc.files)
            with self.assertRaises(ValueError):api.bind_draft(svc.files)
            with self.assertRaises(ValueError):api.change('publish','/releases/'+str(api.rid),dict(draft=False))
            self.assertFalse(api.sent)
    def test_exact_repo_and_staging_ref_before_any_activation(self):
        x = dict(self.x, phase='activate')
        branch = 'akn-stage/'+x['order']
        repo = dict(id=c.RID, full_name=c.REPO, private=False, default_branch='main',
                    owner=dict(login=c.OWNER, id=225951116))
        stage = dict(name=branch, protected=True, commit=dict(sha=x['stage']))
        ref = dict(ref='refs/heads/'+branch, object=dict(type='commit', sha=x['stage']))
        api = self.a.API(x, 'offline')
        items = {'':repo, '/commits/main':dict(sha=x['head']), '/branches/akn-stage%2F'+x['order']:stage,
                 '/git/ref/heads/'+branch:ref}
        with patch.object(api,'get',side_effect=items.__getitem__):
            api.check()
            for row, changes in [(stage,dict(protected=False)), (stage,dict(protected=1)),
                                 (stage,dict(name='akn-stage/other')), (stage,dict(commit=dict(sha='0'*40))),
                                 (ref,dict(ref='refs/heads/other')), (repo,dict(default_branch='other')),
                                 (repo,dict(owner=dict(login='other', id=225951116))), (repo,dict(private=True))]:
                with self.subTest(changes=changes), patch.dict(row,changes), self.assertRaises(ValueError):
                    api.check()
        self.assertFalse(api.sent)

    def test_forbidden_phase(self):
        api=self.a.API(dict(self.x,phase='audit'),'offline')
        with patch.object(api,'_send',side_effect=AssertionError('unexpected write')),self.assertRaises(ValueError):
            api.change('publish','/releases/3',dict(draft=False))
    def test_wire_and_receipt(self):
        x=self.x;files={k:b'{}' for k in elg_bundle.FILES};files[c.DB]=b'fiction'
        files['provenance.json']=c.enc(dict(order_id=x['order'],operation_id=x['operation'],commit=x['build'],logical_sha256='1'*64,request_sha256=c.sha(files['request.json']),candidate_sha256=c.sha(files['candidate.json']),parent_manifest_sha256=x['parent']))
        parts=elg_bundle.pack(x['order'],files);x.update(index=c.sha(parts['index.json']),candidate=c.sha(files['candidate.json']),graph=c.sha(files[c.DB]))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d=root/'wire'/x['order'];d.mkdir(parents=True)
            for k,v in parts.items():(d/k).write_bytes(v)
            self.assertEqual(self.a.load_wire(root,x),files)
            for k in ['candidate','index','graph']:
                with self.assertRaises(ValueError):self.a.load_wire(root,dict(x,**{k:'0'*64}))
            (d/'extra.py').write_bytes(b'')
            with self.assertRaises(ValueError):self.a.load_wire(root,x)
            (d/'extra.py').unlink();(d/'00000.txt').unlink();(d/'00000.txt').symlink_to('index.json')
            with self.assertRaises(ValueError):self.a.load_wire(root,x)
    def test_workflow_and_engine_pins(self):
        here=Path(__file__).resolve().parents[1]
        self.assertEqual(c.sha((here/c.FLOW).read_bytes()),self.a.WORKFLOW)
        self.assertEqual(self.a.WORKFLOW,c.WORKFLOW)
        self.assertEqual(c.sha((here/'relate/requirements.lock').read_bytes()),self.a.ENGINE)
    def test_cas_only(self):
        x=dict(self.x,phase='activate');api=self.a.API(x,'offline');raw=c.enc(dict(repo=c.REPO,release_id=3,asset_id=5,commit=x['build'],sha256=x['graph'],tag='v2.1.0',operation_id=x['operation']))+b'\n'
        result={'data':{'createCommitOnBranch':{'commit':{'oid':'e'*40}}}}
        with patch.object(api,'check',lambda:None),patch.object(api,'_send',return_value=result) as send:
            with self.assertRaises(ValueError):api.activate(x['build'],raw)
            self.assertEqual(api.activate(x['head'],raw),'e'*40)
            var=json.loads(send.call_args.args[0].data)['variables']['input'];self.assertEqual(var['expectedHeadOid'],x['head']);self.assertEqual(var['fileChanges'],{'additions':[dict(path='current.json',contents=base64.b64encode(raw).decode())]})
