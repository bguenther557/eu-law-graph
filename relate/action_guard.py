"""Fail closed on unreviewed workflow/runtime changes. No write permission required."""
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import re

FLOW = '.github/workflows/akn4eu-release.yml'
WORKFLOW_SHA256 = 'f056d029739f71f2bd0c46a494323c15d88d186075b874dc6672db99b52d311f'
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


def verify_check(data, env, now):
    if not (str(data['id']) == env['CHECK_RUN'] != env['GITHUB_RUN_ID']
            and data['head_sha'] == env['GITHUB_SHA'] and data['head_branch'] == 'main'
            and data['event'] == 'workflow_dispatch' and data['path'] == FLOW
            and data['actor']['login'] == data['triggering_actor']['login'] == 'bguenther557'
            and data['display_title'] == 'EU Law Graph ' + env['OP'] + ' · check'
            and data['run_attempt'] == 1 and data['status'] == 'completed'
            and data['conclusion'] == 'success'):
        raise ValueError('A successful check of this operation at this exact commit is required')
    age = now - dt.datetime.fromisoformat(data['updated_at'].replace('Z', '+00:00'))
    if not dt.timedelta(0) <= age <= dt.timedelta(hours=2):
        raise ValueError('Check is not fresh')


def run_info(env):
    run = env['CHECK_RUN']
    if not re.fullmatch('[1-9][0-9]{0,19}', run):
        raise ValueError('A check run ID is required')
    conn = http.client.HTTPSConnection('api.github.com', timeout=30)
    try:
        conn.request('GET', '/repos/bguenther557/eu-law-graph/actions/runs/' + run,
                     headers={'Authorization': 'Bearer ' + env['CHECK_TOKEN'],
                              'Accept': 'application/vnd.github+json',
                              'User-Agent': 'eu-law-graph-check', 'X-GitHub-Api-Version': '2022-11-28'})
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError('Cannot verify check run: ' + str(response.status))
            return json.loads(response.read(2_000_000))
    finally:
        conn.close()


def main():
    now = dt.datetime.now(dt.timezone.utc)
    env = os.environ
    verify_workflow(Path(FLOW).read_bytes(), now.date())
    if env['PHASE'] == 'publish':
        verify_check(run_info(env), env, now)
    elif env['PHASE'] != 'check' or env.get('CHECK_RUN'):
        raise ValueError('Unexpected workflow inputs')
    print('Runtime policy verified:', RUNTIME, 'review before', RECHECK_BY)


if __name__ == '__main__':
    main()
