"""Offline, synthetic integration tests. Not source evidence or review receipts."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import graph as g
import delta
import batch
import controller
import judgments
from reader import Reader
import release
import revisions
import successor
import test_batch
import test_delta
import test_judgments
import test_profile
from test_reader import asset_manifest
import test_revisions as fx
import versioning


def instrument(G, prev, change):
    pairs = change['cross']['pairs']
    change['predecessor'] = prev
    change['cross']['pairs'] = [dict(deepcopy(pairs[0]), document_pair=sorted((doc, change['document_key'])))
                                for doc in successor.registered(G)]
    return test_delta.project(change)


def staged():
    G = fx.fixture()
    row = test_judgments.proposal(G, german=0)
    prev = G.nodes.pop('release')[1]['logical_sha256']
    judgments.apply(G, [row], test_judgments.OP, prev)
    return G, row, prev


class StagedRegistry(unittest.TestCase):
    def test_judicial_identifiers_and_files_cross_the_member_boundary(self):
        for field in ('docket', 'judgment_file', 'instrument_file', 'same_member_file', 'url', 'control'):
            with self.subTest(field=field):
                G, row, prev = staged()
                member = test_profile.german(0 if field in ('docket', 'url') else 1)
                original = row['proposal']['decision']
                if field in ('docket', 'url'):
                    ecli = original['ecli']
                    member = g.parse(g.enc(member).replace(ecli, ecli[:-1] + '1'))
                info = member['instrument']['case_law'][0]['decision']
                if field == 'docket':
                    info['official_url'] = info['official_url'].replace('&v=1', '&v=2')
                elif field == 'url':
                    # Different decision day and ECLI; only the official URL collides.
                    info['decision_date'] = '2024-11-19'
                    member = g.parse(g.enc(member).replace(':181124U', ':191124U'))
                elif field == 'judgment_file':
                    info['source_sha256'] = original['source_sha256']
                elif field == 'instrument_file':
                    test_profile.source(member, member['official_url'], original['source_sha256'])
                elif field == 'same_member_file':
                    info['source_sha256'] = member['source_sha256']
                request = instrument(G, prev, member)
                before = G.fingerprint()
                if field == 'control':
                    successor.append(G, request, prev)
                    self.assertEqual(len(successor.registered(G)), 3)
                    self.assertEqual(g.metrics(G)['labels']['JudicialDecision'], 2)
                    self.assertEqual(g.metrics(G)['labels']['PairReview'], 2)
                    continue
                with self.assertRaisesRegex(ValueError, 'duplicate|already registered'):
                    successor.append(G, request, prev)
                self.assertEqual(G.fingerprint(), before)


class GraphLifecycle(unittest.TestCase):
    def test_graph_audit_and_seal_enforce_judgment_history(self):
        for field in ('orphan', 'manifest', 'review', 'pointer', 'target', 'multiplicity', 'event'):
            with self.subTest(field=field):
                G, row, prev = staged()
                evt, = judgments.history(G)
                rev, = evt['revisions']
                if field == 'orphan':
                    G.nodes[evt['uid']][1]['schema'] = 'other'
                elif field == 'manifest':
                    G.nodes['manifest:' + evt['uid'] + ':0'][1]['sha256'] = g.sha('unrelated source')
                elif field == 'review':
                    G.nodes['review:' + rev + ':1'][1]['details'] = '{}'
                elif field == 'pointer':
                    G.nodes[G.nodes[rev][1]['origin']][1]['source_occurrence'] = 'unrelated'
                elif field == 'target':
                    G.nodes[fx.B][1]['locator'] = 'A different pinpoint'
                elif field == 'multiplicity':
                    G.edges.append(next(e for e in G.edges if e[1] == 'MANIFESTATION'))
                else:
                    G.nodes[evt['uid']][1]['sequence'] = 1
                with self.assertRaisesRegex(ValueError, 'judgment .*drift'):
                    g.audit(G)
                with self.assertRaisesRegex(ValueError, 'judgment .*drift'):
                    g.seal(G, evt['operation_id'], prev, {})
                self.assertNotIn('change:' + evt['operation_id'], G.nodes)

    def test_recomputed_fingerprint_does_not_hide_altered_judicial_evidence(self):
        G, row, prev = staged()
        g.seal(G, test_judgments.OP, prev, {})
        evt, = judgments.history(G)
        G.nodes['manifest:' + evt['uid'] + ':0'][1]['details'] = '{}'
        G.nodes['release'][1]['logical_sha256'] = G.fingerprint()
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'changed.rl'
            g.store(G, db)
            with self.assertRaisesRegex(ValueError, 'judgment .*drift'):
                g.open_graph(db)

    def test_export_preserves_originals_and_separate_judgment_ledger(self):
        G, row, prev = staged()
        g.seal(G, test_judgments.OP, prev, {})
        with tempfile.TemporaryDirectory() as td:
            db, out = Path(td) / 'staged.rl', Path(td) / 'out'
            g.store(G, db)
            cmd = [sys.executable, '-B', g.__file__, 'export', str(db), str(out)]
            check = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertTrue((out / 'judgment-history.json').is_file())
            self.assertEqual(g.parse((out / 'judgment-history.json').read_bytes()), judgments.history(G))
            self.assertEqual(g.parse((out / 'fixture.json').read_bytes()), g.recover(db)[1][0])


def parent(db):
    G = fx.fixture()
    op = G.nodes.pop('release')[1]['operation_id']
    G.nodes.pop('change:' + op)
    fp = g.seal(G, op, None, dict(version='1.0.0', ontology=versioning.baseline_policy()))
    g.store(G, db)
    return G, dict(version='1.0.0', tag='v1.0.0', logical_sha256=fp, operation_id=op,
                   sha256=g.sha(db.read_bytes()))


def order(G, m, rows, changes):
    run = g.digest(['fixture', m['operation_id']])
    keys = [x['document_key'] for x in changes] + [x['issue_key'] for x in rows]
    issues = dict(zip(keys, range(1, len(keys) + 1)))
    notes = ('# v1.1.0\n\n## TL;DR\n\nTest issues ' + ', '.join('#' + str(i) for i in issues.values())
             + '.\n\n' + batch.DISCLAIMER + '\n')
    return test_batch.seal(dict(schema='akn4eu/batch@1', predecessor=G.fingerprint(), lane='weekly',
        parent_manifest_sha256=g.sha(g.enc(m) + '\n'), run_id=run, document_key='batch:' + run,
        date='2027-01-03', version='1.1.0', revisions=rows, changes=changes, issues=issues, notes=notes,
        source_sha256=g.digest([x['source_sha256'] for x in changes])))


def manifest(db, request, review):
    m = asset_manifest(db)
    del m['extra']
    m.update({key: request[key] for key in ('operation_id', 'source_sha256', 'document_key', 'predecessor',
                                             'run_id', 'version', 'date', 'parent_manifest_sha256')})
    m.update(tag='v' + request['version'], documents=batch.documents(request), reviews=review,
             request_sha256=g.digest(request), logical_sha256=review['logical_sha256'])
    notes = request['notes'].encode()
    m['assets']['changes.md'] = dict(size=len(notes), sha256=g.sha(notes))
    return m


class BatchReadback(unittest.TestCase):
    def test_judgment_only_and_combined_member_reopen(self):
        for combined in (False, True):
            with self.subTest(combined=combined), tempfile.TemporaryDirectory() as td:
                before, after = Path(td) / 'before.rl', Path(td) / 'after.rl'
                G, m = parent(before)
                row = test_judgments.proposal(G, (fx.B, fx.C))
                change = instrument(G, G.fingerprint(), test_profile.german(1))
                req = order(G, m, [row], [change] if combined else [])
                candidate = batch.extend(before, req, m)
                op = req['operation_id']
                parts = Path(td) / 'transport'
                review = controller.prepare(before, req, parts, m)
                self.assertEqual(release.join_request(parts, op), req)
                self.assertEqual(review['logical_sha256'], candidate.fingerprint())
                g.store(candidate, after)
                g.check_file(after, candidate)
                fresh = g.open_graph(after)
                self.assertEqual(fresh.fingerprint(), review['logical_sha256'])
                self.assertEqual(g.sha(before.read_bytes()), m['sha256'])
                self.assertEqual(g.recover(after)[1], g.recover(before)[1] + req['changes'])
                evt, = judgments.history(fresh)
                self.assertEqual((evt['request'], evt['operation_id']), (row, op))
                self.assertEqual(len(successor.registered(fresh)), 3 if combined else 2)
                edition = manifest(after, req, review)
                self.assertEqual(controller.check(after, edition)['operation_id'], op)
                with Reader(after, edition) as client:
                    counts = client.coverage()
                    self.assertEqual(counts['pair_reviews'], 2 if combined else 0)
                    self.assertEqual(counts.get('judicial_decisions'), 2 if combined else 1)
                    self.assertEqual(client.changes_since(req['predecessor'])['items'][0]['details']
                                     ['revisions_sha256'], g.digest(req['revisions']))
                    for key in (evt['uid'], row['issue_key'], evt['unit'], fx.B, fx.C, *evt['revisions']):
                        self.assertEqual(judgments.history(client, key), [evt])
                    self.assertEqual(client.case_law(evt['unit'])['by_status']['confirmed']['total'], 2)
                    for n, target in enumerate((fx.B, fx.C)):
                        hit, = client.case_law(target)['by_status']['confirmed']['items']
                        self.assertEqual((hit['uid'], hit['kind'], hit['perspective']),
                                         (evt['revisions'][n], 'interprets', 'inbound'))
                        detail = client.explain(hit['uid'])
                        self.assertEqual(detail['judgment_event'], evt)
                        self.assertEqual([x['details'] for x in detail['manifestations']],
                                         [row['sources'][0], row['sources'][n+1]])
                        self.assertEqual([x['details'] for x in detail['anchors']],
                                         row['proposal']['links'][n]['evidence'])
                        self.assertEqual([x['details'] for x in detail['reviews']], row['reviews'])
                    if combined:
                        source = change['instrument']['case_law'][0]['canonical_ref']
                        hit, = client.case_law(source)['by_status']['confirmed']['items']
                        self.assertNotIn('judgment_event', client.explain(hit['uid']))

    def test_reader_refuses_misbound_manifestation(self):
        G, row, prev = staged()
        g.seal(G, test_judgments.OP, prev, {})
        evt, = judgments.history(G)
        rev, = evt['revisions']
        G.edges = [(s, k, 'manifest:' + evt['uid'] + ':1', p)
                   if s == 'anchor:' + rev + ':0' and k == 'MANIFESTATION' else (s, k, t, p)
                   for s, k, t, p in G.edges]
        G.nodes['release'][1]['logical_sha256'] = G.fingerprint()
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'mismatch.rl'
            g.store(G, db)
            m = dict(asset_manifest(db), operation_id=evt['operation_id'], predecessor=prev,
                     logical_sha256=G.fingerprint())
            with Reader(db, m) as client, self.assertRaisesRegex(ValueError, 'judgment'):
                client.explain(rev)


class LedgerJoin(unittest.TestCase):
    def test_interleaved_batch_readback(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'before.rl'
            G, m = parent(db)
            rows = [test_judgments.proposal(G), fx.repair(G), test_judgments.proposal(G, german=1)]
            req = order(G,m,rows,[])
            new = batch.extend(db,req,m)
            self.assertEqual(controller.recover_order(new,req['operation_id'],{},g.reviewed_rows(new)),req)

    def test_correction_witness_pins(self):
        for celex,(suffix,h,day) in revisions.REVISION_XHTML.items():
            witness=dict(source_sha256=h,official_url=delta.CELLAR+suffix,published_on=day)
            judgments._bind({},celex,witness)
            for k,v in (('source_sha256','1'*64),('official_url',delta.CELLAR+'other'),('published_on','1999-02-01')):
                with self.assertRaises(ValueError):judgments._bind({},celex,dict(witness,**{k:v}))

    def mixed(self, db):
        G, m = parent(db)
        rows = [test_judgments.proposal(G), fx.repair(G), test_judgments.proposal(G, german=1)]
        req = order(G, m, rows, [])
        op, prev = req['operation_id'], req['predecessor']
        G.nodes.pop('release')
        revisions.apply(G, rows[1:2], op)
        judgments.apply(G, rows[::2], op, prev)
        details = {k: v for k, v in req.items() if k not in ('schema', 'operation_id', 'predecessor',
                                                              'changes', 'revisions')}
        details.update(revision_order=[x['issue_key'] for x in rows], revisions_sha256=g.digest(rows),
                       request_sha256=g.digest(req), revision_scopes=batch.revision_scopes(rows),
                       members=[], documents=[])
        return G, req, details

    def test_change_binds_interleaved_ledgers_before_seal(self):
        with tempfile.TemporaryDirectory() as td:
            G, req, info = self.mixed(Path(td) / 'before.rl')
            prev, op = req['predecessor'], req['operation_id']
            for field in ('order', 'missing', 'digest', 'predecessor', 'operation', 'date'):
                with self.subTest(field=field):
                    details, graph = deepcopy(info), deepcopy(G)
                    if field == 'order':
                        details['revision_order'].reverse()
                        details['revisions_sha256'] = g.digest(req['revisions'][::-1])
                    elif field == 'missing':
                        del details['revision_order']
                    elif field == 'digest':
                        details['revisions_sha256'] = g.digest(req['revisions'][1:])
                    elif field == 'date':
                        details['date'] = '2027-01-02'
                    with self.assertRaisesRegex(ValueError, 'ledger'):
                        g.seal(graph, g.sha('other') if field == 'operation' else op,
                               g.sha('another') if field == 'predecessor' else prev, details)
                    self.assertNotIn('change:' + op, graph.nodes)
            g.seal(G, op, prev, info)
            after = Path(td) / 'after.rl'
            g.store(G, after)
            fresh = g.open_graph(after)
            self.assertEqual(len(revisions.history(fresh)), 1)
            self.assertEqual([x['index'] for x in judgments.history(fresh)], [0, 1])
            fresh.nodes['change:' + op][1]['details'] = g.enc(dict(info, revisions_sha256=g.digest([])))
            fresh.nodes['release'][1]['logical_sha256'] = fresh.fingerprint()
            tampered = Path(td) / 'changed.rl'
            g.store(fresh, tampered)
            with self.assertRaisesRegex(ValueError, 'ledger'):
                g.open_graph(tampered)

    def test_controller_reconstructs_exact_order_from_recovered_member_and_events(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'before.rl'
            G, m = parent(db)
            row = test_judgments.proposal(G)
            change = instrument(G, G.fingerprint(), test_delta.example())
            req = order(G, m, [row], [change])
            op = req['operation_id']
            candidate = batch.extend(db, req, m)
            after = Path(td) / 'candidate.rl'
            g.store(candidate, after)
            fresh = g.open_graph(after)
            actual = {item['operation_id']: item for item in g.recover(after)[1][1:]}
            rows = g.reviewed_rows(fresh)
            self.assertTrue(hasattr(controller, 'recover_order'))
            self.assertEqual(controller.recover_order(fresh, op, actual, rows), req)
            for field in ('member', 'rows', 'report', 'scope', 'document'):
                with self.subTest(field=field):
                    members, ledger, graph = deepcopy((actual, rows, fresh))
                    change_node = graph.nodes['change:' + op][1]
                    info = g.parse(change_node['details'])
                    if field == 'member':
                        members[change['operation_id']]['qa']['author'] = 'another'
                    elif field == 'rows':
                        ledger[op][0]['reason'] = 'Unrelated grounds.'
                    elif field == 'report':
                        info['qa']['aggregate'][1]['report'] = 'Different report.'
                    elif field == 'scope':
                        info['revision_scopes'] = {}
                    else:
                        info['documents'] = []
                    change_node['details'] = g.enc(info)
                    with self.assertRaisesRegex(ValueError, 'batch'):
                        controller.recover_order(graph, op, members, ledger)

    def test_controller_open_also_probes_judicial_support(self):
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'before.rl'
            G, m = parent(db)
            req = order(G, m, [test_judgments.proposal(G)], [])
            candidate = batch.extend(db, req, m)
            review = controller.prepare(db, req, Path(td) / 'parts', m)
            evt, = judgments.history(candidate)
            candidate.nodes['manifest:' + evt['uid'] + ':0'][1]['sha256'] = g.sha('another file')
            review['logical_sha256'] = candidate.nodes['release'][1]['logical_sha256'] = candidate.fingerprint()
            after = Path(td) / 'candidate.rl'
            g.store(candidate, after)
            with self.assertRaisesRegex(ValueError, 'judgment'):
                controller.check(after, manifest(after, req, review))


class EvidenceJoin(unittest.TestCase):
    def test_judicial_selection_cannot_reuse_an_ordinary_report_or_its_author(self):
        for field in ('report', 'reviewer'):
            with self.subTest(field=field):
                G = fx.fixture()
                edit = fx.review(dict(fx.repair(G), author=g.sha('another test editor')))
                row = test_judgments.proposal(G)
                if field == 'report':
                    row['reviews'][1]['report_sha256'] = edit['reviews'][0]['report_sha256']
                else:
                    row['reviews'][1]['reviewer'] = edit['author']
                prev = G.nodes.pop('release')[1]['logical_sha256']
                revisions.apply(G, [edit], test_judgments.OP)
                before = G.fingerprint()
                with self.assertRaisesRegex(ValueError, 'duplicate|independent'):
                    judgments.apply(G, [row], test_judgments.OP, prev)
                self.assertEqual(G.fingerprint(), before)

    def test_law_witness_must_not_reuse_an_embedded_court_file(self):
        G = fx.fixture()
        prev = G.nodes.pop('release')[1]['logical_sha256']
        member = instrument(G, prev, test_delta.judicial())
        details = successor.append(G, member, prev)
        g.seal(G, member['operation_id'], prev, details)
        row = test_judgments.proposal(G, german=1)
        prior = member['instrument']['case_law'][0]['decision']
        bad = deepcopy(row)
        bad['sources'][1]['source_sha256'] = prior['source_sha256']
        with self.assertRaisesRegex(ValueError, 'source binding'):
            judgments.apply(G, [test_judgments.reports(bad)], test_judgments.OP, row['predecessor'])
        judgments.apply(G, [row], test_judgments.OP, row['predecessor'])
        self.assertEqual([x['request'] for x in judgments.history(G)], [row])

    def test_judgment_on_an_earlier_member_uses_its_actual_publication_date(self):
        with tempfile.TemporaryDirectory() as td:
            G = fx.fixture()
            prev = G.nodes.pop('release')[1]['logical_sha256']
            member = instrument(G, prev, test_delta.example())
            details = successor.append(G, member, prev)
            g.seal(G, member['operation_id'], prev, details)
            db = Path(td) / 'member.rl'
            g.store(G, db)
            fresh = g.open_graph(db)
            target = member['instrument']['nodes'][1]['canonical_ref']
            row = test_judgments.proposal(fresh, (target,))
            row['sources'][1].update(published_on=member['instrument']['metadata']['publication_date'],
                                     official_url=member['official_url'], source_sha256=member['source_sha256'])
            bad = deepcopy(row)
            bad['sources'][1]['published_on'] = '2027-01-03'
            with self.assertRaisesRegex(ValueError, 'source binding'):
                judgments.apply(fresh, [test_judgments.reports(bad)], test_judgments.OP, row['predecessor'])
            judgments.apply(fresh, [test_judgments.reports(row)], test_judgments.OP, row['predecessor'])
            self.assertEqual(judgments.history(fresh, target)[0]['request'], row)
