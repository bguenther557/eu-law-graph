"""GitHub Actions only. Receives a sealed data artifact; never executes it.
No writes to branches. Activation is an independent, verified pointer CAS.
"""
import os,re,json,hashlib,urllib.request,urllib.error,sys
from pathlib import Path
REPO='bguenther557/AKN4EU'
ASSETS=('akn4eu.rl','qa.json','changes.md')
ROOT='https://api.github.com/repos/'+REPO

def need(ok,msg):
    if not ok: raise ValueError(msg)

def valid(s):return isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s)
def fmt(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()

def check_env(env):
    need(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_ACTOR')=='bguenther557' and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_REF')=='refs/heads/main' and re.fullmatch('[0-9a-f]{40}',env.get('GITHUB_SHA','')) and valid(env.get('OP')) and valid(env.get('EXPECTED')),'not admitted')

def remaining(expected,assets):
    seen=set()
    for a in assets:
        name=a['name'];need(name not in seen and name in expected,'unexpected asset');seen.add(name)
        need(a['state']=='uploaded' and a['size']==expected[name]['size'] and a.get('digest')=='sha256:'+expected[name]['sha256'],'asset drift or interrupted upload; reconcile draft')
    return sorted(set(expected)-seen)

def admit(p,r):
    need(r.get('status')=='pass' and valid(r.get('qa1')) and valid(r.get('qa2')) and r['qa1']!=r['qa2'],'two distinct reviews required')
    for k in ('operation_id','logical_sha256','request_sha256'):need(valid(p.get(k)) and p[k]==r.get(k),'review does not bind '+k)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('unexpected API redirect')

def api(path,method='GET',obj=None,asset=None):
    check_env(os.environ)
    headers={'Authorization':'Bearer '+os.environ['RELEASE_TOKEN'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Content-Type':'application/json'}
    link=ROOT+path;data=fmt(obj).encode() if obj is not None else None
    if asset:
        need(asset.name in ASSETS+('manifest.json',) and re.fullmatch(r'/releases/[0-9]+/assets',path),'upload scope')
        link='https://uploads.github.com/repos/'+REPO+path+'?name='+asset.name
        headers['Content-Type']='application/octet-stream';data=asset.read_bytes()
    req=urllib.request.Request(link,data=data,headers=headers,method=method)
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=240) as r:return json.load(r)

def main():
    check_env(os.environ);commit=os.environ['GITHUB_SHA'];op=os.environ['OP'];tag='akn-'+op;out=Path('delivery');p=json.loads((out/'candidate.json').read_bytes());review=json.loads((Path('requests')/op/'review.json').read_bytes());admit(p,review)
    need(p['commit']==commit and p['operation_id']==op and p['logical_sha256']==os.environ['EXPECTED'] and p['tag']==tag and p['repo']==REPO and p['name']=='akn4eu.rl' and p['engine']=='1.7.0' and p['schema']=='akn4eu/relate@1','wrong release')
    curr=Path('current.json');previous=json.loads(curr.read_bytes())['logical_sha256'] if curr.is_file() else None
    need(previous==p['predecessor'],'stale pointer');need(not (out/'manifest.json').exists(),'unexpected prebuilt manifest')
    def fresh():need(api('/commits/main')['sha']==commit,'head drift: not publishing')
    fresh();meta={}
    for n in ASSETS:
        a=out/n;need(a.is_file() and not a.is_symlink() and a.stat().st_size>0,'unsafe input');meta[n]={'sha256':sha(a.read_bytes()),'size':a.stat().st_size}
    need(meta==p['assets'] and meta['akn4eu.rl']==dict(size=p['size'],sha256=p['sha256']) and p['qa_sha256']==meta['qa.json']['sha256'],'delivery drift')
    matches=[]
    for page in range(1,101):
        group=api('/releases?per_page=100&page='+str(page));matches.extend(x for x in group if x['tag_name']==tag)
        if len(group)<100:break
    else:raise ValueError('release inventory truncated')
    need(len(matches)<2,'ambiguous existing release')
    body='AKN4EU '+op+'\n\nSee changes.md and qa.json. Only current.json identifies the active release.'
    if matches:
        rel=matches[0];need(rel['target_commitish']==commit,'conflicting draft or published tag')
    else:
        rel=api('/releases','POST',dict(tag_name=tag,target_commitish=commit,name='AKN4EU · '+op[:12],body=body,draft=True,prerelease=False,make_latest='false',generate_release_notes=False))
    rid=int(rel['id']);path='/releases/'+str(rid);need(rel['tag_name']==tag,'wrong tag')
    actual=api(path)['assets'];missing=remaining(meta,[a for a in actual if a['name']!='manifest.json'])
    for n in missing:
        need(rel['draft'],'published asset missing');api(path+'/assets','POST',asset=out/n)
    actual=api(path)['assets'];need(not remaining(meta,[a for a in actual if a['name']!='manifest.json']),'incomplete draft')
    p.update(release_id=rid,asset_id=next(x['id'] for x in actual if x['name']=='akn4eu.rl'),reviews=review)
    b=(fmt(p)+'\n').encode();(out/'manifest.json').write_bytes(b);meta['manifest.json']={'size':len(b),'sha256':sha(b)}
    for n in remaining(meta,actual):
        need(rel['draft'] and n=='manifest.json','draft incomplete');api(path+'/assets','POST',asset=out/n)
    need(not remaining(meta,api(path)['assets']),'upload not verified');fresh()
    if rel['draft']:api(path,'PATCH',dict(draft=False,prerelease=False,make_latest='false'))
    live=api(path);need(not live['draft'] and live['tag_name']==tag and not remaining(meta,live['assets']),'publication readback failed')
    print('Release id',rid,'logical',p['logical_sha256'],'immutable',live.get('immutable'),'not activated')
    need(live.get('immutable') is True,'enable immutable releases before activation; existing mutable tag cannot be reused')
if __name__=='__main__':main()
