"""Synthetic GitHub event projections. No credentials, real data or dispatch."""
import base64
import json
from pathlib import Path
import tempfile
import unittest

import package_contract as c

ROOT = Path(__file__).resolve().parents[1]
OWNER = dict(login='bguenther557', id=225951116)


def dispatch(x, event_path):
    token = base64.b64encode(c.enc(x)).decode()
    env = dict(GITHUB_ACTIONS='true', GITHUB_SHA=x['head'], GITHUB_RUN_ATTEMPT='1',
               GITHUB_RUN_NUMBER=str(x['number']), GITHUB_RUN_ID='42',
               GITHUB_REPOSITORY=c.REPO, GITHUB_REPOSITORY_ID=str(c.RID),
               GITHUB_REPOSITORY_OWNER_ID='225951116', GITHUB_ACTOR_ID='225951116',
               GITHUB_ACTOR=c.OWNER, GITHUB_TRIGGERING_ACTOR=c.OWNER, GITHUB_REF='refs/heads/main',
               GITHUB_JOB='change' if c.SENDS[x['phase']] else 'observe',
               GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_EVENT_PATH=str(event_path),
               GITHUB_WORKFLOW_REF=c.REPO+'/'+c.FLOW+'@refs/heads/main', GITHUB_WORKFLOW_SHA=x['publisher'],
               PHASE=x['phase'], STAGE=x['stage'], TICKET=token)
    event = dict(sender=OWNER, ref='main',
                 repository=dict(full_name=c.REPO, id=c.RID, private=False, default_branch='main', owner=OWNER),
                 inputs=dict(ticket=token, phase=x['phase'], stage=x['stage']))
    event_path.write_bytes(c.enc(event))
    return env, event


class Binding(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.event = Path(td.name)/'event.json'
        self.x = dict(schema='elg/package-dispatch@2', repo=c.REPO, repo_id=c.RID, order='a'*64,
                      operation='b'*64, version='2.1.0', phase='finish', number=6, build='a'*40,
                      publisher='b'*40, head='b'*40, stage='c'*40, index='d'*64, parent='e'*64,
                      candidate='f'*64, graph='4'*64, qa='8'*64, release_id=3, asset_id=5)

    def test_no_legacy_dispatch(self):
        old = (ROOT/'.github/workflows/akn4eu-release.yml').read_text()
        self.assertEqual(old.count('false &&'), 3, 'legacy dispatch remains active')

    def test_private_package_only(self):
        current = (ROOT/c.FLOW).read_text()
        for forbidden in ('actions/upload-artifact@', 'release.py build', 'signature', 'SIGNATURE',
                          'pull_request', 'workflow_call', 'repository_dispatch'):
            self.assertNotIn(forbidden, current)
        for condition in ("github.event_name == 'workflow_dispatch'", "github.repository == '"+c.REPO+"'",
                          "github.repository_id == '1312709195'", 'github.event.repository.private == false',
                          "github.repository_owner_id == '225951116'", "github.actor_id == '225951116'",
                          "github.actor == 'bguenther557'", "github.triggering_actor == 'bguenther557'",
                          "github.ref == 'refs/heads/main'", 'github.run_attempt == 1',
                          'persist-credentials: false'):
            self.assertEqual(current.count(condition), 2, condition)
        self.assertEqual(current.count('contents: write'), 1)
        observe, change = current.split('  change:\n')
        self.assertIn('contents: read', observe)
        self.assertNotIn('contents: write', observe)
        self.assertIn('["audit","reader"]', observe)
        self.assertIn('["draft","finish","activate"]', change)
        self.assertIn('ubuntu-24.04', current)
        self.assertIn('group: akn4eu-publisher', current)
        self.assertIn('cancel-in-progress: false', current)
        # A partial source clone cannot lazily read the parent's pointer after credentials removal.
        source, incoming = current.split('ref: ${{ inputs.stage }}')
        self.assertIn('fetch-depth: 2', source)
        self.assertNotIn('sparse-checkout', source)
        self.assertIn('/wire/', incoming)
        self.assertLess(source.index('ref: ${{ github.sha }}'), source.index('package_action.py admit'))
        self.assertLess(incoming.index('package_action.py verify'), incoming.index('PACKAGE_TOKEN:'))

    def test_strict_ticket(self):
        x = self.x
        self.assertEqual(c.validate(x), x)
        for key, v in dict(schema='elg/package-dispatch@1', repo=c.REPO+'-test', repo_id=True,
                           phase='upload', operation='D'*64, number=True, build='B'*40,
                           publisher='1'*40, stage='short', release_id=0, asset_id=False,
                           foo=True, version='01.0.0', qa='').items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.validate(dict(x, **{key:v}))
        for key in x:
            with self.subTest(missing=key), self.assertRaises(ValueError):
                c.validate({k:v for k,v in x.items() if k != key})
        with self.assertRaises(ValueError):
            c.validate(dict(x, order=x['operation']))
        for raw in [b'{"a":2,"a":3}', b'{"x":NaN}', b'{"x":1.0}']:
            with self.assertRaises(ValueError):
                c.strict(raw)

    def test_native_roles_only(self):
        for phase in c.PHASES:
            x = dict(self.x, phase=phase)
            if phase == 'draft':
                x.update(release_id=0, asset_id=0)
            env, event = dispatch(x, self.event)
            self.assertEqual(c.admit(env), x)
            self.event.write_bytes(c.enc(dict(event, ref='refs/heads/main')))
            self.assertEqual(c.admit(env), x)
            with self.assertRaises(ValueError):
                c.admit(dict(env, GITHUB_JOB='observe' if env['GITHUB_JOB']=='change' else 'change'))

    def test_owner_identity_and_runner_are_required_in_addition_to_ticket(self):
        x = self.x
        env, event = dispatch(x, self.event)
        self.assertEqual(c.admit(env), x)
        for key, v in dict(GITHUB_REPOSITORY=c.REPO+'-test', GITHUB_RUN_NUMBER='7', GITHUB_RUN_ATTEMPT='2',
                           GITHUB_ACTIONS='false', GITHUB_ACTOR='other', GITHUB_TRIGGERING_ACTOR='other',
                           GITHUB_RUN_ID='0', GITHUB_ACTOR_ID='1', GITHUB_REPOSITORY_ID='1',
                           GITHUB_REPOSITORY_OWNER_ID='1', GITHUB_EVENT_NAME='push',
                           GITHUB_REF='refs/heads/other', GITHUB_WORKFLOW_SHA='9'*40, GITHUB_SHA='4'*40,
                           GITHUB_WORKFLOW_REF=c.REPO+'/other@refs/heads/main', PHASE='draft', STAGE='9'*40,
                           SIGNATURE='', TICKET=base64.b64encode(c.enc(dict(x, graph='2'*64))).decode()).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.admit(dict(env, **{key:v}))
        for key, changes in [('sender', dict(id=1)), ('sender', dict(login='other')),
                             ('repository', dict(owner=dict(OWNER, id=1))), ('repository', dict(id=1)),
                             ('repository', dict(full_name=c.REPO+'-test')), ('repository', dict(private=True)),
                             ('repository', dict(private=0)), ('repository', dict(default_branch='other')),
                             ('inputs', dict(ticket='foreign')), ('inputs', dict(phase='reader')),
                             ('inputs', dict(stage='9'*40)), ('inputs', dict(signature='legacy'))]:
            with self.subTest(key=key, changes=changes), self.assertRaises(ValueError):
                self.event.write_bytes(c.enc(event | {key:event[key] | changes}))
                c.admit(env)
        self.event.write_bytes(c.enc(dict(event, ref='refs/tags/main')))
        with self.assertRaises(ValueError):
            c.admit(env)
        self.event.write_bytes(c.enc(event))
        with self.assertRaises(ValueError):
            c.admit(dict(GITHUB_EVENT_PATH=str(self.event), TICKET=env['TICKET']))
        for body in (json.dumps(x).encode(), c.enc(dict(x, schema='elg/package-dispatch@1')), c.enc(x)+b' '):
            token = base64.b64encode(body).decode()
            self.event.write_bytes(c.enc(dict(event, inputs=dict(event['inputs'], ticket=token))))
            with self.assertRaises(ValueError):
                c.admit(dict(env, TICKET=token))
