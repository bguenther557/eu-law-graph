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
    WIRE['live'](fields['expires'], now)
    pointer = root / 'current.json'
    if (pointer.is_symlink() or not pointer.is_file() or
            WIRE['blob'](pointer.read_bytes()) != fields['pointer']):
        raise ValueError('pinned pointer differs')
    return fields


def verify_run(data, env, phase, run_id, ticket):
    if not (str(data['id']) == run_id != env['GITHUB_RUN_ID']
            and data['head_sha'] == env['GITHUB_SHA'] and data['head_branch'] == 'main'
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
    verify_run(data, env, 'check', run, ticket)
    age = now - dt.datetime.fromisoformat(data['updated_at'].replace('Z', '+00:00'))
    if not dt.timedelta(0) <= age <= dt.timedelta(hours=2):
        raise ValueError('Check is not fresh')


def api_read(env, endpoint):
    conn = http.client.HTTPSConnection('api.github.com', timeout=30)
    try:
        conn.request('GET', '/repos/' + WIRE['REPO'] + endpoint,
                     headers={'Authorization': 'Bearer ' + env['CHECK_TOKEN'],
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
    return artifact_row(read(endpoint + '/artifacts?per_page=100'), check, fields['artifact'], fields['archive'])


def main():
    now = dt.datetime.now(dt.timezone.utc)
    env = os.environ
    verify_workflow(Path(FLOW).read_bytes(), now.date())
    fields = require_ticket(env, now=now)
    if fields['phase'] != 'check' and not WIRE['send_fields'](fields):
        raise ValueError('Historical dispatch is read-only')
    if fields['phase'] == 'publish':
        verify_artifact(env, fields, now, lambda path: api_read(env, path))
    if fields['phase'] != 'stage':
        public = runpy.run_path(str(Path(__file__).resolve().with_name('publish.py')))
        _, request, review, _ = public['reviewed'](Path('.'), fields['operation'], fields['expected'])
        expected = WIRE['stage_message'](request['version'],fields['operation'],'complete.json',fields['expires'])
        checked = subprocess.run(['/usr/bin/git','show','-s','--format=%B',fields['head']],
                                 check=True,capture_output=True,timeout=10).stdout.decode().rstrip('\n')
        if review['request_sha256'] != fields['request'] or expected != checked:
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
