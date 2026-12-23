"""Offline Reader regressions. Unsigned projections only, never release fixtures."""
from collections import defaultdict
from importlib import import_module
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

import graph as g
import reader
import revisions as rv
from test_admission_mapping import ALT, DOC, unsigned_mapping


SRC, DST, OTHER = (ALT + '/article-Art1-Para' + str(i) for i in (1, 2, 3))


def projection(*, evidence=None):
    docs, units = [], {}
    for i, doc in enumerate((DOC, ALT)):
        data = dict(mapping=doc, nodes=[])
        docs.append(data)
        for n in (1, 2, 3):
            local = ('article-Art1-Para' if i else 'article-1-paragraph-') + str(n)
            text = 'Test paragraph ' + str(n)
            data['nodes'].append(dict(text=text))
            units[doc + '/' + local] = dict(i=i, ptr=f'/nodes/{n-1}', local=local, doc=doc,
                type='article_paragraph', locator=f'Article 1({n})', text=text)
    anchors = [dict(anchor_role='source', canonical_ref=SRC, quote='Test paragraph 1'),
               dict(anchor_role='interpretive_identity_support', canonical_ref=OTHER, quote='Test paragraph 3'),
               dict(anchor_role='interpretive_identity_support', canonical_ref=OTHER, quote='paragraph 3')]
    docs[1]['hints'] = [dict(relation='mentions', reasoning='Test only',
                             evidence=anchors if evidence is None else evidence)]
    decisions = {(1, '/hints/0'): dict(status='hint', why='Unconfirmed', src=SRC, dst=DST)}
    files = [g.source(f'test-{i}.json', data) for i, data in enumerate(docs)]
    graph = g.materialize(docs, files, units, {}, [], [], decisions)
    graph.put('Comparison', 'test-comparison', details=g.enc(list(units)))
    row = unsigned_mapping(graph)
    revision = row['proposal']['assertions'][0]['prior']['uid']
    op = g.digest(['unsigned test', row])
    rv._project_mapping(graph, row, 'revision:' + op + ':0', op, 0, 0)
    return graph, revision


def view(graph, module=reader):
    # Exercise real Cypher on a private in-memory store without a Release or manifest.
    result = object.__new__(module.Reader)
    result._logical, result._provenance = graph.fingerprint(), None
    result._db = db = g.relate.connect(':memory:')
    nodes, edges = defaultdict(list), defaultdict(list)
    for label, fields in graph.nodes.values():
        nodes[label].append(fields)
    for src, kind, dst, props in graph.edges:
        edges[kind].append(dict(src=src, dst=dst, props=props))
    for label, rows in nodes.items():
        db.execute(f'UNWIND $rows AS row CREATE (n:Item:{label}) SET n = row', dict(rows=rows))
    for kind, rows in edges.items():
        db.execute('UNWIND $rows AS row MATCH (n:Item {uid:row.src}) MATCH (t:Item {uid:row.dst}) '
                   f'CREATE (n)-[r:{kind}]->(t) SET r = row.props', dict(rows=rows))
    db.commit()
    return result


class MappingIncident(unittest.TestCase):
    def test_graph_replay_preserves_archived_secondary_anchors(self):
        from provenance import GraphAccess, Replay
        graph, uid = projection()
        record = graph.nodes[uid][1]
        occurrence = graph.nodes[record['origin']][1]
        def replay():
            return Replay(GraphAccess(graph), rv.history(graph)).original(record, occurrence)
        self.assertEqual(len(replay()['anchors']), 3)
        binding = next(e for e in graph.edges if e[:2] == (OTHER, 'MAPPING_EVENT'))
        graph.edges.remove(binding)
        with self.assertRaisesRegex(ValueError, 'outside archived mapping'):
            replay()
        graph.edges.append(binding)
        anchor = f'anchor:{uid}:1'
        graph.edges.remove((anchor, 'ANCHORS_IN', OTHER, {}))
        graph.link(anchor, 'ANCHORS_IN', SRC)
        with self.assertRaisesRegex(ValueError, 'source anchor reference binding'):
            replay()

    def test_endpoint_and_secondary_incidence_once(self):
        graph, revision = projection()
        with view(graph) as client:
            for ref in (SRC, DST, OTHER):
                with self.subTest(ref=ref):
                    self.assertEqual(client.mapping_history(ref)['incident'], [revision])
            for uid in ('expr:' + ALT, revision):
                self.assertEqual(client.mapping_history(uid)['incident'], [])

    def test_future_revision_is_not_a_reviewed_incident(self):
        graph, revision = projection()
        future = graph.put('RelationAssertion', 'later', src=SRC, dst=DST, status='hint')
        anchor = graph.put('EvidenceAnchor', 'later-anchor', revision=future)
        graph.link(future, 'SOURCE', SRC)
        graph.link(future, 'TARGET', DST)
        graph.link(future, 'ANCHOR', anchor)
        graph.link(anchor, 'ANCHORS_IN', OTHER)
        with view(graph) as client:
            for ref in (SRC, DST, OTHER):
                self.assertEqual(client.mapping_history(ref)['incident'], [revision])

    def test_unbound_quote_and_registered_anchor_do_not_create_archived_link(self):
        graph, revision = projection(evidence=[
            dict(anchor_role='source', canonical_ref=DOC + '/article-1-paragraph-1', quote='Test paragraph 1'),
            dict(anchor_role='interpretive_identity_support', canonical_ref=OTHER, quote='absent')])
        with view(graph) as client:
            self.assertEqual(client.mapping_history(OTHER)['incident'], [])
            self.assertEqual(client.mapping_history(SRC)['incident'], [revision])

    def test_reject_drift_without_changing_the_event(self):
        for change in ('SOURCE', 'TARGET', 'ANCHOR', 'ANCHORS_IN', 'duplicate', 'retarget',
                       'wrong-owner', 'support', 'assertion', 'event', 'extra-target', 'expression'):
            graph, revision = projection()
            aid = f'anchor:{revision}:1'
            if change in ('SOURCE', 'TARGET', 'ANCHOR', 'ANCHORS_IN'):
                graph.edges.remove(next(e for e in graph.edges if e[1] == change and
                                        (change in ('SOURCE', 'TARGET') or aid in e)))
            elif change == 'duplicate':
                graph.link(aid, 'ANCHORS_IN', OTHER)
            elif change == 'retarget':
                graph.edges.remove((aid, 'ANCHORS_IN', OTHER, {}))
                graph.link(aid, 'ANCHORS_IN', SRC)
            elif change == 'wrong-owner':
                graph.nodes[aid][1]['revision'] = 'unreviewed'
            elif change == 'support':
                graph.nodes[aid][1]['quote'] = 'paragraph 3'
            elif change == 'assertion':
                graph.nodes[revision][1]['dst'] = OTHER
            elif change == 'extra-target':
                graph.link(aid, 'ANCHORS_IN', DOC + '/article-1-paragraph-1')
            elif change == 'expression':
                graph.edges.remove(next(e for e in graph.edges if e[:2] == ('expr:' + ALT, 'MAPPING_EVENT')))
            else:
                graph.edges.remove(next(e for e in graph.edges if e[:2] == (revision, 'MAPPING_EVENT')))
            ref = {'SOURCE': SRC, 'TARGET': DST}.get(change, OTHER)
            with self.subTest(change=change), view(graph) as client, self.assertRaises(ValueError):
                client.mapping_history(ref)

    def test_explain_keeps_secondary_binding_after_archive(self):
        graph, revision = projection()
        with view(graph) as client:
            explanation = client.explain(revision)
            self.assertTrue(explanation['historical_mapping'])
            self.assertEqual([a['details']['canonical_ref'] for a in explanation['anchors']], [SRC, OTHER, OTHER])


class NISImports(unittest.TestCase):
    def test_isolated_standalone_and_package_verify_both_witnesses(self):
        from test_admission_mapping import commit, nis, UNIT
        import delta
        data = nis()
        node, = data['instrument']['nodes']
        original = node['text']
        corrected = original[:32] + 'by' + original[34:]
        # Pin just this unsigned fixture's strings. No manifest, QA or author.
        pins = dict(NIS_ORIGINAL=g.sha(original), NIS_READING=g.sha(corrected))
        with patch.multiple(delta, **pins):
            records = delta._nis_records(original, '2026-01-01')
            data['instrument']['metadata']['source_attributions']['records'] = records
            node.update(text=corrected, text_sha256=g.sha(corrected))
            commit(data)
            unit = dict(i=0, ptr='/instrument/nodes/0', doc=data['document_key'], local=node['id'],
                        type=node['type'], locator=node['locator'], text=corrected)
            graph = g.materialize([data], [g.source('unsigned.json', data)], {UNIT: unit}, {}, [], [], {},
                                  previous=g.Graph())
        paths = list(dict.fromkeys(str(Path(m.__file__).resolve().parent) for m in (reader, g)))
        clean = [p for p in sys.path if str(Path(p).resolve()) not in paths]
        for packaged in (False, True):
            with self.subTest(packaged=packaged), patch.dict(sys.modules), patch.object(sys, 'path', clean.copy()):
                for name in ('reader', 'delta', 'graph', 'revisions', 'provenance'):
                    sys.modules.pop(name, None)
                if packaged:
                    package = ModuleType('_reader_test')
                    package.__path__ = paths
                    sys.modules[package.__name__] = package
                    module = import_module('_reader_test.reader')
                else:
                    sys.path[:0] = paths
                    module = import_module('reader')
                before = sys.path.copy()
                helper = import_module('_reader_test.delta' if packaged else 'delta')
                with patch.multiple(helper, **pins), view(graph, module) as client:
                    result = client.resolve_unit(UNIT)
                    self.assertEqual(result['oj_text'], original)
                    self.assertEqual(result['text'], corrected)
                    self.assertEqual(result['first_admission']['sources'], records)
                    self.assertEqual(client.resolve_unit(UNIT), result)
                # With the real pins the same synthetic reading must not pass.
                with view(graph, module) as client, self.assertRaisesRegex(ValueError, 'NIS2: original Article'):
                    client.resolve_unit(UNIT)
                self.assertEqual(sys.path, before)
                if packaged:
                    self.assertFalse({'delta', 'graph', 'revisions', 'provenance'} & sys.modules.keys())


if __name__ == '__main__':
    unittest.main()
