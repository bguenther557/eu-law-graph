"""Offline, unsigned mapping projections. No authorization or publication."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import graph as g
import judgments
import revisions as rv
from test_admission_mapping import DOC, ALT, parallel_graph, unsigned_mapping


TARGET = DOC + '/article-1-paragraph-1'
MAPPING_OP = g.sha('test mapping operation')


def admit(G, predecessor, target=TARGET):
    """Materialize an actual incoming open row, including its evidence and support."""
    doc = 'celex:32027R9988@oj:eng'
    src = doc + '/article-1'
    node = G.nodes[target][1]
    anchor = dict(canonical_ref=target, anchor_role='referenced_target', quote=node['text'])
    incoming = dict(source=dict(canonical_ref=src), target=dict(canonical_ref=target),
                    relation='mentions', reasoning='Unsigned test reference.', evidence=[anchor])
    req = dict(schema='akn4eu/change@1', predecessor=predecessor, document_key=doc,
               source_sha256=g.sha('unsigned source'), instrument=dict(nodes=[dict(text='Test')]),
               cross=dict(unresolved=[incoming]))
    op = req['operation_id'] = g.digest(req)
    desc = g.source('change-' + op + '.json', req)
    unit = dict(i=0, ptr='/instrument/nodes/0', doc=doc, local='article-1',
                type='article_paragraph', locator='Article 1', text='Test')
    ptr = '/cross/unresolved/0'
    decision = dict(status='open', why='Unresolved test', src=src, dst=target)
    g.materialize([req], [desc], {src: unit}, {}, [], [], {(0, ptr): decision}, previous=G)
    uid = G.nodes[g.occ(desc, ptr)][1]['revision']
    assert G.nodes[uid][1]['dst'] == target and (uid, 'TARGET', target, {}) in G.edges
    assert ('anchor:' + uid + ':0', 'ANCHORS_IN', target, {}) in G.edges
    return uid, dict(artifact=desc['blob'], operation_id=op, request_sha256=g.digest(req),
                     document_key=doc, source_sha256=req['source_sha256'])


def inventory(G, row):
    row = deepcopy(row)
    row['predecessor'] = G.fingerprint()
    known = {x['prior']['uid']: x for x in row['proposal']['assertions']}
    items = rv.mapping_inventory(G, DOC, ALT)['assertions']
    for item in items:
        uid = item['prior']['uid']
        if uid in known:
            item.update(known[uid])
        else:
            item.update(decision='retain', reason='Unsigned test only', official_locator='Test')
    row['proposal']['assertions'] = items
    row['issue_key'] = rv.issue_key(row)
    return row


def project(G, row):
    key = 'revision:' + MAPPING_OP + ':0'
    rv._project_mapping(G, row, key, MAPPING_OP, 0, len(rv.history(G)))
    return key


def omit(G, key, uid):
    record = G.nodes[key][1]
    event = g.parse(record['details'])
    row = event['request']
    items = row['proposal']['assertions']
    items.remove(next(x for x in items if x['prior']['uid'] == uid))
    row['issue_key'] = rv.issue_key(row)
    record.update(details=g.enc(event), request_sha256=g.digest(row))
    return row


def closure(G):
    (_, pre), = rv._mapping_closure(G, rv.history(G))
    return pre


def record(G, op, prev, rows, members=()):
    # Unsigned Change metadata for a data-only replay. No seal or release.
    data = dict(document_key='batch:' + op, members=list(members), date='2027-01-03',
                revision_order=[r['issue_key'] for r in rows], revisions_sha256=g.digest(rows))
    G.put('Change', 'change:' + op, operation_id=op, predecessor=prev, details=g.enc(data))
    g.reviewed_rows(G)


def overlay(G, op, prev, judicial, index=0, replace=None):
    """Use the real projections, but without fabricating any review or approval."""
    unit = G.nodes[TARGET][1]
    ecli = 'ECLI:TEST:' + op[:8]
    src = ecli + '/judgment-' + ecli if judicial else DOC + '/article-1-paragraph-2'
    anchor = dict(canonical_ref=TARGET, anchor_role='referenced_target', quote=unit['text'],
                  locator=unit['locator'])
    edge = dict(source=dict(canonical_ref=src), target=dict(canonical_ref=TARGET),
                relation='interprets' if judicial else 'references', reasoning='Unsigned test.',
                directionality='directed', relation_family='formal', assertion_mode='test',
                legal_effect='test', scope='inter_document', evidence=[anchor])
    row = dict(schema=rv.SCHEMA, predecessor=prev, proposal=edge, sources=[], author=None,
               reviews=[], reason='Synthetic test only', as_of='2027-01-03', prior=None)
    if judicial:
        info = dict(ecli=ecli, court='Test', holding='Test', official_url='https://example.invalid/',
                    procedural_posture='Test', source_sha256=g.sha(ecli))
        proof = dict(official_url=info['official_url'], source_sha256=info['source_sha256'])
        row.update(action='judgment', issue_key=ecli, proposal=dict(decision=info, text='Test',
                   text_sha256=g.sha('Test'), authority='Test', locator='Test', links=[edge]),
                   sources=[proof, dict(proof, prior=rv.prior(G, TARGET), celex=unit['celex'])])
        judgments._render(G, row, op, index, len(judgments.history(G)))
        uid, = judgments.history(G)[-1]['revisions']
    else:
        old = G.nodes[replace][1] if replace else None
        row.update(action='replace' if old else 'densify', prior=rv.prior(G, replace) if old else None)
        row['issue_key'] = rv.issue_key(row)
        key = f'revision:{op}:{index}'
        result = rv._project(G, row, dict(edge, edge_id='test'), old, key)
        if old:
            G.edges = [e for e in G.edges if e[3].get('revision') != replace]
            rv._retire(G, G, row, old, result, key)
        rv._record(G, row, old, result, key, op, index, len(rv.history(G)))
        uid = result['uid']
    return row, uid


class MappingOrder(unittest.TestCase):
    def test_existing_incoming_member_cannot_disappear(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        for n in range(10):
            doc = dict(test=n)
            g.materialize([doc], [g.source(f'fixture-{n}.json', doc)], {}, {}, [], [], {}, previous=G)
        prev = G.fingerprint()
        uid, member = admit(G, prev)
        self.assertEqual(G.nodes['file:' + member['artifact']][1]['ordinal'], 12)
        op = member.pop('operation_id')
        G.put('Change', 'change:' + op, operation_id=op, predecessor=prev, details=g.enc(member))
        row = inventory(G, row)
        before = deepcopy(G)
        key = project(G, row)
        self.assertIn(uid, closure(G).nodes)
        missing = omit(G, key, uid)
        with self.assertRaisesRegex(ValueError, 'mapping census'):
            rv.mapping_check(before, missing)
        with self.assertRaisesRegex(ValueError, 'mapping census'):
            closure(G)

    def test_member_after_mapping_same_batch_and_successor(self):
        for same in (True, False):
            with self.subTest(same=same):
                G = parallel_graph()
                row = unsigned_mapping(G)
                project(G, row)
                parent = row['predecessor']
                if not same:
                    record(G, MAPPING_OP, parent, [row])
                    parent = G.fingerprint()
                uid, member = admit(G, parent)
                self.assertNotIn(uid, closure(G).nodes)
                record(G, MAPPING_OP if same else g.sha('next'), parent, [row] if same else [], [member])
                G.nodes = dict(reversed(G.nodes.items()))
                G.edges.reverse()
                pre = closure(G)
                self.assertNotIn(uid, pre.nodes)
                self.assertEqual(pre.fingerprint(), row['predecessor'])

    def test_earlier_judgment_and_revision_cannot_disappear(self):
        for judicial in (True, False):
            with self.subTest(judicial=judicial):
                G = parallel_graph()
                row = unsigned_mapping(G)
                op, parent = g.sha('earlier'), G.fingerprint()
                change, uid = overlay(G, op, parent, judicial)
                record(G, op, parent, [change])
                key = project(G, inventory(G, row))
                self.assertIn(uid, closure(G).nodes)
                omit(G, key, uid)
                with self.assertRaisesRegex(ValueError, 'mapping census'):
                    closure(G)

    def test_same_batch_judgment_is_after_mapping_even_if_listed_first(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        project(G, row)
        change, uid = overlay(G, MAPPING_OP, row['predecessor'], True)
        self.assertNotIn(uid, closure(G).nodes)
        record(G, MAPPING_OP, row['predecessor'], [change, row])
        self.assertNotIn(uid, closure(G).nodes)

    def test_judicial_claim_is_replayed_by_its_own_auditor(self):
        from test_judicial_join import staged
        G, _, _ = staged()  # Existing synthetic judgment regression, not the live ledger.
        event, = judgments.history(G)
        uid, = event['revisions']
        row = dict(proposal=dict(assertions=[dict(prior=dict(uid=k)) for k in (uid, 'ordinary')]))
        self.assertEqual(rv._mapping_assertions(G, row), {'ordinary'})
        G.nodes[uid][1]['reasoning'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'judgment overlay drift'):
            rv._mapping_assertions(G, row)

    def test_ledger_member_and_checkpoint_must_match(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        key = project(G, row)
        _, member = admit(G, row['predecessor'])
        member['operation_id'] = g.sha('foreign operation')
        record(G, MAPPING_OP, row['predecessor'], [row], [member])
        with self.assertRaisesRegex(ValueError, 'mapping member binding'):
            closure(G)
        del G.nodes[key][1]['prior_changes']
        with self.assertRaisesRegex(ValueError, 'missing mapping operation prefix'):
            closure(G)

    def test_later_judgment_and_replacement_restore_original_support(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        op, parent = g.sha('earlier'), G.fingerprint()
        first, uid = overlay(G, op, parent, False)
        record(G, op, parent, [first])
        row = inventory(G, row)
        project(G, row)
        record(G, MAPPING_OP, row['predecessor'], [row])
        op, parent = g.sha('later'), G.fingerprint()
        replacement, other = overlay(G, op, parent, False, replace=uid)
        case, judicial = overlay(G, op, parent, True)
        record(G, op, parent, [replacement, case])
        pre = closure(G)
        self.assertNotIn(other, pre.nodes)
        self.assertNotIn(judicial, pre.nodes)
        self.assertEqual(pre.nodes[uid][1]['status'], 'confirmed')
        self.assertEqual(G.nodes[uid][1]['status'], 'historical')
        self.assertEqual(pre.fingerprint(), row['predecessor'])

    def test_forged_prefix_does_not_authenticate_itself(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        op, parent = g.sha('earlier'), G.fingerprint()
        change, uid = overlay(G, op, parent, True)
        record(G, op, parent, [change])
        key = project(G, inventory(G, row))
        omit(G, key, uid)
        G.nodes[key][1]['prior_changes'] = '[]'
        with self.assertRaisesRegex(ValueError, 'mapping predecessor drift'):
            closure(G)

    def test_unbound_member_and_conflicting_operations_fail_closed(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        project(G, row)
        admit(G, g.sha('foreign predecessor'))
        with self.assertRaisesRegex(ValueError, 'mapping pending member'):
            closure(G)
        for op in (g.sha('first'), g.sha('second')):
            G.put('Change', 'change:' + op, operation_id=op, predecessor=row['predecessor'], details='{}')
        with self.assertRaisesRegex(ValueError, 'ambiguous mapping operation'):
            closure(G)

    def test_stray_member_after_committed_mapping_is_not_a_pending_successor(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        project(G, row)
        record(G, MAPPING_OP, row['predecessor'], [row])
        admit(G, g.sha('foreign predecessor'))
        with self.assertRaisesRegex(ValueError, 'mapping pending predecessor'):
            closure(G)

    def test_pending_judgment_requires_its_predecessor_and_operation(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        project(G, row)
        record(G, MAPPING_OP, row['predecessor'], [row])
        overlay(G, g.sha('later'), g.sha('foreign predecessor'), True)
        with self.assertRaisesRegex(ValueError, 'mapping pending predecessor'):
            closure(G)

    def test_mapping_order_survives_native_storage(self):
        G = parallel_graph()
        row = unsigned_mapping(G)
        project(G, row)
        uid, member = admit(G, row['predecessor'])
        record(G, MAPPING_OP, row['predecessor'], [row], [member])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'projection.rl'
            g.store(G, path)
            copy = g.Graph()
            db = g.connect(path)
            try:
                for item in g.rows(db, 'MATCH (n) RETURN labels(n) AS l, properties(n) AS p'):
                    kind, = set(item['l']) - {'Item'}
                    copy.put(kind, **item['p'])
                for edge in g.rows(db, 'MATCH (a)-[r]->(b) RETURN a.uid AS s, b.uid AS t, '
                                   'type(r) AS k, properties(r) AS p'):
                    copy.link(edge['s'], edge['k'], edge['t'], **edge['p'])
            finally:
                db.close()
        self.assertEqual(copy.fingerprint(), G.fingerprint())
        self.assertNotIn(uid, closure(copy).nodes)


if __name__ == '__main__':
    unittest.main()
