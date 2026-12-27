"""Synthetic, closed Relate snapshots only; no network or publication."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import batch
import controller
import delta_reader as probe
import graph as g
import publish
import test_batch
import test_batch_release as fixture
import test_delta
import test_judgments
import test_revisions as edit
import test_sealed_package as package


class DeltaReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.parent, cls.manifest = package.prior(root)
        cls.request = test_batch.example(cls.manifest['logical_sha256'], cls.manifest)
        cls.want = probe.expected(cls.request)
        cls.graph = batch.extend(cls.parent, cls.request, cls.manifest)

    def snapshot(self, graph, req):
        # Rebind even the physical and logical hashes of negative fixtures. The
        # defect under test must not be hidden behind a stale file checksum.
        db = Path(self.enterContext(TemporaryDirectory())) / package.DB
        fp = graph.fingerprint()
        graph.nodes['release'][1]['logical_sha256'] = fp
        g.save(graph, db)
        assets = {package.DB: db.read_bytes(), 'qa.json': b'{}', 'changes.md': req['notes'].encode()}
        inventory = {name: dict(size=len(data), sha256=g.sha(data)) for name, data in assets.items()}
        return db, dict(publish.batch_fields(req), schema=g.SCHEMA, repo=publish.REPO, engine=g.ENGINE,
                        name=package.DB, commit=package.COMMIT, tag='v' + req['version'],
                        operation_id=req['operation_id'], predecessor=req['predecessor'], logical_sha256=fp,
                        release_id=21, asset_id=22, assets=inventory, qa_sha256=inventory['qa.json']['sha256'],
                        reviews=fixture.review(req, fp), **inventory[package.DB])

    def test_reversed_projection_same_count(self):
        graph = deepcopy(self.graph)
        src = self.request['changes'][0]['instrument']['nodes'][0]['canonical_ref']
        graph.edges = [(t, k, s, p) if k == 'CANONICAL_RELATION' and s == src else (s, k, t, p)
                       for s, k, t, p in graph.edges]
        self.assertNotEqual(graph.fingerprint(), self.graph.fingerprint())
        db, manifest = self.snapshot(graph, self.request)
        self.assertEqual(controller.check(db, manifest)['assertions']['confirmed'], 2)
        with self.assertRaises(ValueError):
            probe.verify(db, manifest, self.request, self.want)

    def test_exact_delivery_and_preselected_revision(self):
        req = g.parse(g.enc(self.request))
        self.assertEqual(probe.expected(req), self.want)
        # Both members use the same local edge ID; neither is a global key.
        edge = req['changes'][0]['instrument']['canonical_edges'][0]
        src = edge['source_canonical_ref']
        uid, = [uid for s, _, uid in edit.projections(self.graph) if s == src]
        self.assertEqual((self.want['src'], self.want['uid']), (src, uid))
        db, m = self.snapshot(self.graph, req)
        result = probe.verify(db, m, req, g.parse(g.enc(self.want)))
        self.assertEqual(result['manifest_sha256'], g.sha(g.enc(m) + '\n'))
        self.assertEqual(result['expect_sha256'], g.digest(self.want))
        for k in ('sha256', 'asset_id', 'release_id', 'logical_sha256', 'operation_id', 'request_sha256'):
            self.assertEqual(result[k], m[k])
        self.assertEqual(g.parse(g.enc(result)), result)
        self.assertLess(len(g.enc(result)), 1600)
        with self.assertRaises(ValueError):
            probe.verify(db, m, req, dict(self.want, dst=src))
        other = test_batch.seal(dict(req, date='2027-01-04'))
        with self.assertRaises(ValueError):
            probe.verify(db, m, other, probe.expected(other))
        with self.assertRaises(ValueError):
            probe.verify(db, dict(m, reviews=dict(m['reviews'], qa1='0'*64)), req, self.want)
        with db.open('ab') as stream:
            stream.write(b'x')
        with self.assertRaises(ValueError):
            probe.verify(db, m, req, self.want)

    def test_bad_evidence_or_reason_despite_valid_other_member(self):
        for label, field in [('EvidenceAnchor', 'quote'), ('Rationale', 'reasoning')]:
            with self.subTest(label=label):
                graph = deepcopy(self.graph)
                support = next(p for kind, p in graph.nodes.values()
                               if kind == label and p['revision'] == self.want['uid'])
                support[field] += ' changed'
                db, manifest = self.snapshot(graph, self.request)
                with self.assertRaises(ValueError):
                    probe.verify(db, manifest, self.request, self.want)

    def test_cross_link_before_internal_relation(self):
        item = test_delta.review(dict(test_delta.mixed(), predecessor=self.request['predecessor']))
        req = test_batch.seal(dict(self.request, changes=[item], issues={item['document_key']: 1},
                                   version='2.1.0', source_sha256=g.digest([item['source_sha256']]),
                                   notes='# v2.1.0\n\n## TL;DR\n\nTwo links #1.\n\n' + batch.DISCLAIMER + '\n'))
        want = probe.expected(req)
        self.assertEqual(want['dst'], test_delta.OLD_REF)
        graph = batch.extend(self.parent, req, self.manifest)
        self.assertEqual(probe.verify(*self.snapshot(graph, req), req, want)['uid'], want['uid'])

    def revision(self, graph, version, *makers):
        root = Path(self.enterContext(TemporaryDirectory()))
        db, parent = package.prior(root, graph)
        before = g.open_graph(db)
        rows = [maker(before) for maker in makers]
        issues = {r['issue_key']: i for i, r in enumerate(rows, 1)}
        refs = ' '.join('#' + str(i) for i in issues.values())
        req = test_batch.example(parent['logical_sha256'], parent)
        req = test_batch.seal(dict(req, changes=[], revisions=rows, version=version, issues=issues,
                                   source_sha256=g.digest([]), notes='# v' + version + '\n\n## TL;DR\n\nTest '
                                   + refs + '.\n\n' + batch.DISCLAIMER + '\n'))
        want = probe.expected(req)
        changed = batch.extend(db, req, parent)
        self.assertEqual(probe.verify(*self.snapshot(changed, req), req, want)['uid'], want['uid'])
        return changed, req, want

    def test_new_relation_and_replacement(self):
        _, _, want = self.revision(edit.fixture(), '2.1.0', edit.relation)
        self.assertEqual((want['mode'], want['src'], want['dst']), ('confirmed', edit.A, edit.B))
        graph, old = edit.with_edge()
        _, _, want = self.revision(graph, '2.0.1', lambda g: edit.relation(
            g, prior_uid=old, reason='Article 2 supplies the reporting rule for the listed cases.'))
        self.assertEqual(want['mode'], 'confirmed')
        self.assertNotEqual(want['uid'], old)

    def test_judgment_beats_text_correction_in_another_partition(self):
        _, _, want = self.revision(edit.fixture(), '2.1.0', edit.repair, test_judgments.proposal)
        self.assertEqual((want['mode'], want['kind'], want['dst']), ('confirmed', 'interprets', edit.B))

    def test_withdrawal_checks_historical_revision_and_no_projection(self):
        graph, old = edit.with_edge()
        link, = [e for e in graph.edges if e[1] == 'CANONICAL_RELATION']
        graph, req, want = self.revision(graph, '2.0.1', lambda g: edit.withdrawal(g, old))
        self.assertEqual((want['mode'], want['uid']), ('withdraw', old))
        graph.edges.append(link)
        db, m = self.snapshot(graph, req)
        with self.assertRaises(ValueError):
            probe.verify(db, m, req, want)

    def test_changed_text_without_positive_link(self):
        for notice in (False, True):
            with self.subTest(notice=notice):
                graph, req, want = self.revision(edit.fixture(), '2.0.1', lambda g: edit.repair(g, notice=notice))
                self.assertEqual(want['uid'], edit.CITE)
                wrong = 'Other text with the same Article 4 reference.'
                graph.nodes[edit.CITE][1].update(text=wrong, text_sha256=g.sha(wrong))
                db, m = self.snapshot(graph, req)
                with self.assertRaises(ValueError):
                    probe.verify(db, m, req, want)

    def test_mapping_selects_a_changed_not_retained_address(self):
        import test_admission_mapping as mapping
        row = mapping.unsigned_mapping(mapping.parallel_graph())
        req = test_batch.seal(dict(self.request, changes=[], revisions=[row], predecessor=row['predecessor']))
        want = probe.expected(req)
        self.assertEqual(want['mode'], 'canonicalize_mapping')
        self.assertEqual(want['uid'], mapping.ALT + '/article-Art1-Para1')

    def test_locator_only_readback(self):
        import revisions
        import test_scoped_support as scoped
        fixture_case = scoped.Support()
        self.addCleanup(fixture_case.doCleanups)
        fixture_case.locators()
        graph = fixture_case.G
        prev = graph.nodes.pop('release')[1]['logical_sha256']
        req = test_batch.seal(dict(self.request, changes=[], revisions=fixture_case.rows,
                                   source_sha256=g.digest([]), predecessor=prev))
        want = probe.expected(req)
        self.assertEqual(want['mode'], 'locator_correction')
        revisions.apply(graph, req['revisions'], req['operation_id'])
        details = dict(fixture.details(req), revisions_sha256=g.digest(req['revisions']))
        g.seal(graph, req['operation_id'], prev, details)
        self.assertEqual(probe.verify(*self.snapshot(graph, req), req, want)['uid'], scoped.POINT)

    def test_empty_or_unbound_request_is_not_a_probe(self):
        with self.assertRaises(ValueError):
            probe.expected(test_batch.seal(dict(self.request, changes=[])))
        with self.assertRaises(ValueError):
            probe.expected(dict(self.request, operation_id='0' * 64))
