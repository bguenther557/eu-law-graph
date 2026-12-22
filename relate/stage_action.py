"""Actions only: move one prepared, commit-pinned public file with server CAS."""
import base64
import http.client
import json
import os
from pathlib import Path
import runpy


def sibling(name):
    return runpy.run_path(str(Path(__file__).resolve().with_name(name + '.py')))


S = sibling('stage_wire')
WIRE = S['WIRE']
need, enc, hexed, blob = (S[k] for k in ('need', 'enc', 'hexed', 'blob'))
REPO = WIRE['REPO']
ROOT = '/repos/' + REPO
MUTATION = ('mutation Stage($input: CreateCommitOnBranchInput!) { '
            'createCommitOnBranch(input: $input) { commit { oid } } }')


class GitHub:
    def __init__(self, token):
        need(bool(token), 'missing stage credential')
        self.headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                        'User-Agent': 'eu-law-graph-stage', 'Content-Type': 'application/json',
                        'X-GitHub-Api-Version': '2022-11-28'}

    def _request(self, method, path, *, payload=None, timeout=20, missing=False, authorize=None):
        conn = http.client.HTTPSConnection('api.github.com', timeout=timeout)
        try:
            if method != 'GET':
                authorize()
            conn.request(method, path, body=payload, headers=self.headers)
            with conn.getresponse() as r:
                if missing and r.status == 404:
                    return None
                need(r.status == 200, 'stage GitHub request failed')
                raw = r.read(8_000_001)
                need(len(raw) <= 8_000_000, 'stage GitHub response too large')
                return json.loads(raw)
        finally:
            conn.close()

    def read(self, path, *, missing=False):
        return self._request('GET', ROOT + path, missing=missing)

    def cas(self, payload, authorize):
        return self._request('POST', '/graphql', payload=enc(payload), timeout=S['WRITE_TIMEOUT'], authorize=authorize)


def tip(api, branch):
    row = api.read('/git/ref/heads/' + branch)
    need(row['ref'] == 'refs/heads/' + branch and row['object']['type'] == 'commit'
         and hexed(row['object']['sha'], 40), 'invalid stage branch ref')
    return row['object']['sha']


def contents(api, path, oid, *, missing=False):
    need(hexed(oid, 40), 'invalid content ref')
    row = api.read('/contents/' + path + '?ref=' + oid, missing=missing)
    if row is None:
        return None
    need(type(row) is dict and row['type'] == 'file' and row['path'] == path and
         row['name'] == path.rsplit('/', 1)[-1] and row['encoding'] == 'base64'
         and type(row['size']) is int and 0 < row['size'] <= S['MAX_FILE'], 'invalid stage content object')
    raw = base64.b64decode(row['content'].replace('\n', ''), validate=True)
    need(row['size'] == len(raw) and row['sha'] == blob(raw), 'stage content object differs')
    return raw


def regular_file(api, oid, path, expected):
    # The Contents API can dereference links. Walk the exact commit's Git tree
    # to require an ordinary non-executable blob instead of trusting that view.
    obj = api.read('/git/commits/' + oid)
    tree = obj['tree']['sha']
    need(obj['sha'] == oid and hexed(tree, 40), 'wrong stage commit tree')
    parts = path.split('/')
    for i, name in enumerate(parts):
        row = api.read('/git/trees/' + tree)
        need(row['sha'] == tree and row['truncated'] is False, 'stage tree unavailable')
        entry, = (item for item in row['tree'] if item['path'] == name)
        tree = entry['sha']
        need(hexed(tree, 40), 'wrong stage tree entry')
        if i < len(parts) - 1:
            need((entry['type'], entry['mode']) == ('tree', '040000'), 'invalid stage path directory')
        else:
            need((entry['type'], entry['mode'], tree) == ('blob', '100644', expected), 'invalid stage blob mode')


def exact_commit(api, oid, parent, path, message, want_blob):
    need(hexed(oid, 40) and oid != parent, 'stage commit unavailable')
    row = api.read('/commits/' + oid + '?per_page=100')
    need(row['sha'] == oid and [p['sha'] for p in row['parents']] == [parent]
         and row['commit']['message'] == message and len(row['files']) == 1, 'stage commit parent, scope or message differs')
    file, = row['files']
    need((file['filename'], file['status'], file['sha']) == (path, 'added', want_blob), 'stage file metadata differs')
    regular_file(api, oid, path, want_blob)
    return row['commit']['committer']['date']


def prepared_file(root, fields, raw):
    public = sibling('publish')
    S['validate_bytes'](fields, raw)
    part = fields['part']
    if part.endswith('.txt'):
        need(raw.endswith(b'\n'), 'missing stage part newline')
        decoded = base64.b64decode(raw[:-1], validate=True)
        need(0 < len(decoded) <= S['CHUNK'] and base64.b64encode(decoded) + b'\n' == raw,
             'invalid stage part encoding')
    elif part == 'review.json':
        review = public['strict_json'](raw)
        need(enc(review) + b'\n' == raw, 'noncanonical stage review')
        public['admit'](dict(operation_id=fields['operation'], logical_sha256=fields['expected'],
                             request_sha256=fields['request']), review)
    elif part == 'notes':
        text = raw.decode('utf-8')
        need(text.startswith('# ') and '\x00' not in text, 'invalid stage notes')
    else:
        # The exact checked-out parent already has all parts, review, and notes.
        # Complete only the ephemeral checkout, then use the exact build guard.
        p = root / S['path'](fields)
        need(p.parent.is_dir() and not p.parent.is_symlink() and not p.parent.parent.is_symlink(),
             'unsafe stage request directory')
        with p.open('xb') as f:
            try:
                f.write(raw)
                f.flush()
                _, req, review, _ = public['reviewed'](root, fields['operation'], fields['expected'])
                need((req['version'], req['date'], review['request_sha256']) ==
                     (fields['version'], fields['date'], fields['request']), 'completed stage differs from ticket')
            finally:
                p.unlink()


def stage(api, root, fields, recheck, *, now=None):
    ticket = S['bind'](fields)
    need(WIRE['send_fields'](fields), 'historical staging is read-only')
    path, source, parent = S['path'](fields), fields['source'], fields['head']
    scratch = S['branch'](fields['operation'])
    need(tip(api, scratch) == source, 'scratch ref differs from pinned source')
    exact_commit(api, source, fields['source_parent'], path, S['SCRATCH_MESSAGE'], fields['blob'])
    raw = contents(api, path, source)
    prepared_file(root, fields, raw)
    pointer = contents(api, 'current.json', parent)
    need(blob(pointer) == fields['pointer'] and pointer == (root/'current.json').read_bytes() and
         contents(api, path, parent, missing=True) is None and tip(api, 'main') == parent,
         'stage prestate differs')
    headline, body = S['message'](fields).split('\n\n', 1)
    payload = dict(query=MUTATION, variables=dict(input=dict(
        branch=dict(repositoryNameWithOwner=REPO, branchName='main'), expectedHeadOid=parent,
        message=dict(headline=headline, body=body),
        fileChanges=dict(additions=[dict(path=path, contents=base64.b64encode(raw).decode('ascii'))]))))
    need(recheck() == fields, 'stage authorization differs at send')
    send = None

    def authorize():
        nonlocal send
        need(send is None, 'stage send cannot be repeated')
        send = WIRE['send_stamp'](fields, ticket, 'stage', now() if now else None)

    try:
        result = api.cas(payload, authorize)
        need(not result.get('errors'), 'stage CAS not acknowledged')
        oid = result['data']['createCommitOnBranch']['commit']['oid']
        need(hexed(oid, 40) and oid not in (parent, source), 'stage CAS reply invalid')
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        if send is None:
            raise
        # Pin the tip, then find the last change to this exact path. A later
        # unrelated commit is not the stage effect, and a lost reply is not a retry.
        oid = tip(api, 'main')
        if oid != parent and contents(api, path, oid, missing=True) == raw:
            rows = api.read('/commits?sha=' + oid + '&path=' + path + '&per_page=1')
            need(type(rows) is list and len(rows) == 1 and type(rows[0]) is dict and
                 hexed(rows[0].get('sha'), 40), 'ambiguous stage path history')
            oid = rows[0]['sha']
    when = exact_commit(api, oid, parent, path, S['message'](fields), fields['blob'])
    need(contents(api, path, oid) == raw and contents(api, 'current.json', oid) == pointer,
         'stage bytes or pointer differ at readback')
    return S['receipt'](fields, oid, when, send)


def main():
    env = os.environ
    policy = sibling('action_guard')
    root = Path('.')
    verify = lambda: policy['require_ticket'](env, root)
    fields = verify()
    need(fields['phase'] == 'stage', 'not a stage run')
    proof = stage(GitHub(env['STAGE_TOKEN']), root, fields, verify)
    print('Stage committed:', enc(proof).decode())


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Stage not verified; reconcile without dispatching again.') from None
