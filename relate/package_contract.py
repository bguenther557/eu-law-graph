"""Data contract and authenticated entry for an immutable release phase."""
import base64, hashlib, json, re
from pathlib import Path

REPO = 'bguenther557/eu-law-graph'
RID = 1312709195
OWNER = 'bguenther557'
FLOW = '.github/workflows/graph-package.yml'
FLOW_ID = 470700351
WORKFLOW = 'eefb9c1bb0f7af8ff2bf43d15f7c156cf6ae72495cbf9f9cfe326ac78dcfcb55'
TARGET = 'main'
REF = 'refs/heads/'+TARGET
UID = 225951116
SCHEMA = 'elg/package-dispatch@2'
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
    need(type(x) is dict and x.keys() == FIELDS and x['schema'] == SCHEMA, 'schema')
    need(x['repo'] == REPO and type(x['repo_id']) is int and x['repo_id'] == RID, 'target')
    for key in ('order','operation','index','parent','candidate','graph','qa','build','publisher','head','stage'):
        pattern = '[a-f0-9]{40}' if key in ('build','publisher','head','stage') else '[a-f0-9]{64}'
        need(type(x[key]) is str and re.fullmatch(pattern, x[key]), 'invalid '+key)
    need(x['order'] != x['operation'], 'order confused with operation')
    need(x['head'] == x['publisher'] and x['stage'] not in (x['head'], x['build']), 'ref binding')
    need(x['phase'] in PHASES and type(x['number']) is int and x['number']>0, 'phase')
    need(type(x['version']) is str and re.fullmatch(r'(?:0|[1-9][0-9]*)(?:[.](?:0|[1-9][0-9]*)){2}',x['version']), 'version')
    for key in ('release_id','asset_id'):
        need(type(x[key]) is int and (x[key] == 0 if x['phase']=='draft' else x[key] > 0),'missing or premature identity')
    return x

def review_binding(request, review):
    """Check the public commitments. Native identity checks remain private."""
    qa = request.get('qa')
    reports = qa.get('aggregate') if type(qa) is dict else None
    need(type(reports) is list and len(reports) == 2
         and all(type(r) is dict and r.get('outcome') == 'pass'
                 and type(r.get('reviewer')) is str and r['reviewer'] for r in reports)
         and reports[0]['reviewer'] != reports[1]['reviewer']
         and [sha(enc(r)) for r in reports] == [review.get('qa1'), review.get('qa2')],
         'unbound aggregate review')

def admit(env):
    """Authenticate the runner's dispatch context, not a purported approval file.

    This is only an entry check in the pinned GitHub-hosted workflow. Its input
    and local simulations cannot attest to a private decision or mint authority.
    """
    token = env.get('TICKET')
    need(type(token) is str and 0 < len(token) <= 2732 and 'SIGNATURE' not in env, 'dispatch input')
    body = base64.b64decode(token, validate=True)
    need(0 < len(body) <= 2048 and base64.b64encode(body).decode() == token, 'ticket encoding')
    x = validate(strict(body))
    need(enc(x) == body and re.fullmatch('[1-9][0-9]*', env.get('GITHUB_RUN_ID', '')), 'run or ticket')
    values = dict(GITHUB_ACTIONS='true', GITHUB_ACTOR_ID=str(UID), GITHUB_SHA=x['head'],
                  GITHUB_RUN_NUMBER=str(x['number']), GITHUB_RUN_ATTEMPT='1', GITHUB_REPOSITORY=REPO,
                  GITHUB_REPOSITORY_ID=str(RID), GITHUB_REPOSITORY_OWNER_ID=str(UID),
                  GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF=REF, GITHUB_ACTOR=OWNER,
                  GITHUB_WORKFLOW_REF=REPO+'/'+FLOW+'@'+REF, GITHUB_WORKFLOW_SHA=x['publisher'],
                  GITHUB_TRIGGERING_ACTOR=OWNER, PHASE=x['phase'], STAGE=x['stage'],
                  GITHUB_JOB='change' if SENDS[x['phase']] else 'observe')
    need(all(env.get(k) == v for k,v in values.items()), 'wrong dispatch')
    event = strict(Path(env['GITHUB_EVENT_PATH']).read_bytes())
    repo = event['repository']
    need(repo['full_name'] == REPO and repo['id'] == RID and repo['private'] is False
         and repo['default_branch'] == TARGET and event['ref'] in (TARGET, REF)
         and all(p['login'] == OWNER and p['id'] == UID for p in (repo['owner'], event['sender']))
         and event['inputs'] == dict(ticket=token, stage=x['stage'], phase=x['phase']), 'wrong event')
    return x
