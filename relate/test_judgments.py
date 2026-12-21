"""Synthetic offline tests only. No findings, publication authority or real reviews."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import unittest

import graph as g
import revisions
import successor
import test_delta
import test_profile
import test_revisions as fx
import versioning

if importlib.util.find_spec('judgments'):
    import judgments as j

OP = g.sha('test judicial intake')
CHECKS = ('official_text expression_and_date evidence prior_and_lineage dependencies omissions '
          'reasoning rights_and_privacy identity_and_aliases authority_and_history '
          'narrowest_target direction_and_effect').split()


def reports(row):
    row['reviews'] = []
    subject = g.digest({k: v for k, v in row.items() if k != 'reviews'})
    for number in (1, 2):
        previous = g.digest(row['reviews'][0]) if number == 2 else None
        row['reviews'].append(dict(round=number, reviewer=g.sha('test reviewer ' + str(number)),
            outcome='pass', subject_sha256=subject, previous_sha256=previous,
            report_sha256=g.sha(report_bytes(subject, number)), checks=dict.fromkeys(CHECKS, 'pass')))
    return row


def report_bytes(subject, number):
    return f'Offline test report {number} for {subject}.\n'.encode()


def proposal(G, targets=(fx.B,), german=None):
    # test_profile uses public routes for syntax only. Its text is synthetic.
    request = test_delta.judicial() if german is None else test_profile.german(german)
    node = request['instrument']['case_law'][0]
    info = node['decision']
    if german is None:
        info.update(docket='C-9999/27', decision_type='judgment', source_language='en', analysis_language='en')
    info['source_sha256'] = g.sha('test bytes ' + info['ecli'])
    prop = dict(decision=info, text=node['text'], text_sha256=node['text_sha256'], locator=node['locator'],
                authority='The court addressed the stated question only.', links=[])
    doc = info['ecli']
    src = dict(document_key=doc, canonical_ref=doc + '/' + node['id'])
    sources = [dict(prior=None, ecli=doc, published_on=info['decision_date'], official_url=info['official_url'],
                    source_sha256=info['source_sha256'], locator=node['locator'], quote=node['text'],
                    quote_sha256=node['text_sha256'], official_verified=True, public=True,
                    rights_cleared=True, privacy_checked=True)]

    def anchor(ep, role, u):
        return dict(ep, anchor_role=role, quote=u['text'], locator=u['locator'], char_start=0,
                    char_end=len(u['text']), quote_sha256=u['text_sha256'], node_text_sha256=u['text_sha256'])

    for ref in targets:
        u = G.nodes[ref][1]
        dst = dict(document_key=u['doc'], canonical_ref=ref)
        prop['links'].append(dict(source=src, target=dst, relation_family='judicial_to_legislation',
            relation='interprets', scope='inter_document', directionality='directed', assertion_mode='judicial',
            confidence='high', legal_effect='interpretive', review=dict(status='accepted', independent_qa_rounds=2),
            reasoning='Test construction of the reporting rule at ' + ref + ' by ' + doc + '.',
            narrowness='The quoted passage identifies this text and not a smaller component.',
            evidence=[anchor(src, 'judicial_source', node), anchor(dst, 'referenced_target', u)]))
        sources.append(fx.source(G, ref))
    return reports(dict(schema='akn4eu/revision@1', predecessor=G.nodes['release'][1]['logical_sha256'],
        action='judgment', prior=None, proposal=prop, sources=sources, as_of='2027-01-03',
        author=g.sha('test author'), reason='The court considered the reporting provision.', issue_key=doc))


class Intake(unittest.TestCase):
    def test_one_decision_two_instruments_and_no_reingestion(self):
        self.assertIsNotNone(importlib.util.find_spec('judgments'), 'judicial intake missing')
        G = fx.fixture()
        original = deepcopy(G)
        before = versioning.inventory(G)
        row = proposal(G, (fx.B, fx.C))
        self.assertIsNone(j.apply(G, [row], OP, row['predecessor']))
        ref = row['issue_key'] + '/judgment-62027CJ9999'
        self.assertEqual(G.nodes[ref][1]['ecli'], row['issue_key'])
        self.assertEqual(G.nodes['judgment:' + ref][1]['celex'], '62027CJ9999')
        self.assertEqual(successor.registered(G), successor.registered(original))
        self.assertEqual({uid: G.nodes[uid] for uid in original.nodes}, original.nodes)
        self.assertEqual(G.edges[:len(original.edges)], original.edges)
        for uid in G.nodes.keys() - original.nodes.keys():
            kind, p = G.nodes[uid]
            self.assertNotIn(kind, ('LegalExpression', 'LegalAct', 'SourceArtifact', 'PairReview', 'Change', 'Release'))
            if kind == 'Occurrence':
                self.assertEqual((p['shape'], p['overlay']), ('scalar', True))
        nodes, edges = versioning.inventory(G)
        self.assertEqual(nodes - before[0], {('judgment', row['issue_key'])})
        self.assertEqual(len(edges - before[1]), 2)
        self.assertCountEqual([(s, t) for s, t, _ in fx.projections(G)], [(ref, fx.B), (ref, fx.C)])
        for s, t, rev in fx.projections(G):
            a = G.nodes[rev][1]
            self.assertEqual((a['status'], a['kind'], a['src'], a['dst']), ('confirmed', 'interprets', s, t))
            self.assertEqual(j.view(a, s)['relation'], 'interprets')
            self.assertEqual(j.view(a, t)['relation'], 'interpreted_by')
            self.assertEqual(j.view(a, t)['canonical_relation'], 'interprets')
            self.assertEqual(j.history(G, rev)[0]['request'], row)
        g.audit(G)
        j.audit_history(G)
        self.assertEqual(revisions.history(G), [])

    def reject(self, G, rows, gate, op=OP, prev=None):
        before = deepcopy(G)
        with self.assertRaisesRegex(ValueError, gate):
            j.apply(G, rows, op, prev or G.nodes['release'][1]['logical_sha256'])
        self.assertEqual((G.nodes, G.edges), (before.nodes, before.edges))

    def test_exact_row_commitment_and_independent_rounds(self):
        for path, replacement, gate in [
            ('reason', 'A different reason.', 'review binding'),
            ('proposal.decision.holding', 'Changed holding.', 'review binding'),
            ('reviews.0.reviewer', g.sha('test author'), 'independent'),
            ('reviews.1.reviewer', g.sha('test reviewer 1'), 'independent'),
            ('reviews.1.report_sha256', 'not-a-digest', 'report commitment'),
            ('reviews.1.report_sha256', None, 'independent'),
            ('reviews.0.round', True, 'review binding'),
            ('reviews.1.previous_sha256', None, 'review binding'),
            ('reviews.1.checks.narrowest_target', 'pending', 'review binding'),
            ('reviews.1.outcome', 'reject', 'review binding'),
            ('reviews', [], 'two reviews'),
            ('author', 'alice', 'author commitment'),
            ('review_text', 'Injected text.', 'fields'),
            ('reason', 'See https://example.invalid/', 'unsafe'),
        ]:
            with self.subTest(path=path, gate=gate):
                G = fx.fixture()
                row = proposal(G)
                parent = row
                for step in path.split('.')[:-1]:
                    parent = parent[int(step)] if step.isdigit() else parent[step]
                if path == 'reviews.1.report_sha256' and replacement is None:
                    replacement = row['reviews'][0]['report_sha256']
                parent[path.split('.')[-1]] = replacement
                self.reject(G, [row], gate)

    def test_authority_matches_authenticated_records_and_raw_bytes(self):
        G = fx.fixture()
        row = proposal(G)
        self.assertIsNotNone(getattr(j, 'verify_bindings', None), 'missing authentication boundary')
        self.assertEqual(j.subject(row), row['reviews'][0]['subject_sha256'])
        trusted = dict(author=row['author'], reports=[(deepcopy(q), report_bytes(j.subject(row), q['round']))
                       for q in row['reviews']], sources=[(deepcopy(q), ('test bytes ' + row['issue_key'] if n == 0
                       else 'fixture source ' + q['celex']).encode()) for n, q in enumerate(row['sources'])])
        self.assertEqual(j.verify_bindings(row, **trusted), g.digest(row))
        for group in ('reports', 'sources'):
            for i in range(2):
                for attack in ('record', 'bytes', 'missing', 'extra'):
                    with self.subTest(group=group, index=i, attack=attack):
                        bad = deepcopy(trusted)
                        record, raw = bad[group][i]
                        if attack == 'bytes':
                            bad[group][i] = record, raw + b'\n'
                        elif attack == 'record':
                            record['reviewer' if group == 'reports' else 'official_url'] = 'substituted'
                        elif attack == 'missing':
                            bad[group].pop(i)
                        else:
                            bad[group].append(bad[group][i])
                        with self.assertRaisesRegex(ValueError, 'authenticated'):
                            j.verify_bindings(row, **bad)
        with self.assertRaisesRegex(ValueError, 'authenticated'):
            j.verify_bindings(row, **dict(trusted, author=g.sha('other author')))
        # Recompute every editable commitment: the independently held copies still fail.
        row['proposal']['decision']['holding'] = 'A different alleged holding.'
        with self.assertRaisesRegex(ValueError, 'authenticated'):
            j.verify_bindings(reports(row), **trusted)

    def test_predecessor_and_operation_guards(self):
        for patch, gate in [(dict(action='replace'), 'action'), (dict(schema='other'), 'schema'),
                            (dict(prior={}), 'prior'), (dict(predecessor=g.sha('wrong')), 'predecessor'),
                            (dict(issue_key='judgment:other'), 'issue'), (dict(as_of='2027-02-31'), 'date')]:
            with self.subTest(patch=patch):
                G = fx.fixture()
                self.reject(G, [reports(dict(proposal(G), **patch))], gate)
        G = fx.fixture()
        row = proposal(G)
        self.reject(G, [row], 'replay', G.nodes['release'][1]['operation_id'])
        self.reject(G, [row], 'predecessor', prev=g.sha('unknown'))
        G.nodes[fx.C][1]['locator'] = 'Different locator'
        self.reject(G, [row], 'predecessor drift')

    def test_identity_profiles_and_court_bytes(self):
        for change, gate in [(dict(ecli='ECLI:EU:T:2027:9999'), 'ECLI'),
                             (dict(celex='62027CO9999'), 'CELEX'),
                             (dict(official_url='https://example.invalid/'), 'official_url'),
                             (dict(source_language='de'), 'language'), (dict(docket='C-9999/28'), 'docket'),
                             (dict(verified_on='2027-01-02'), 'dates'), (dict(holding=''), 'holding'),
                             (dict(source_sha256=g.sha('changed')), 'court witness')]:
            with self.subTest(change=change):
                G = fx.fixture()
                row = proposal(G)
                info = row['proposal']['decision']
                info.update(change)
                row['issue_key'] = info['ecli']
                self.reject(G, [reports(row)], gate)
        for change in (dict(prior={}), dict(published_on='2027-01-04'), dict(ecli='not an ECLI'),
                       dict(official_verified=1), dict(rights_cleared=False), dict(locator='page 1'),
                       dict(quote='Paraphrase.', quote_sha256=g.sha('Paraphrase.'))):
            with self.subTest(change=change):
                G = fx.fixture()
                row = proposal(G)
                row['sources'][0].update(change)
                self.reject(G, [reports(row)], 'court witness')

    def test_german_and_eu_in_one_unsealed_batch(self):
        G = fx.fixture()
        rows = [proposal(G), proposal(G, german=0), proposal(G, german=1)]
        prev = G.nodes.pop('release')[1]['logical_sha256']
        j.apply(G, rows, OP, prev)
        self.assertNotIn('release', G.nodes)
        self.assertNotIn('change:' + OP, G.nodes)
        self.assertEqual([x['request'] for x in j.history(G)], rows)
        for row in rows[1:]:
            ecli = row['issue_key']
            unit = G.nodes[ecli + '/judgment-' + ecli][1]
            self.assertEqual(unit['celex'], '')
            self.assertEqual(unit['text'], row['proposal']['text'])
        self.reject(G, rows, 'replay', prev=prev)

    def test_dedup_by_trusted_aliases_docket_url_and_manifestation(self):
        for field in ('ecli', 'celex', 'docket', 'url', 'hash', 'local'):
            with self.subTest(field=field):
                G = fx.fixture()
                row = proposal(G, german=0 if field in ('ecli', 'docket', 'local') else None)
                info = row['proposal']['decision']
                if field in ('ecli', 'celex', 'docket'):
                    old = dict(ecli='ECLI:DE:BGH:2024:181124UVIZR10.24.1', celex='', court='Bundesgerichtshof')
                    if field == 'docket':
                        old.update(date='2024-11-18', case_number='VI ZR 10/24', file_number='VI ZR 10/24')
                    else:
                        old[field] = info[field].lower() if field == 'ecli' else info[field]
                    G.put('JudicialDecision', 'legacy', ecli=old['ecli'], celex=old['celex'], details=g.enc(old))
                elif field == 'local':
                    ref = 'celex:32016R0679@oj:eng/case-BGH-VIZR10-24'
                    G.put('LegalUnit', ref, text='Historical text.', text_sha256=g.sha('Historical text.'),
                          origin=G.nodes[fx.B][1]['origin'], type='case_law', ecli='', celex='')
                    G.link(ref, 'ORIGIN', G.nodes[fx.B][1]['origin'])
                else:
                    G.put('SourceManifestation', 'legacy', url=info['official_url'] if field == 'url' else '',
                          sha256=info['source_sha256'] if field == 'hash' else '')
                G.nodes['release'][1]['logical_sha256'] = row['predecessor'] = G.fingerprint()
                self.reject(G, [reports(row)], 'duplicate|already registered')

    def test_same_batch_identity_collision_rolls_back_first_item(self):
        for collision in ('same', 'source', 'report'):
            with self.subTest(collision=collision):
                G = fx.fixture()
                first, second = proposal(G), proposal(G, german=1)
                if collision == 'same':
                    second = deepcopy(first)
                elif collision == 'source':
                    second['proposal']['decision']['source_sha256'] = first['sources'][0]['source_sha256']
                    second['sources'][0]['source_sha256'] = first['sources'][0]['source_sha256']
                    reports(second)
                else:
                    second['reviews'][1]['report_sha256'] = first['reviews'][0]['report_sha256']
                self.reject(G, [first, second], 'duplicate')

    def test_only_active_directed_high_judicial_edges(self):
        for change, gate in [(dict(relation='interpreted_by'), 'judicial family'),
                             (dict(relation='explicitly_references'), 'judicial family'),
                             (dict(relation_family='formal'), 'judicial family'),
                             (dict(scope='intra_expression'), 'scope'),
                             (dict(directionality='symmetric'), 'direction'),
                             (dict(assertion_mode='analytical'), 'mode'),
                             (dict(legal_effect='binding'), 'effect'),
                             (dict(relation='references'), 'effect'),
                             (dict(confidence='medium'), 'unreviewed'),
                             (dict(review=dict(status='pending', independent_qa_rounds=2)), 'unreviewed'),
                             (dict(validity_outcome='valid'), 'fields'),
                             (dict(narrowness=''), 'narrowness'), (dict(reasoning='TODO'), 'reasoning'),
                             (dict(edge_id='my-inverse'), 'fields'), (dict(source={}), 'source endpoint')]:
            with self.subTest(change=change):
                G = fx.fixture()
                row = proposal(G)
                row['proposal']['links'][0].update(change)
                self.reject(G, [reports(row)], gate)
        for kind, inverse in [('references', 'referenced_by'), ('applies', 'applied_by')]:
            G = fx.fixture()
            row = proposal(G)
            row['proposal']['links'][0].update(relation=kind,
                legal_effect='none_asserted' if kind == 'references' else 'interpretive')
            j.apply(G, [reports(row)], OP, row['predecessor'])
            src, dst, uid = fx.projections(G)[0]
            a = G.nodes[uid][1]
            self.assertEqual(j.view(a, dst)['relation'], inverse)
            for other, owner in [(dict(a, status='historical'), src), (a, fx.A)]:
                with self.assertRaisesRegex(ValueError, 'perspective'):
                    j.view(other, owner)

    def test_exact_two_sided_anchors_and_official_target_proof(self):
        for side in (0, 1):
            for change, gate in [(dict(canonical_ref=fx.A), 'anchor endpoint'),
                                 (dict(document_key=fx.OTHER), 'anchor endpoint'),
                                 (dict(anchor_role='source'), 'anchor role'),
                                 (dict(node_text_sha256=g.sha('stale')), 'anchor text'),
                                 (dict(locator='different paragraph'), 'anchor locator'),
                                 (dict(quote_sha256=g.sha('stale')), 'quote hash'),
                                 (dict(char_start=False), 'quote offsets'),
                                 (dict(quote='Paraphrase', quote_sha256=g.sha('Paraphrase'), char_end=10), 'quote offsets')]:
                with self.subTest(side=side, change=change):
                    G = fx.fixture()
                    row = proposal(G)
                    row['proposal']['links'][0]['evidence'][side].update(change)
                    self.reject(G, [reports(row)], gate)
        for change, gate in [(dict(prior={}), 'evidence prior'), (dict(privacy_checked=1), 'unapproved'),
                             (dict(source_sha256='bad'), 'manifestation digest'),
                             (dict(locator='Article 1'), 'unit evidence'),
                             (dict(celex='32024R9999'), 'official identity'),
                             (dict(official_url='https://example.invalid/'), 'official_url'),
                             (dict(published_on='2027-01-03'), 'chronology'),
                             (dict(quote='Report', quote_sha256=g.sha('Report')), 'target witness')]:
            with self.subTest(change=change):
                G = fx.fixture()
                row = proposal(G, german=0)
                row['sources'][1].update(change)
                self.reject(G, [reports(row)], gate)

    def test_existing_narrow_text_only_and_no_hidden_duplicates(self):
        for mode, gate in [('missing', 'endpoint'), ('nontext', 'endpoint'), ('wrong_work', 'endpoint'),
                           ('retired', 'target'), ('derived', 'target'), ('duplicate', 'duplicate'),
                           ('no_claim', 'links'), ('no_evidence', 'anchor count'), ('no_witness', 'witness count'),
                           ('child', 'narrower'), ('citation', 'citation'), ('reason', 'duplicate')]:
            with self.subTest(mode=mode):
                G = fx.fixture()
                if mode in ('retired', 'derived', 'child'):
                    if mode == 'child':
                        child = fx.B + '-subunit-1'
                        G.put('LegalUnit', child, **{**{k: v for k, v in G.nodes[fx.B][1].items() if k != 'uid'},
                              'ref': child, 'local': child.split('/')[1], 'type': 'subunit'})
                        G.link(child, 'ORIGIN', G.nodes[fx.B][1]['origin'])
                        G.link(child, 'PART_OF', fx.B)
                    elif mode == 'retired':
                        G.nodes[fx.B][1]['retired'] = True
                    else:
                        G.nodes[fx.B][1]['text_basis'] = 'derived_corrigendum'
                    G.nodes['release'][1]['logical_sha256'] = G.fingerprint()
                targets = (fx.CITE,) if mode == 'nontext' else (fx.B, fx.C) if mode == 'reason' else (fx.B,)
                row = proposal(G, targets)
                links = row['proposal']['links']
                if mode == 'missing':
                    links[0]['target']['canonical_ref'] += '-missing'
                elif mode == 'wrong_work':
                    links[0]['target']['document_key'] = fx.OTHER
                elif mode in ('duplicate', 'citation'):
                    links.append(deepcopy(links[0]))
                    row['sources'].append(deepcopy(row['sources'][1]))
                    if mode == 'citation':
                        links[1].update(relation='references', legal_effect='none_asserted', reasoning='A citation.')
                elif mode == 'no_claim':
                    links.clear()
                elif mode == 'no_evidence':
                    links[0]['evidence'].pop()
                elif mode == 'no_witness':
                    row['sources'].pop()
                elif mode == 'reason':
                    links[1]['reasoning'] = links[0]['reasoning']
                self.reject(G, [reports(row)], gate)

    def test_no_conflicting_url_hash_or_publication_date(self):
        for field, value in [('source_sha256', g.sha('other source')), ('published_on', '2024-06-02')]:
            G = fx.fixture()
            row = proposal(G, (fx.B, fx.A))
            row['sources'][2][field] = value
            self.reject(G, [reports(row)], 'source binding')
        G = fx.fixture()
        row = proposal(G)
        row['sources'][1]['source_sha256'] = row['sources'][0]['source_sha256']
        self.reject(G, [reports(row)], 'source binding')

    def test_validity_only_on_verified_subject_before_eu_court(self):
        for attack, gate in [('court', 'jurisdiction'), ('outcome', 'validity outcome'),
                             ('subject', 'validity subject'), ('anchor', 'validity subject'),
                             ('quote', 'validity subject'), ('separable', 'validity subject'), ('positive', None)]:
            with self.subTest(attack=attack):
                G = fx.fixture()
                row = proposal(G, german=1 if attack == 'court' else None)
                link = row['proposal']['links'][0]
                a = link['evidence'][0]
                link.update(relation='reviews_validity_of', validity_subject_ref=fx.A if attack == 'subject' else fx.B,
                            validity_outcome='unknown' if attack == 'outcome' else 'valid',
                            validity_subject_evidence_id=g.digest(link['evidence'][1] if attack == 'anchor' else a),
                            validity_subject_quote='Not found' if attack == 'quote' else a['quote'],
                            separable_norm=attack != 'separable')
                if gate:
                    self.reject(G, [reports(row)], gate)
                else:
                    j.apply(G, [reports(row)], OP, row['predecessor'])
                    a = G.nodes[fx.projections(G)[0][2]][1]
                    self.assertEqual(j.view(a, fx.B)['relation'], 'validity_reviewed_by')
                    self.assertEqual(g.parse(a['details'])['validity_outcome'], 'valid')

    def test_graph_reopen_source_recovery_and_reader_after_another_change(self):
        from reader import Reader
        from test_reader import asset_manifest
        G = fx.fixture()
        with tempfile.TemporaryDirectory() as td:
            old, new = (Path(td) / name for name in ('before.rl', 'after.rl'))
            g.store(G, old)
            case = proposal(G, (fx.B, fx.C))
            prev = G.nodes['release'][1]['logical_sha256']
            correction = fx.repair(G)
            del G.nodes['release']
            revisions.apply(G, [correction], OP)
            j.apply(G, [case], OP, prev)
            g.seal(G, OP, prev, {'summary': 'Local test only.'})
            first = j.history(G)
            self.reject(G, [reports(dict(case, predecessor=G.fingerprint()))], 'duplicate', g.sha('second'))
            other = proposal(G, (fx.A,), german=1)
            later = g.sha('second')
            j.apply(G, [other], later, G.fingerprint())
            fx.finish(G, later)
            g.store(G, new)
            g.check_file(new, G)
            reopened = g.open_graph(new)
            j.audit_history(reopened)
            revisions.audit_history(reopened)
            self.assertEqual(g.recover(old), g.recover(new))
            self.assertEqual(j.history(reopened)[:1], first)
            self.assertEqual(len(j.history(reopened)), 2)
            self.assertEqual(g.metrics(reopened)['labels']['SourceArtifact'], 1)
            m = asset_manifest(new)
            for key in ('logical_sha256', 'predecessor', 'operation_id'):
                m[key] = G.nodes['release'][1][key]
            with Reader(new, m) as reader:
                self.assertEqual(j.history(reader), j.history(G))
                self.assertEqual(j.history(reader, fx.C), first)
                self.assertEqual(revisions.history(reader)[0]['request'], correction)
                self.assertEqual(reader.coverage()['pair_reviews'], 0)
                source = j.unit_ref(case)
                self.assertEqual(reader.resolve_unit(source)['text'], case['proposal']['text'])
                self.assertEqual(reader.case_law(source)['by_status']['confirmed']['total'], 2)
                inbound = reader.case_law(fx.B)['by_status']['confirmed']['items'][0]
                self.assertEqual((inbound['perspective'], inbound['kind']), ('inbound', 'interprets'))
                self.assertEqual(j.view(inbound, fx.B)['relation'], 'interpreted_by')
                detail = reader.explain(inbound['uid'])
                self.assertEqual([x['details'] for x in detail['reviews']], case['reviews'])
                self.assertEqual([x['details'] for x in detail['anchors']], case['proposal']['links'][0]['evidence'])
                self.assertEqual(detail['assertion']['details']['authority'], case['proposal']['authority'])
                self.assertEqual(reader.neighbors(source)['items'][0]['perspective'], 'outbound')

    def test_audit_rejects_orphan_event_target_and_evidence_drift(self):
        for field in ('schema', 'report', 'source', 'anchor', 'target', 'projection', 'review'):
            with self.subTest(field=field):
                G = fx.fixture()
                row = proposal(G)
                j.apply(G, [row], OP, row['predecessor'])
                event = j.history(G)[0]
                rev = event['revisions'][0]
                if field == 'schema':
                    G.nodes[event['uid']][1]['schema'] = 'other'
                elif field == 'target':
                    G.nodes[fx.B][1]['locator'] = 'Wrong locator'
                elif field in ('projection', 'review'):
                    rel = 'CANONICAL_RELATION' if field == 'projection' else 'REVIEW'
                    G.edges.append(next(e for e in G.edges if e[1] == rel))
                else:
                    uid = {'report': 'review:' + rev + ':1', 'source': 'manifest:' + event['uid'] + ':0',
                           'anchor': 'anchor:' + rev + ':0'}[field]
                    G.nodes[uid][1]['details'] = '{}'
                with self.assertRaisesRegex(ValueError, 'drift'):
                    j.audit_history(G)

    def test_recital_express_interpretation_and_no_application_to_guidance(self):
        for fixture, change, gate in [('recital', dict(relation='applies'), 'operative target'),
                                      ('recital', {}, 'fields'), ('recital', dict(interpretation_quote='absent'), 'interpretation'),
                                      ('recital', dict(interpretation_quote='Notice'), None),
                                      ('guide', dict(relation='applies'), 'operative target'),
                                      ('guide', dict(relation='references', legal_effect='none_asserted'), None),
                                      ('annex', dict(relation='applies'), None)]:
            with self.subTest(fixture=fixture, change=change):
                doc = 'celex:52024XC09001@oj:eng' if fixture == 'guide' else fx.DOC
                kind, local = {'recital': ('recital', 'recital-R5'), 'guide': ('article_paragraph', 'guidance-point-001'),
                               'annex': ('annex_point', 'annex-Point1')}[fixture]
                data = {'text': 'Test text with a pinpoint.'}
                ref = doc + '/' + local
                units = {ref: dict(i=0, ptr='', doc=doc, local=local, type=kind, text=data['text'], locator='Point 1')}
                G = g.materialize([data], [g.source('text.json', data)], units, {}, [], [], {})
                g.seal(G, g.sha('text'), None, {})
                row = proposal(G, (ref,))
                row['proposal']['links'][0].update(change)
                if gate:
                    self.reject(G, [reports(row)], gate)
                else:
                    j.apply(G, [reports(row)], OP, row['predecessor'])
                    self.assertEqual(fx.projections(G)[0][1], ref)

    def test_retired_assertion_stays_historical_and_prior_date_is_binding(self):
        G, rev = fx.with_edge()
        op = g.sha('test earlier withdrawal')
        revisions.apply(G, [fx.withdrawal(G, rev)], op)
        fx.finish(G, op)
        old = deepcopy(G.nodes[rev])
        row = proposal(G)
        bad = deepcopy(row)
        bad['sources'][1]['published_on'] = '2024-06-02'
        self.reject(G, [reports(bad)], 'source binding')
        j.apply(G, [row], OP, G.fingerprint())
        self.assertEqual(G.nodes[rev], old)
        self.assertEqual(G.nodes[rev][1]['status'], 'historical')
        self.assertNotIn(rev, [x[2] for x in fx.projections(G)])
        revisions.audit_history(G)

    def test_no_cross_authorship_or_malformed_authentication(self):
        G = fx.fixture()
        first, second = proposal(G), proposal(G, german=1)
        second['author'] = g.sha('other test author')
        reports(second)
        first['reviews'][1]['reviewer'] = second['author']
        self.reject(G, [first, second], 'independent')
        for field in ('decision', 'links'):
            row = proposal(G)
            row['proposal'][field] = []
            with self.assertRaises(ValueError):
                j.verify_bindings(reports(row), author=row['author'], reports=[], sources=[])

    def test_general_court_and_literal_mixed_case_german_ecli(self):
        doc, local = 'celex:32020R9998@oj:eng', 'article-Art1-Para1'
        ref = doc + '/' + local
        data = {'text': 'Test historical rule.'}
        units = {ref: dict(i=0, ptr='', doc=doc, local=local, type='article_paragraph',
                           text=data['text'], locator='Article 1')}
        G = g.materialize([data], [g.source('test.json', data)], units, {}, [], [], {})
        g.seal(G, g.sha('test earlier instrument'), None, {})
        de = proposal(G, (ref,), german=2)
        eu = g.parse(g.enc(proposal(G, (ref,))).replace('62027CJ9999', '62027TJ9999')
                     .replace('ECLI:EU:C:', 'ECLI:EU:T:'))
        eu['proposal']['decision'].update(court='T', docket='T-9999/27')
        for row in (eu, de):
            row['sources'][1]['published_on'] = '2020-06-01'
        j.apply(G, [reports(eu), reports(de)], OP, G.fingerprint())
        self.assertIn('ECLI:EU:T:2027:9999/judgment-62027TJ9999', G.nodes)
        self.assertEqual(j.history(G, test_profile.DE[2][3])[0]['request'], de)
        self.assertEqual(j.history(G, test_profile.DE[2][3].upper()), [])
