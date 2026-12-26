"""Fail closed on unreviewed workflow/runtime changes. No write permission required."""
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import subprocess

WIRE = runpy.run_path(str(Path(__file__).resolve().with_name('transport.py')))

# One reviewed code-only child of the final stage. No renewed deadline or restaging.
STAGED_HEAD = '723b5dd926ee1dc137853e415e17380a78c1773a'
STAGED_PARENT = 'ae613f86672c9f4c2154f4cabd92c9c8cde631fb'
MAINTENANCE_MESSAGE = ('fix: isolate transfer tests and verify the maintenance successor of a staged batch\n\n'
                       'Preserve the staged request, release notes and active pointer.')
MAINTENANCE_BATCH = dict(
    operation='042b098d9f2c583d0fb826f1c87a498319f73a129278ec6cb95acabd0199336f',
    expected='c9a5470bce6c5f3d8f511b6ee234a67c8355ff94684a44e73a72ebd5bacff496',
    request='22c24cedef6e90a9ceb0e84a8d39fb38aac893008cffaa9a4a76ab2d5f81430a',
    pointer='ff5ddfe036ad01d5c199a39937295dacaa726e3b', expires='2026-12-26T09:00:00+00:00')
# Drift check only: omit just this digest's bytes. Independent review must pin the
# entire guard and actual successor commit before dispatch.
GUARD_PIN = 'da4edf37c663ff41e2fac0b1b7f1766bd1a9cddc94cd7c1f9e865f32b01f79ba'
REPAIRS = {
    'action_guard.py': ('c0bbf6fd04d20d973894ff2ce4b1ebadc741d978', GUARD_PIN),
    'test_delivery_bound.py': ('27e0884e8501cff8af8f5bbed5fc1d54caf12af7',
                               'dc188fc59ad8a33841ac8f58d4d12d51c905befdd021a7cc1f3fb904e51e3245'),
    'test_transport.py': ('c7a36daa0bd116f9dc58822b856561d5001e19c2',
                          'e7f0e11648a4cdfd8521fb41e38d128681237995e60afee6948140c36e249598'),
}

# One historical result, not a general permission to transfer checks across heads.
BUILD_HEAD = '9149a89681bf7033ea9380042c79a938a67d6191'
BUILD_ROOT = '8c2c6c3e183eaeb4752031e1efa644128d7652b1'
PROMOTION_MESSAGE = ('fix(relate): promote the original checked artifact from a maintenance successor\n\n'
                     'Keep the original build and release identity while binding publication and activation to the reviewed successor.')
PROMOTION = dict(
    MAINTENANCE_BATCH, build_head=BUILD_HEAD, send_policy='outbound@1',
    check_run='51817003149', check_ticket='3890829b3b00699a7ebd1cd494cda8de631e2e7a12294e00bf50eaa2318175ba',
    artifact='17859824407', archive='256ad4a33fc7ab8e65c7165ff901e6cd1a9afbb25e8898fcada9f73319dae31f',
    candidate='f67d3db8da2a7bebada9a1d4cf207f27f38768293f079967a063effed343216b')
PROMOTION_REPAIRS = {
    'action_guard.py': ('61f0ec4ab4a26042f369d3c3f70a245a90c59ca5', GUARD_PIN),
    'publish.py': ('f8b0417dbcd19dfcb7601fb61bcd4aa2c57be308', '3a0e06bf92b2c1d469de781b0fd1a85ae39f94cc2fe30d789cd0b1708ae9a644'),
    'transport.py': ('f6749cabd39a26c3a024c05f0145ca42aafe29f8', '3888c0a75926d9aaf215198754173be94926b532ba629694986e0d5943a67e5a'),
    'test_actions_runtime.py': ('37978fd5918157f3cc077bc13c1dc0ac4639d1c5', '537ed2330e1135e4e5acf9405f9b0464e2a811e3a7a6442de69f1d8640985146'),
}

FLOW = '.github/workflows/akn4eu-release.yml'
WORKFLOW_SHA256 = '15983522375bd68fe0dd932b59ba18a0e8d8a82f5161ca5fc19a93198240a05b'
# Require a fresh review before Node 24 EOL (2028-04-30). The controller also
# checks each upstream action.yml and the complete runner logs on every run.
RECHECK_BY = dt.date(2027, 10, 1)
RUNTIME = 'node24'
# Each value binds a full release commit to its reviewed action.yml SHA-256.
PINS = {
    'checkout': ('3d3c42e5aac5ba805825da76410c181273ba90b1',
                 'd59219cb79590abdb877deaa14e3b65a00c05318bf5a6f3b989b9162b5d08c35'),
    'upload-artifact': ('cf430e030ddbb5b0abf93d22962f4752f3646cd9',
                        'c5979822866a72362e609844b6ebe77d4b7e759af68cc1c2c425dcf51481fab4'),
    'download-artifact': ('9000827ccba6bdab643e8b6fd33ac0654aef8333',
                          'e98559b7a31ba31be4709f20d22102dc2737fa630f69a339eb89981151e505fe'),
}


def verify_workflow(data, today):
    if today >= RECHECK_BY:
        raise ValueError('Action runtime review expired. Review runner support before release.')
    actions = re.findall(r'^ *- uses: (\S+)', data.decode('utf-8'), re.MULTILINE)
    expected = ['actions/' + name + '@' + PINS[name][0] for name in (
        'checkout', 'checkout', 'upload-artifact', 'checkout', 'download-artifact',
        'checkout', 'download-artifact')]
    # Comparing all bytes covers unfamiliar YAML syntax, additional jobs and overrides.
    if actions != expected or hashlib.sha256(data).hexdigest() != WORKFLOW_SHA256:
        raise ValueError('Workflow or action pin changed; runtime review required')


def require_ticket(env, root=Path('.'), now=None):
    raw = env['DISPATCH']
    if env.get('PHASE') == 'stage':
        if not raw:
            raw = json.loads(Path(env['GITHUB_EVENT_PATH']).read_bytes())['inputs']['dispatch']
        stage = runpy.run_path(str(Path(__file__).resolve().with_name('stage_wire.py')))
        bind = stage['bind']
    else:
        bind = WIRE['bind']
    fields = json.loads(raw)
    if not (WIRE['enc'](fields).decode() == raw and fields.get('phase') == env['PHASE']
            and bind(fields) == env['TICKET']
            and all(fields[key] == env[other] for key, other in
                    (('operation', 'OP'), ('expected', 'EXPECTED'), ('phase', 'PHASE'), ('head', 'GITHUB_SHA')))
            and env.get('GITHUB_ACTIONS') == 'true' and env.get('GITHUB_REPOSITORY') == WIRE['REPO']
            and env.get('GITHUB_REPOSITORY_ID') == '1312709195' and env.get('GITHUB_REF') == 'refs/heads/main'
            and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and env.get('GITHUB_RUN_ATTEMPT') == '1'
            and env.get('GITHUB_ACTOR') == env.get('GITHUB_TRIGGERING_ACTOR') == 'bguenther557'):
        raise ValueError('invalid dispatch, actor, attempt or checked head')
    now = dt.datetime.now(dt.timezone.utc) if now is None else now
    WIRE['live'](fields['expires'], now)
    if 'build_head' in fields:
        promotion_fields(fields, env)
        WIRE['promotion_live'](fields, now)
        if (env.get('GITHUB_WORKFLOW_SHA') != fields['head'] or
                env.get('GITHUB_WORKFLOW_REF') != WIRE['REPO'] + '/' + FLOW + '@refs/heads/main'):
            raise ValueError('promotion workflow revision differs')
    pointer = root / 'current.json'
    if (pointer.is_symlink() or not pointer.is_file() or
            WIRE['blob'](pointer.read_bytes()) != fields['pointer']):
        raise ValueError('pinned pointer differs')
    return fields


def promotion_fields(fields, env):
    if not (fields['phase'] in ('publish', 'activate') and
            fields['head'] == env['GITHUB_SHA'] != BUILD_HEAD and WIRE['hexed'](fields['head'], 40) and
            all(fields.get(key) == value for key, value in PROMOTION.items())):
        raise ValueError('original check promotion fields differ')


def verify_publisher_origin(data):
    if not (type(data['id']) is int and type(data['run_attempt']) is int and
            type(data['workflow_id']) is int and data['workflow_id'] == 461497004 and
            data['repository']['id'] == data['head_repository']['id'] == 1312709195):
        raise ValueError('publisher provider identity differs')


def verify_run(data, env, phase, run_id, ticket, *, check_head=None):
    if not (str(data['id']) == run_id != env['GITHUB_RUN_ID']
            and data['head_sha'] == (env['GITHUB_SHA'] if check_head is None else check_head)
            and data['head_branch'] == 'main'
            and data['event'] == 'workflow_dispatch' and data['path'] == FLOW
            and data['actor']['login'] == data['triggering_actor']['login'] == 'bguenther557'
            and data['display_title'] == WIRE['title'](env['OP'], phase, ticket)
            and data['run_attempt'] == 1 and data['status'] == 'completed'
            and data['conclusion'] == 'success'):
        raise ValueError('A successful ' + phase + ' of this operation at this exact commit is required')


def verify_check(data, env, now, fields=None):
    run, ticket = (env['CHECK_RUN'], None) if fields is None else (fields['check_run'], fields['check_ticket'])
    if fields is not None and WIRE['bind'](WIRE['check_fields'](fields)) != ticket:
        raise ValueError('Check ticket differs')
    promotion = fields is not None and 'build_head' in fields
    if promotion:
        promotion_fields(fields, env)
        verify_publisher_origin(data)
        if not (data['created_at'] == '2026-12-25T16:47:58Z' and data['updated_at'] == '2026-12-25T16:56:45Z'):
            raise ValueError('original check timing differs')
    verify_run(data, env, 'check', run, ticket, check_head=BUILD_HEAD if promotion else None)
    age = now - dt.datetime.fromisoformat(data['updated_at'].replace('Z', '+00:00'))
    # The pinned artifact is identified by its exact run and digest, not by age.
    if age < dt.timedelta(0) or (not promotion and age > dt.timedelta(hours=2)):
        raise ValueError('Check is not fresh')


def api_read(env, endpoint):
    conn = http.client.HTTPSConnection('api.github.com', timeout=30)
    try:
        # All jobs can verify the public parent without forwarding a token.
        auth = {} if endpoint == '/git/commits/' + STAGED_HEAD else {'Authorization': 'Bearer ' + env['CHECK_TOKEN']}
        conn.request('GET', '/repos/' + WIRE['REPO'] + endpoint,
                     headers={**auth,
                              'Accept': 'application/vnd.github+json',
                              'User-Agent': 'eu-law-graph-check', 'X-GitHub-Api-Version': '2022-11-28'})
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError('Cannot verify check run: ' + str(response.status))
            return json.loads(response.read(2_000_000))
    finally:
        conn.close()


def artifact_row(data, run, artifact=None, archive=None, *, repository_ids=True):
    rows = data['artifacts']
    if type(data['total_count']) is not int or data['total_count'] != len(rows) or len(rows) != 1:
        raise ValueError('missing or ambiguous checked artifact')
    row, = rows
    origin = row['workflow_run']
    if not (type(row['id']) is int and WIRE['positive'](str(row['id']))
            and (artifact is None or str(row['id']) == artifact)
            and row['name'] == 'reviewed-' + str(run['id']) + '-1'
            and row['expired'] is False
            and type(row['size_in_bytes']) is int and 0 < row['size_in_bytes'] <= 1_073_741_824
            and isinstance(row['digest'], str) and row['digest'].startswith('sha256:')
            and WIRE['hexed'](row['digest'][7:]) and (archive is None or row['digest'][7:] == archive)
            and origin['id'] == run['id'] and origin['head_sha'] == run['head_sha'] and origin['head_branch'] == 'main'
            and (not repository_ids or origin['repository_id'] == origin['head_repository_id'] == 1312709195)):
        raise ValueError('checked artifact origin or digest differs')
    return row


def verify_artifact(env, fields, now, read):
    endpoint = '/actions/runs/' + fields['check_run']
    check = read(endpoint)
    verify_check(check, env, now, fields)
    row = artifact_row(read(endpoint + '/artifacts?per_page=100'), check, fields['artifact'], fields['archive'])
    if 'build_head' in fields and row['size_in_bytes'] != 35_002_783:
        raise ValueError('original checked artifact size differs')
    return row


def git_read(*args):
    return subprocess.run(['/usr/bin/git', '--no-replace-objects', '--no-optional-locks',
                           '-c', 'core.filemode=true', *args], check=True, capture_output=True, timeout=10,
                          env=dict(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
                                   GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1')).stdout


def restore_entry(tree, key, new, old):
    # Git stores mode/name, NUL, then exactly 20 binary bytes per entry.
    pos, matches = 0, []
    while pos < len(tree):
        end = tree.index(b'\0', pos)
        if tree[pos:end] == key:
            matches.append(end + 1)
        pos = end + 21
    if pos != len(tree) or len(matches) != 1 or tree[matches[0]:matches[0]+20] != new:
        raise ValueError('maintenance tree entry differs')
    start, = matches
    return tree[:start] + old + tree[start+20:]


def restored_root(head, repairs, *, after_transfer=False):
    # Reverse only the pinned edits in memory. Matching the original root
    # covers every other name, object and mode, including sparse-excluded paths.
    def oid(tree):
        return hashlib.sha1(b'tree ' + str(len(tree)).encode() + b'\0' + tree).digest()

    paths = ('--', '.', ':(top,exclude)incoming', ':(top,exclude)delivery') if after_transfer else ()
    if (git_read('rev-parse', 'HEAD') != head.encode() + b'\n' or
            git_read('status', '--porcelain', '-z', '--untracked-files=all', '--ignored', *paths)):
        raise ValueError('maintenance checkout differs')
    updated = original = git_read('cat-file', 'tree', head + ':relate')
    for name, (old, pin) in repairs.items():
        data = (Path('relate') / name).read_bytes()
        checked = data.replace(pin.encode(), b'', 1) if name == 'action_guard.py' else data
        if WIRE['sha'](checked) != pin:
            raise ValueError('maintenance source differs')
        original = restore_entry(original, b'100644 ' + name.encode(),
                                 bytes.fromhex(WIRE['blob'](data)), bytes.fromhex(old))
    root = git_read('cat-file', 'tree', head + '^{tree}')
    return oid(restore_entry(root, b'40000 relate', oid(updated), oid(original))).hex()


def maintenance_root(head):
    return restored_root(head, REPAIRS)


def verify_promotion(fields, *, after_transfer=False):
    # A shallow/sparse checkout need not contain the H1 commit or hidden blobs.
    header, message = git_read('cat-file', 'commit', fields['head']).split(b'\n\n', 1)
    parents = [line for line in header.split(b'\n') if line.startswith(b'parent ')]
    text = PROMOTION_MESSAGE.encode()
    if parents != [b'parent ' + BUILD_HEAD.encode()] or message not in (text, text + b'\n'):
        raise ValueError('promotion commit differs')
    if restored_root(fields['head'], PROMOTION_REPAIRS, after_transfer=after_transfer) != BUILD_ROOT:
        raise ValueError('original checked tree differs')


def verify_maintenance(fields, expected):
    if not all(fields[key] == value for key, value in MAINTENANCE_BATCH.items()):
        raise ValueError('maintenance batch differs')
    # Depth-one checkout hides parents from rev-list, not from the commit object.
    header, message = git_read('cat-file', 'commit', fields['head']).split(b'\n\n', 1)
    parents = [line for line in header.split(b'\n') if line.startswith(b'parent ')]
    text = MAINTENANCE_MESSAGE.encode()
    if parents != [b'parent ' + STAGED_HEAD.encode()] or message not in (text, text + b'\n'):
        raise ValueError('maintenance commit differs')
    root = maintenance_root(fields['head'])
    stage = api_read({}, '/git/commits/' + STAGED_HEAD)
    if not (stage['sha'] == STAGED_HEAD and [p['sha'] for p in stage['parents']] == [STAGED_PARENT]
            and stage['message'] == expected and stage['tree']['sha'] == root):
        raise ValueError('original stage or tree differs')


def main():
    now = dt.datetime.now(dt.timezone.utc)
    env = os.environ
    verify_workflow(Path(FLOW).read_bytes(), now.date())
    fields = require_ticket(env, now=now)
    if fields['phase'] != 'check' and not WIRE['send_fields'](fields):
        raise ValueError('Historical dispatch is read-only')
    if 'build_head' in fields:
        verify_promotion(fields)
    if fields['phase'] == 'publish':
        verify_artifact(env, fields, now, lambda path: api_read(env, path))
    if fields['phase'] != 'stage':
        public = runpy.run_path(str(Path(__file__).resolve().with_name('publish.py')))
        _, request, review, _ = public['reviewed'](Path('.'), fields['operation'], fields['expected'])
        expected = WIRE['stage_message'](request['version'],fields['operation'],'complete.json',fields['expires'])
        if review['request_sha256'] != fields['request']:
            raise ValueError('request does not match workflow ticket')
        if 'build_head' not in fields:
            if fields['operation'] == MAINTENANCE_BATCH['operation'] and fields['head'] != STAGED_HEAD:
                verify_maintenance(fields, expected)
            elif expected != git_read('show', '-s', '--format=%B', fields['head']).decode().rstrip('\n'):
                raise ValueError('request does not match workflow ticket')
    print('Transport ticket verified:', env['TICKET'])
    print('Runtime policy verified:', RUNTIME, 'review before', RECHECK_BY)


if __name__ == '__main__':
    if os.environ.get('PHASE') == 'stage':
        try:
            main()
        except Exception:
            raise SystemExit('Stage dispatch or runtime verification failed.') from None
    else:
        main()
