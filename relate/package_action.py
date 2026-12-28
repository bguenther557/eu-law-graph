"""One owner-dispatched phase. Only data is read from the staging branch; never build here."""
import base64, errno, http.client, json, os, re, socket, subprocess, sys, time
from pathlib import Path
from urllib import request, error, parse

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import elg_bundle
from package_contract import REPO,RID,FLOW,DB,SENDS,WORKFLOW,OWNER,UID,admit,enc,sha,strict
ROOT='https://api.github.com/repos/'+REPO
ENGINE='679262784bb394efd8f9a8239d8d2ac93d81556c515d740b3a6948191c1386bb'

def require(ok):
    if not ok:raise ValueError('package contract mismatch')

def load_wire(root,x):
    wire=root/'wire';folder=wire/x['order']
    require(folder.resolve()==folder.absolute() and folder.is_dir() and list(wire.iterdir())==[folder])
    entries=list(folder.iterdir())
    require(1<len(entries)<=elg_bundle._MAX_PARTS+1)
    require(all(not p.is_symlink() and p.is_file() and p.stat().st_nlink==1 and p.stat().st_size<=800001 and
                (p.name=='index.json' or re.fullmatch('[0-9]{5}[.]txt',p.name)) for p in entries))
    parts={p.name:p.read_bytes() for p in entries}
    files=elg_bundle.unpack(x['order'],parts,x['index'])
    require(sha(files[DB])==x['graph'] and sha(files['candidate.json'])==x['candidate'])
    return files

class Veto(ValueError):pass
class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*a):return None

def temporary(exc):
    if isinstance(exc,error.HTTPError):return exc.code in (408,429,500,502,503,504)
    if isinstance(exc,error.URLError):return temporary(exc.reason)
    if isinstance(exc,socket.gaierror):return exc.errno==socket.EAI_AGAIN
    return isinstance(exc,(TimeoutError,ConnectionError,http.client.IncompleteRead)) or (isinstance(exc,OSError) and exc.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.ENETDOWN))

class API:
    def __init__(self,x,token):
        self.x=x;self.headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'eu-law-graph-publisher'}
        self.opener=request.build_opener(NoRedirect());self.sent=[];self.downloads={};self.rid=x['release_id']
        self.bound={DB:x['asset_id']} if x['phase']=='finish' else {}
        self._draft_target=None;self._draft_specs={}
    def bind_draft(self,files):
        # Pin the verified package once, never a draft read from the provider.
        if self.x['phase'] not in ('draft','finish'):return
        import package_writer as writer
        require(self._draft_target is None)
        candidate,review,payload,specs=writer._bind(self.x,files)
        if self.x['phase']=='finish':
            manifest=dict(candidate,release_id=self.rid,asset_id=self.x['asset_id'],reviews=review)
            specs[writer.MANIFEST]=writer._spec(enc(manifest)+b'\n')
        tag=candidate['tag']
        self._draft_target=dict(name='EU Law Graph · '+tag,tag_name=tag,target_commitish=self.x['build'],
                                body=payload['changes.md'].decode(),prerelease=False)
        self._draft_specs=specs
    def get(self,path):return self._observe(self._get,path)
    def _get(self,path):
        require(path=='' or (path.startswith('/') and '..' not in path and '#' not in path))
        try:
            with self.opener.open(request.Request(ROOT+path,headers=self.headers),timeout=30) as res:
                require(res.status==200);return json.load(res)
        except error.HTTPError as e:
            if e.code==404:return None
            raise
    def download(self,asset_id):return self._observe(self._download,asset_id)
    def _download(self,asset_id):
        require(type(asset_id) is int and asset_id>0)
        url=ROOT+'/releases/assets/'+str(asset_id)
        try:res=self.opener.open(request.Request(url,headers={**self.headers,'Accept':'application/octet-stream'}),timeout=40)
        except error.HTTPError as e:
            if e.code!=302:raise
            target=e.headers['Location'];u=parse.urlsplit(target)
            require(u.scheme=='https' and u.netloc in {'release-assets.githubusercontent.com','objects.githubusercontent.com'} and not u.fragment)
            res=self.opener.open(request.Request(target),timeout=40)
        with res:
            require(res.status==200);data=res.read(268435457);require(0<len(data)<=268435456);self.downloads[asset_id]=data;return data
    _epoch=0
    def _observe(self,method,argument):
        delay=2
        while True:
            try:return method(argument)
            except Exception as exc:
                if not temporary(exc):raise
                retry=(getattr(exc,'headers',None) or {}).get('Retry-After','')
                pause=max(delay,int(retry) if str(retry).isdecimal() else 0)
                self._epoch+=1
                print('ELG-READ-WAIT',type(exc).__name__,pause,flush=True)
                time.sleep(pause);delay=min(60,delay*2)
    def check(self):
        # A retry anywhere invalidates the earlier head, draft and owner reads.
        while True:
            before=self._epoch;self._check()
            if before==self._epoch:return
    def _check(self):
        if self.x['phase'] in ('draft','finish'):
            import package_writer as writer
            require(self._draft_target is not None)
            if self.rid:
                state=self.get('/releases/'+str(self.rid))
                require(writer._detail(state,self.rid,self._draft_target,self._draft_specs,True)==self.bound)
        r=self.get('')
        require(r['full_name']==REPO==self.x['repo'] and type(r['id']) is int and r['id']==RID==self.x['repo_id']
                and r['owner']['login']==OWNER and type(r['owner']['id']) is int and r['owner']['id']==UID
                and r['default_branch']=='main' and r['private'] is False)
        require(self.get('/commits/main')['sha']==self.x['head'])
        branch=self.get('/branches/akn-stage%2F'+self.x['order'])
        require(branch and branch.get('protected') is True and branch['name']=='akn-stage/'+self.x['order'])
        if branch['commit']['sha']!=self.x['stage']:raise Veto('control branch changed')
        ref=self.get('/git/ref/heads/akn-stage/'+self.x['order'])
        require(ref and ref['ref']=='refs/heads/'+branch['name'] and ref['object']['type']=='commit')
        if ref['object']['sha']!=self.x['stage']:raise Veto('control branch changed')
    def _send(self,req):
        with self.opener.open(req,timeout=45) as res:
            require(res.status in (200,201));return json.load(res)
    def _write(self,action,url,method,value):
        require(action in SENDS[self.x['phase']] and action not in self.sent)
        if action=='publish':require(self.bound.keys()==self._draft_specs.keys())
        binary=type(value) is bytes
        headers={**self.headers,'Content-Type':'application/octet-stream' if binary else 'application/json'}
        req=request.Request(url,data=value if binary else enc(value),headers=headers,method=method)
        print('INTENT',self.x['number'],action,sha(req.data),flush=True)
        self.check();self.sent.append(action)
        try:return self._send(req)
        except Exception as exc:
            if not temporary(exc):raise
            # The request might already have succeeded. Never repeat the write.
            print('ELG-RECONCILE',action,sha(req.data),flush=True)
            return self._reconcile(action,value)
    def _reconcile(self,action,value):
        # No writes in this method. The caller still applies every normal postcondition.
        for delay in (0,2,4,8,16,30,60):
            if delay:time.sleep(delay)
            if action=='activate':
                row=self.get('/commits/main')
                if row['sha']==self.x['head']:continue
                require([p['sha'] for p in row['parents']]==[self.x['head']])
                require([(f['filename'],f['status']) for f in row['files']]==[('current.json','modified')])
                raw=self.get('/contents/current.json?ref='+row['sha'])
                require(base64.b64decode(raw['content'])==base64.b64decode(value['variables']['input']['fileChanges']['additions'][0]['contents']))
                return row['sha']
            if action=='draft':
                rows=[];page=1
                while True:
                    batch=self.get('/releases?per_page=100&page='+str(page));require(isinstance(batch,list) and len(batch)<=100)
                    rows.extend(batch);require(len(rows)==len({item['id'] for item in rows}))
                    if len(batch)<100:break
                    page+=1
                hits=[r for r in rows if r['tag_name']==value['tag_name']]
                if not hits:continue
                row,=hits;item=self.get('/releases/'+str(row['id']))
                require(item['id']==row['id'] and item['draft'] is True and not item['assets'] and all(item[k]==value[k] for k in ('target_commitish','name','body','tag_name','prerelease')))
                return item
            row=self.get('/releases/'+str(self.rid))
            require(row['id']==self.rid and row['target_commitish']==self.x['build'] and row['tag_name']=='v'+self.x['version'])
            ids={r['name']:r['id'] for r in row['assets']};require(len(row['assets'])==len(ids)==len(set(ids.values())) and all(ids.get(k)==i for k,i in self.bound.items()))
            if action=='publish':
                require(ids==self.bound)
                if row['draft'] is True:continue
                require(row['draft'] is False and row['immutable'] is True);return row
            name=action[6:];require(row['draft'] is True and name not in self.bound)
            if ids==self.bound:continue
            require(set(ids)==set(self.bound)|{name});asset,=[a for a in row['assets'] if a['name']==name]
            require(asset['state']=='uploaded' and asset['digest']=='sha256:'+sha(value) and asset['size']==len(value) and self.download(asset['id'])==value)
            return asset
        raise ValueError('mutation effect unresolved; no replay')
    def change(self,action,path,value):
        url=ROOT+path;method='POST'
        if action=='draft':
            require(not self.rid and path=='/releases' and value['draft'] is True and value['target_commitish']==self.x['build'] and value['tag_name']=='v'+self.x['version'])
        elif action=='publish':
            require(self.rid and path=='/releases/'+str(self.rid) and value['draft'] is False);method='PATCH'
        else:
            require(action.startswith('asset:') and self.rid and path==f'/releases/{self.rid}/assets?name='+action[6:] and type(value) is bytes)
            url='https://uploads.github.com/repos/'+REPO+path
        result=self._write(action,url,method,value)
        if action=='draft':
            self.rid=result['id'];require(type(self.rid) is int and self.rid>0)
        if action.startswith('asset:'):
            require(type(result['id']) is int and result['id']>0)
            self.bound[action[6:]]=result['id']
        return result
    def activate(self,parent,raw):
        require(parent==self.x['head'] and self.x['phase']=='activate')
        m=json.loads(raw);require(m['repo']==REPO and m['release_id']==self.rid and m['commit']==self.x['build'] and m['sha256']==self.x['graph'] and m['asset_id']==self.x['asset_id'] and m['operation_id']==self.x['operation'] and m['tag']=='v'+self.x['version'])
        data=dict(branch=dict(repositoryNameWithOwner=REPO,branchName='main'),expectedHeadOid=parent,
                  message=dict(headline='Activate EU Law Graph v'+self.x['version']),
                  fileChanges=dict(additions=[dict(path='current.json',contents=base64.b64encode(raw).decode())]))
        result=self._write('activate','https://api.github.com/graphql','POST',dict(query='mutation Activate($input: CreateCommitOnBranchInput!) {createCommitOnBranch(input:$input){commit{oid}}}',variables={'input':data}))
        if isinstance(result,dict):
            require(not result.get('errors'));oid=result['data']['createCommitOnBranch']['commit']['oid']
        else:oid=result
        require(re.fullmatch('[a-f0-9]{40}',oid));return oid

def predecessor(x):
    root=HERE.parent
    if x['phase']=='reader':
        raw=subprocess.check_output(['git','-C',str(root),'show',x['head']+'^1:current.json'])
    else:
        raw=(root/'current.json').read_bytes()
    require(sha(raw)==x['parent'])
    return raw

def bound(files,x):
    m=strict(files['candidate.json'])
    require(m['operation_id']==x['operation'] and m['run_id']==x['order'] and m['version']==x['version']
            and m['parent_manifest_sha256']==x['parent'] and m['repo']==REPO and m['commit']==x['build']
            and m['sha256']==x['graph'] and m['name']==DB and m['tag']=='v'+x['version'])
    return m

def probe_download(api,x,files,manifest,result,python):
    import tempfile
    require(x['phase']=='reader' and result['commit']==x['head'] and result['release_id']==manifest['release_id']==x['release_id'] and result['graph_id']==manifest['asset_id']==x['asset_id'])
    require(sha(enc(manifest)+b'\n')==result['manifest_sha256'] and manifest['run_id']==x['order'])
    fresh=api.download(x['asset_id'])
    require(sha(fresh)==manifest['sha256']==x['graph'] and fresh==files[DB])
    with tempfile.TemporaryDirectory() as d:
        wd=Path(d);(wd/DB).write_bytes(fresh);(wd/'current.json').write_bytes(enc(manifest)+b'\n');(wd/'request.json').write_bytes(files['request.json'])
        # Never pass the runner's credentials, workflow commands or network client to the reader.
        code="import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import delta_reader as p,package_contract as c;r=c.strict(Path('request.json').read_bytes());m=c.strict(Path('current.json').read_bytes());sys.stdout.buffer.write(c.enc(p.verify(Path(c.DB).resolve(),m,r,p.expected(r))))"
        raw=subprocess.check_output([str(python),'-IB','-c',code,str(HERE)],cwd=wd,env={'PATH':'/usr/bin:/bin','HOME':d,'TMPDIR':d,'LANG':'C.UTF-8'},stderr=subprocess.DEVNULL)
    r=strict(raw);require(enc(r)==raw and all(r[k]==manifest[k] for k in ('release_id','asset_id','commit','sha256','size','logical_sha256','operation_id','request_sha256')) and r['manifest_sha256']==result['manifest_sha256'] and re.fullmatch('[a-f0-9]{64}',r['expect_sha256']))
    api.check();return r['expect_sha256']

def main(mode):
    require(__debug__ and os.environ.get('GITHUB_ACTIONS')=='true')
    require(sha((HERE.parent/FLOW).read_bytes())==WORKFLOW and sha((HERE/'requirements.lock').read_bytes())==ENGINE)
    x=admit(os.environ);phase=x['phase']
    if mode=='admit':return
    require(mode in ('verify','execute'))
    files=load_wire(Path('incoming'),x);candidate=bound(files,x);parent=predecessor(x)
    receipt=Path(os.environ['RUNNER_TEMP'])/'sealed-check.json'
    expected=enc(dict(ticket=sha(enc(x)),digests={k:sha(v) for k,v in files.items()},run=os.environ['GITHUB_RUN_ID']))
    if mode=='verify':
        require('PACKAGE_TOKEN' not in os.environ)
        import sealed_package
        require(enc(sealed_package.verify(files,parent,x['build'],x['order']))==enc(candidate))
        with receipt.open('xb') as f:f.write(expected)
        return
    require(not receipt.is_symlink() and receipt.read_bytes()==expected)
    import package_writer
    api=API(x,os.environ.pop('PACKAGE_TOKEN'));api.bind_draft(files);api.check()
    result=package_writer.run(api,x,files)
    require(set(result)=={'release_id','graph_id','commit','manifest_sha256'})
    require(sorted(api.sent)==sorted(SENDS[phase]))
    require(result['release_id']==api.rid and (api.bound.get(DB) if phase=='draft' else x['asset_id'])==result['graph_id'])
    if phase=='draft':api.check()
    if phase=='reader':
        manifest=strict((HERE.parent/'current.json').read_bytes())
        marker=probe_download(api,x,files,manifest,result,Path(os.environ['RUNNER_TEMP'])/'engine/bin/python')
        print('ELG-DELTA',sha(enc(x)),marker,flush=True)
    print('ELG-RESULT',enc(dict(result,ticket=sha(enc(x)),writes=api.sent)).decode(),flush=True)

if __name__=='__main__':
    try:
        mode,=sys.argv[1:];main(mode)
    except Exception as exc:
        # Never put an untrusted URL, stage datum, token or API body in public logs.
        print('ELG-REFUSED',type(exc).__name__,flush=True)
        raise SystemExit(1) from None
