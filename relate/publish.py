"""Actions only: publish the checked data, and separately activate it by CAS."""
import base64
import datetime as dt
import os,re,json,hashlib,urllib.request,urllib.error,sys,runpy
from http.client import HTTPException
from pathlib import Path
WIRE = runpy.run_path(str(Path(__file__).resolve().with_name('transport.py')))
REPO='bguenther557/eu-law-graph'
ASSETS=('eu-law-graph.rl','qa.json','changes.md')
ROOT='https://api.github.com/repos/'+REPO

def need(ok,msg):
    if not ok: raise ValueError(msg)

def valid(s):return isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s)
def fmt(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()

BASELINE_SHA256 = '1fe5acb7addc2ea5210953ab1232c4d0f77bf770b77204b3e2217ee84376b4b6'
BATCH_FIELDS = set('schema operation_id predecessor parent_manifest_sha256 lane run_id changes '
                   'revisions qa document_key source_sha256 date notes version issues'.split())
VERSION = r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}'


def digest(obj):
    return sha(fmt(obj).encode())


def strict_json(raw):
    def strict(pairs):
        data = dict(pairs)
        need(len(data) == len(pairs), 'duplicate JSON key')
        return data
    value = json.loads(raw.decode('utf-8'), object_pairs_hook=strict)
    fmt(value)  # Reject non-finite numbers, including overflowing floats.
    return value


def join_request(root, op):
    """The unprivileged builder and the isolated publisher read the same wire."""
    need(valid(op), 'unsafe operation')
    request_dir = Path(root) / 'requests' / op
    complete = request_dir / 'complete.json'
    need(not request_dir.parent.is_symlink() and not request_dir.is_symlink()
         and complete.is_file() and not complete.is_symlink(), 'unsafe request path')
    m = strict_json(complete.read_bytes())
    need(type(m) is dict and set(m) == {'operation_id', 'size', 'sha256', 'parts'}
         and m['operation_id'] == op and type(m['size']) is int and 0 < m['size'] <= 64_000_000
         and type(m['parts']) is list and 0 < len(m['parts']) <= 500, 'bad request manifest')
    need(complete.read_bytes() == (fmt(m)+'\n').encode(), 'noncanonical request manifest')
    want = {f'{i:05d}.txt' for i in range(len(m['parts']))} | {'complete.json'}
    need({f.name for f in request_dir.iterdir()} in (want, want | {'review.json'})
         and not (request_dir / 'review.json').is_symlink(), 'request inventory')
    data = bytearray()
    for i, h in enumerate(m['parts']):
        part = request_dir / f'{i:05d}.txt'
        need(not part.is_symlink() and part.is_file() and part.stat().st_size <= 500_000, 'part path')
        b = part.read_bytes()
        need(sha(b) == h and b.endswith(b'\n'), 'part hash')
        decoded = base64.b64decode(b[:-1], validate=True)
        need(decoded and base64.b64encode(decoded)+b'\n' == b, 'noncanonical part bytes')
        data.extend(decoded)
        need(len(data) <= m['size'], 'request overflow')
    raw = bytes(data)
    need(len(raw) == m['size'] and sha(raw) == m['sha256'], 'request hash')
    req = strict_json(raw)
    need(type(req) is dict and req.get('operation_id') == op and fmt(req).encode() == raw,
         'request identity')
    return req


def check_version(parent, req):
    version, day = req['version'], req['date']
    need(isinstance(version, str) and re.fullmatch(VERSION, version), 'invalid version')
    need(isinstance(day, str) and dt.date.fromisoformat(day).isoformat() == day, 'invalid release date')
    if 'version' not in parent:
        need(req['parent_manifest_sha256'] == BASELINE_SHA256, 'unrecognized unversioned parent')
        return  # The first arithmetic version, like all deltas, is checked by batch.extend.
    old = parent['version']
    need(isinstance(old, str) and re.fullmatch(VERSION, old) and parent.get('tag') == 'v' + old
         and parent.get('date', '') <= day and parent.get('run_id') != req['run_id'], 'stale batch')
    major, minor, patch = map(int, old.split('.'))
    need(version in (f'{major+1}.0.0', f'{major}.{minor+1}.0', f'{major}.{minor}.{patch+1}'),
         'version is not a direct successor')


def checked_notes(root, req):
    body = req['notes']
    need(isinstance(body, str) and 'TL;DR' in body.upper() and '.rl' in body.lower()
         and re.search(r'\brepo(?:sitory)?\b', body, re.I)
         and re.search(r'AI[- ]generated|generated (?:by|using|with) (?:AI|artificial intelligence)', body, re.I),
         'missing release notes summary or AI disclaimer')
    path = root / 'docs' / 'releases' / f"{req['date']}-v{req['version']}.md"
    need(not path.parent.parent.is_symlink() and not path.parent.is_symlink()
         and path.is_file() and not path.is_symlink() and path.read_bytes() == body.encode(),
         'reviewed notes path or bytes changed')


def batch_fields(req):
    # Also used in an isolated Actions process without the checkout on sys.path.
    runpy.run_path(str(Path(__file__).resolve().with_name('delta.py')))['bind_pdf_order'](req)
    docs = []
    for change in req['changes']:
        need(isinstance(change, dict) and change.get('schema') == 'akn4eu/change@1'
             and change.get('predecessor') == req['predecessor']
             and isinstance(change.get('document_key'), str) and change['document_key'].strip()
             and valid(change.get('source_sha256')), 'invalid batch document')
        docs.append({k: change[k] for k in ('document_key', 'source_sha256')})
    need(len({d['document_key'] for d in docs}) == len(docs)
         and digest([d['source_sha256'] for d in docs]) == req['source_sha256'], 'batch source drift')
    return dict(documents=docs, request_sha256=digest(req),
                **{k: req[k] for k in ('version', 'date', 'run_id', 'parent_manifest_sha256',
                                       'document_key', 'source_sha256')})


def reviewed(root, op, expected):
    """Rebind the exact dispatch, source pointer, reviews and notes at this checkout."""
    need(valid(op) and valid(expected) and op != COMPACT_JOB, 'only a reviewed batch may be built')
    req = join_request(root, op)
    need(set(req) == BATCH_FIELDS and req['schema'] == 'akn4eu/batch@1'
         and op == digest({k:v for k,v in req.items() if k != 'operation_id'})
         and valid(req['run_id']) and req['document_key'] == 'batch:' + req['run_id']
         and req['lane'] in ('night', 'weekly', 'special') and isinstance(req['changes'], list)
         and isinstance(req['revisions'], list) and (req['changes'] or req['revisions'])
         and isinstance(req['issues'], dict) and isinstance(req['qa'], dict)
         and isinstance(req['qa'].get('aggregate'), list), 'invalid batch request')
    current = root / 'current.json'
    need(current.is_file() and not current.is_symlink(), 'missing current pointer')
    raw = current.read_bytes()
    parent = strict_json(raw)
    need(isinstance(parent, dict) and sha(raw) == req['parent_manifest_sha256']
         and valid(req['predecessor']) and parent.get('logical_sha256') == req['predecessor'] != expected
         and op != parent.get('operation_id'), 'stale or replayed batch')
    check_version(parent, req)
    checked_notes(root, req)
    fields = batch_fields(req)
    receipt = root / 'requests' / op / 'review.json'
    need(receipt.is_file() and not receipt.is_symlink(), 'missing review')
    review = strict_json(receipt.read_bytes())
    admit(dict(operation_id=op, logical_sha256=expected, request_sha256=fields['request_sha256']), review)
    need([digest(item) for item in req['qa']['aggregate']] == [review['qa1'], review['qa2']],
         'review report drift')
    return parent, req, review, fields


def check_env(env):
    need(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REPOSITORY_ID')=='1312709195' and env.get('GITHUB_ACTOR')=='bguenther557' and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_REF')=='refs/heads/main' and re.fullmatch('[0-9a-f]{40}',env.get('GITHUB_SHA','')) and valid(env.get('OP')) and valid(env.get('EXPECTED')),'not admitted')

def remaining(expected,assets):
    seen=set()
    for a in assets:
        name=a['name'];need(name not in seen and name in expected,'unexpected asset');seen.add(name)
        need(a['state']=='uploaded' and a['size']==expected[name]['size'] and a.get('digest')=='sha256:'+expected[name]['sha256'],'asset drift or interrupted upload; reconcile draft')
    return sorted(set(expected)-seen)

def admit(p,r):
    need(type(r) is dict and set(r) == {'status','qa1','qa2','operation_id','logical_sha256','request_sha256'}, 'review fields')
    need(r.get('status')=='pass' and valid(r.get('qa1')) and valid(r.get('qa2')) and r['qa1']!=r['qa2'],'two distinct reviews required')
    for k in ('operation_id','logical_sha256','request_sha256'):need(valid(p.get(k)) and p[k]==r.get(k),'review does not bind '+k)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('unexpected API redirect')

def open_mutation(opener, request, fields, action, timeout, sends):
    # Payload, opener and all prerequisite reads are complete. No logging or
    # other I/O between the runner's clock sample and the outbound call.
    stamp = WIRE['send_stamp'](fields, os.environ['TICKET'], action)
    try:
        with opener.open(request,timeout=timeout) as response:
            return json.load(response)
    finally:
        sends.append(stamp)
        print(WIRE['SEND_MARKER'] + fmt(stamp), flush=True)


def api(path,method='GET',obj=None,asset=None,*,sends=None):
    check_env(os.environ)
    headers={'Authorization':'Bearer '+os.environ['RELEASE_TOKEN'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Content-Type':'application/json'}
    link=ROOT+path;data=fmt(obj).encode() if obj is not None else None
    if asset:
        need(asset.name in ASSETS+('manifest.json',) and re.fullmatch(r'/releases/[0-9]+/assets',path),'upload scope')
        link='https://uploads.github.com/repos/'+REPO+path+'?name='+asset.name
        headers['Content-Type']='application/octet-stream';data=asset.read_bytes()
    req=urllib.request.Request(link,data=data,headers=headers,method=method)
    opener = urllib.request.build_opener(NoRedirect())
    if method == 'GET':
        with opener.open(req,timeout=240) as r:return json.load(r)
    fields = policy()['require_ticket'](os.environ)
    need(fields['phase'] == 'publish' and sends is not None, 'release write only during publication')
    if method == 'POST' and asset:
        action = 'asset:' + asset.name
    elif method == 'POST' and path == '/releases' and obj['draft'] is True:
        action = 'draft'
    elif method == 'PATCH' and re.fullmatch(r'/releases/[0-9]+',path) and obj['draft'] is False:
        action = 'publish'
    else:
        raise ValueError('unexpected release mutation')
    return open_mutation(opener, req, fields, action, 240 if asset else 30, sends)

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
    p = strict_json(raw)
    meta = {}
    for n in ASSETS:
        asset = out / n
        need(asset.is_file() and not asset.is_symlink() and asset.stat().st_size > 0, 'unsafe input')
        meta[n] = dict(sha256=sha(asset.read_bytes()), size=asset.stat().st_size)
    need(fmt(meta) == fmt(p['assets']) and type(p['size']) is int
         and meta['eu-law-graph.rl'] == dict(size=p['size'], sha256=p['sha256'])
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


def policy():
    # -I excludes checkout files from sys.path; load only our reviewed sibling.
    return runpy.run_path(str(Path(__file__).resolve().with_name('action_guard.py')))


def publication_guard(commit):
    """Re-read the exact check before writing and again before making a draft public."""
    guard = policy()
    fields = guard['require_ticket'](os.environ) if 'TICKET' in os.environ else None
    run = fields['check_run'] if fields else os.environ.get('CHECK_RUN', '')
    need(os.environ.get('PHASE') == 'publish' and re.fullmatch('[1-9][0-9]{0,19}', run)
         and os.environ.get('GITHUB_RUN_ATTEMPT') == '1'
         and os.environ.get('GITHUB_TRIGGERING_ACTOR') == 'bguenther557'
         and os.environ.get('RELEASE_TOKEN'), 'publication requires a checked workflow')
    now = dt.datetime.now(dt.timezone.utc)
    if fields:
        if 'build_head' in fields:
            guard['verify_promotion'](fields, after_transfer=True)
        guard['verify_artifact'](os.environ, fields, now, api)
    else:
        guard['verify_check'](api('/actions/runs/' + run), os.environ, now)
    fresh_head(commit)


def tag_commit(tag):
    try:
        ref = api('/git/ref/tags/' + tag)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    need(ref['ref'] == 'refs/tags/' + tag, 'wrong tag ref')
    target = ref['object']
    if target['type'] == 'tag':
        need(re.fullmatch('[0-9a-f]{40}', target['sha']), 'invalid tag object')
        annotated = api('/git/tags/' + target['sha'])
        need(annotated['tag'] == tag and annotated['sha'] == target['sha'], 'wrong annotated tag')
        target = annotated['object']
    need(target['type'] == 'commit' and re.fullmatch('[0-9a-f]{40}', target['sha']), 'wrong tag type')
    return target['sha']


def find_release(tag):
    matches = []
    for page in range(1, 101):
        group = api('/releases?per_page=100&page=' + str(page))
        need(isinstance(group, list), 'bad release inventory')
        matches.extend(x for x in group if x['tag_name'] == tag)
        if len(group) < 100:
            break
    else:
        raise ValueError('release inventory truncated')
    need(len(matches) < 2, 'ambiguous existing release')
    return matches[0] if matches else None


def release_identity(rel, rid, target, draft):
    need(type(rid) is int and rid > 0 and rel['id'] == rid and type(draft) is bool
         and rel['draft'] is draft and rel['prerelease'] is False
         and all(rel[k] == target[k] for k in ('tag_name', 'target_commitish', 'name')),
         'conflicting release or draft')
    need(rel.get('body') == target['body'], 'release body does not match reviewed notes')
    if not draft:
        need(rel.get('immutable') is True, 'published release is not immutable')
    assets = rel['assets']
    need(all(type(a.get('id')) is int and a['id'] > 0 for a in assets)
         and len({a['id'] for a in assets}) == len(assets), 'invalid asset identity')
    return assets


def batch_candidate(root, p, commit, op, expected):
    parent, req, review, fields = reviewed(root, op, expected)
    wanted = dict(schema='akn4eu/relate@1', repo=REPO, engine='1.7.0',
                  tag='v' + req['version'], operation_id=op, logical_sha256=expected,
                  predecessor=parent['logical_sha256'], commit=commit, name=ASSETS[0],
                  assets=p['assets'], qa_sha256=p['assets']['qa.json']['sha256'],
                  **p['assets'][ASSETS[0]], **fields)
    need(fmt(p) == fmt(wanted), 'wrong batch release')
    return review, req


def verify_batch_delivery(root, out, p, commit, op, expected):
    review, req = batch_candidate(root, p, commit, op, expected)
    need((out/'changes.md').read_bytes() == req['notes'].encode(), 'delivery notes mismatch')
    qa = strict_json((out/'qa.json').read_bytes())
    need(all(qa.get(k) == p[k] for k in ('schema','logical_sha256','operation_id')), 'QA binding drift')
    return review, req['notes']


def main(verify_only=False):
    check_env(os.environ)
    execution, op = os.environ['GITHUB_SHA'], os.environ['OP']
    fields = policy()['require_ticket'](os.environ) if 'TICKET' in os.environ else None
    built = WIRE['build_head'](fields) if fields is not None and 'build_head' in fields else execution
    out = Path('delivery')
    p = verify_delivery(out, os.environ.get('CANDIDATE_SHA256'))
    review, body = verify_batch_delivery(Path('.'), out, p, built, op, os.environ['EXPECTED'])
    if fields is not None:
        need(fields['request'] == p['request_sha256'] and
             (fields['phase'] == 'check' or fields['candidate'] == os.environ['CANDIDATE_SHA256']),
             'candidate differs from dispatch')
    if verify_only:
        need('RELEASE_TOKEN' not in os.environ, 'unexpected write credential')
        print('Transfer verified:', p['size'], p['sha256'], p['logical_sha256'])
        return
    need('TICKET' in os.environ and WIRE['send_fields'](fields), 'historical publication is read-only')
    sends = []
    tag = p['tag']
    target = dict(tag_name=tag, target_commitish=built, name='EU Law Graph · ' + tag, body=body)
    publication_guard(execution)
    rel = find_release(tag)
    existing = tag_commit(tag)
    if rel is None:
        need(existing is None, 'tag already exists without the reviewed release')
        fresh_head(execution)
        rel = api('/releases', 'POST', dict(target, draft=True, prerelease=False,
                                             make_latest='false', generate_release_notes=False), sends=sends)
        need(rel['draft'] is True, 'expected a draft')
    rid, draft = rel['id'], rel['draft']
    release_identity(rel, rid, target, draft)
    need(existing == (None if draft else built), 'conflicting tag target')
    path = '/releases/' + str(rid)
    meta = p['assets'].copy()
    actual = release_identity(api(path), rid, target, draft)
    missing = remaining(meta, [a for a in actual if a['name'] != 'manifest.json'])
    if missing:
        need(draft and not any(a['name'] == 'manifest.json' for a in actual), 'incomplete sealed release')
        for name in missing:
            api(path + '/assets', 'POST', asset=out/name, sends=sends)
    actual = release_identity(api(path), rid, target, draft)
    need(not remaining(meta, [a for a in actual if a['name'] != 'manifest.json']), 'incomplete draft')
    db_id = next(a['id'] for a in actual if a['name'] == ASSETS[0])
    p.update(release_id=rid, asset_id=db_id, reviews=review)
    b = (fmt(p) + '\n').encode()
    (out/'manifest.json').write_bytes(b)
    meta['manifest.json'] = {'size':len(b), 'sha256':sha(b)}
    for name in remaining(meta, actual):
        need(draft and name == 'manifest.json', 'draft incomplete')
        api(path + '/assets', 'POST', asset=out/name, sends=sends)
    complete = release_identity(api(path), rid, target, draft)
    need(not remaining(meta, complete) and any(a['name'] == ASSETS[0] and a['id'] == db_id
                                              for a in complete), 'upload not verified')
    if draft:
        need(tag_commit(tag) is None, 'tag created during upload')
        publication_guard(execution)
        try:
            api(path, 'PATCH', dict(draft=False, prerelease=False, make_latest='false'), sends=sends)
        except (OSError, ValueError, HTTPException):
            if api(path)['draft'] is not False:
                raise
    readback = api(path)
    live = release_identity(readback, rid, target, False)
    need(not remaining(meta, live) and {a['name']:a['id'] for a in live} ==
         {a['name']:a['id'] for a in complete} and tag_commit(tag) == built,
         'publication or tag readback failed')
    WIRE['verify_sends'](fields, os.environ['TICKET'], sends)
    effected = effect_time(readback['published_at'])
    print('Release id', rid, 'logical', p['logical_sha256'], 'immutable', True, 'not activated')
    print('Published delivery:', fmt(dict(WIRE['checked_file'](p), release=rid, asset=db_id, manifest=sha(b))))
    print('Publication effected:', effected)


def effect_time(value):
    when = dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    need(when.tzinfo == dt.timezone.utc, 'invalid remote effect timestamp')
    return value


def pointer_at(commit):
    result = api('/contents/current.json?ref=' + commit)
    need(result['path'] == result['name'] == 'current.json' and result['type'] == 'file'
         and result['encoding'] == 'base64', 'wrong pointer object')
    raw = base64.b64decode(result['content'].replace('\n', ''), validate=True)
    need(result['size'] == len(raw) and result['sha'] == WIRE['blob'](raw), 'pointer readback differs')
    return raw


class AssetRedirect(NoRedirect):
    def redirect_request(self, req, fp, code, msg, headers, url):
        from urllib.parse import urlparse
        parsed = urlparse(url)
        need(parsed.scheme == 'https' and parsed.netloc in {'release-assets.githubusercontent.com',
             'objects.githubusercontent.com', 'github-releases.githubusercontent.com'} and not parsed.fragment,
             'unexpected manifest redirect')
        return urllib.request.HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, url)


def published_manifest(fields, req):
    rid = int(fields['release'])
    tag = 'v' + req['version']
    built = WIRE['build_head'](fields)
    target = dict(tag_name=tag, target_commitish=built, name='EU Law Graph · ' + tag, body=req['notes'])
    rows = release_identity(api('/releases/' + str(rid)), rid, target, False)
    need(tag_commit(tag) == built, 'wrong published tag')
    item, = (r for r in rows if r['name'] == 'manifest.json')
    url = 'https://github.com/' + REPO + '/releases/download/' + tag + '/manifest.json'
    need(item['browser_download_url'] == url and type(item['size']) is int and 0 < item['size'] <= 1_000_000
         and item['digest'] == 'sha256:' + fields['manifest'], 'wrong released manifest')
    with urllib.request.build_opener(AssetRedirect()).open(url, timeout=30) as reply:
        raw = reply.read(item['size'] + 1)
    need(len(raw) == item['size'] and sha(raw) == fields['manifest'], 'manifest download differs')
    p = strict_json(raw)
    need(raw == (fmt(p) + '\n').encode() and p['release_id'] == rid and p['reviews'] == req['review'],
         'bound manifest differs')
    candidate = {k: v for k, v in p.items() if k not in ('release_id', 'asset_id', 'reviews')}
    need(sha((fmt(candidate) + '\n').encode()) == fields['candidate'], 'published bytes differ from check')
    batch_candidate(Path('.'), candidate, built, fields['operation'], fields['expected'])
    need(not remaining(dict(p['assets'], **{'manifest.json': dict(size=len(raw), sha256=sha(raw))}), rows)
         and [r['id'] for r in rows if r['name'] == p['name']] == [p['asset_id']], 'released assets differ')
    return raw


def graphql_commit(fields, raw, ticket, sends):
    headline, body = WIRE['activation_message'](fields['operation'], ticket)
    mutation = 'mutation Activate($input: CreateCommitOnBranchInput!) { createCommitOnBranch(input: $input) { commit { oid } } }'
    variables = dict(input=dict(branch=dict(repositoryNameWithOwner=REPO, branchName='main'),
                               expectedHeadOid=fields['head'], message=dict(headline=headline, body=body),
                               fileChanges=dict(additions=[dict(path='current.json',
                                                                contents=base64.b64encode(raw).decode('ascii'))])))
    payload = fmt(dict(query=mutation, variables=variables)).encode()
    request = urllib.request.Request('https://api.github.com/graphql', data=payload, method='POST',
           headers={'Authorization': 'Bearer ' + os.environ['RELEASE_TOKEN'],
                    'Content-Type': 'application/json', 'Accept': 'application/vnd.github+json'})
    opener = urllib.request.build_opener(NoRedirect())
    need(policy()['require_ticket'](os.environ) == fields and fields['phase'] == 'activate' and
         os.environ['TICKET'] == ticket, 'activation ticket differs at send')
    result = open_mutation(opener, request, fields, 'activate', 30, sends)
    need(not result.get('errors'), 'GitHub rejected pointer CAS')
    commit = result['data']['createCommitOnBranch']['commit']['oid']
    need(WIRE['hexed'](commit, 40) and commit != fields['head'], 'no conditional commit returned')
    return commit


def checked_activation(commit, fields, raw, ticket):
    need(WIRE['hexed'](commit, 40) and commit != fields['head'], 'activation commit unavailable')
    detail = api('/commits/' + commit + '?per_page=100')
    headline, body = WIRE['activation_message'](fields['operation'], ticket)
    need(detail['sha'] == commit and [row['sha'] for row in detail['parents']] == [fields['head']]
         and detail['commit']['message'] == headline + '\n\n' + body
         and len(detail['files']) == 1 and detail['files'][0]['filename'] == 'current.json'
         and detail['files'][0]['status'] == 'modified' and detail['files'][0]['sha'] == WIRE['blob'](raw)
         and pointer_at(commit) == raw, 'activation parent, paths or bytes differ')
    return effect_time(detail['commit']['committer']['date'])


def activate_pointer(fields, raw, ticket):
    """Use GitHub's server-side branch precondition, not the preflight GET, as the lock."""
    fresh_head(fields['head'])
    need(WIRE['blob'](pointer_at(fields['head'])) == fields['pointer'], 'pinned pointer differs')
    sends = []
    try:
        result = graphql_commit(fields, raw, ticket, sends)
    except (OSError, ValueError, KeyError, TypeError, HTTPException):
        if not sends:
            raise
        # A lost response is not a rejection. Follow the pointer's own history
        # at a pinned tip; an unrelated follow-up commit is not the activation.
        result = api('/commits/main')['sha']
        if pointer_at(result) == raw:
            rows = api('/commits?sha=' + result + '&path=current.json&per_page=1')
            need(isinstance(rows,list) and len(rows)==1 and WIRE['hexed'](rows[0]['sha'],40),
                 'ambiguous pointer history')
            result = rows[0]['sha']
    WIRE['verify_sends'](fields, ticket, sends)
    print('Activation effected:', checked_activation(result, fields, raw, ticket))
    return result


def activate():
    guard = policy()
    fields = guard['require_ticket'](os.environ)
    need(fields['phase'] == 'activate' and fields['publish_ticket'] == WIRE['bind'](WIRE['publish_fields'](fields)),
         'publication does not match activation')
    if 'build_head' in fields:
        guard['verify_promotion'](fields)
        guard['verify_artifact'](os.environ, fields, dt.datetime.now(dt.timezone.utc), api)
    publication = api('/actions/runs/' + fields['publish_run'])
    if 'build_head' in fields:
        guard['verify_publisher_origin'](publication)
    guard['verify_run'](publication, os.environ, 'publish', fields['publish_run'], fields['publish_ticket'])
    _, req, review, _ = reviewed(Path('.'), fields['operation'], fields['expected'])
    need(review['request_sha256'] == fields['request'], 'request does not match activation')
    raw = published_manifest(fields, dict(req, review=review))
    commit = activate_pointer(fields, raw, os.environ['TICKET'])
    print('Activated pointer:', fmt(dict(commit=commit, parent=fields['head'], path='current.json',
                                         blob=WIRE['blob'](raw), manifest=sha(raw))))


if __name__ == '__main__':
    if sys.argv[1:] == ['--receive']:
        receive(Path('incoming'), Path('delivery'), os.environ['ARCHIVE_SHA256'], os.environ['CANDIDATE_SHA256'])
        artifact = os.environ['ARTIFACT_ID']
        need(WIRE['positive'](artifact), 'invalid artifact ID')
        print('Transfer seal:', fmt(dict(artifact=artifact, archive=os.environ['ARCHIVE_SHA256'].removeprefix('sha256:'),
                                         candidate=os.environ['CANDIDATE_SHA256'])))
    elif sys.argv[1:] == ['--activate']:
        activate()
    else:
        need(sys.argv[1:] in ([], ['--verify-only']), 'invalid mode')
        main(verify_only=bool(sys.argv[1:]))
