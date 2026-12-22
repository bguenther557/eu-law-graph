"""Adversarial native reopen probes for source-bound explanations (#72–74)."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import graph as g
import public_view
import revisions as r
import successor
from reader import Reader
from test_reader import asset_manifest
import test_delta as member
import test_revisions as f
import test_scoped_support as scoped
import test_successor as successor_fixture


def reopen(G, path):
    root = G.nodes['release'][1]
    root['logical_sha256'] = G.fingerprint()
    g.store(G, path)
    manifest = asset_manifest(path)
    for key in ('operation_id', 'predecessor', 'logical_sha256'):
        manifest[key] = root[key] or None
    return Reader(path, manifest)


def remove(G, source, kind, target):
    G.edges.remove((source, kind, target, {}))


def corrupt_hint(G, uid, field):
    origin = G.nodes[uid][1]['origin']
    run = 'run:' + G.nodes[origin][1]['artifact']
    if field == 'quote':
        anchor = G.nodes[f'anchor:{uid}:1'][1]
        anchor['quote'] = 'SLOT'
        anchor['details'] = g.enc(dict(g.parse(anchor['details']), quote='SLOT', quote_sha256=g.sha('SLOT')))
    elif field == 'decision':
        record = G.nodes['review:' + origin][1]
        record['details'] = g.enc(dict(g.parse(record['details']), status='unreviewed'))
    elif field == 'analysis path':
        clone = 'analysis:separate-synthetic-source'
        G.put('AnalysisRun', clone, **{k: v for k, v in G.nodes[run][1].items() if k != 'uid'})
        remove(G, uid, 'ANALYSIS', run)
        G.link(uid, 'ANALYSIS', clone)
    elif field == 'analysis content':
        G.nodes[run][1]['details'] = g.enc({'validation': 'Different source.'})
    elif field == 'hint projected':
        assertion = G.nodes[uid][1]
        G.link(assertion['src'], 'CANONICAL_RELATION', assertion['dst'], revision=uid,
               kind=assertion['kind'], family=assertion['family'], effect=assertion['effect'])


class Provenance(unittest.TestCase):
    bind = scoped.Support.bind

    def paired(self):
        build = g.materialize

        def with_source_fields(data, desc, units, aliases, tree, comparisons, decisions):
            data[0]['validation'] = {'finding': 'Fixture analysis before editing.'}
            for item in data[0]['canonical_edges']:
                item['evidence'][1]['note'] = 'Fixture anchor note before editing.'
            data[0]['canonical_edges'][0]['source_occurrence_references'] = ['/units/0']
            decisions[0, '/canonical_edges/0']['links'] = [[0, '/units/0']]
            return build(data, [g.source('paired.json', data[0])], units, aliases, tree, comparisons, decisions)

        with patch.object(g, 'materialize', with_source_fields):
            return scoped.Support.paired(self)

    def test_original_reference_rejects_retargeting_all_mirrors(self):
        source = self.paired()
        G = self.G
        a = G.nodes[self.old][1]
        origin = G.nodes[a['origin']][1]
        desc = {'blob': origin['artifact']}
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            with reopen(G, path / 'original.rl') as reader:
                self.assertEqual(reader.explain(self.old)['occurrence']['links'], [[0, '/units/0']])
            g.open_graph(path / 'original.rl')
            for ptrs in (('/units/1',), (), ('/units/0', '/units/0')):
                H = deepcopy(G)
                o = H.nodes[origin['uid']][1]
                remove(H, o['uid'], 'REFERS_TO', g.occ(desc, '/units/0'))
                for ptr in ptrs:
                    H.link(o['uid'], 'REFERS_TO', g.occ(desc, ptr))
                links = [[0, ptr] for ptr in ptrs]
                o['links'] = g.enc(links)
                o['assessment'] = H.nodes[self.old][1]['assessment'] = g.enc(dict(g.parse(o['assessment']), links=links))
                target = path / 'changed.rl'
                with self.subTest(ptrs=ptrs), reopen(H, target) as reader:
                    self.assertEqual(g.recover(target)[1], [source])
                    with self.assertRaisesRegex(ValueError, 'occurrence reference'):
                        reader.explain(self.old)
                    with self.assertRaisesRegex(ValueError, 'occurrence reference'):
                        g.open_graph(target)
                target.unlink()

    def test_retired_reference_cannot_be_added_at_reopen(self):
        self.paired()
        G = self.G
        r.apply(G, self.rows, f.OP)
        f.finish(G)
        origin = G.nodes[self.old][1]['origin']
        G.link(origin, 'REFERS_TO', G.nodes[self.alt][1]['origin'])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'changed.rl'
            with reopen(G, path) as reader:
                with self.assertRaisesRegex(ValueError, 'occurrence reference'):
                    reader.explain(self.old)
            with self.assertRaisesRegex(ValueError, 'occurrence reference'):
                g.open_graph(path)

    def test_scoped_reopen_before_and_after_the_editorial_layer(self):
        source = self.paired()
        base = self.G
        blob = base.nodes[base.nodes[self.old][1]['origin']][1]['artifact']
        file_id = 'file:' + blob
        original_desc = deepcopy(base.nodes[file_id][1])
        previous_bytes = g.raw(original_desc, source)
        projected = deepcopy(base)
        edits = {g.sha('Fixture analysis before editing.'): 'Fixture analysis after editing.',
                 g.sha('Fixture anchor note before editing.'): 'Fixture anchor note after editing.'}
        with patch.object(g, 'locked', return_value=[{'blob': blob}]), patch.object(public_view, 'EDITS', edits):
            public_view.apply(projected)
            # Independent editorial control: no revision or candidate to validate yet.
            p = projected.nodes[self.old][1]
            support = [row for label, row in projected.nodes.values()
                       if label in ('Rationale', 'ReviewDecision', 'EvidenceAnchor') and row.get('revision') == self.old]
            stage = (g.digest(projected.nodes[file_id][1]), g.digest(sorted(support, key=lambda x: x['uid'])),
                     g.digest(public_view.project(source['canonical_edges'][0])))
            self.assertEqual(p['edition_content_sha256'], stage[2])
            with patch.object(r, '_PROJECTED_SUPPORT', stage):
                for order in ('revision first', 'editorial first'):
                    G = deepcopy(base if order == 'revision first' else projected)
                    rows = deepcopy(self.rows)
                    pins = r._ERRATA
                    if order == 'editorial first':
                        previous = g.sha('synthetic editorial baseline')
                        f.finish(G, previous)
                        for row in rows:
                            row['predecessor'] = G.fingerprint()
                            row['prior'] = f.prior(G, row['prior']['uid'])
                            if row['action'] in r.UNIT:
                                row['proposal']['incident'] = r.incident(G, row['prior']['uid'])
                            f.review(row)
                        pins = {row['prior']['uid']: (scoped.pin(row), g.digest(G.nodes[row['prior']['origin']][1]))
                                for row in rows}
                    with patch.multiple(r, _ERRATA=pins, _ERRATA_PREDECESSOR=G.fingerprint()):
                        r.apply(G, rows, f.OP)
                        public_view.apply(G)
                        f.finish(G)
                        for mode in ('control', 'retarget', 'retarget all mirrors', 'duplicate analysis', 'duplicate reference',
                                     'quote', 'decision', 'analysis path', 'analysis content'):
                            H = deepcopy(G)
                            origin = H.nodes[self.old][1]['origin']
                            old_target = g.occ({'blob': blob}, '/units/0')
                            probe = self.old
                            if mode in ('retarget', 'retarget all mirrors'):
                                remove(H, origin, 'REFERS_TO', old_target)
                                H.link(origin, 'REFERS_TO', g.occ({'blob': blob}, '/units/1'))
                                if mode == 'retarget all mirrors':
                                    o = H.nodes[origin][1]
                                    o['links'] = '[[0,"/units/1"]]'
                                    o['assessment'] = g.enc(dict(g.parse(o['assessment']), links=g.parse(o['links'])))
                                    H.nodes[self.old][1]['assessment'] = o['assessment']
                            elif mode == 'duplicate analysis':
                                H.link(self.old, 'ANALYSIS', 'run:' + blob)
                            elif mode == 'duplicate reference':
                                H.link(origin, 'REFERS_TO', old_target)
                            elif mode != 'control':
                                probe = self.hint
                                corrupt_hint(H, probe, mode)
                            with self.subTest(order=order, mode=mode), tempfile.TemporaryDirectory() as td:
                                path = Path(td) / 'edition.rl'
                                with reopen(H, path) as reader:
                                    if mode == 'control':
                                        old = reader.explain(self.old)
                                        hint = reader.explain(self.hint)
                                        self.assertEqual(old['assertion']['status'], 'historical')
                                        self.assertEqual(hint['assertion']['status'], 'hint')
                                        self.assertEqual(old['anchors'][1]['details'],
                                                         public_view.project(source['canonical_edges'][0]['evidence'][1]))
                                        self.assertEqual(hint['anchors'][1]['details'],
                                                         public_view.project(source['canonical_edges'][1]['evidence'][1]))
                                    else:
                                        with self.assertRaisesRegex(ValueError, 'occurrence reference|source anchor|source decision|source analysis'):
                                            reader.explain(probe)
                                if mode == 'control':
                                    g.open_graph(path)
                                    ds, docs = g.recover(path)
                                    public_view.verify(docs[0], ds[0], original_desc, source)
                                    self.assertEqual(g.raw(original_desc, source), previous_bytes)
                                    self.assertEqual(len(f.projections(G)), 1)
                                else:
                                    with self.assertRaisesRegex(ValueError, 'erratum original|occurrence reference|retired support links|source anchor|source decision|source analysis'):
                                        g.open_graph(path)

    def test_retirement_rounds_follow_actual_review_links(self):
        G, rev = f.with_edge()
        op = g.sha('distinct replacement')
        r.apply(G, [f.relation(G, prior_uid=rev, reason='A later reviewed explanation.')], op)
        f.finish(G, op)
        expected = [x['request']['reviews'] for x in r.history(G, rev)]
        with tempfile.TemporaryDirectory() as td, reopen(G, Path(td) / 'history.rl') as reader:
            result = reader.explain(rev)
            self.assertEqual([x['details'] for x in result['reviews']], expected[0] + expected[1])

    def test_member_decisions_are_resolved_by_subject_and_round(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            req = member.linked()
            req['predecessor'] = successor_fixture.Successor().base(path / 'base.rl')
            req = member.review(req)
            clean = successor.extend(path / 'base.rl', req)
            desc = g.source('change-' + req['operation_id'] + '.json', g.parse(g.enc(req)))
            subject = '/cross/edges/0'
            origin = g.occ(desc, subject)
            uid = clean.nodes[origin][1]['revision']
            reports = [(i, p) for i, p in enumerate(req['cross']['reviews']) if p['subject'] == subject]
            base_rid = 'review:' + origin
            rounds = ['review:' + g.occ(desc, f'/cross/reviews/{i}') for i, _ in reports]
            foreign = next(i for i, p in enumerate(req['cross']['reviews']) if p['subject'] != subject)
            foreign = 'review:' + g.occ(desc, f'/cross/reviews/{foreign}')
            for i, field in enumerate(('control', 'swapped anchors', 'missing review', 'borrowed review', 'wrong role')):
                G = deepcopy(clean)
                if field == 'swapped anchors':
                    a, b = [G.nodes[f'anchor:{uid}:{j}'][1] for j in (0, 1)]
                    for key in ('quote', 'role', 'locator', 'details'):
                        a[key], b[key] = b[key], a[key]
                elif field == 'missing review':
                    remove(G, uid, 'REVIEW', rounds[1])
                elif field == 'borrowed review':
                    remove(G, uid, 'REVIEW', rounds[1])
                    G.link(uid, 'REVIEW', foreign)
                elif field == 'wrong role':
                    G.nodes[f'anchor:{uid}:1'][1]['role'] = 'operative_source'
                with self.subTest(field=field), reopen(G, path / f'{i}.rl') as reader:
                    if field == 'control':
                        result = reader.explain(uid)
                        self.assertEqual([x['uid'] for x in result['reviews']], [base_rid, *rounds])
                        self.assertEqual([x['details'] for x in result['reviews'][1:]], [p for _, p in reports])
                        self.assertEqual([x['details'] for x in result['anchors']], req['cross']['edges'][0]['evidence'])
                        self.assertEqual(reader.explain(uid), result)
                    else:
                        with self.assertRaisesRegex(ValueError, 'source anchor|source review inventory'):
                            reader.explain(uid)

    def test_native_reopen_binds_non_assertion_member_review_to_source_round(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)
            req = member.linked()
            req['predecessor'] = successor_fixture.Successor().base(path / 'base.rl')
            req = member.review(req)
            clean = successor.extend(path / 'base.rl', req)
            desc = g.source('change-' + req['operation_id'] + '.json', g.parse(g.enc(req)))
            i, report = next((i, r) for i, r in enumerate(req['cross']['reviews']) if r['subject'] == '/cross/pairs/0')
            origin = g.occ(desc, f'/cross/reviews/{i}')
            rid = 'review:' + origin
            run = 'run:' + desc['blob']
            for mode in ('control', 'decision', 'missing', 'wrong round'):
                G = deepcopy(clean)
                record = G.nodes[rid][1]
                self.assertEqual(record['revision'], '')
                if mode == 'decision':
                    record['details'] = g.enc(dict(report, decision='unrelated synthetic decision'))
                elif mode == 'missing':
                    remove(G, run, 'DECISION', rid)
                    remove(G, rid, 'ORIGIN', origin)
                    del G.nodes[rid]
                elif mode == 'wrong round':
                    record['details'] = g.enc(dict(report, round=2))
                with self.subTest(mode=mode), reopen(G, path / (mode + '.rl')):
                    self.assertEqual(g.recover(path / (mode + '.rl'))[1][-1], req)
                    if mode == 'control':
                        row = g.open_graph(path / (mode + '.rl')).nodes[rid][1]
                        self.assertEqual(g.parse(row['details']), report)
                    else:
                        with self.assertRaisesRegex(ValueError, 'provenance node: ReviewDecision|source decision'):
                            g.open_graph(path / (mode + '.rl'))

    def test_retire_then_correct_does_not_move_the_historical_anchor(self):
        G = f.fixture()
        first = f.repair(G, f.A, 'three', 'four')
        r.apply(G, [first], f.OP)
        f.finish(G)
        op = g.sha('assertion after first correction')
        r.apply(G, [f.relation(G)], op)
        f.finish(G, op)
        uid = f.projections(G)[0][2]
        historic = G.nodes[f.A][1]['text_revision']
        retire = g.sha('retired separately')
        r.apply(G, [f.withdrawal(G, uid)], retire)
        f.finish(G, retire)
        later = g.sha('correct after retirement')
        row = f.repair(G, f.A, 'four', 'five', incident=r.incident(G, f.A))
        r.apply(G, [row], later)
        f.finish(G, later)
        for i, target in enumerate((historic, G.nodes[f.A][1]['text_revision'])):
            H = deepcopy(G)
            anchor = f'anchor:{uid}:0'
            remove(H, anchor, 'DERIVED_FROM', historic)
            H.link(anchor, 'DERIVED_FROM', target)
            with self.subTest(target=target), tempfile.TemporaryDirectory() as td:
                path = Path(td) / f'{i}.rl'
                with reopen(H, path) as reader:
                    if target == historic:
                        self.assertEqual(reader.explain(uid)['anchors'][0]['quote'], 'Apply Article 2 in four cases.')
                        g.open_graph(path)
                    else:
                        with self.assertRaisesRegex(ValueError, 'historical binding'):
                            reader.explain(uid)
                        with self.assertRaisesRegex(ValueError, 'historical binding'):
                            g.open_graph(path)

    def test_retained_hint_uses_its_own_source_not_the_sibling(self):
        source = self.paired()
        before = deepcopy(self.G)
        r.apply(self.G, self.rows, f.OP)
        f.finish(self.G)
        for stage, clean in enumerate((before, self.G)):
            quote = source['canonical_edges'][1]['evidence'][1]['quote']
            for field in ('control', 'quote', 'decision', 'analysis path', 'analysis content', 'hint projected'):
                G = deepcopy(clean)
                corrupt_hint(G, self.hint, field)
                with self.subTest(stage=stage, field=field), tempfile.TemporaryDirectory() as td:
                    path = Path(td) / 'pair.rl'
                    with reopen(G, path) as reader:
                        if field == 'control':
                            result = reader.explain(self.hint)
                            self.assertEqual(result['assertion']['status'], 'hint')
                            self.assertEqual(result['anchors'][1]['quote'], quote)
                            self.assertEqual([x['details']['status'] for x in result['reviews']], ['accepted'])
                            self.assertEqual(g.recover(path)[1], [source])
                        else:
                            with self.assertRaisesRegex(ValueError, 'source anchor|source decision|source analysis|canonical projections'):
                                reader.explain(self.hint)
                    if stage and field != 'control':
                        with self.assertRaisesRegex(ValueError, 'source anchor|source decision|source analysis|projection multiset'):
                            g.open_graph(path)
