"""Synthetic protocol fixtures, not legal determinations or release approvals."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
import unittest

import graph as g

if importlib.util.find_spec('revisions'):
    import revisions as r

DOC = 'celex:32024R9998@oj:eng'
OTHER = 'celex:32024L9999@oj:eng'
CITE = DOC + '/preamble-citation-2'
A = DOC + '/article-Art1-Para1'
B = DOC + '/article-Art2-Para1'
C = OTHER + '/article-Art1-Para1'
OP = g.sha('test operation')
CHECKS = ('official_text expression_and_date evidence prior_and_lineage '
          'dependencies omissions reasoning rights_and_privacy').split()


def fixture(role=None, target=None):
    body = {CITE: ('preamble_citation', 'Preamble citation 2', 'Having regard to Article 3,'),
            A: ('article_paragraph', 'Article 1', 'Apply Article 2 in three cases.'),
            B: ('article_paragraph', 'Article 2', 'Report changes.'),
            C: ('article_paragraph', 'Article 1', 'Conditions for making reports.')}
    data = {'units': [{'text': x[2]} for x in body.values()]}
    if role:
        data['units'][0].update(akn4eu_citation_role=role,
                                akn4eu_target_uri='http://data.europa.eu/eli/dir/2024/' + target + '/oj')
    desc = g.source('fixture.json', data)
    units = {ref: dict(i=0, ptr=f'/units/{n}', doc=ref.split('/')[0],
                       local=ref.split('/')[1], type=typ, text=text, locator=loc)
             for n, (ref, (typ, loc, text)) in enumerate(body.items())}
    G = g.materialize([data], [desc], units, {}, [], [], {})
    g.seal(G, g.sha('baseline'), None, {})
    return G


def prior(G, uid):
    p = G.nodes[uid][1]
    return dict(uid=uid, origin=p['origin'], row_sha256=g.digest(p),
                content_sha256=p.get('content_sha256') or p['text_sha256'])


def source(G, ref, quote=None, notice=False):
    p = G.nodes[ref][1]
    code = p['celex'] + ('R(01)' if notice else '')
    quote = quote or p['text']
    return dict(prior=prior(G, ref), celex=code, published_on='2025-03-01' if notice else '2024-06-01',
                official_url='https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:' + code,
                source_sha256=g.sha('fixture source ' + code), locator=p['locator'],
                quote=quote, quote_sha256=g.sha(quote), official_verified=True,
                public=True, rights_cleared=True, privacy_checked=True)


def review(row):
    row['issue_key'] = 'revision:' + g.digest([row['action'], row['prior'], row['proposal']])
    row['reviews'] = []
    target = g.digest({k: v for k, v in row.items() if k != 'reviews'})
    for i in (1, 2):
        reports = row['reviews']
        reports.append(dict(round=i, reviewer=g.sha('test reviewer ' + str(i)), outcome='pass',
                            subject_sha256=target, previous_sha256=g.digest(reports[-1]) if reports else None,
                            report_sha256=g.digest(['test report', i, target]), checks=dict.fromkeys(CHECKS, 'pass')))
    return row


def request(G, action, uid, proposal, sources):
    return review(dict(schema='akn4eu/revision@1', predecessor=G.nodes['release'][1]['logical_sha256'],
                       action=action, prior=prior(G, uid) if uid else None, proposal=proposal, sources=sources,
                       as_of='2025-06-01', author=g.sha('test author'),
                       reason='The published passage controls the scope of the reporting requirement.'))


def repair(G, ref=CITE, old='Article 3', new='Article 4', notice=False, incident=None):
    text = G.nodes[ref][1]['text']
    proposal = dict(start=text.index(old), before=old, after=new, incident=incident or [],
                    application='This record concerns the text, not the date of application of the duty.')
    if notice:
        return request(G, 'corrigendum', ref, proposal,
                       [source(G, ref, old), source(G, ref, f'For “{old}” read “{new}”.', True)])
    return request(G, 'source_correction', ref, proposal, [source(G, ref, text.replace(old, new))])


def finish(G, op=OP):
    prev = G.nodes.pop('release')[1]['logical_sha256']
    return g.seal(G, op, prev, {'summary': 'Local unit test only.'})


def relation(G, src=A, dst=B, prior_uid=None, reason='The text directly points to the reporting rule.',
             current=None):
    current = current or {}
    def endpoint(ref):
        return {'canonical_ref': ref, 'document_key': G.nodes[ref][1]['doc']}
    def anchor(ref, role):
        unit = G.nodes[ref][1]
        text = current.get(ref, unit['text'])
        return dict(endpoint(ref), anchor_role=role, quote=text, locator=unit['locator'],
                    char_start=0, char_end=len(text), quote_sha256=g.sha(text), node_text_sha256=g.sha(text))
    cross = endpoint(src)['document_key'] != endpoint(dst)['document_key']
    source_role, target_role = ('operative_source', 'referenced_target') if cross else ('source', 'target')
    edge = dict(source=endpoint(src), target=endpoint(dst), relation='references',
                relation_family='provision_to_provision', scope='intra_expression', confidence='high',
                directionality='directed', assertion_mode='explicit_normative', legal_effect='binding',
                reasoning=reason, review={'status': 'accepted', 'independent_qa_rounds': 2},
                evidence=[anchor(src, source_role), anchor(dst, target_role)])
    if cross:
        edge.update(relation_family='formal', scope='inter_document', relation='explicitly_references',
                    qualifiers=dict(conditions=[], exceptions=[], residual_requirements=[]))
    return request(G, 'replace' if prior_uid else 'densify', prior_uid, edge,
                   [source(G, src), source(G, dst)])


PDF = 'commission-guidance:C2025-9998-FINAL@final:eng'
PDF2 = 'commission-guidance:C2024-9997-FINAL@final:eng'
PDF_URL = 'https://ec.europa.eu/newsroom/dae/redirection/document/999998'
P1, P2, STATUS, ANNEX = (PDF + '/' + x for x in ('guidance-point-001', 'guidance-point-002',
                                                 'guidance-unnumbered-003', 'annex-I-Point1'))
Q1, Q2 = PDF2 + '/guidance-point-001', PDF2 + '/guidance-point-002'
FILES = {PDF: (PDF_URL, g.sha('admitted file'), '2025-12-05'),
         PDF2: (PDF_URL.replace('999998', '999997'), g.sha('second file'), '2024-09-09')}


def pdf_fixture(admitted=True):
    """Invented final Commission PDFs, which have no CELEX number, and two acts."""
    texts = {P1: 'Systems may adapt after deployment.', P2: 'Adaptation is optional for every system.',
             STATUS: 'These guidelines are not binding.', ANNEX: 'Example of a system that adapts.',
             Q1: 'Reports follow the directive.', Q2: 'The second guidelines are not binding.',
             A: 'Apply Article 2 in three cases.', C: 'Conditions for making reports.'}
    data = {'units': [{'text': t} for t in texts.values()]}
    units = {ref: dict(i=0, ptr=f'/units/{n}', doc=ref.split('/')[0], local=ref.split('/')[1], text=text,
                       type='annex_point' if ref == ANNEX else 'article_paragraph', locator=f'Place {n + 1}')
             for n, (ref, text) in enumerate(texts.items())}
    G = g.materialize([data], [g.source('fixture.json', data)], units, {}, [], [], {})
    for doc, (url, digest, _) in FILES.items() if admitted else ():
        G.put('SourceManifestation', 'meta:' + doc, origin=G.nodes[doc + '/guidance-point-001'][1]['origin'],
              details='{}', url=url, sha256=digest)
        G.link('expr:' + doc, 'MANIFESTATION', 'meta:' + doc)
    g.seal(G, g.sha('baseline'), None, {})
    return G


def pdf_sources(G, row, refs, **change):
    """Official evidence for REFS. CHANGE falsifies the evidence of the PDFs."""
    row['sources'] = [source(G, ref) for ref in refs]
    for ref, proof in zip(refs, row['sources']):
        if ref.split('/')[0] in FILES:
            url, digest, day = FILES[ref.split('/')[0]]
            proof.update(dict(official_url=url, source_sha256=digest, published_on=day), **change)
    row['as_of'] = '2026-01-01'
    return review(row)


def pdf_row(G, action='densify', uid=None, reason='Point 2 limits what the word may in point 1 permits.', **change):
    row = relation(G, P2, P1, uid, reason)
    edge = dict(row['proposal'], relation='qualifies', assertion_mode='analytical', legal_effect='none_asserted')
    row.update(action=action, proposal=None if action == 'withdraw' else edge)
    return pdf_sources(G, row, (P2, P1), **change)


def guidance_row(G, src, dst, status=None, kind='explicitly_references', binding=False, **change):
    """A citation between a PDF and another work. STATUS is the unit that states the non-binding character."""
    row = relation(G, src, dst, reason=f'The passage in {src} names the document of {dst} directly.')
    edge, refs = row['proposal'], (src, dst)
    edge['relation'] = kind
    if not binding:
        edge['legal_effect'] = 'interpretive'
    if status:
        edge['assertion_mode'] = 'formal_metadata'
        edge['evidence'][0]['anchor_role'] = 'guidance_source'
        unit, text = G.nodes[status][1], G.nodes[status][1]['text']
        edge['evidence'].append(dict(document_key=unit['doc'], canonical_ref=status, anchor_role='source_status',
                                     quote=text, locator=unit['locator'], char_start=0, char_end=len(text),
                                     quote_sha256=g.sha(text), node_text_sha256=g.sha(text)))
        refs += status,
    return pdf_sources(G, row, refs, **change)


def withdrawal(G, uid):
    p = G.nodes[uid][1]
    return request(G, 'withdraw', uid, None, [source(G, p['src']), source(G, p['dst'])])


def projections(G):
    return [(s, t, p['revision']) for s, k, t, p in G.edges if k == 'CANONICAL_RELATION']


def with_edge():
    G = fixture()
    r.apply(G, [relation(G)], OP)
    finish(G)
    return G, projections(G)[0][2]


class Revision(unittest.TestCase):
    def test_original_transcription_and_official_corrigendum(self):
        self.assertIsNotNone(importlib.util.find_spec('revisions'), 'revision adapter missing')
        G = fixture()
        original = deepcopy(G.nodes)
        rows = [repair(G), repair(G, A, 'three', 'four', True)]
        self.assertEqual(r.prior(G, A), prior(G, A))
        self.assertIsNone(r.apply(G, rows, OP))
        self.assertEqual(G.nodes['release'], original['release'])
        self.assertEqual(G.nodes[B], original[B])
        self.assertEqual(G.nodes[CITE][1]['oj_text'], 'Having regard to Article 4,')
        self.assertEqual(G.nodes[CITE][1]['text_basis'], 'original_oj')
        self.assertEqual(G.nodes[A][1]['oj_text'], original[A][1]['text'])
        self.assertEqual(G.nodes[A][1]['text_basis'], 'derived_corrigendum')
        self.assertEqual(G.nodes[A][1]['text'], 'Apply Article 2 in four cases.')
        for uid, (label, p) in original.items():
            if label == 'Occurrence':
                self.assertEqual(G.nodes[uid][1], p)
        self.assertEqual([x['request'] for x in r.history(G)], rows)
        self.assertEqual(r.history(G, CITE)[0]['previous']['text'], 'Having regard to Article 3,')
        self.assertEqual(r.history(G, A)[0]['operation_id'], OP)
        g.audit(G)

    def test_traceable_replacement_and_withdrawal(self):
        G, first = with_edge()
        original = deepcopy(G.nodes[first][1])
        a = relation(G, prior_uid=first, reason='Article 2 supplies the reporting rule for the listed cases.')
        b = relation(G, B, C, reason='The second instrument supplies the reporting conditions.')
        op = g.sha('second')
        self.assertIsNone(r.apply(G, [a, b], op))
        self.assertEqual(len(projections(G)), 2)
        self.assertEqual(G.nodes[first][1]['status'], 'historical')
        self.assertEqual(G.nodes[first][1]['reasoning'], original['reasoning'])
        second = next(uid for s, t, uid in projections(G) if s == A)
        cross = next(uid for s, t, uid in projections(G) if s == B)
        self.assertEqual(G.nodes[first][1]['superseded_by'], second)
        self.assertEqual(G.nodes[second][1]['replaces'], first)
        self.assertEqual(G.nodes[second][1]['identity'], original['identity'])
        self.assertEqual(r.history(G, first)[-1]['previous'], original)
        self.assertEqual(len([s for s, k, t, p in G.edges if s == second and k == 'REVIEW']), 2)
        self.assertEqual(len([s for s, k, t, p in G.edges if s == second and k == 'ANCHOR']), 2)
        finish(G, op)
        r.apply(G, [withdrawal(G, second)], g.sha('third'))
        self.assertEqual(projections(G), [(B, C, cross)])
        self.assertEqual(G.nodes[second][1]['status'], 'historical')
        self.assertEqual(r.history(G, second)[-1]['request']['action'], 'withdraw')
        g.audit(G)

    def test_no_stale_projection_even_if_old_quote_still_present(self):
        G, rev = with_edge()
        self.assertEqual(r.incident(G, A), [prior(G, rev)])
        patch = repair(G, A, 'three', 'four', True, incident=r.incident(G, A))
        with self.assertRaisesRegex(ValueError, 'incident confirmed'):
            r.apply(G, [patch], g.sha('next'))
        replacement = relation(G, prior_uid=rev, current={A: 'Apply Article 2 in four cases.'})
        r.apply(G, [replacement, patch], g.sha('next'))
        self.assertEqual(len(projections(G)), 1)
        self.assertNotEqual(projections(G)[0][2], rev)
        self.assertEqual(G.nodes[rev][1]['status'], 'historical')
        g.audit(G)

    def test_real_store_readonly_reopen_recovery_and_export(self):
        G, uid = with_edge()
        op = g.sha('test retired')
        r.apply(G, [withdrawal(G, uid), repair(G)], op)
        fp = finish(G, op)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = root / 'test.rl'
            g.store(G, db)
            g.check_file(db, G)
            fresh = g.open_graph(db)
            self.assertEqual(fresh.fingerprint(), fp)
            self.assertEqual(r.history(fresh), r.history(G))
            desc, docs = g.recover(db)
            self.assertEqual(len(desc), 1)
            self.assertEqual(docs[0]['units'][0]['text'], 'Having regard to Article 3,')
            g.export(db, root / 'out')
            self.assertEqual(g.parse((root / 'out' / 'fixture.json').read_bytes()), docs[0])
            self.assertEqual(g.parse((root / 'out' / 'assertions.jsonl').read_bytes())['status'], 'historical')

    def reject(self, G, rows, reason=None, op=OP):
        fp = G.fingerprint()
        guard = self.assertRaisesRegex(ValueError, reason) if reason else self.assertRaises(ValueError)
        with guard:
            r.apply(G, rows, op)
        self.assertEqual(G.fingerprint(), fp, 'partial write on failure')

    def test_strict_witness_review_and_qualified_preconditions(self):
        for path, value, fix in [
                (('action',), 'lint', True), (('extra',), True, True),
                (('predecessor',), g.sha('other'), True), (('issue_key',), 'arbitrary', False),
                (('prior', 'origin'), 'legacy-edge-id', True), (('prior', 'uid'), B, True),
                (('prior', 'row_sha256'), g.sha('stale'), True),
                (('prior', 'content_sha256'), g.sha('stale'), True),
                (('proposal', 'start'), False, True), (('proposal', 'before'), 'fiction', True),
                (('proposal', 'after'), 'unverified', True), (('proposal', 'incident'), [{}], True),
                (('sources', 0, 'official_url'), 'https://example.org/act', True),
                (('sources', 0, 'celex'), '32024R9998R(01)', True),
                (('sources', 0, 'locator'), 'Other article', True), (('sources', 0, 'public'), 1, True),
                (('sources', 0, 'quote_sha256'), g.sha('other'), True),
                (('sources', 0, 'published_on'), '2026-01-01', True),
                (('sources', 0, 'official_verified'), False, True),
                (('sources', 0, 'source_sha256'), 'bad', True),
                (('reason',), 'from analyst@example.org', True), (('reason',), '1' + 'x'*32, True),
                (('reason',), 'A report at %2Fhome%2Fuser%2Freport', True),
                (('reason',), 'Changed after review.', False), (('reviews',), [], False),
                (('reviews', 0, 'round'), True, False),
                (('reviews', 1, 'previous_sha256'), g.sha('wrong'), False),
                (('reviews', 1, 'reviewer'), g.sha('test reviewer 1'), False),
                (('reviews', 1, 'reviewer'), g.sha('test author'), False),
                (('reviews', 1, 'outcome'), 'hold', False),
                (('reviews', 1, 'checks', 'evidence'), 'fail', False)]:
            with self.subTest(path=path):
                G = fixture()
                row = repair(G)
                parent = row
                for k in path[:-1]:
                    parent = parent[k]
                parent[path[-1]] = value
                self.reject(G, [review(row) if fix else row])

    def test_corrigendum_not_a_transcription_repair(self):
        G = fixture()
        for key, value in [('published_on', '2024-01-01'), ('celex', '32024R9998'),
                           ('official_url', 'https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32024R9998R(01)'),
                           ('quote', 'For “three” read “six”.')]:
            row = repair(G, A, 'three', 'four', True)
            row['sources'][1][key] = value
            row['sources'][1]['quote_sha256'] = g.sha(row['sources'][1]['quote'])
            self.reject(G, [review(row)])
        row = repair(G, A, 'three', 'four', True)
        row['action'] = 'source_correction'
        self.reject(G, [review(row)])
        row['action'] = 'corrigendum'
        r.apply(G, [review(row)], OP)
        finish(G)
        self.reject(G, [repair(G, A, 'four', 'five')], 'original OJ', g.sha('next'))

    def test_relations_must_pass_fresh_dual_evidence_and_family_gates(self):
        for path, value in [(('confidence',), 'medium'), (('directionality',), 'symmetric'),
                            (('relation',), 'part_of'), (('relation',), 'interpreted_by'),
                            (('relation_family',), 'analytical'), (('legal_effect',), 'interpretive'),
                            (('review', 'independent_qa_rounds'), 1), (('reasoning',), 'TODO'),
                            (('evidence', 0, 'quote_sha256'), g.sha('other')),
                            (('evidence', 1, 'char_start'), False), (('evidence', 1, 'char_end'), 1),
                            (('evidence', 1, 'anchor_role'), 'source'), (('evidence', 0, 'canonical_ref'), B),
                            (('target', 'document_key'), OTHER), (('evidence',), []), (('source', 'extra'), 'x')]:
            with self.subTest(path=path):
                G = fixture()
                row = relation(G)
                obj = row['proposal']
                for part in path[:-1]:
                    obj = obj[part]
                obj[path[-1]] = value
                self.reject(G, [repair(G), review(row)])
        G = fixture()
        row = relation(G, B, C)
        row['proposal']['relation'] = 'references'
        self.reject(G, [review(row)])

    def test_duplicate_replay_wrong_revision_and_rollback(self):
        G, uid = with_edge()
        op = g.sha('next')
        row = relation(G, reason='Additional information on this same assertion.')
        self.reject(G, [row], 'duplicate semantic', op)
        self.reject(G, [withdrawal(G, uid), row], 'existing prior', op)
        self.reject(G, [withdrawal(G, uid), withdrawal(G, uid)], 'duplicate', op)
        self.reject(G, [relation(G, prior_uid=uid)], 'unchanged', op)
        self.reject(G, [withdrawal(G, uid)], 'replay', OP)
        stale = withdrawal(G, uid)
        r.apply(G, [withdrawal(G, uid)], op)
        finish(G, op)
        self.reject(G, [stale], 'predecessor', g.sha('third'))
        self.reject(G, [withdrawal(G, uid)], 'not current', g.sha('third'))

    def test_overlapping_copies_are_edited_together(self):
        G = fixture()
        child = A + '-subunit-1'
        old = G.nodes[A][1]
        text = 'in three cases.'
        G.put('LegalUnit', child, **{**{k:v for k,v in old.items() if k != 'uid'}, 'ref': child,
                                     'type': 'point', 'local': 'subunit-1', 'text': text, 'text_sha256': g.sha(text)})
        G.link(child, 'ORIGIN', old['origin'])
        G.link(child, 'PART_OF', A, origin=old['origin'])
        finish(G)
        op = g.sha('paired')
        patch = repair(G, A, 'three', 'four', True)
        self.reject(G, [patch], 'overlap', op)
        self.reject(G, [patch, repair(G, child, 'three', 'five', True)], 'overlap', op)
        r.apply(G, [patch, repair(G, child, 'three', 'four', True)], op)
        self.assertIn(G.nodes[child][1]['text'], G.nodes[A][1]['text'])

    def test_review_ledger_and_cross_view(self):
        G = fixture()
        r.apply(G, [relation(G, B, C)], OP)
        finish(G)
        uid = projections(G)[0][2]
        source_view = dict(edges=[], delta_count=0, dispositions={})
        view = r.augment_view(G, source_view)
        self.assertEqual(view['edges'][0]['revision'], uid)
        self.assertEqual(view['dispositions'], {'confirmed': 1})
        self.assertEqual(view['delta_count'], 1)
        self.assertEqual(source_view['edges'], [])
        r.apply(G, [withdrawal(G, uid)], g.sha('second'))
        self.assertEqual(r.augment_view(G, source_view)['dispositions'], {'historical': 1})
        r.audit_history(G)
        G.edges.remove(next(x for x in G.edges if x[1] == 'REVIEW' and x[0] == uid))
        with self.assertRaises(ValueError):
            r.audit_history(G)

    def test_conflicting_official_sources_and_false_notice(self):
        G = fixture()
        for field in ('source_sha256', 'published_on'):
            row = relation(G)
            row['sources'][1][field] = g.sha('other source') if field == 'source_sha256' else '2024-06-02'
            self.reject(G, [review(row)], 'inconsistent source')
        row = repair(G, A, 'three', 'four', True)
        witness = row['sources'][-1]
        witness['quote'] = 'The figures are three and four.'
        witness['quote_sha256'] = g.sha(witness['quote'])
        self.reject(G, [review(row)], 'corrigendum witnesses')

    def test_enabling_citation_must_match_the_actual_target_act(self):
        for role, target, valid in [('proposal', '9999', False), ('enablingAct', '1234', False),
                                    ('enablingAct', '9999', True)]:
            with self.subTest(role=role, target=target):
                G = fixture(role, target)
                op = g.sha('enabling citation')
                row = relation(G, CITE, C)
                edge = row['proposal']
                edge.update(relation='has_legal_basis_in', assertion_mode='formal_metadata')
                edge['evidence'][0]['anchor_role'] = 'formal_source'
                if valid:
                    r.apply(G, [review(row)], op)
                    self.assertEqual(projections(G)[0][:2], (CITE, C))
                else:
                    self.reject(G, [review(row)], op=op)

    def test_next_notice_preserves_oj_text_and_prevents_backdating(self):
        G = fixture()
        old = G.nodes[A][1]['text']
        r.apply(G, [repair(G, A, 'three', 'four', True)], OP)
        finish(G)
        op = g.sha('later notice')
        row = repair(G, A, 'Article 2', 'Article 5', True)
        notice = row['sources'][1]
        notice['celex'] = notice['celex'].replace('(01)', '(02)')
        notice['official_url'] = notice['official_url'].replace('(01)', '(02)')
        notice['source_sha256'] = g.sha('notice two')
        notice['published_on'] = '2025-04-01'
        row['as_of'] = '2025-05-01'
        self.reject(G, [review(row)], 'backdated', op)
        row['as_of'] = '2025-07-01'
        r.apply(G, [review(row)], op)
        self.assertEqual(G.nodes[A][1]['oj_text'], old)
        self.assertEqual(G.nodes[A][1]['text'], 'Apply Article 5 in four cases.')
        self.assertEqual(r.history(G, A)[1]['previous'], r.history(G, A)[0]['result'])
        r.audit_history(G)

    def test_reader_retrieves_exact_review_history(self):
        from reader import Reader
        from test_reader import asset_manifest
        G, rev = with_edge()
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'sample.rl'
            g.store(G, db)
            manifest = asset_manifest(db)
            root = G.nodes['release'][1]
            for k in ('predecessor', 'operation_id', 'logical_sha256'):
                manifest[k] = root[k]
            with Reader(db, manifest) as client:
                self.assertEqual(r.history(client, rev), r.history(G, rev))
                self.assertEqual(client.explain(rev)['assertion']['kind'], 'references')
                self.assertEqual(len(client.explain(rev)['reviews']), 2)

    def test_detached_predecessor_and_manifestation_drift(self):
        G = fixture()
        original = deepcopy(G.nodes)
        r.apply(G, [], OP)
        self.assertEqual(original, G.nodes)
        row = repair(G)
        G.nodes.pop('release')
        r.apply(G, [row], OP)
        self.assertNotIn('release', G.nodes)
        self.assertFalse(any(p.get('operation_id') == OP for l, p in G.nodes.values() if l == 'Change'))
        r.audit_history(G)
        source_row = next(p for l, p in G.nodes.values() if l == 'SourceManifestation')
        source_row['sha256'] = g.sha('different file')
        with self.assertRaisesRegex(ValueError, 'source drift'):
            r.audit_history(G)

    def test_historical_material_cannot_be_resurrected_by_relabeling(self):
        G, rev = with_edge()
        op = g.sha('withdrawn')
        r.apply(G, [withdrawal(G, rev)], op)
        finish(G, op)
        attempt = relation(G, reason='The prior assessment has a newly worded rationale only.')
        self.reject(G, [attempt], 'retired relation', g.sha('again'))

    def test_subject_boundary_and_whole_row_commitment(self):
        G = fixture()
        row = relation(G)
        original = deepcopy(row)
        self.assertEqual(row['issue_key'], r.issue_key(row))
        target = r.subject(row)
        self.assertEqual(target, row['reviews'][0]['subject_sha256'])
        row['reviews'][1]['report_sha256'] = g.sha('changed report')
        self.assertNotEqual(g.digest(row), g.digest(original))
        self.assertEqual(r.subject(row), target)
        row['reason'] += ' Revised.'
        self.reject(G, [row], 'review binding')

    def test_revision_cellar_pins_cover_originals_and_notices(self):
        # Exercise only manifestation identity. No synthetic unit certifies the wording of an act.
        prefix = 'https://publications.europa.eu/resource/cellar/'
        pins = {
            '32024R2690': ('28f15de8-8ce9-11ef-a130-01aa75ed71a1.0006.03/DOC_1',
                           '1d10f42c31a2b3c6b929b4696a04093ee1d84a298c0c0437a22f8718a9ffb3cd',
                           '2024-10-18'),
            '32024R1774': ('dc25b21e-328d-11ef-a61b-01aa75ed71a1.0006.03/DOC_1',
                           '3fbf45496164c4951eb66c56de0f08c3b8c9749a00532fd6f1ee7a831f037920',
                           '2024-06-25'),
            '32024R1774R(02)': ('d43ebba5-3124-11f0-8a44-01aa75ed71a1.0006.03/DOC_1',
                                '7d372558c4b301e53fa52e086b19392469564de8a9eca1bd2d6d501088f3ff02',
                                '2025-05-15'),
            '32024R2847': ('21b7d4eb-a6e2-11ef-85f0-01aa75ed71a1.0006.03/DOC_1',
                           'fe0cca4a0caec50e7cf5a91432b94a19b211f86be8584fdba56372bdcea571ed',
                           '2024-11-20'),
            '32024R2847R(02)': ('696c22ec-56e1-11f0-a9d0-01aa75ed71a1.0006.03/DOC_1',
                                '8fb5f7dad72e6d9211b28ee3daf88eb85df0c64c33382c8568b586e6d31c1bd9',
                                '2025-07-02'),
            '32024R2847R(04)': ('0ac89423-aaf2-11f0-89c6-01aa75ed71a1.0006.03/DOC_1',
                                '56458cbf1c09f57ac261cd785d15c345309177d9b5d487cb08c30051d320cc9c',
                                '2025-10-17'),
        }
        for code, (suffix, sha, date) in pins.items():
            with self.subTest(celex=code):
                G = g.Graph()
                base = code.split('R(')[0]
                doc = f'celex:{base}@oj:eng'
                ref = doc + '/fixture'
                G.put('LegalUnit', ref, doc=doc, celex=base, type='article_paragraph',
                      origin='fixture', text='Test only.', text_sha256=g.sha('Test only.'), locator='Fixture')
                proof = dict(source(G, ref), celex=code, official_url=prefix + suffix,
                             source_sha256=sha, published_on=date)

                def check(**overrides):
                    return r._source(G, {'as_of': '2026-01-01'}, dict(proof, **overrides), ref,
                                     notice=base != code)

                with self.assertRaisesRegex(ValueError, 'CELLAR binding'):
                    check(official_url='https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:' + code)
                self.assertEqual(check().isoformat(), date)
                for url in (prefix + suffix + '?lang=EN', prefix + suffix + '#ref',
                            prefix + suffix.replace('DOC_1', 'DOC_2'), prefix + suffix.replace('.', '%2E'),
                            prefix.replace('https:', 'http:') + suffix,
                            prefix + next(s for s, _, _ in pins.values() if s != suffix)):
                    with self.assertRaisesRegex(ValueError, 'CELLAR binding'):
                        check(official_url=url)
                with self.assertRaisesRegex(ValueError, 'CELLAR digest'):
                    check(source_sha256=g.sha('wrong manifestation'))
                with self.assertRaisesRegex(ValueError, 'CELLAR publication'):
                    check(published_on='2025-01-01')
                with self.assertRaisesRegex(ValueError, 'identity'):
                    check(celex='32024R9999R(02)' if base != code else '32024R9999')
                with self.assertRaisesRegex(ValueError, 'unapproved evidence'):
                    check(privacy_checked=False)

    def test_relations_of_an_issuer_pdf_follow_the_admitted_file(self):
        G = pdf_fixture()
        self.assertEqual(G.nodes[P1][1]['celex'], '')
        r.apply(G, [pdf_row(G)], OP)
        finish(G)
        (src, dst, first), = projections(G)
        self.assertEqual((src, dst), (P2, P1))
        r.apply(G, [pdf_row(G, 'replace', first, 'Point 2 makes the adaptation named in point 1 optional.')], g.sha('second'))
        finish(G, g.sha('second'))
        (_, _, second), = projections(G)
        self.assertEqual(G.nodes[first][1]['status'], 'historical')
        r.apply(G, [pdf_row(G, 'withdraw', second)], g.sha('third'))
        finish(G, g.sha('third'))
        self.assertEqual(projections(G), [])
        g.audit(G)
        r.audit_history(G)

    def test_issuer_pdf_refuses_every_other_evidence(self):
        G = pdf_fixture()
        other = PDF_URL.replace('999998', '999997')
        self.reject(G, [pdf_row(G, source_sha256=g.sha('another file'))], 'admitted PDF')
        self.reject(G, [pdf_row(G, official_url=other)], 'admitted PDF')
        self.reject(G, [pdf_row(G, celex='52025XC9998')], 'official identity')
        self.reject(G, [pdf_row(G, published_on='2024-12-31')], 'evidence older than the PDF')
        bare = pdf_fixture(admitted=False)
        self.reject(bare, [pdf_row(bare)], 'admitted PDF')
        act = guidance_row(G, P1, A, STATUS)
        act['sources'][1]['celex'] = ''
        self.reject(G, [review(act)], 'official identity')
        text = G.nodes[P1][1]['text']
        row = repair(G, P1, 'may', 'can')
        row['sources'][0].update(official_url=PDF_URL, source_sha256=g.sha('admitted file'))
        self.reject(G, [review(row)], 'exact OJ expression')
        self.assertEqual(G.nodes[P1][1]['text'], text)

    def test_every_unit_of_an_issuer_pdf_is_guidance(self):
        for src, dst, status in ((P1, A, STATUS), (STATUS, A, STATUS), (ANNEX, A, STATUS), (A, P1, None), (A, ANNEX, None)):
            with self.subTest(src=src, dst=dst):
                G = pdf_fixture()
                r.apply(G, [guidance_row(G, src, dst, status)], OP)
                finish(G)
                (_, _, uid), = projections(G)
                self.assertEqual(G.nodes[uid][1]['effect'], 'interpretive')
                r.audit_history(G)
        for src, dst, kind in ((ANNEX, A, 'explicitly_references'), (ANNEX, A, 'repeals'), (P1, A, 'repeals'),
                               (A, ANNEX, 'implements'), (A, P1, 'implements')):
            with self.subTest(src=src, dst=dst, kind=kind):
                G = pdf_fixture()
                self.reject(G, [guidance_row(G, src, dst, kind=kind, binding=True)])

    def test_issuer_pdfs_keep_separate_dates_in_one_batch(self):
        G = pdf_fixture()
        rows = [guidance_row(G, P1, A, STATUS), guidance_row(G, Q1, C, Q2)]
        for order in (rows, rows[::-1]):
            H = pdf_fixture()
            r.apply(H, order, OP)
            finish(H)
            self.assertEqual(len(projections(H)), 2)

    def test_no_relabelling_a_pinned_manifestation(self):
        G = fixture()
        row = repair(G)
        row['sources'][0]['source_sha256'] = '7d372558c4b301e53fa52e086b19392469564de8a9eca1bd2d6d501088f3ff02'
        self.reject(G, [review(row)], 'CELLAR identity')

    def test_existing_official_xhtml_must_match_its_bytes(self):
        G = g.Graph()
        code = '32024R1772'
        doc = f'celex:{code}@oj:eng'
        ref = doc + '/fixture'
        G.put('LegalUnit', ref, doc=doc, celex=code, type='article_paragraph',
              origin='fixture', text='Test only.', text_sha256=g.sha('Test only.'), locator='Fixture')
        proof = dict(source(G, ref), official_url='https://publications.europa.eu/resource/cellar/'
                     'fa35ec94-328d-11ef-a61b-01aa75ed71a1.0006.03/DOC_1')
        with self.assertRaisesRegex(ValueError, 'CELLAR digest'):
            r._source(G, {'as_of': '2026-01-01'}, proof, ref)
        proof['source_sha256'] = 'ff97c2c669031563bfe256ae39a06f9d07b9136267577e447f1ac339265816c0'
        self.assertTrue(r._source(G, {'as_of': '2026-01-01'}, proof, ref))

    @staticmethod
    def nested(parent, point):
        G = fixture()
        child = A + '-subunit-1'
        unit = G.nodes[A][1]
        unit.update(text=parent, text_sha256=g.sha(parent))
        G.put('LegalUnit', child, **{**{k: v for k, v in unit.items() if k != 'uid'}, 'ref': child,
                                     'type': 'point', 'local': 'subunit-1', 'text': point, 'text_sha256': g.sha(point)})
        G.link(child, 'ORIGIN', unit['origin'])
        G.link(child, 'PART_OF', A, origin=unit['origin'])
        finish(G)
        return G, child

    def test_numeric_call_spacing_is_only_a_comparison_view(self):
        parent = 'Apply Article 2 in three cases (\u00a012 ).'
        point = 'in three cases (12).'
        G, child = self.nested(parent, point)
        op = g.sha('paired test')
        a, b = [repair(G, ref, 'three', 'four', True) for ref in (A, child)]
        for rows in ([a], [b], [a, repair(G, child, 'three', 'five', True)]):
            with self.subTest(rows=len(rows), first=rows[0]['prior']['uid']):
                self.reject(deepcopy(G), rows, 'overlap', op)
        # The same result is insufficient if one notice, original or span has been substituted.
        for key in ('notice', 'original', 'span', 'as_of'):
            with self.subTest(key=key):
                other = deepcopy(b)
                original, notice = other['sources']
                if key == 'notice':
                    notice['quote'] += ' A different instruction.'
                    notice['quote_sha256'] = g.sha(notice['quote'])
                elif key == 'original':
                    original['official_url'] = original['official_url'].replace('/HTML/', '/PDF/')
                    original['source_sha256'] = g.sha('another file')
                elif key == 'span':
                    other = repair(G, child, 'three cases', 'four cases', True)
                else:
                    other['as_of'] = '2025-06-02'
                self.reject(deepcopy(G), [a, review(other)], 'overlap', op)
        r.apply(G, [b, a], op)
        for ref, text in [(A, parent), (child, point)]:
            after = text.replace('three', 'four')
            self.assertEqual(G.nodes[ref][1]['oj_text'], text)
            self.assertEqual(G.nodes[ref][1]['text'], after)
            self.assertEqual(G.nodes[ref][1]['text_sha256'], g.sha(after))

    def test_equal_counts_cannot_hide_a_misplaced_copy(self):
        parent = 'Four cases. Three cases.'
        point = 'Three cases.'
        G, child = self.nested(parent, point)
        op = g.sha('unrelated change')
        self.reject(deepcopy(G), [repair(G, A, 'Three', 'Five'), repair(G, child, 'Three', 'Four')], 'overlap', op)
        # An unrelated parent-only repair does not require an unchanged child to be resubmitted.
        r.apply(G, [repair(G, A, 'Four', 'Five')], op)
        self.assertEqual(G.nodes[child][1]['text'], point)

    @staticmethod
    def single_unit(code, local, text):
        doc = f'celex:{code}@oj:eng'
        ref = doc + '/' + local
        data = {'units': [{'text': text}]}
        unit = dict(i=0, ptr='/units/0', doc=doc, local=local, text=text, locator='Fixture',
                    type='preamble_citation' if local.startswith('preamble') else 'article_paragraph')
        G = g.materialize([data], [g.source('fixture.json', data)], {ref: unit}, {}, [], [], {})
        g.seal(G, g.sha('test only'), None, {})
        return G, ref

    @staticmethod
    def pinned(row, *codes):
        for w, key in zip(row['sources'], codes, strict=True):
            suffix, digest, date = r.REVISION_XHTML[key]
            w.update(celex=key, source_sha256=digest, published_on=date,
                     official_url='https://publications.europa.eu/resource/cellar/' + suffix)
        row['as_of'] = '2026-01-01'
        return review(row)

    def test_exact_oj_citation_not_a_rehashed_misquotation(self):
        # © European Union, OJ L 2024/2690, 18 October 2024, preamble, second citation.
        text = ('Having regard to Directive (EU) 2022/2555 of the European Parliament and of the Council of '
                '14 December 2022 on measures for a high common level of cybersecurity across the Union, '
                'amending Regulation (EU) No 910/2014 and Directive (EU) 2018/1972, and repealing Directive '
                '(EU) 2016/1148 (NIS 2 Directive) (1), and in particular Articles 21(5), first subparagraph '
                'and 23(11), second subparagraph thereof,')
        code = '32024R2690'
        G, ref = self.single_unit(code, 'preamble-citation-2', 'Test input.')
        bad = repair(G, ref, 'Test input.', text.replace('21(5)', '21(6)'))
        self.reject(G, [self.pinned(bad, code)], 'pinned instruction')
        r.apply(G, [self.pinned(repair(G, ref, 'Test input.', text), code)], OP)
        self.assertEqual(G.nodes[ref][1]['oj_text'], text)
        self.assertEqual(G.nodes[ref][1]['text_basis'], 'original_oj')

    def test_cra_notices_cannot_be_swapped_or_shortened(self):
        # © European Union, OJ L 2025/90555, 2 July 2025 and OJ L 2025/90828, 17 October 2025.
        code = '32024R2847'
        intro = ('By way of derogation from paragraphs 3 to 9, the administrative fines referred to in those '
                 'paragraphs shall not apply to the following:')
        insertion = '69. Regulation (EU) 2024/2847 of the European Parliament and of the Council'
        for suffix, other, local, locator, old, new, note in [
                ('R(02)', 'R(04)', 'article-Art64-Para10', 'Page 65, Article 64(10), introductory wording:',
                 intro, intro.replace('3 to 9', '2 to 9'), ''),
                ('R(04)', 'R(02)', 'article-Art67-Para1', 'On page 66, in Article 67:',
                 insertion, insertion.replace('69.', '72.'), ' (*).')]:
            with self.subTest(suffix=suffix):
                G, ref = self.single_unit(code, local, old + note)
                row = repair(G, ref, old, new, True)
                instruction = f'{locator} for: ‘{old}{note}’, read: ‘{new}{note}’.'
                row['sources'][1].update(quote=instruction, quote_sha256=g.sha(instruction))
                self.reject(G, [self.pinned(deepcopy(row), code, code + other)], 'pinned instruction')
                bad = deepcopy(row)
                bad['proposal']['after'] = new.split()[0]
                self.reject(G, [self.pinned(bad, code, code + suffix)], 'pinned instruction')
                r.apply(G, [self.pinned(row, code, code + suffix)], OP)
                self.assertEqual(G.nodes[ref][1]['text'], new + note)
                self.assertEqual(G.nodes[ref][1]['oj_text'], old + note)

    @staticmethod
    def dora_rows(*, linked=True):
        # Synthetic graph, not the complete article. English point and instruction:
        # © European Union, OJ L 2025/90420, 15 May 2025, Article 22(d).
        code = '32024R1774'
        doc = f'celex:{code}@oj:eng'
        parent = doc + '/article-Art22-Para1'
        child = parent + '-subunit-7'
        old = 'Article 15 of Commission Delegated Regulation (EU) 2024/1772'
        new = 'Article 8(2) of Commission Delegated Regulation (EU) 2024/1772'
        point = ('retain all evidence relating to ICT-related incidents for a period that shall be no longer '
                 'than necessary for the purposes for which the data are collected, commensurate with the '
                 'criticality of the affected business functions, supporting processes, and ICT and information '
                 'assets, in accordance with ' + old + ' (12) and with any applicable retention requirement '
                 'pursuant to Union law;')
        notice = ('On page 23, in Article 22 (‘ICT-related incident management policy’), first subparagraph, '
                  'point (d): for: ‘(d) ' + point + '’, read: ‘(d) ' + point.replace(old, new) + '’.')
        units = [(parent, 'article_paragraph', '(d) ' + point.replace('(12)', '( 12 )')),
                 (child, 'point', point)]
        data = {'units': [{'text': t} for _, _, t in units]}
        body = {ref: dict(i=0, ptr=f'/units/{i}', doc=doc, local=ref.split('/')[1], type=typ,
                          text=text, locator='Article 22' if i == 0 else 'Article 22(d)')
                for i, (ref, typ, text) in enumerate(units)}
        G = g.materialize([data], [g.source('fixture.json', data)], body, {}, [], [], {})
        if linked:
            G.link(child, 'PART_OF', parent, origin=G.nodes[child][1]['origin'])
        g.seal(G, g.sha('test only'), None, {})
        rows = []
        for ref in (child, parent):
            row = repair(G, ref, old, new, True)
            row['sources'][1].update(quote=notice, quote_sha256=g.sha(notice))
            rows.append(Revision.pinned(row, code, code + 'R(02)'))
        return G, rows

    def test_dora_notice_needs_both_local_copies_and_their_parent_link(self):
        G, rows = self.dora_rows()
        for row in rows:
            self.reject(deepcopy(G), [row], 'overlap')
        detached, pair = self.dora_rows(linked=False)
        self.reject(deepcopy(detached), pair, 'overlap')
        self.reject(deepcopy(detached), pair[:1], 'overlap')
        r.apply(G, rows, OP)
        for row in rows:
            u = G.nodes[row['prior']['uid']][1]
            self.assertEqual(u['text'], u['oj_text'].replace('Article 15', 'Article 8(2)'))
            self.assertEqual(u['text_source_celex'], '32024R1774R(02)')

    def test_dora_matching_edits_cannot_shorten_or_relabel_the_notice(self):
        for change in ('short reading', 'short notice', 'alternate suffix', 'transcription'):
            with self.subTest(change=change):
                G, rows = self.dora_rows()
                for row in rows:
                    p = row['proposal']
                    original, witness = row['sources']
                    if change == 'short reading':
                        p['after'] = 'Article 8'
                    elif change == 'short notice':
                        witness['quote'] = witness['quote'].split('point (d): ')[1]
                        witness['quote_sha256'] = g.sha(witness['quote'])
                    elif change == 'alternate suffix':
                        code = '32024R1774R(01)'
                        witness.update(celex=code, source_sha256=g.sha('another file'),
                                       official_url='https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:' + code)
                    else:
                        row['action'] = 'source_correction'
                        row['sources'] = [original]
                        text = G.nodes[row['prior']['uid']][1]['text'].replace(p['before'], p['after'])
                        original.update(quote=text, quote_sha256=g.sha(text))
                    review(row)
                self.reject(G, rows, 'pinned instruction')
