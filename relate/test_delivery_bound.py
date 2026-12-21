"""Synthetic, closed Relate files only. Uses the same pinned CLI as test_build."""
from pathlib import Path
from contextlib import redirect_stdout, chdir
import io
import os
import zipfile
import tempfile
import unittest
from unittest.mock import patch

import graph as g
import release
import publish
import reader
import test_batch_release as fixtures


class Delivery(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / 'sample.rl'

    def store(self, *, prefix='', suffix='', node='', edge='', data=None):
        doc = data or {'citation': 'See https://data.europa.eu/eli/reg/2024/2847/oj, Article 3.'}
        graph = g.Graph()
        g.decompose(graph, g.source('test.md', doc, prefix, suffix), doc, {}, 0)
        graph.put('Rationale', 'sample', text=node)
        graph.edges[0][-1]['note'] = edge
        fp = g.seal(graph, 'b' * 64, None, {})
        g.save(graph, self.path)
        raw = self.path.read_bytes()
        self.meta = dict(operation_id='b' * 64, predecessor=None, logical_sha256=fp,
                         sha256=g.sha(raw), size=len(raw))
        return graph

    def test_exact_file_and_independent_logical_binding(self):
        graph = self.store()
        self.assertTrue(hasattr(release, 'check_delivery'), 'missing physical delivery check')
        expected = graph.fingerprint()
        report = release.check_delivery(self.path, expected, self.meta)
        for field in ('size', 'sha256', 'logical_sha256', 'operation_id'):
            self.assertEqual(report[field], self.meta[field])
        for bad in [dict(size=self.meta['size'] + 1), dict(sha256='0'*64),
                    dict(operation_id='a'*64), dict(predecessor='1'*64), dict(logical_sha256='a'*64)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                release.check_delivery(self.path, expected, dict(self.meta, **bad))
        with self.assertRaises(ValueError):
            release.check_delivery(self.path, 'a'*64, dict(self.meta, logical_sha256='a'*64))
        raw = self.path.read_bytes()
        self.path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            release.check_delivery(self.path, expected, self.meta)

    def test_decoded_node_and_edge_not_just_binary(self):
        token = 'fixture-local-value'
        self.store(node=r'{"x":"fixture\u002dlocal%252Dvalue"}')
        self.assertNotIn(token.encode(), self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, '^unsafe delivery content$'):
            release.check_delivery(self.path, self.meta['logical_sha256'], self.meta, protected=[token])
        self.path = self.root / 'second.rl'
        self.store(edge='~%2FExample folder%2F.config%2Fsettings.toml')
        with self.assertRaisesRegex(ValueError, '^unsafe delivery content$'):
            release.check_delivery(self.path, self.meta['logical_sha256'], self.meta)

    def test_legal_prose_and_citations(self):
        self.store(prefix='Approx. ~ 20 %, /part/1; see Article 1(2)(b).\n',
                   node='https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R2847',
                   edge='ECLI:EU:C:2021:1, see paragraphs 1–3; /metadata/1; ~1escaped',
                   suffix='\nAgency guidance, OJ L 2025/90555; internal market.')
        result = release.check_delivery(self.path, self.meta['logical_sha256'], self.meta,
                                        protected=['fixture-local-value'])
        self.assertEqual(result['sha256'], self.meta['sha256'])

    def test_binary_only_with_matching_physical_metadata(self):
        self.store()
        # Add a marker outside the logical content, with an honestly refreshed byte inventory.
        raw = self.path.read_bytes() + b'\x00fixture-only'
        self.path.write_bytes(raw)
        self.meta.update(sha256=g.sha(raw), size=len(raw))
        with self.assertRaisesRegex(ValueError, '^unsafe delivery content$'):
            release.check_delivery(self.path, self.meta['logical_sha256'], self.meta, protected=['fixture-only'])

    def test_raw_home_locator_and_multiple_physical_builds(self):
        graph = self.store()
        original = self.path.read_bytes()
        alternate = self.root / 'alternate.rl'
        g.store(graph, alternate)
        raw = alternate.read_bytes()
        self.assertNotEqual(g.sha(original), g.sha(raw))
        expected = self.meta['logical_sha256']
        first = release.check_delivery(self.path, expected, self.meta)
        second = release.check_delivery(alternate, expected, dict(self.meta, sha256=g.sha(raw), size=len(raw)))
        self.assertEqual(first['exports_sha256'], second['exports_sha256'])
        with self.assertRaises(ValueError):
            release.check_delivery(alternate, expected, self.meta)
        contaminated = original + b'\x00~/.env\x00'
        self.path.write_bytes(contaminated)
        with self.assertRaisesRegex(ValueError, 'unsafe delivery content'):
            release.check_delivery(self.path, expected,
                                   dict(self.meta, sha256=g.sha(contaminated), size=len(contaminated)))

    def test_wrappers_and_reconstructed_bytes(self):
        for i, placement in enumerate([{'prefix': 'file:///fixture'}, {'suffix': 'https://docs.google.com/example'},
                                       {'prefix': 'split-'}]):
            with self.subTest(case=i):
                self.path = self.root / f'wrapper-{i}.rl'
                self.store(**placement)
                with self.assertRaisesRegex(ValueError, '^unsafe delivery content$'):
                    release.check_delivery(self.path, self.meta['logical_sha256'], self.meta,
                                           protected=['split-{'])

    def test_export_only_and_replacement_during_scan(self):
        self.store()
        original = g.export
        for case in ('jsonl', 'name', 'swap'):
            def export(path, out):
                original(path, out)
                if case == 'jsonl':
                    (out/'assertions.jsonl').write_text(r'{"s":"ex\u0070ort-only"}'+'\n')
                elif case == 'name':
                    (out/'export-only.json').write_text('{}')
                else:
                    spare = path.with_suffix('.copy')
                    spare.write_bytes(path.read_bytes())
                    spare.replace(path)
            with self.subTest(case=case), patch.object(g, 'export', export):
                error = 'changed during inspection' if case == 'swap' else 'unsafe delivery content'
                with self.assertRaisesRegex(ValueError, error):
                    release.check_delivery(self.path, self.meta['logical_sha256'], self.meta,
                                           protected=['export-only'])


class BuildBoundary(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(root))
        self.root, self.out = root, root / 'delivery'
        parent = dict(logical_sha256='1'*64, version='1.0.0', tag='v1.0.0',
                      date=fixtures.DAY, run_id='2'*64)
        self.req = fixtures.request(parent)
        self.op = self.req['operation_id']
        self.graph = fixtures.graph(self.req)
        self.fp = self.graph.fingerprint()
        fixtures.stage(root, self.req, self.fp, parent)
        self.enterContext(patch.object(reader, '_manifest'))
        self.enterContext(patch.object(reader, 'download', return_value=Path('fixture.rl')))
        self.enterContext(patch.object(reader, 'Reader'))
        self.enterContext(patch('batch.extend', return_value=self.graph))
        self.enterContext(patch.dict(os.environ, OP=self.op, EXPECTED=self.fp,
                                     GITHUB_SHA=fixtures.COMMIT))

    def build(self):
        return release.build(self.root, self.out, self.op, self.fp, fixtures.COMMIT)

    def test_both_phases_abort_before_candidate(self):
        for phase in ('check', 'publish'):
            self.out = self.root / phase
            with self.subTest(phase=phase), patch.dict(os.environ, PHASE=phase), \
                    patch.object(release, 'check_delivery', side_effect=ValueError('screen refused')) as gate:
                with self.assertRaisesRegex(ValueError, 'screen refused'):
                    self.build()
                self.assertEqual(gate.call_args.args[:2], (self.out / release.NAMES[0], self.fp))
                self.assertFalse((self.out / 'candidate.json').exists())

    def test_same_checked_file_reaches_transfer(self):
        receipts = []
        for phase in ('check', 'publish'):
            output = io.StringIO()
            with patch.dict(os.environ, PHASE=phase), redirect_stdout(output):
                candidate = self.build()
            self.assertIn('Delivery checked:', output.getvalue())
            receipt = g.parse(output.getvalue().split('Delivery checked: ')[1].splitlines()[0])
            receipts.append(receipt)
            for k in ('sha256', 'size', 'operation_id', 'logical_sha256'):
                self.assertEqual(receipt[k], candidate[k])
            self.assertEqual(receipt['wrappers'], 1)
            self.assertEqual(receipt['exports'], 4)
            inbox = self.root / ('archive-' + phase)
            inbox.mkdir()
            archive = inbox / 'test.zip'
            with zipfile.ZipFile(archive, 'x') as out:
                for f in self.out.iterdir():
                    out.write(f, f.name)
            pin = g.sha((self.out / 'candidate.json').read_bytes())
            self.out.rename(self.root / ('built-' + phase))
            with patch.dict(os.environ, CANDIDATE_SHA256=pin), patch.object(publish, 'check_env'), \
                    patch.object(publish, 'api', side_effect=AssertionError), redirect_stdout(output):
                publish.receive(inbox, self.out, g.sha(archive.read_bytes()), pin)
                publish.main(verify_only=True)
            evidence = f"Transfer verified: {receipt['size']} {receipt['sha256']} {self.fp}"
            self.assertIn(evidence, output.getvalue())
            db = self.out / candidate['name']
            db.write_bytes(db.read_bytes() + b'x')
            with self.assertRaisesRegex(ValueError, 'delivery drift'):
                publish.verify_delivery(self.out, pin)
            self.out.rename(self.root / ('received-' + phase))
        self.assertEqual(receipts[0]['logical_sha256'], receipts[1]['logical_sha256'])
        self.assertEqual(receipts[0]['exports_sha256'], receipts[1]['exports_sha256'])

    def test_change_after_inspection_prevents_build_success(self):
        check = release.check_delivery
        def swap(path, *args, **kwargs):
            receipt = check(path, *args, **kwargs)
            path.write_bytes(path.read_bytes() + b'x')
            return receipt
        output = io.StringIO()
        with patch.object(release, 'check_delivery', swap), redirect_stdout(output), \
                self.assertRaisesRegex(ValueError, 'delivery drift|asset integrity failure'):
            self.build()
        self.assertNotIn('Delivery checked:', output.getvalue())

    def test_receipt_must_be_for_this_build(self):
        check = release.check_delivery
        def stale(*args, **kwargs):
            return dict(check(*args, **kwargs), sha256='0'*64)
        with patch.object(release, 'check_delivery', stale), redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(ValueError, 'delivery receipt'):
            self.build()
        self.assertFalse((self.out / 'candidate.json').exists())

    def test_generated_sidecar_checked_before_upload(self):
        metrics = g.metrics
        def extra(graph):
            result = metrics(graph)
            if graph is self.graph:
                result['fixture'] = 'file:///not-for-transfer'
            return result
        with patch.object(g, 'metrics', extra), redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(ValueError, 'unsafe delivery content'):
            self.build()
        self.assertFalse((self.out / 'candidate.json').exists())
