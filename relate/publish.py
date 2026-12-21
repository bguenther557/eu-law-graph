"""GitHub Actions only. Receives a sealed data artifact; never executes it.
No writes to branches. Activation is an independent, verified pointer CAS.
"""
import os,re,json,hashlib,urllib.request,urllib.error,sys
from pathlib import Path
REPO='bguenther557/eu-law-graph'
ASSETS=('eu-law-graph.rl','qa.json','changes.md')
ROOT='https://api.github.com/repos/'+REPO

def need(ok,msg):
    if not ok: raise ValueError(msg)

def valid(s):return isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s)
def fmt(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()

def check_env(env):
    need(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REPOSITORY_ID')=='1312709195' and env.get('GITHUB_ACTOR')=='bguenther557' and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_REF')=='refs/heads/main' and re.fullmatch('[0-9a-f]{40}',env.get('GITHUB_SHA','')) and valid(env.get('OP')) and valid(env.get('EXPECTED')),'not admitted')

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

# Physical edition only. The workflow input is NOT a legal operation ID.
# SHA-256 of the domain separator followed by the exact original current.json.
COMPACT_JOB = 'f1065e5dd47a6fa8831caa2ff3572426a2c310b2e3fa69028ffe09272df9d9ad'
EDITION_SUFFIX = '-eu-law-graph'


def compact_source(path):
    need(path.is_file() and not path.is_symlink(), 'missing edition source')
    data = path.read_bytes()
    need(sha(b'eu-law-graph/asset-name-v1\n' + data) == COMPACT_JOB, 'stale edition source')
    return json.loads(data)


def check_edition(old, candidate, review):
    # The reviewed operation, source, logical predecessor and legal QA stay intact.
    skip = {'release_id', 'asset_id', 'reviews'}
    variable = {'name', 'repo', 'tag', 'commit', 'assets'}
    need(sha(b'eu-law-graph/asset-name-v1\n' + (fmt(old)+'\n').encode()) == COMPACT_JOB, 'wrong source')
    need(set(candidate) == set(old) - skip and review == old['reviews'], 'edition fields')
    need(all(candidate[k] == old[k] for k in set(candidate) - variable), 'edition drift')
    need(old['tag'] == 'akn-' + old['operation_id'] + '-compact2' and
         candidate['tag'] == 'akn-' + old['operation_id'] + EDITION_SUFFIX and
         candidate['repo'] == REPO and candidate['name'] == ASSETS[0] and
         set(candidate['assets']) == set(ASSETS) and
         candidate['assets']['qa.json'] == old['assets']['qa.json'] and
         candidate['assets'][ASSETS[0]] == old['assets']['akn4eu.rl'] and
         re.fullmatch('[a-f0-9]{40}',candidate['commit']) and
         candidate['commit'] != old['commit'], 'wrong edition')


def fresh_head(commit):
    need(api('/commits/main')['sha'] == commit, 'head drift: not publishing')


def verify_delivery(out, expected):
    need(out.is_dir() and not out.is_symlink() and
         {f.name for f in out.iterdir()} == set(ASSETS) | {'candidate.json'}, 'delivery scope')
    candidate = out / 'candidate.json'
    need(candidate.is_file() and not candidate.is_symlink(), 'unsafe candidate')
    raw = candidate.read_bytes()
    need(valid(expected) and sha(raw) == expected, 'candidate changed in transit')
    p = json.loads(raw)
    meta = {}
    for n in ASSETS:
        asset = out / n
        need(asset.is_file() and not asset.is_symlink() and asset.stat().st_size > 0, 'unsafe input')
        meta[n] = dict(sha256=sha(asset.read_bytes()), size=asset.stat().st_size)
    need(meta == p['assets'] and meta['eu-law-graph.rl'] == dict(size=p['size'], sha256=p['sha256'])
         and p['qa_sha256'] == meta['qa.json']['sha256'], 'delivery drift')
    return p


def receive(inbox, target, archive_sha, candidate_sha):
    """Bypass the deprecated Node ZIP extractor, not the digest checks."""
    import stat
    import tempfile
    import zipfile
    need('RELEASE_TOKEN' not in os.environ, 'unexpected release credential')
    need(not target.exists() and not target.is_symlink(), 'refuse overwrite')
    need(inbox.is_dir() and not inbox.is_symlink(), 'missing transfer directory')
    files = list(inbox.iterdir())
    need(len(files) == 1 and files[0].is_file() and not files[0].is_symlink(), 'transfer scope')
    expected = archive_sha.removeprefix('sha256:')
    limit = 1_073_741_824
    need(valid(expected) and 0 < files[0].stat().st_size <= limit, 'invalid transfer')
    with files[0].open('rb') as raw, tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        need(hashlib.file_digest(raw, 'sha256').hexdigest() == expected, 'archive hash mismatch')
        raw.seek(0)
        output = Path(tmp) / 'verified'
        output.mkdir()
        with zipfile.ZipFile(raw) as z:
            items = z.infolist()
            names = (*ASSETS, 'candidate.json')
            need(len(items) == len(names) and {i.orig_filename for i in items} == set(names), 'archive inventory')
            need(sum(i.file_size for i in items) <= limit, 'archive too large')
            for name in names:
                info = z.getinfo(name)
                need(info.filename == info.orig_filename == name and info.file_size > 0
                     and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                     and not info.flag_bits & 1 and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                     'unexpected archive member')
                with z.open(info) as src, (output / name).open('xb') as dest:
                    while block := src.read(1024 * 1024):
                        need(dest.tell() + len(block) <= info.file_size, 'overlong archive member')
                        dest.write(block)
                    need(dest.tell() == info.file_size, 'incomplete archive member')
        verify_delivery(output, candidate_sha)
        output.rename(target)
    print('Verified CI archive and exact delivery inventory')


def main(verify_only=False):
    check_env(os.environ)
    commit = os.environ['GITHUB_SHA']
    job = os.environ['OP']
    curr = Path('current.json')
    compact = job == COMPACT_JOB
    old = compact_source(curr) if compact else None
    op = old['operation_id'] if compact else job
    tag = 'akn-' + op + (EDITION_SUFFIX if compact else '')
    out = Path('delivery')
    p = verify_delivery(out, os.environ.get('CANDIDATE_SHA256'))
    review = json.loads((Path('requests')/op/'review.json').read_bytes())
    admit(p, review)
    need(p['commit']==commit and p['operation_id']==op and p['logical_sha256']==os.environ['EXPECTED'] and p['tag']==tag and p['repo']==REPO and p['name']=='eu-law-graph.rl' and p['engine']=='1.7.0' and p['schema']=='akn4eu/relate@1','wrong release')
    if compact:
        check_edition(old, p, review)
    else:
        previous = json.loads(curr.read_bytes())['logical_sha256'] if curr.is_file() else None
        need(previous == p['predecessor'] and previous != p['logical_sha256'], 'stale pointer')
    if verify_only:
        need('RELEASE_TOKEN' not in os.environ, 'unexpected write credential')
        print('Transfer verified:', p['size'], p['sha256'], p['logical_sha256'])
        return
    need(os.environ.get('PHASE') == 'publish' and re.fullmatch('[1-9][0-9]*', os.environ.get('CHECK_RUN','')),
         'publication requires a checked workflow')
    fresh_head(commit)
    meta = p['assets'].copy()
    matches=[]
    for page in range(1,101):
        group=api('/releases?per_page=100&page='+str(page));matches.extend(x for x in group if x['tag_name']==tag)
        if len(group)<100:break
    else:raise ValueError('release inventory truncated')
    need(len(matches)<2,'ambiguous existing release')
    body='EU Law Graph '+op+'\n\nSee changes.md and qa.json. Only current.json identifies the active release.'
    if compact:
        body = 'Download eu-law-graph.rl with the updated reader. The database is byte-for-byte identical to the compact2 release; legal content and review evidence are unchanged.\n\n' + body
    if matches:
        rel=matches[0];need(rel['target_commitish']==commit,'conflicting draft or published tag')
    else:
        rel=api('/releases','POST',dict(tag_name=tag,target_commitish=commit,name='EU Law Graph · '+op[:12]+(' · eu-law-graph.rl' if compact else ''),body=body,draft=True,prerelease=False,make_latest='false',generate_release_notes=False))
    rid=int(rel['id']);path='/releases/'+str(rid);need(rel['tag_name']==tag,'wrong tag')
    actual=api(path)['assets'];missing=remaining(meta,[a for a in actual if a['name']!='manifest.json'])
    for n in missing:
        need(rel['draft'],'published asset missing');api(path+'/assets','POST',asset=out/n)
    actual=api(path)['assets'];need(not remaining(meta,[a for a in actual if a['name']!='manifest.json']),'incomplete draft')
    p.update(release_id=rid,asset_id=next(x['id'] for x in actual if x['name']=='eu-law-graph.rl'),reviews=review)
    b=(fmt(p)+'\n').encode();(out/'manifest.json').write_bytes(b);meta['manifest.json']={'size':len(b),'sha256':sha(b)}
    for n in remaining(meta,actual):
        need(rel['draft'] and n=='manifest.json','draft incomplete');api(path+'/assets','POST',asset=out/n)
    need(not remaining(meta,api(path)['assets']),'upload not verified');fresh_head(commit)
    if rel['draft']:api(path,'PATCH',dict(draft=False,prerelease=False,make_latest='false'))
    live=api(path);need(not live['draft'] and live['tag_name']==tag and not remaining(meta,live['assets']),'publication readback failed')
    print('Release id',rid,'logical',p['logical_sha256'],'immutable',live.get('immutable'),'not activated')
    need(live.get('immutable') is True,'enable immutable releases before activation; existing mutable tag cannot be reused')
if __name__ == '__main__':
    if sys.argv[1:] == ['--receive']:
        receive(Path('incoming'), Path('delivery'), os.environ['ARCHIVE_SHA256'], os.environ['CANDIDATE_SHA256'])
    else:
        need(sys.argv[1:] in ([], ['--verify-only']), 'invalid mode')
        main(verify_only=bool(sys.argv[1:]))
