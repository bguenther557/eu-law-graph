"""Data contract and authenticated entry for an immutable release phase."""
import base64, hashlib, json, re, subprocess, tempfile
from pathlib import Path

REPO = 'bguenther557/eu-law-graph'
RID = 1312709195
OWNER = 'bguenther557'
FLOW = '.github/workflows/graph-package.yml'
KEY = Path(__file__).resolve().with_name('package-signing.pub')
PIN = '959adf342d650986cbce076c6a8586514ad977b9cfa2b1a4e4155be642e1ea6f'
DB = 'eu-law-graph.rl'
SENDS = {'draft': ('draft', 'asset:'+DB), 'finish': ('asset:qa.json', 'asset:changes.md', 'asset:manifest.json', 'publish'),
         'audit': (), 'activate': ('activate',), 'reader': ()}
PHASES = tuple(SENDS)
FIELDS = set('schema repo repo_id order operation version phase number build publisher head stage index parent candidate graph qa release_id asset_id'.split())

def need(ok, message):
    if not ok:
        raise ValueError(message)

def enc(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def strict(raw):
    def unique(pairs):
        data = dict(pairs)
        need(len(data) == len(pairs), 'duplicate field')
        return data
    def reject(_):
        raise ValueError('not an integer')
    return json.loads(raw, object_pairs_hook=unique, parse_float=reject, parse_constant=reject)

def validate(x):
    need(type(x) is dict and x.keys() == FIELDS and x['schema'] == 'elg/package-dispatch@1', 'schema')
    need(x['repo'] == REPO and type(x['repo_id']) is int and x['repo_id'] == RID, 'target')
    for key in ('order','operation','index','parent','candidate','graph','qa','build','publisher','head','stage'):
        pattern = '[a-f0-9]{40}' if key in ('build','publisher','head','stage') else '[a-f0-9]{64}'
        need(type(x[key]) is str and re.fullmatch(pattern, x[key]), 'invalid '+key)
    need(x['head'] == x['publisher'] and x['stage'] not in (x['head'], x['build']), 'ref binding')
    need(x['phase'] in PHASES and type(x['number']) is int and x['number']>0, 'phase')
    need(type(x['version']) is str and re.fullmatch(r'(?:0|[1-9][0-9]*)(?:[.](?:0|[1-9][0-9]*)){2}',x['version']), 'version')
    for key in ('release_id','asset_id'):
        need(type(x[key]) is int and (x[key] == 0 if x['phase']=='draft' else x[key] > 0),'missing or premature identity')
    return x

def admit(env):
    body=base64.b64decode(env['TICKET'], validate=True)
    sig=base64.b64decode(env['SIGNATURE'], validate=True)
    need(0<len(body)<=2048 and len(sig)==64, 'size')
    x=validate(strict(body))
    need(enc(x)==body and not KEY.is_symlink() and sha(KEY.read_bytes())==PIN, 'ticket or key')
    values=dict(GITHUB_SHA=x['head'], GITHUB_RUN_NUMBER=str(x['number']), GITHUB_RUN_ATTEMPT='1',
                GITHUB_REPOSITORY=REPO, GITHUB_REPOSITORY_ID=str(RID), GITHUB_REPOSITORY_OWNER_ID='225951116',
                GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF='refs/heads/main',
                GITHUB_WORKFLOW_REF=REPO+'/'+FLOW+'@refs/heads/main', GITHUB_WORKFLOW_SHA=x['publisher'],
                GITHUB_ACTOR=OWNER, GITHUB_TRIGGERING_ACTOR=OWNER, PHASE=x['phase'], STAGE=x['stage'])
    need(all(env.get(k)==v for k,v in values.items()), 'wrong dispatch')
    with tempfile.TemporaryDirectory() as td:
        t=Path(td);(t/'body').write_bytes(body);(t/'signature').write_bytes(sig)
        verified=subprocess.run(['/usr/bin/openssl','pkeyutl','-verify','-pubin','-inkey',str(KEY),'-rawin',
                                 '-in',str(t/'body'),'-sigfile',str(t/'signature')],
                                env={'PATH':'/usr/bin:/bin'},capture_output=True,timeout=10)
        need(verified.returncode==0, 'unverified dispatch')
    return x
