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

    def test_transfer_without_legacy_node_extractor(self):
        data = FLOW.read_text()
        self.assertEqual(data.count('skip-decompress: true'), 2)
        self.assertEqual(data.count('python3 -I relate/publish.py --receive'), 2)
        self.assertNotIn('NODE_NO_WARNINGS', data)
        self.assertNotIn('--no-deprecation', data)

    def test_bound_archive_transfer(self):
        import zipfile
        self.assertTrue(hasattr(publish, 'receive'), 'missing raw transfer handler')
        for variant in ('normal', 'bad-hash', 'bad-candidate', 'path', 'symlink', 'extra', 'changed-file'):
            with self.subTest(case=variant), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                inbox, out = root/'incoming', root/'delivery'
                inbox.mkdir()
                inv = {n: {'size': len(n), 'sha256': publish.sha(n.encode())} for n in publish.ASSETS}
                candidate = publish.fmt({'assets': inv, 'qa_sha256': inv['qa.json']['sha256'],
                                         **inv['eu-law-graph.rl']}).encode()
                archive = inbox/'transfer.zip'
                with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_STORED) as z:
                    z.writestr('candidate.json', candidate)
                    for n in publish.ASSETS:
                        if n == 'qa.json' and variant == 'symlink':
                            item = zipfile.ZipInfo(n)
                            item.external_attr = 0o120777 << 16
                            z.writestr(item, n.encode())
                        else:
                            z.writestr('../outside' if n == 'qa.json' and variant == 'path' else n,
                                       b'drift' if variant == 'changed-file' else n.encode())
                    if variant == 'extra':
                        z.writestr('extra', b'x')
                args = (inbox, out, '1'*64 if variant == 'bad-hash' else publish.sha(archive.read_bytes()),
                        '2'*64 if variant == 'bad-candidate' else publish.sha(candidate))
                if variant == 'normal':
                    publish.receive(*args)
                    self.assertEqual(publish.verify_delivery(out, args[-1])['assets'], inv)
                    with self.assertRaises(ValueError):
                        publish.receive(*args)
                else:
                    with self.assertRaises(ValueError):
                        publish.receive(*args)
                    self.assertFalse(out.exists())
                    self.assertFalse((root/'outside').exists())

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
                    path=g.FLOW, display_title='EU Law Graph '+env['OP']+' · check', status='completed',
                    conclusion='success', run_attempt=1, updated_at='2027-01-01T11:35:10Z')
        g.verify_check(data, env, now)
        completed = dt.datetime.fromisoformat(data['updated_at'].replace('Z', '+00:00'))
        for elapsed in (dt.timedelta(0), dt.timedelta(hours=2)):
            with self.subTest(elapsed=elapsed):
                g.verify_check(data, env, completed + elapsed)
        for elapsed in (dt.timedelta(microseconds=-1), dt.timedelta(hours=2, microseconds=1)):
            with self.subTest(elapsed=elapsed), self.assertRaisesRegex(ValueError, 'Check is not fresh'):
                g.verify_check(data, env, completed + elapsed)
        with self.assertRaisesRegex(ValueError, 'exact commit'):
            g.verify_check(data, dict(env, GITHUB_SHA='c'*40), completed + dt.timedelta(hours=1))
        for key, wrong in [('id',124),('head_sha','c'*40),('head_branch','dev'),('event','push'),
                           ('path','bad'),('actor',{'login':'other'}),('run_attempt',2),
                           ('display_title','unrelated'),('status','queued'),('conclusion','failure'),
                           ('updated_at','2026-12-01T00:00:00Z'),('updated_at','2027-01-02T00:00:00Z')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                g.verify_check(dict(data, **{key:wrong}),env,now)

    def test_promotion_preserves_ticket_and_authorization_without_build_age_limit(self):
        import action_guard as g
        wire = g.WIRE
        fields = dict(g.PROMOTION, head='b'*40, phase='publish')
        self.assertEqual(wire['bind'](wire['check_fields'](fields)), g.PROMOTION['check_ticket'])
        ticket = wire['bind'](fields)
        activation = dict(fields, phase='activate', publish_run='15', publish_ticket=ticket,
                          release='16', manifest='c'*64)
        self.assertEqual(wire['publish_fields'](activation), fields)
        completed = wire['PROMOTION_COMPLETED']
        expiry = wire['instant'](fields['expires'])
        for f, action in ((fields, 'draft'), (fields, 'asset:eu-law-graph.rl'), (fields, 'publish'),
                          (activation, 'activate')):
            t = wire['bind'](f)
            wire['send_stamp'](f, t, action, completed + dt.timedelta(hours=14))
            wire['send_stamp'](f, t, action, expiry - dt.timedelta(microseconds=1))
            with self.assertRaisesRegex(ValueError, 'not completed'):
                wire['send_stamp'](f, t, action, completed - dt.timedelta(microseconds=1))
            with self.assertRaisesRegex(ValueError, 'authorization expired'):
                wire['send_stamp'](f, t, action, expiry)

    def test_no_publication_without_transfer_identity(self):
        self.assertTrue(hasattr(publish,'verify_delivery'), 'missing transfer validation')
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            for n in publish.ASSETS:
                (out/n).write_bytes(n.encode())
            inv={n:{'size':len(n),'sha256':publish.sha(n.encode())} for n in publish.ASSETS}
            p={'assets':inv,'qa_sha256':inv['qa.json']['sha256'],**inv['eu-law-graph.rl']}
            (out/'candidate.json').write_text(publish.fmt(p))
            expected=publish.sha((out/'candidate.json').read_bytes())
            self.assertEqual(publish.verify_delivery(out,expected),p)
            with self.assertRaises(ValueError):publish.verify_delivery(out,'e'*64)
            (out/'eu-law-graph.rl').write_bytes(b'changed')
            with self.assertRaises(ValueError):publish.verify_delivery(out,expected)

    def test_technical_issue_cannot_replay_earlier_job(self):
        self.assertEqual(publish.COMPACT_JOB, 'f1065e5dd47a6fa8831caa2ff3572426a2c310b2e3fa69028ffe09272df9d9ad')
        self.assertEqual(publish.EDITION_SUFFIX,'-eu-law-graph')
        with self.assertRaises(ValueError):
            publish.check_edition({'tag':'akn-x','size':105570304,'reviews':{},'assets':{}}, {},{})
