"""One guarded transition for an authenticated, already verified release package.

The caller authenticates the ticket, verifies the wire index and sealed package,
and owns serialization, vetoes and recovery. No transport or retry of writes here.
"""
import base64
import hashlib
import json
import re
import time

from package_contract import OWNER, UID, REPO, validate, review_binding
DB, MANIFEST = 'eu-law-graph.rl', 'manifest.json'
ORDER = (DB, 'qa.json', 'changes.md', MANIFEST)
WIRE = {*ORDER[:3], 'candidate.json', 'review.json', 'request.json', 'provenance.json'}


def _need(ok, reason):
    if not ok:
        raise ValueError(reason)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _enc(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _object(raw, suffix=b''):
    value = json.loads(raw)
    _need(type(value) is dict and _enc(value) + suffix == raw, 'noncanonical object')
    return value


def _oid(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{40}', value)


def _id(row):
    _need(type(row) is dict and type(row.get('id')) is int and 0 < row['id'] < 2**63, 'invalid ID')
    return row['id']


def _head(api, expected):
    row = api.get('/commits/main')
    _need(_oid(expected) and type(row) is dict and row.get('sha') == expected, 'main moved')
    return row


def _pointer(api, oid):
    row = api.get('/contents/current.json?ref=' + oid)
    _need(type(row) is dict and row.get('name') == row.get('path') == 'current.json'
          and row.get('type') == 'file' and row.get('encoding') == 'base64'
          and type(row.get('content')) is str and type(row.get('size')) is int, 'invalid pointer')
    encoded = row['content'].replace('\n', '')
    raw = base64.b64decode(encoded, validate=True)
    blob = hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()
    _need(base64.b64encode(raw).decode() == encoded and len(raw) == row['size']
          and row.get('sha') == blob, 'pointer bytes changed')
    return raw, blob


def _parent(tip):
    parents = tip.get('parents')
    _need(type(parents) is list and len(parents) == 1 and type(parents[0]) is dict
          and _oid(parents[0].get('sha')) and parents[0]['sha'] != tip['sha'], 'not a direct child')
    return parents[0]['sha']


def _stage_origin(api, ticket, parent):
    # The reader's publisher is already the new tip. The order's original
    # control branch still commits to the authorized *old* tip, not just its
    # pointer bytes. The bounded wire format fits in <100 stage commits.
    tip = ticket['stage']
    rows = api.get('/commits?sha='+tip+'&per_page=100')
    _need(type(rows) is list and 0 < len(rows) <= 100, 'stage history unavailable')
    expected = None
    seen = set()
    for row in rows:
        _need(type(row) is dict and row.get('sha') == tip and tip not in seen, 'stage chain')
        seen.add(tip)
        actor = row.get('author') or {}
        message = (row.get('commit') or {}).get('message', '').rstrip('\n')
        part = re.fullmatch('Stage '+ticket['order']+r' part ([1-9][0-9]?)', message)
        _need(part and actor.get('login') == OWNER and _id(actor) == UID, 'stage origin')
        number = int(part[1])
        _need(expected is None or expected == number, 'stage order')
        tip = _parent(row)
        if number == 1:
            _need(tip == parent and tip not in seen, 'stage base moved')
            return
        expected = number - 1
    raise ValueError('incomplete stage chain')


def _activation(api, commit, parent, manifest):
    tip = _head(api, commit)
    files = tip.get('files')
    _need(_parent(tip) == parent and type(files) is list and len(files) == 1
          and type(files[0]) is dict and files[0].get('filename') == 'current.json'
          and files[0].get('status') == 'modified' and 'previous_filename' not in files[0],
          'wrong activation delta')
    raw, blob = _pointer(api, commit)
    _need(raw == manifest and files[0].get('sha') == blob, 'activation pointer mismatch')
    _head(api, commit)


def _listing(api, prior, tag, rid):
    tags, seen, found = {}, set(), None
    for page in range(1, 101):
        rows = api.get('/releases?per_page=100&page=' + str(page))
        _need(type(rows) is list and len(rows) <= 100, 'invalid release inventory')
        for row in rows:
            key = _id(row)
            name = row.get('tag_name')
            _need(type(name) is str and name and name not in tags and key not in seen,
                  'duplicate or invalid release')
            tags[name] = key
            seen.add(key)
            if name == tag:
                _need(key == rid, 'conflicting release')
                found = row
            else:
                _need(row.get('draft') is False and key != rid, 'foreign draft or reused ID')
            if name == prior['tag']:
                _need(row.get('immutable') is True, 'mutable predecessor')
                if 'assets' in row:
                    assets = row['assets']
                    _need(type(assets) is list and len({_id(a) for a in assets}) == len(assets),
                          'invalid predecessor assets')
                    matches = [a for a in assets if a.get('name') == prior.get('name')]
                    _need(len(matches) == 1 and type(prior.get('name')) is str
                          and type(prior.get('size')) is int and _digest(prior.get('sha256'))
                          and _asset(matches[0], {prior['name']: prior}) == prior['asset_id'],
                          'predecessor graph mismatch')
        if len(rows) < 100:
            break
    else:
        raise ValueError('release inventory truncated')
    _need(tags.get(prior['tag']) == prior['release_id'], 'prior release mismatch')
    return found


def _tag(api, tag, commit):
    ref = api.get('/git/ref/tags/' + tag)
    if commit is None:
        _need(ref is None, 'tag already exists')
        return
    _need(type(ref) is dict and ref.get('ref') == 'refs/tags/' + tag, 'wrong tag ref')
    obj = ref.get('object')
    if type(obj) is dict and obj.get('type') == 'tag':
        _need(_oid(obj.get('sha')), 'invalid tag object')
        row = api.get('/git/tags/' + obj['sha'])
        _need(type(row) is dict and row.get('tag') == tag and row.get('sha') == obj['sha'],
              'wrong annotated tag')
        obj = row.get('object')
    _need(type(obj) is dict and obj.get('type') == 'commit' and obj.get('sha') == commit,
          'wrong tag target')


def _digest(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{64}', value)


def _spec(raw):
    return dict(size=len(raw), sha256=_sha(raw))


def _bind(ticket, files):
    # Verify the handoff between the two upstream verifiers. Do not equate
    # ticket.qa (an attestation) with the hash of the public qa.json file.
    validate(ticket)
    _need(type(files) is dict and files.keys() == WIRE
          and all(type(v) is bytes and v for v in files.values()), 'invalid package')
    c = _object(files['candidate.json'], b'\n')
    review = _object(files['review.json'])
    proof = _object(files['provenance.json'])
    payload = {name: files[name] for name in ORDER[:3]}
    specs = {name: _spec(raw) for name, raw in payload.items()}
    binding = dict(operation_id=ticket['operation'], logical_sha256=c.get('logical_sha256'),
                   request_sha256=_sha(files['request.json']))
    _need(_digest(binding['logical_sha256']) and _digest(c.get('predecessor'))
          and all(c.get(k) == v for k, v in binding.items())
          and c.get('version') == ticket['version'] and c.get('tag') == 'v' + ticket['version']
          and c.get('repo') == REPO and c.get('schema') == 'akn4eu/relate@1' and c.get('name') == DB
          and c.get('run_id') == ticket['order'] and c.get('commit') == ticket['build']
          and c.get('parent_manifest_sha256') == ticket['parent']
          and _sha(files['candidate.json']) == ticket.get('candidate')
          and not {'reviews', 'asset_id', 'release_id'} & c.keys(), 'candidate mismatch')
    _need(_enc(c.get('assets')) == _enc(specs) and type(c.get('size')) is int
          and c['size'] == specs[DB]['size'] and c.get('sha256') == specs[DB]['sha256'] == ticket.get('graph')
          and c.get('qa_sha256') == specs['qa.json']['sha256'], 'payload mismatch')
    _need(proof == dict(binding, order_id=ticket['order'], commit=ticket['build'],
                        candidate_sha256=ticket['candidate'], parent_manifest_sha256=ticket['parent']),
          'provenance mismatch')
    _need(_digest(review.get('qa1')) and _digest(review.get('qa2')) and review['qa1'] != review['qa2']
          and review == dict(binding, status='pass', qa1=review['qa1'], qa2=review['qa2']), 'review mismatch')
    request = _object(files['request.json'])
    _need(request.get('run_id') == ticket['order'] and request.get('version') == ticket['version']
          and request.get('parent_manifest_sha256') == ticket['parent']
          and request.get('predecessor') == c['predecessor']
          and request.get('operation_id') == ticket['operation']
          == _sha(_enc({k:v for k,v in request.items() if k != 'operation_id'})), 'request mismatch')
    review_binding(request, review)
    return c, review, payload, specs


def _asset(row, specs):
    aid = _id(row)
    name = row.get('name')
    _need(type(name) is str and name in specs and row.get('state') == 'uploaded', 'unexpected asset')
    spec = specs[name]
    _need(type(row.get('size')) is int and row['size'] == spec['size']
          and row.get('digest') == 'sha256:' + spec['sha256'], 'asset metadata mismatch')
    return aid


def _assets(rows, specs):
    _need(type(rows) is list, 'invalid asset list')
    ids = {}
    for asset in rows:
        aid = _asset(asset, specs)
        _need(asset['name'] not in ids and aid not in ids.values(), 'duplicate asset')
        ids[asset['name']] = aid
    return ids


def _detail(row, rid, target, specs, draft):
    _need(_id(row) == rid and row.get('draft') is draft and row.get('prerelease') is False
          and row.get('immutable', False) is (not draft) and type(row.get('assets')) is list
          and all(row.get(k) == v for k, v in target.items()), 'release mismatch')
    ids = _assets(row['assets'], specs)
    _need(draft or set(ids) == set(ORDER), 'incomplete published release')
    return ids


def _download(api, aid, expected):
    data = api.download(aid)
    _need(type(data) is bytes and data == expected, 'download differs from package')


def _guard(api):
    result = api.check()
    _need(result is None or result is True, 'send vetoed')


def run(api, ticket: dict, files: dict[str, bytes]) -> dict:
    """Use exactly one authenticated phase. The adapter sends each change at most once."""
    phase = ticket['phase']
    _need(phase in ('draft', 'finish', 'audit', 'activate', 'reader'), 'unsupported phase')
    fresh, draft = phase == 'draft', phase in ('draft', 'finish')
    rid, graph = ticket['release_id'], ticket['asset_id']
    _need(all(type(i) is int and (i == 0 if fresh else 0 < i < 2**63) for i in (rid, graph)),
          'invalid dispatch IDs')
    c, review, payload, specs = _bind(ticket, files)
    tag = c['tag']
    build, head = ticket['build'], ticket['head']
    target = dict(name='EU Law Graph · ' + tag, tag_name=tag, target_commitish=build,
                  body=payload['changes.md'].decode(), prerelease=False)
    tip = _head(api, head)
    # The reader is dispatched at the new head. The parent field of its ticket
    # pins the old pointer bytes, not a commit; inspect the actual sole parent.
    parent = _parent(tip) if phase == 'reader' else head
    _stage_origin(api, ticket, parent)
    raw, _ = _pointer(api, parent)
    _need(_sha(raw) == ticket['parent'] == c.get('parent_manifest_sha256'), 'wrong predecessor')
    if build != parent:
        _need(_pointer(api, build)[0] == raw, 'build predecessor changed')
    prior = _object(raw, b'\n')
    _need(prior.get('repo') == REPO and _oid(prior.get('commit'))
          and type(prior.get('tag')) is str and prior['tag'] and prior['tag'] != tag
          and prior.get('logical_sha256') == c['predecessor'] != c['logical_sha256']
          and prior.get('run_id') != c['run_id'] and prior.get('operation_id') != c['operation_id']
          and all(type(prior.get(k)) is int and 0 < prior[k] < 2**63 for k in ('release_id', 'asset_id'))
          and prior['release_id'] != rid and prior['asset_id'] != graph, 'invalid predecessor identity')
    if not fresh:
        payload[MANIFEST] = _enc(dict(c, release_id=rid, asset_id=graph, reviews=review)) + b'\n'
        specs[MANIFEST] = _spec(payload[MANIFEST])

    def census(*, just_published=False):
        # Only a missing known ID or a stale draft immediately after publish
        # may be lag. Propagate identity contradictions without another send.
        for delay in (0, 1, 2, 4):
            if delay:
                time.sleep(delay)
            row = _listing(api, prior, tag, rid)
            if row is None and rid:
                continue
            if row is not None:
                _need(all(k not in row or row[k] == v for k, v in target.items())
                      and row.get('prerelease', False) is False, 'listed target changed')
                if just_published and row.get('draft') is True:
                    continue
                _need(row.get('draft') is draft and row.get('immutable', not draft) is (not draft),
                      'listed state changed')
            _tag(api, tag, None if draft else build)
            return _assets(row['assets'], specs) if row and 'assets' in row else {}
        raise TimeoutError('known release not visible; reconcile without replay')

    def change(action, path, value):
        _guard(api)
        return api.change(action, path, value)

    listed = census()
    if fresh:
        created = change('draft', '/releases', dict(target, draft=True, make_latest='false',
                                                   generate_release_notes=False))
        rid = _id(created)
        _need(not _detail(created, rid, target, specs, True), 'nonempty new draft')
        listed = census()
    path = '/releases/' + str(rid)
    ids = _detail(api.get(path), rid, target, specs, draft)
    _need(listed.items() <= ids.items() and prior['asset_id'] not in ids.values(), 'asset identity mismatch')
    if draft:
        # The authenticated finish phase starts with exactly the receipted database.
        _need(ids == ({} if fresh else {DB: graph}), 'unexpected draft inventory')
    else:
        _need(ids[DB] == graph, 'wrong graph ID')

    def checkpoint(*, just_published=False):
        # List entries can lack recent uploads; only the full detail is authoritative.
        # Read detail last: a download or list request can race a replacement.
        known = census(just_published=just_published)
        _need(known.items() <= ids.items() and _detail(api.get(path), rid, target, specs, draft) == ids,
              'asset identities changed')

    for name in ORDER[:len(ids)]:
        _download(api, ids[name], payload[name])
    if not fresh:
        checkpoint()
    if draft:
        for name in (ORDER[:1] if fresh else ORDER[1:]):
            row = change('asset:' + name, path + '/assets?name=' + name, payload[name])
            aid = _asset(row, specs)
            _need(row['name'] == name and aid not in ids.values() and aid != prior['asset_id'], 'wrong upload')
            ids[name] = aid
            _need(_detail(api.get(path), rid, target, specs, True) == ids, 'upload not verified')
            _download(api, aid, payload[name])
            checkpoint()
        if not fresh:
            reply = change('publish', path, dict(draft=False, prerelease=False, make_latest='false'))
            draft = False
            checkpoint(just_published=True)
            _need(_detail(reply, rid, target, specs, False) == ids, 'publish reply mismatch')
    _head(api, head)
    commit = None
    if phase == 'activate':
        _guard(api)
        commit = api.activate(head, payload[MANIFEST])
        _activation(api, commit, head, payload[MANIFEST])
    elif phase == 'reader':
        commit = head
        _activation(api, commit, parent, payload[MANIFEST])
    return dict(release_id=rid, graph_id=ids[DB], commit=commit,
                manifest_sha256=None if fresh else _sha(payload[MANIFEST]))
