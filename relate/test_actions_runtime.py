import datetime as dt
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import publish

ROOT = Path(__file__).resolve().parents[1]
FLOW = ROOT / '.github/workflows/akn4eu-release.yml'


class Runtime(unittest.TestCase):
    def test_only_node24_steps_with_readonly_transfer(self):
        data = FLOW.read_text()
        self.assertNotIn('actions/checkout@11d5960a326750d5838078e36cf38b85af677262', data)
        self.assertIn('  transfer:', data)
        self.assertIn('python3 -I relate/publish.py --verify-only', data)
        self.assertEqual(data.count('digest-mismatch: error'), 2)
        self.assertEqual(data.count('contents: write'), 1)
        self.assertNotIn('FORCE_JAVASCRIPT_ACTIONS_TO_', data)

    def test_pins_and_expiry(self):
        self.assertIsNotNone(importlib.util.find_spec('action_guard'), 'missing runtime gate')
        import action_guard as g
        text = FLOW.read_bytes()
        today = dt.date(2026, 12, 20)
        g.verify_workflow(text, today)
        self.assertEqual(set(g.PINS), {'checkout', 'download-artifact', 'upload-artifact'})
        for name, (sha, meta) in g.PINS.items():
            self.assertRegex(sha, r'^[0-9a-f]{40}$')
            self.assertRegex(meta, r'^[0-9a-f]{64}$')
            for change in (b'v4', b'0'*40, b'11d5960a326750d5838078e36cf38b85af677262'):
                with self.subTest(action=name, change=change), self.assertRaises(ValueError):
                    g.verify_workflow(text.replace(sha.encode(), change, 1), today)
        for bad in (text + b'      - uses: thirdparty/extra@main\n', text.replace(b'contents: read',b'contents: write')):
            with self.assertRaises(ValueError):
                g.verify_workflow(bad, today)
        with self.assertRaisesRegex(ValueError, 'expired'):
            g.verify_workflow(text, g.RECHECK_BY)
        self.assertLess(g.RECHECK_BY, dt.date(2028,4,30))

    def test_check_bound_to_dispatch(self):
        self.assertIsNotNone(importlib.util.find_spec('action_guard'), 'missing prepublication check')
        import action_guard as g
        now = dt.datetime(2027,1,1,12,tzinfo=dt.timezone.utc)
        env = dict(OP='a'*64, EXPECTED='1'*64, GITHUB_SHA='b'*40, CHECK_RUN='123', GITHUB_RUN_ID='124')
        data = dict(id=123, head_sha=env['GITHUB_SHA'], head_branch='main', event='workflow_dispatch',
                    actor={'login':'bguenther557'}, triggering_actor={'login':'bguenther557'},
                    path=g.FLOW, display_title='AKN '+env['OP']+' · check', status='completed',
                    conclusion='success', run_attempt=1, updated_at='2027-01-01T11:35:10Z')
        g.verify_check(data, env, now)
        for key, wrong in [('id',124),('head_sha','c'*40),('head_branch','dev'),('event','push'),
                           ('path','bad'),('actor',{'login':'other'}),('run_attempt',2),
                           ('display_title','unrelated'),('status','queued'),('conclusion','failure'),
                           ('updated_at','2026-12-01T00:00:00Z'),('updated_at','2027-01-02T00:00:00Z')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                g.verify_check(dict(data, **{key:wrong}),env,now)

    def test_no_publication_without_transfer_identity(self):
        self.assertTrue(hasattr(publish,'verify_delivery'), 'missing transfer validation')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            for n in publish.ASSETS:
                (out/n).write_bytes(n.encode())
            inv={n:{'size':len(n),'sha256':publish.sha(n.encode())} for n in publish.ASSETS}
            p={'assets':inv,'qa_sha256':inv['qa.json']['sha256'],**inv['akn4eu.rl']}
            (out/'candidate.json').write_text(publish.fmt(p))
            expected=publish.sha((out/'candidate.json').read_bytes())
            self.assertEqual(publish.verify_delivery(out,expected),p)
            with self.assertRaises(ValueError):publish.verify_delivery(out,'e'*64)
            (out/'akn4eu.rl').write_bytes(b'changed')
            with self.assertRaises(ValueError):publish.verify_delivery(out,expected)

    def test_technical_issue_cannot_replay_earlier_job(self):
        self.assertEqual(publish.COMPACT_JOB, 'd0e692e605953b7a5a000e8ba00d7629c37336bbd533b8761733cb3760b70ed3')
        self.assertEqual(publish.EDITION_SUFFIX,'-compact2')
        with self.assertRaises(ValueError):
            publish.check_edition({'tag':'akn-x','size':105570304,'reviews':{},'assets':{}}, {},{})
