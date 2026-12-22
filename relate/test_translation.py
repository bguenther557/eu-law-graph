"""Offline native tests; fixture reviews do not grant publication authority."""
from collections import Counter
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import batch
import controller
import graph as g
import release
import public_view
import revisions
import test_batch
import test_revisions as fixture
import versioning

BASE = Path(__file__).resolve().parents[1] / 'base/original'
CASE = 'judgment:celex:32016R0679@oj:eng/case-BGH-VIZR10-24'
HOLDING = '148d7660a05e84d3c3fcec1a63ede71a2b60c7b02480a8bf19fe4bf2043cb8ad'
REASON = '8219083709f68407d7eee33f13f734c65f8164ee18e016f6783a6613358bf1b2'


def predecessor(test, db):
    graph = fixture.fixture()
    old_op = graph.nodes.pop('release')[1]['operation_id']
    graph.nodes.pop('change:' + old_op)
    _, baseline = g.baseline(BASE)
    actual = baseline[0]['case_law'][0]
    ref = CASE.removeprefix('judgment:')
    data = {'case_law': [{k: actual[k] for k in ('holding', 'court', 'ecli', 'later_history')}],
            'judicial_canonical_edges': [dict(reasoning=actual['outbound_relations'][0]['reasoning'],
                holding=actual['holding'], review={'comment': actual['later_history']}) for _ in range(5)]}
    desc = g.source('judicial-fixture.md', data)
    # Use a small baseline lock fixture, so the former global pass runs here too.
    original = graph.nodes[next(uid for uid, (l, _) in graph.nodes.items() if l == 'SourceArtifact')][1]
    lock = {k: original[k] for k in desc}
    test.enterContext(patch.object(g, 'locked', return_value=[lock, desc]))
    units = {ref: dict(i=0, ptr='/case_law/0', doc=ref.split('/')[0], local=ref.split('/')[1],
                       type='case_law', locator='Fixture paragraph', text='German evidence fixture.')}
    claims = {(0, f'/judicial_canonical_edges/{i}'): dict(status=status, why='Fixture review',
                   src=ref, dst=fixture.B if not i else '') for i, status in
                   enumerate(('hint', 'open', 'open', 'open', 'open'))}
    g.materialize([data], [desc], units, {}, [], [], claims, previous=graph)
    fp = g.seal(graph, release.INITIAL, None, dict(version='1.0.0', ontology=versioning.baseline_policy()))
    g.save(graph, db)
    return dict(operation_id=release.INITIAL, version='1.0.0', tag='v1.0.0',
                logical_sha256=fp, sha256=g.sha(db.read_bytes()))


def order(before, manifest, notes=''):
    change = fixture.repair(before)
    run = g.sha('offline independent batch')
    return test_batch.seal(dict(schema='akn4eu/batch@1', predecessor=manifest['logical_sha256'],
        parent_manifest_sha256=g.sha(g.enc(manifest) + '\n'), run_id=run, document_key='batch:' + run,
        date='2026-12-22', version='1.0.1', lane='weekly', source_sha256=g.digest([]),
        changes=[], revisions=[change], issues={change['issue_key']: 14},
        notes='# v1.0.1\n\n## TL;DR\n\nCorrect the fixture citation #14.\n\n'
              + batch.DISCLAIMER + '\n' + notes))


class Translation(unittest.TestCase):
    def test_legislative_correction_reopens_against_untranslated_predecessor(self):
        with tempfile.TemporaryDirectory() as td:
            parent, result = (Path(td) / name for name in ('before.rl', 'after.rl'))
            manifest = predecessor(self, parent)
            before = g.open_graph(parent)
            req = order(before, manifest)
            candidate = batch.extend(parent, req, manifest)
            g.save(candidate, result)
            after = g.open_graph(result)
            self.assertEqual(after.nodes['release'][1]['predecessor'], before.fingerprint())
            self.assertEqual(after.nodes[fixture.CITE][1]['text'], 'Having regard to Article 4,')
            holding = before.nodes[CASE][1]
            self.assertEqual(g.sha(holding['holding']), HOLDING)
            self.assertTrue(any(label == 'Rationale' and g.sha(p['reasoning']) == REASON
                                for label, p in before.nodes.values()))
            self.assertEqual(after.nodes[CASE][1], holding)
            for uid, row in before.nodes.items():
                if uid not in ('release', fixture.CITE):
                    self.assertTrue(after.nodes.get(uid) == row, f'inherited row drift: {uid}')
            self.assertFalse(Counter(map(g.enc, before.edges)) - Counter(map(g.enc, after.edges)))
            self.assertEqual(g.recover(result), g.recover(parent))
            self.assertEqual(g.sha(parent.read_bytes()), manifest['sha256'])

    def test_candidate_check_detects_inherited_nested_commentary_drift(self):
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td) / 'before.rl'
            manifest = predecessor(self, parent)
            req = order(g.open_graph(parent), manifest)
            apply = revisions.apply

            def drift(graph, rows, op):
                apply(graph, rows, op)
                case = graph.nodes[CASE][1]
                case['details'] = g.enc(dict(g.parse(case['details']), holding='Undeclared translation.'))

            with patch.object(revisions, 'apply', side_effect=drift):
                with self.assertRaisesRegex(ValueError, 'inherited source or commentary drift'):
                    batch.extend(parent, req, manifest)

    def test_candidate_check_rejects_rehashed_judicial_unit_text_drift(self):
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td) / 'before.rl'
            manifest = predecessor(self, parent)
            req = order(g.open_graph(parent), manifest)
            apply = revisions.apply

            def drift(graph, rows, op):
                apply(graph, rows, op)
                unit = graph.nodes[CASE.removeprefix('judgment:')][1]
                unit['text'] = 'Unselected translation of the judicial reading.'
                unit['text_sha256'] = g.sha(unit['text'])

            with patch.object(revisions, 'apply', side_effect=drift):
                with self.assertRaisesRegex(ValueError, 'inherited source or commentary drift'):
                    batch.extend(parent, req, manifest)

    def test_order_recovery_rejects_rebound_unreviewed_translation_annotation(self):
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td) / 'before.rl'
            manifest = predecessor(self, parent)
            before = g.open_graph(parent)
            item = dict(origin=before.nodes[CASE][1]['origin'], field='holding',
                        original_sha256=HOLDING, text=public_view.EDITS[HOLDING])
            section = '\n' + public_view.TRANSLATION_HEADING + '\n\n```json\n{}\n```\n'
            req = order(before, manifest, section.format(g.enc([item])))
            candidate = batch.extend(parent, req, manifest)
            op = req['operation_id']
            change = candidate.nodes['change:' + op][1]
            for label, annotation in (
                ('rewritten', [dict(item, text='Unreviewed annotation.', kind='commentary_translation',
                                    source_language='de', target_language='en')]),
                ('omitted', None),
            ):
                with self.subTest(label=label):
                    details = g.parse(change['details'])
                    if annotation is None:
                        del details['editorial_translations']
                    else:
                        details['editorial_translations'] = annotation
                    change['details'] = g.enc(details)
                    # Preserve the reviewed order and consistently rebind the synthetic asset.
                    candidate.nodes['release'][1]['logical_sha256'] = candidate.fingerprint()
                    result = Path(td) / f'{label}.rl'
                    g.store(candidate, result)
                    after = g.open_graph(result)
                    self.assertEqual(details['notes'], req['notes'])
                    with self.assertRaisesRegex(ValueError, 'editorial translation readback drift'):
                        controller.recover_order(after, op, {}, g.reviewed_rows(after))

    def test_explicit_reviewed_translation_reopens_as_commentary(self):
        with tempfile.TemporaryDirectory() as td:
            parent, result = (Path(td) / name for name in ('before.rl', 'after.rl'))
            manifest = predecessor(self, parent)
            before = g.open_graph(parent)
            case = before.nodes[CASE][1]
            item = dict(origin=case['origin'], field='holding', original_sha256=HOLDING,
                        text=public_view.EDITS[HOLDING])
            section = '\n## Editorial translations (German to English)\n\n```json\n{}\n```\n'
            req = order(before, manifest, section.format(g.enc([item])))
            # Changing the selected text requires new aggregate reviews.
            stale = dict(req, notes=req['notes'].replace('EUR 100', 'EUR 200'))
            stale['operation_id'] = batch.delta.digest(stale, 'operation_id')
            with self.assertRaisesRegex(ValueError, 'joint review mismatch'):
                batch.extend(parent, stale, manifest)
            for bad in ([dict(item, field='quote')], [dict(item, original_sha256=g.sha('stale'))],
                        [dict(item, text='https://drive.google.com/private')], [item, item]):
                with self.subTest(bad=bad != [item, item]), self.assertRaises(ValueError):
                    batch.extend(parent, order(before, manifest, section.format(g.enc(bad))), manifest)
            candidate = batch.extend(parent, req, manifest)
            g.save(candidate, result)
            after = g.open_graph(result)
            change = g.parse(after.nodes['change:' + req['operation_id']][1]['details'])
            overlay, = change['editorial_translations']
            self.assertEqual(overlay, dict(item, kind='commentary_translation',
                                          source_language='de', target_language='en'))
            self.assertEqual(controller.recover_order(after, req['operation_id'], {}, g.reviewed_rows(after)), req)
            self.assertEqual(after.nodes[CASE][1], case)
            self.assertEqual(g.recover(result), g.recover(parent))
