"""Offline regression tests for the release transport."""
import datetime as dt
import base64
from contextlib import chdir, redirect_stdout
from http.client import IncompleteRead
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import action_guard
import publish
import transport


class Transport(unittest.TestCase):
    def test_only_the_direct_maintenance_successor_preserves_the_original_stage(self):
        g = action_guard
        fields = dict(g.MAINTENANCE_BATCH, head='a'*40, phase='check')
        expected = transport.stage_message('1.1.0', fields['operation'], 'complete.json', fields['expires'])
        stage = dict(sha=g.STAGED_HEAD, message=expected, tree=dict(sha='b'*40),
                     parents=[dict(sha=g.STAGED_PARENT)])
        header = b'tree ' + b'c'*40 + b'\nparent ' + g.STAGED_HEAD.encode()
        commit = header + b'\n\n' + g.MAINTENANCE_MESSAGE.encode() + b'\n'

        def verify(raw=commit, parent=stage, **changes):
            with patch.object(g, 'git_read', return_value=raw), \
                    patch.object(g, 'maintenance_root', return_value='b'*40), \
                    patch.object(g, 'api_read', return_value=parent) as read:
                g.verify_maintenance(dict(fields, **changes), expected)
                read.assert_called_once_with({}, '/git/commits/' + g.STAGED_HEAD)

        verify()
        for raw in (commit + b'\n', commit + b'body', header + b'\n\n' + expected.encode(),
                    commit.replace(b'parent ', b'parent ' + b'd'*40 + b'\nparent '),
                    commit.replace(g.STAGED_HEAD.encode(), b'd'*40)):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'maintenance commit'):
                verify(raw)
        for key in g.MAINTENANCE_BATCH:
            wrong = '2026-12-26T09:00:01+00:00' if key == 'expires' else '0'*len(fields[key])
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'maintenance batch'):
                verify(**{key:wrong})
        for change in (dict(sha='d'*40), dict(parents=[]), dict(message=expected+' '),
                       dict(tree=dict(sha='d'*40))):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'original stage'):
                verify(parent=dict(stage, **change))

    def test_maintenance_tree_reverses_only_exact_regular_blob_changes(self):
        entry = b'100644 test.py\0' + b'a'*20
        sibling = b'100755 other\0' + b'b'*20
        restore = action_guard.restore_entry
        self.assertEqual(restore(sibling + entry, b'100644 test.py', b'a'*20, b'c'*20),
                         sibling + entry[:-20] + b'c'*20)
        for bad in (sibling, entry + entry, entry[:-1] + b'b', entry.replace(b'100644', b'120000'),
                    entry.replace(b'100644', b'100755'), entry.replace(b'test.py', b'test.py.old')):
            with self.subTest(tree=bad), self.assertRaisesRegex(ValueError, 'maintenance tree'):
                restore(bad, b'100644 test.py', b'a'*20, b'c'*20)

    def test_existing_publisher_must_not_rebuild(self):
        data = (Path(__file__).resolve().parents[1] / '.github/workflows/akn4eu-release.yml').read_text()
        self.assertIn("if: inputs.phase == 'check'", data.split('  build:\n', 1)[1].split('    steps:', 1)[0])
        self.assertIn('artifact-ids:', data)
        self.assertIn('run-id:', data)

    def test_pointer_write_requires_atomic_branch_precondition(self):
        invalid_commit = 'activation parent, paths or bytes differ'
        for mode, error in (('success',None),('same-pointer-race',invalid_commit),('lost-response',None),
                            ('lost-later',None),('truncated-later',None),
                            ('truncated-late',None),('queued-expired','expired'),('extra-path',invalid_commit)):
            with self.subTest(mode=mode):
                api = FakeActions(mode)
                with patch.object(publish,'api',api.rest),patch.object(publish,'policy',lambda:{'require_ticket':lambda _:api.fields}), \
                        patch.object(publish.urllib.request,'build_opener',return_value=api), \
                        patch.dict(os.environ,RELEASE_TOKEN='fixture',TICKET=api.ticket), \
                        patch.dict(publish.WIRE,send_stamp=lambda fields,ticket,action: transport.send_stamp(
                            fields,ticket,action,api.instant)):
                    if error is None:
                        self.assertEqual(publish.activate_pointer(api.fields,api.new,api.ticket),api.accepted)
                    else:
                        with self.assertRaisesRegex(ValueError,error):
                            publish.activate_pointer(api.fields,api.new,api.ticket)
                self.assertEqual(api.calls,0 if mode=='queued-expired' else 1)
                self.assertEqual(api.effect,mode not in ('same-pointer-race','queued-expired'))
                if mode=='same-pointer-race':
                    self.assertEqual(api.pointer[api.head],api.old)

    def test_truncated_release_patch_reconciles_without_resend(self):
        for mode in ('published','late','not applied'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as td, chdir(td):
                out = Path('delivery'); out.mkdir()
                assets = {}
                for name in publish.ASSETS:
                    raw = name.encode()
                    (out/name).write_bytes(raw)
                    assets[name] = dict(size=len(raw),sha256=transport.sha(raw))
                op, expected, commit, request_sha = 'a'*64, 'b'*64, 'c'*40, 'd'*64
                p = dict(tag='v1.2.3',operation_id=op,logical_sha256=expected,request_sha256=request_sha,
                         assets=assets,qa_sha256=assets['qa.json']['sha256'],**assets[publish.ASSETS[0]])
                candidate = transport.enc(p) + b'\n'
                (out/'candidate.json').write_bytes(candidate)
                review, body = {'status':'pass'}, 'reviewed notes'
                manifest = transport.enc(dict(p,release_id=22,asset_id=1,reviews=review)) + b'\n'
                meta = dict(assets, **{'manifest.json':dict(size=len(manifest),sha256=transport.sha(manifest))})
                rows = [dict(id=i,name=name,state='uploaded',size=m['size'],digest='sha256:'+m['sha256'])
                        for i,(name,m) in enumerate(meta.items(),1)]
                rel = dict(id=22,draft=True,prerelease=False,tag_name=p['tag'],target_commitish=commit,
                           name='EU Law Graph · '+p['tag'],body=body,assets=rows,immutable=False)
                now = dt.datetime.now(dt.timezone.utc)
                fields = dict(phase='publish',check_run='123',request=request_sha,candidate=transport.sha(candidate),
                              send_policy=transport.SEND_POLICY,
                              expires=(now+dt.timedelta(minutes=5)).isoformat())
                env = dict(RELEASE_TOKEN='fixture',TICKET='e'*64,GITHUB_SHA=commit,OP=op,EXPECTED=expected,
                           CANDIDATE_SHA256=fields['candidate'],PHASE='publish',GITHUB_RUN_ATTEMPT='1',
                           GITHUB_ACTIONS='true',GITHUB_REPOSITORY=publish.REPO,GITHUB_REPOSITORY_ID='1312709195',
                           GITHUB_ACTOR='bguenther557',GITHUB_TRIGGERING_ACTOR='bguenther557',
                           GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REF='refs/heads/main')
                requests = []

                def open_response(req, timeout):
                    self.assertTrue(req.full_url.startswith(publish.ROOT+'/'))
                    path = req.full_url.removeprefix(publish.ROOT)
                    requests.append((req.method,path))
                    if (req.method,path) == ('PATCH','/releases/22'):
                        self.assertEqual(publish.strict_json(req.data),
                                         dict(draft=False,prerelease=False,make_latest='false'))
                        self.assertEqual(timeout,30)
                        if mode != 'not applied':
                            rel.update(draft=False,immutable=True,
                                       published_at=fields['expires'] if mode=='late' else now.isoformat())
                        return TruncatedReply()
                    self.assertEqual(req.method,'GET')
                    if path == '/commits/main':
                        result = dict(sha=commit)
                    elif path == '/releases?per_page=100&page=1':
                        result = [rel]
                    elif path == '/releases/22':
                        result = rel
                    elif path == '/git/ref/tags/'+p['tag']:
                        if rel['draft']:
                            error = publish.urllib.error.HTTPError(req.full_url,404,'Not Found',{},None)
                            self.addCleanup(error.close)
                            raise error
                        result = dict(ref='refs/tags/'+p['tag'],object=dict(type='commit',sha=commit))
                    else:
                        self.fail(f'unexpected read: {path}')
                    return io.BytesIO(transport.enc(result))

                stdout = io.StringIO()
                with patch.dict(os.environ,env,clear=True), redirect_stdout(stdout), \
                     patch.object(publish,'verify_batch_delivery',return_value=(review,body)), \
                     patch.object(publish,'policy',return_value={'require_ticket':lambda _:fields,
                                                                 'verify_artifact':lambda *args:None}), \
                     patch.dict(publish.WIRE,send_stamp=lambda fields,ticket,action: transport.send_stamp(fields,ticket,action,
                         transport.instant(fields['expires'])-dt.timedelta(microseconds=1))), \
                     patch.object(publish.urllib.request,'build_opener') as opener:
                    opener.return_value.open.side_effect = open_response
                    if mode != 'not applied':
                        publish.main()
                    else:
                        with self.assertRaises(IncompleteRead):
                            publish.main()
                write = ('PATCH','/releases/22')
                self.assertEqual([r for r in requests if r[0]!='GET'],[write])
                self.assertIn(('GET','/releases/22'),requests[requests.index(write)+1:])
                self.assertEqual('Publication effected:' in stdout.getvalue(),mode!='not applied')
                self.assertEqual(stdout.getvalue().count(transport.SEND_MARKER),1)

    def test_queued_expiry_is_exclusive(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); raw=b'{"predecessor":"fixture"}\n'; (root/'current.json').write_bytes(raw)
            end=dt.datetime(2027,1,1,12,tzinfo=dt.timezone.utc)
            fields=dict(operation='a'*64,expected='b'*64,head='c'*40,phase='check',expires=end.isoformat(),
                        pointer=transport.blob(raw),request='d'*64)
            env=dict(DISPATCH=transport.enc(fields).decode(), TICKET=transport.bind(fields), OP=fields['operation'],
                     EXPECTED=fields['expected'], PHASE=fields['phase'], GITHUB_SHA=fields['head'],
                     GITHUB_ACTIONS='true', GITHUB_REPOSITORY=transport.REPO, GITHUB_REPOSITORY_ID='1312709195',
                     GITHUB_REF='refs/heads/main',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
                     GITHUB_ACTOR='bguenther557',GITHUB_TRIGGERING_ACTOR='bguenther557')
            self.assertEqual(action_guard.require_ticket(env,root,end-dt.timedelta(microseconds=1)),fields)
            with self.assertRaisesRegex(ValueError,'expired'):
                action_guard.require_ticket(env,root,end)
            with self.assertRaisesRegex(ValueError,'dispatch'):
                action_guard.require_ticket(dict(env,TICKET='e'*64),root,end-dt.timedelta(microseconds=1))
            (root/'current.json').write_bytes(raw+b' ')
            with self.assertRaisesRegex(ValueError,'pointer'):
                action_guard.require_ticket(env,root,end-dt.timedelta(microseconds=1))

    def test_equal_logical_content_does_not_authorize_another_file(self):
        row=dict(size=10,sha256='a'*64,logical_sha256='b'*64,operation_id='c'*64)
        self.assertEqual(transport.equal_delivery(row,row),row)
        with self.assertRaisesRegex(ValueError,'conflicting delivery'):
            transport.equal_delivery(row,dict(row,sha256='d'*64))


class TruncatedReply(io.BytesIO):
    def read(self, *args):
        raise IncompleteRead(b'{"data":', 20)


class FakeActions:
    def __init__(self, mode):
        self.mode=mode; self.calls=0; self.effect=False
        self.base='a'*40; self.accepted='b'*40; self.unrelated='c'*40; self.head=self.base
        self.old=b'{"operation":"old"}\n'; self.new=b'{"operation":"next"}\n'
        self.pointer={self.base:self.old,self.unrelated:self.old}
        self.fields=dict(operation='d'*64,head=self.base,pointer=transport.blob(self.old),phase='activate',
                         send_policy=transport.SEND_POLICY,
                         expires=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=1)).isoformat())
        self.ticket='e'*64
        self.instant=transport.instant(self.fields['expires'])-dt.timedelta(microseconds=0 if mode=='queued-expired' else 1)

    def rest(self, path):
        if path=='/commits/main':
            return dict(sha=self.head)
        if path=='/commits?sha='+self.head+'&path=current.json&per_page=1':
            return [dict(sha=self.accepted)]
        if path.startswith('/contents/current.json?ref='):
            change=self.pointer[path.split('=')[1]]
            return dict(name='current.json',path='current.json',type='file',encoding='base64',
                        content=base64.b64encode(change).decode(),size=len(change),sha=transport.blob(change))
        head=path.split('?')[0].rsplit('/',1)[1]
        self.scope(head)
        message='\n\n'.join(transport.activation_message(self.fields['operation'],self.ticket))
        files=[dict(filename='current.json',status='modified',sha=transport.blob(self.new))]
        if head==self.unrelated:
            files=[dict(filename='unrelated.txt',status='added',sha=transport.blob(b'unrelated'))]
        if self.mode=='extra-path':
            files.append(dict(filename='unrelated.txt',status='modified',sha=transport.blob(b'unrelated')))
        when = (transport.instant(self.fields['expires'])+dt.timedelta(seconds=1)).isoformat()
        return dict(sha=head,parents=[dict(sha=self.base)],files=files,
                    commit=dict(message=message,committer=dict(date=when)))

    def scope(self, head):
        if head not in (self.accepted,self.unrelated):raise AssertionError(head)

    def open(self, request, timeout):
        self.calls+=1
        data=publish.strict_json(request.data)
        if request.full_url!='https://api.github.com/graphql' or request.method!='POST' or not 0<timeout<=30:
            raise AssertionError('not the bounded GraphQL operation')
        expected=dict(branch=dict(repositoryNameWithOwner=transport.REPO,branchName='main'),
                      expectedHeadOid=self.base,message=dict(zip(('headline','body'),
                      transport.activation_message(self.fields['operation'],self.ticket))),
                      fileChanges=dict(additions=[dict(path='current.json',contents=base64.b64encode(self.new).decode())]))
        if 'createCommitOnBranch' not in data['query'] or data['variables']!={'input':expected}:
            raise AssertionError('no exact conditional request or unexpected files')
        if self.mode=='same-pointer-race':self.head=self.unrelated
        if self.head!=expected['expectedHeadOid']:
            return io.BytesIO(b'{"errors":[{"type":"STALE_DATA"}]}')
        self.effect=True; self.pointer[self.accepted]=self.new; self.head=self.accepted
        if self.mode in ('lost-later','truncated-later','truncated-late'):
            self.head=self.unrelated;self.pointer[self.head]=self.new
            if self.mode=='lost-later':raise TimeoutError('effect response lost before unrelated commit')
            return TruncatedReply()
        if self.mode=='lost-response':raise TimeoutError('effect response lost')
        return io.BytesIO(transport.enc(dict(data=dict(createCommitOnBranch=dict(commit=dict(oid=self.head))))))
