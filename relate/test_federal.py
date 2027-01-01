"""German statutes and bundled transcription corrections. Invented texts, no legal claims, no network."""
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import batch
import delta
import graph as g
import delta_reader
import judgments
import revisions as r
import sealed_package
import successor
import test_batch
import test_delta as td
import test_judgments
import test_judicial_join as join
import test_revisions as fx
import test_sealed_package as sealed
import versioning
from reader import Reader

KEY = 'gii:bsig_2025@2027-01-01:deu'
NORM = 'BJNR12D0B0025BJNE00%s00000'
DIRECTIVE, REGULATION = fx.C, fx.A
ONE = '(1) Einrichtungen ergreifen Maßnahmen. Sie dokumentieren diese.'
TWO = '(2) Maßnahmen nach Absatz 1 umfassen\n1. Konzepte,\n2. Meldungen\na) an Kunden und\nb) an Behörden.'


def spans(text, *parts):
    """Addresses from the passages themselves: name, first words, last words."""
    out = []
    for name, first, last in parts:
        start = text.index(first)
        out.append(f'{name}@{start}-{text.index(last, start) + len(last)}')
    return ' '.join(out)


NAMED = '(1) Das Amt ist die Behörde nach der Verordnung. Es prüft.'
S_ONE = spans(ONE, ('s-1', '(1)', 'Maßnahmen.'), ('s-2', 'Sie', 'diese.'))
S_TWO = spans(TWO, ('nr-1', '1. Konzepte', ','), ('nr-2', '2. Meldungen', 'Behörden.'), ('nr-2-bst-a', 'a) an', 'Kunden und'), ('nr-2-bst-b', 'b) an', 'Behörden.'))
TEXTS = {
    'par-30-abs-1': ('§ 30 Abs. 1 BSIG', ONE, S_ONE, '31'),
    'par-30-abs-2': ('§ 30 Abs. 2 BSIG', TWO, S_TWO, '31'),
    'par-66-ne0069': ('§ 66 BSIG [Übergang]', '§ 30 ist ab Juli anzuwenden.', '', '69'),
    'par-66-ne0071-abs-1': ('§ 66 Abs. 1 BSIG [Notifizierung]', NAMED, spans(NAMED, ('s-1', '(1)', 'Verordnung.'), ('s-2', 'Es', 'prüft.')), '71'),
    'annex-1-nr-1.1': ('Anlage 1 Nr. 1.1 BSIG', '1.1 Stromlieferanten', '', '67'),
}
LATER = 'As of 2027-01-01: Not applicable yet. The transitional rule keeps the earlier wording in force until the ordinance takes effect.'
PATHS = {'par-66-ne0069': ['§ 66 Übergang'], 'par-66-ne0071-abs-1': ['§ 66 Notifizierung']}


def passed(G, order):
    """The two reviews of an order, bound to the graph it produced."""
    return dict(operation_id=order['operation_id'], logical_sha256=G.fingerprint(), request_sha256=g.digest(order),
                qa1=g.digest(order['qa']['aggregate'][0]), qa2=g.digest(order['qa']['aggregate'][1]), status='pass')


def seal_source(m):
    """Recompute every commitment that follows from metadata and source record."""
    meta = m['instrument']['metadata']
    src = meta['source_attributions']['records'][0]
    src['manifestation'] = dict(schema='akn4eu/manifestation@1', media_type='application/zip', size=10,
                                text_sha256='1' * 64, records_sha256='2' * 64)
    src['manifestation']['identity_sha256'] = delta.manifestation_identity(meta, src, src['manifestation'])
    return m


def statute(registry=td.REG):
    m = td.example()
    url, digest = delta.GII + 'bsig_2025/xml.zip', g.sha('synthetic statute')
    inst, meta = m['instrument'], m['instrument']['metadata']
    m.update(document_key=KEY, official_url=url, source_sha256=digest)
    m['publication'].update(document_key=KEY, source_sha256=digest)
    meta.update(document='Synthetic statute', celex=None, document_key=KEY, document_date='2025-12-02',
                publication_date='2025-12-05', akn4eu_frbr_language='de', akn4eu_document_name='FEDERAL_STATUTE')
    meta['source_attributions']['records'] = [dict(
        id='official', provider=delta.BMJ, official_url=url, source_sha256=digest, verified_on='2027-01-02', notice='Synthetic source notice.',
        consolidation=dict(document_number='BJNR12D0B0025', build_date='2026-12-30', in_force_on='2027-01-01',
                           promulgation='BGBl. 2025 I Nr. 301', status='Stand: synthetic'))]
    inst['nodes'] = [dict(id=i, type='annex_point' if i.startswith('annex') else 'article_paragraph', canonical_ref=f'{KEY}/{i}', text=t,
                          text_sha256=g.sha(t), locator=loc, norm_number=NORM % n, segments=s, applicability=LATER if i == 'par-66-ne0071-abs-1' else '', section_path=PATHS.get(i, ['Teil 1']))
                     for i, (loc, t, s, n) in TEXTS.items()]
    a, b = inst['nodes'][1], inst['nodes'][0]
    e = dict(edge_id='internal-1', family='provision_to_provision', relation='depends_on', scope='intra_expression', assertion_mode='analytical',
             directionality='directed', legal_effect='none_asserted', confidence='high', status='accepted', evidence_anchors=[],
             reasoning='The list concerns the measures that the first subsection requires.')
    for role, node in zip(('source', 'target'), (a, b)):
        e.update({role: node['id'], role + '_type': node['type'], role + '_canonical_ref': node['canonical_ref'], role + '_quote': node['text']})
        e['evidence_anchors'].append(dict(role=role, canonical_ref=node['canonical_ref'], node_id=node['id'], quote_verbatim=node['text'],
                                          quote_sha256=g.sha(node['text']), char_start=0, char_end=len(node['text']),
                                          source_pinpoint=node['locator'], source_attribution_id='official'))
    inst['canonical_edges'] = [e]
    inst['intentional_absences'] = [dict(source=i, reasoning=f'No internal relation of {i} in this example.') for i in TEXTS if i != a['id']]
    row = m['cross']['pairs'][0]
    m['cross'].update(edges=[], unresolved=[], rejected=[], pairs=[dict(deepcopy(row), document_pair=sorted((KEY, old))) for old in registry])
    return td.project(seal_source(m))


def measure(source, target, relation, texts, locators, quote=None, **change):
    """One relation from the statute to another document."""
    family = next(f for f, kinds in delta.FAMILIES.items() if relation in kinds.split())
    comparison = family in delta.COMPARISONS
    roles = ('analytical_source', 'analytical_target') if comparison else ('operative_source', 'referenced_target')
    e = dict(edge_id='national-1', source=td.endpoint(source), target=td.endpoint(target), relation=relation, relation_family=family,
             scope='inter_document', confidence='high', directionality='directed',
             assertion_mode='analytical' if comparison else 'explicit_normative', legal_effect='none_asserted' if comparison else 'binding',
             reasoning='The list of measures covers what the other provision asks for.',
             qualifiers=dict(conditions=[], exceptions=[], residual_requirements=[]), review=dict(status='accepted', independent_qa_rounds=2),
             evidence=[td.evidence(ref, role, texts[ref], locators[ref]) for ref, role in zip((source, target), roles)])
    if quote:
        a = e['evidence'][0]
        start = texts[source].index(quote)
        a.update(quote=quote, quote_sha256=g.sha(quote), char_start=start, char_end=start + len(quote))
    if comparison:
        e.update(bridge_proposition='Comparison of content.', comparison_dimensions=['content'], counterevidence_search='No exception found.',
                 residual_differences=['The wording differs.'],
                 no_legal_effect_disclaimer=delta.NATIONAL_DISCLAIMER if family == 'national' else delta.DISCLAIMER)
    return dict(e, **change)


def add(m, e):
    """Insert the relation and account for it in its pair."""
    m['cross']['edges'].append(e)
    left, right = e['source']['document_key'], e['target']['document_key']
    pair = next(p for p in m['cross']['pairs'] if p['document_pair'] == sorted((left, right)))
    lane = {'analytical': 'implicit', 'national': 'implicit', 'terminological': 'terminological'}.get(
        e['relation_family'], 'explicit_forward' if left < right else 'explicit_reverse')
    pair.update(status='relations_emitted', accepted_edge_ids=pair['accepted_edge_ids'] + [e['edge_id']])
    pair[lane]['edge_ids'].append(e['edge_id'])
    return td.review(m)


ACTS = {'celex:32024L9999@oj:eng/article-Art1-Para1': 'States ensure measures.', 'celex:32024R9998@oj:eng/article-Art1-Para1': 'States name an authority.',
        'celex:32024R9998@oj:eng/recital-1': 'Authorities matter.', 'gii:tkg_2021@2027-01-01:deu/par-1': 'Zweck dieses Gesetzes.'}
ACT_DOCS = sorted({x.split('/')[0] for x in ACTS})
L, R, RECITAL, TKG = ACTS


class Profile(unittest.TestCase):
    def check(self, m, registry=td.REG, texts=td.TEXT):
        delta.validate(m, td.PREV, registry, texts)

    def reject(self, message, change, registry=td.REG, texts=td.TEXT):
        m = statute(registry)
        change(m)
        with self.assertRaisesRegex(ValueError, message):
            self.check(td.project(seal_source(m)), registry, texts)

    def test_statute_is_accepted(self):
        self.check(statute())
        self.assertEqual(delta.federal(KEY), ('bsig_2025', '2027-01-01'))
        self.assertEqual(delta.work(KEY), 'gii:bsig_2025')

    def test_identity_edition_and_source(self):
        for key in ('gii:bgb@2027-01-01:deu', 'gii:bsig_2025', 'gii:bsig_2025@2027-01-01:eng', 'gii:bsig_2025@2027-02-30:deu',
                    'gii:bsig_2025@2025-12-04:deu', 'gii:BSIG_2025@2027-01-01:deu'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                delta.expression(key)
        for field, value, message in [('official_url', delta.GII + 'bdsg_2018/xml.zip', 'official_url'),
                                      ('official_url', 'http://www.gesetze-im-internet.de/bsig_2025/xml.zip', 'official_url')]:
            self.reject(message, lambda m: m.update({field: value}))
        for field, value, message in [('akn4eu_frbr_language', 'en', 'identity'), ('akn4eu_document_name', 'REG', 'metadata'),
                                      ('akn4eu_frbrprescriptive', False, 'metadata'), ('document_date', '2025-12-01', 'identity'),
                                      ('publication_date', '2025-12-06', 'identity')]:
            self.reject(message, lambda m: m['instrument']['metadata'].update({field: value}))
        record = lambda m: m['instrument']['metadata']['source_attributions']['records'][0]
        for field, value, message in [('document_number', 'BJNR209710017', 'identity'), ('build_date', '2027-01-02', 'dates'),
                                      ('in_force_on', '2026-12-31', 'identity'), ('promulgation', 'BGBl. 2025 I Nr. 302', 'identity'),
                                      ('status', '', 'status')]:
            self.reject(message, lambda m: record(m)['consolidation'].update({field: value}))
        self.reject('dates', lambda m: record(m).update(verified_on='2026-12-31'))
        self.reject('fields', lambda m: record(m).pop('consolidation'))
        self.reject('identity', lambda m: record(m).update(provider='European Union'))

    def test_addresses_and_citations(self):
        node = lambda m, i: m['instrument']['nodes'][i]
        for i, change, message in [(0, dict(locator='§ 30 Abs. 2 BSIG'), 'citation'), (0, dict(norm_number='BJNR209710017BJNE003100000'), 'norm number'),
                                   (2, dict(locator='§ 66 BSIG'), 'citation'), (2, dict(norm_number=NORM % '71'), 'citation'),
                                   (0, dict(segments=S_ONE.split()[0]), 'sentence count'), (0, dict(segments=S_ONE.replace('s-2', 's-3')), 'sentence count'),
                                   (0, dict(segments=spans(ONE, ('s-1', '(1)', 'Maßnahmen'), ('s-2', 'Sie', 'diese.'))), 'sentence count'),
                                   (0, dict(segments=spans(ONE, ('s-1', '(1)', 'Sie'), ('s-2', 'Sie', 'diese.'))), 'sentence count'),
                                   (1, dict(segments=S_TWO.split()[0].replace('nr-1', 'nr-2')), 'printed number'),
                                   (1, dict(segments=' '.join(S_TWO.split()[1::-1])), 'printed number'),
                                   (1, dict(segments=S_TWO.split()[0] + ' ' + S_TWO.split()[0]), 'range'),
                                   (1, dict(segments=spans(TWO, ('nr-2', '2. Meldungen', 'a)'), ('nr-2-bst-a', 'a) an', 'Kunden und'))), 'range'),
                                   (1, dict(segments='nr-1@37-490'), 'range'), (1, dict(segments='nr-1:37-49'), 'syntax'),
                                   (0, dict(source_page_start=1), 'fields'), (0, dict(applicability=None), 'applicability'), (0, dict(applicability=' '), 'applicability'),
                                   (0, dict(applicability=LATER[18:]), 'applicability'), (0, dict(applicability='As of 2027-01-01: '), 'applicability'), (0, dict(applicability=LATER.replace('2027', '2026')), 'applicability'),
                                   (1, dict(segments='nr-1@38-49'), 'printed number'), (1, dict(segments=spans(TWO, ('nr-2', '2. Meldungen', 'Meld'))), None)]:
            with self.subTest(change=change):
                if message:
                    self.reject(message, lambda m: node(m, i).update(change))
        for text, spec, message in [('11. Meldungen an das Amt', 'nr-1@1-24', 'printed number'), ('1.1 Strom', 'nr-1@0-9', 'printed number'),
                                    ('siehe Absatza) Text', 'bst-a@12-19', 'printed number'), ('(1) Das Amt meldet.', 's-1@0-9 s-2@9-19', 'sentence count')]:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                delta.segments(text, spec)
        heading = dict(id='heading-par-30', type='heading', text='§ 30', norm_number=NORM % '31', segments='', applicability='')
        delta._statute_unit(KEY, heading)
        delta._statute_unit(KEY, dict(heading, applicability='As of 2027-01-01: Repealed.'))  # says why a section is empty
        with self.assertRaisesRegex(ValueError, 'heading segments'):
            delta._statute_unit(KEY, dict(heading, segments='s-1@0-1 s-2@2-4'))
        spec = TEXTS['par-30-abs-2'][2]
        text = TEXTS['par-30-abs-2'][1]
        start = text.index('an Kunden')
        self.assertEqual(delta.pinpoint(text, spec, start, start + 9), 'nr-2-bst-a')
        self.assertEqual(delta.pinpoint(text, spec, 0, 20), '')
        self.assertEqual(delta.pinpoint(text, spec, 40, 90), '')
        self.assertEqual(delta.cite(KEY, 'par-30-abs-2-s-2-nr-4-bst-a-dbst-bb'), '§ 30 Abs. 2 Satz 2 Nr. 4 Buchst. a Doppelbuchst. bb BSIG')
        self.assertEqual(delta.cite(KEY, 'par-66-ne0071-abs-1'), '§ 66 Abs. 1 BSIG')

    def test_two_norms_under_one_number_never_share_an_address(self):
        nodes = lambda *rows: {local: dict(norm_number=n) for local, n in rows}
        delta._one_norm_per_number(nodes(('par-66-ne0069', 'A'), ('par-66-ne0071-abs-1', 'B'), ('par-6', 'C'), ('par-6a', 'D')))
        for message, rows in (('two norms', [('par-66-abs-1', 'A'), ('par-66-abs-2', 'B')]), ('two norms', [('par-66', 'A'), ('par-66-ne0071-abs-1', 'B')]),
                              ('two norms', [('par-66-ne0071-abs-1', 'A'), ('par-66-ne0071-abs-2', 'B')]),
                              ('two section numbers', [('par-30-abs-1', 'A'), ('par-31', 'A')]),
                              ('section and its subsections', [('par-30', 'A'), ('par-30-abs-1', 'A')])):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, message):
                delta._one_norm_per_number(nodes(*rows))

        def plain(m):  # one of the two sections takes the plain address
            node = m['instrument']['nodes'][2]
            node.update(id='par-66', canonical_ref=KEY + '/par-66', locator='§ 66 BSIG')
            next(a for a in m['instrument']['intentional_absences'] if a['source'] == 'par-66-ne0069')['source'] = 'par-66'
        self.reject('two norms', plain)


    def test_one_address_means_one_text(self):
        def twice(m):
            inst = m['instrument']
            text = '1. Etwas anderes.'
            inst['nodes'].append(dict(deepcopy(inst['nodes'][1]), id='par-30-abs-2-nr-1', canonical_ref=KEY + '/par-30-abs-2-nr-1', text=text,
                                      text_sha256=g.sha(text), locator='§ 30 Abs. 2 Nr. 1 BSIG', segments=''))
            inst['intentional_absences'].append(dict(source='par-30-abs-2-nr-1', reasoning='No internal relation of this number in the example.'))
        self.reject('address used twice', twice)

    def test_judgments_on_a_statute_are_not_covered(self):
        m = statute()
        m['instrument']['case_law'].append({})
        with self.assertRaisesRegex(ValueError, 'judgments on a statute'):
            delta.inventory(m, draft=False)


class Relations(unittest.TestCase):
    def build(self, target, relation, source='par-30-abs-2', **change):
        m = statute(ACT_DOCS)
        ref = f'{KEY}/{source}'
        texts, locators = {**ACTS, ref: TEXTS[source][1]}, {**dict.fromkeys(ACTS, 'Place'), ref: TEXTS[source][0]}
        return add(m, measure(ref, target, relation, texts, locators, **change))

    def check(self, m):
        delta.validate(m, td.PREV, ACT_DOCS, ACTS)

    def test_three_kinds_of_national_measure_and_the_plain_reference(self):
        for target, relation in [(L, 'transposes'), (R, 'implements_regulation'), (R, 'exercises_opening_clause'), (L, 'explicitly_references'),
                                 (R, 'derogates_from'), (TKG, 'explicitly_references'), (R, 'complements'), (RECITAL, 'complements')]:
            with self.subTest(relation=relation, target=target):
                self.check(self.build(target, relation))

    def test_confusions_are_refused(self):
        for target, relation in [(R, 'transposes'), (L, 'implements_regulation'), (L, 'exercises_opening_clause'), (TKG, 'transposes'),
                                 (TKG, 'implements_regulation'), (RECITAL, 'implements_regulation'), (L, 'implements'), (R, 'delegated_under'),
                                 (R, 'has_legal_basis_in'), (R, 'amends'), (L, 'repeals')]:
            with self.subTest(relation=relation, target=target), self.assertRaisesRegex(ValueError, 'national measure|expression'):
                self.check(self.build(target, relation))

    def test_an_assessment_never_claims_correct_transposition(self):
        for change, message in [(dict(no_legal_effect_disclaimer=delta.DISCLAIMER), 'disclaimer'), (dict(residual_differences=[]), 'residual'),
                                (dict(bridge_proposition=''), 'bridge'), (dict(legal_effect='binding'), 'effect'),
                                (dict(assertion_mode='explicit_normative'), 'mode')]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                self.check(self.build(L, 'transposes', **change))

    def test_eu_law_does_not_cite_or_transpose_a_statute(self):
        source = KEY + '/par-30-abs-2'
        texts, locators = {**ACTS, source: TEXTS['par-30-abs-2'][1]}, {**dict.fromkeys(ACTS, 'Place'), source: TEXTS['par-30-abs-2'][0]}
        for relation in ('explicitly_references', 'transposes'):
            with self.subTest(relation=relation), self.assertRaisesRegex(ValueError, 'national'):
                self.check(add(statute(ACT_DOCS), measure(R, source, relation, texts, locators)))

    def test_other_statutes_stay_open_without_an_invented_edition(self):
        def opened(target, disposition='outside_corpus', factory=lambda: statute(ACT_DOCS)):
            m = factory()
            node = m['instrument']['nodes'][0]
            m['cross']['unresolved'].append(dict(unresolved_id='open-1', source=td.endpoint(node['canonical_ref']), target_document_key=target,
                target_locator='§ 5', disposition=disposition, reasoning='The other act is not in the graph.',
                evidence=[td.evidence(node['canonical_ref'], 'operative_source' if 'norm_number' in node else 'explicit_source', node['text'], node['locator'])]))
            return td.review(m)
        for target in ('gii:enwg_2005', 'gii:bsi-kritisv', 'celex:32018L1972@oj:eng'):
            self.check(opened(target))
        for target in ('gii:enwg_2005@2027-01-01:deu', 'gii:bdsg_2018', 'gii:', 'gii:EnWG', 'EnWG'):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'outside|expression'):
                self.check(opened(target))
        with self.assertRaisesRegex(ValueError, 'expression'):
            delta.validate(opened('gii:enwg_2005', factory=td.example), td.PREV, td.REG, td.TEXT)


class Version(unittest.TestCase):
    def test_support_alone_is_no_new_class_of_law(self):
        G = fx.fixture()
        op = G.nodes['release'][1]['operation_id']
        old = versioning.baseline_policy()
        G.nodes['change:' + op][1]['details'] = g.enc(dict(version='1.2.1', ontology=old))
        m = dict(version='1.2.1', tag='v1.2.1', operation_id=op)
        version, change, contract = versioning.policy(G, m, ['celex:32027R0001@oj:eng'])
        self.assertEqual((change, contract), ('same', old))
        self.assertEqual(versioning.next_version(version, 9, 9, 0, 0, 1, change), '1.2.2')
        version, change, contract = versioning.policy(G, m, [KEY])
        self.assertEqual(change, 'new_act_class')
        self.assertEqual(versioning.next_version(version, 9, 9, 1, 1, 0, change), '2.0.0')
        self.assertFalse(any('transposes' in x for x in old['rules']))
        self.assertTrue(any('transposes' in x for x in contract['rules']))
        G.nodes['change:' + op][1]['details'] = g.enc(dict(version='2.0.0', ontology=contract))
        G.put('LegalExpression', 'expr:' + KEY, doc=KEY)
        self.assertEqual(versioning.policy(G, dict(m, version='2.0.0', tag='v2.0.0'))[1], 'same')


class EndToEnd(unittest.TestCase):
    """Admission, read-only reopening, pinpoints and a later correction with the admitted file."""

    def test_admit_read_and_correct(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after = Path(tmp) / 'before.rl', Path(tmp) / 'after.rl'
            G, m = join.parent(before)
            source = KEY + '/par-30-abs-2'
            texts = {source: TEXTS['par-30-abs-2'][1], DIRECTIVE: G.nodes[DIRECTIVE][1]['text']}
            locators = {source: TEXTS['par-30-abs-2'][0], DIRECTIVE: G.nodes[DIRECTIVE][1]['locator']}
            late = KEY + '/par-66-ne0071-abs-1'
            texts[late], locators[late] = TEXTS['par-66-ne0071-abs-1'][1], TEXTS['par-66-ne0071-abs-1'][0]
            member = add(join.instrument(G, G.fingerprint(), statute()), measure(source, DIRECTIVE, 'transposes', texts, locators, quote='an Kunden'))
            add(member, measure(late, DIRECTIVE, 'explicitly_references', texts, locators, quote='Es prüft.', edge_id='national-2',
                                reasoning='The second sentence names the other provision.'))
            order = join.order(G, m, [], [member])
            with self.assertRaisesRegex(ValueError, 'expected 2.0.0'):
                batch.extend(before, order, m)
            order.update(version='2.0.0', notes=order['notes'].replace('v1.1.0', 'v2.0.0'))
            order = test_batch.seal({k: v for k, v in order.items() if k not in ('qa', 'operation_id')})
            new = batch.extend(before, order, m)
            g.store(new, after)
            new = g.open_graph(after)
            self.assertEqual(new.nodes['expr:' + KEY][1]['language'], 'deu')
            rev = next(u for u, (k, p) in new.nodes.items() if k == 'RelationAssertion' and p['kind'] == 'transposes')
            review = dict(operation_id=order['operation_id'], logical_sha256=new.fingerprint(), request_sha256=g.digest(order),
                          qa1='1' * 64, qa2='2' * 64, status='pass')
            with Reader(after, join.manifest(after, order, review)) as reader:
                hit = reader.resolve_unit(KEY + '/par-30-abs-2-nr-2-bst-a')
                self.assertEqual((hit['passage'], hit['passage_locator'], hit['unit_ref']),
                                 ('a) an Kunden und', '§ 30 Abs. 2 Nr. 2 Buchst. a BSIG', source))
                self.assertEqual((hit['text'], hit['applicability']), (texts[source], None))
                self.assertEqual(reader.resolve_unit(KEY + '/par-66-ne0071-abs-1')['applicability'], LATER)
                self.assertEqual(reader.neighbors(KEY + '/par-30-abs-2-nr-1')['total'], reader.neighbors(source)['total'])
                self.assertEqual([a.get('pinpoint') for a in reader.explain(rev)['anchors']], ['§ 30 Abs. 2 Nr. 2 Buchst. a BSIG', None])
                self.assertNotIn('applicability', reader.explain(rev))
                # the limit of a suspended wording travels with every relation that ends there
                item, = reader.neighbors(KEY + '/par-66-ne0071-abs-1')['items']
                self.assertEqual(item['applicability'], {'src': LATER})
                self.assertEqual(reader.explain(item['uid'])['applicability'], {'src': LATER})
                self.assertEqual(reader.explain(item['uid'])['anchors'][0]['pinpoint'], '§ 66 Abs. 1 Satz 2 BSIG [Notifizierung]')
                hit = reader.resolve_unit(KEY + '/par-66-ne0071-abs-1-s-2')
                self.assertEqual((hit['passage_locator'], hit['applicability']), ('§ 66 Abs. 1 Satz 2 BSIG [Notifizierung]', LATER))
                for ref, near in [(KEY + '/par-66', 'par-66-ne0069.*par-66-ne0071-abs-1'), (KEY + '/par-30', 'par-30-abs-1')]:
                    with self.assertRaisesRegex(KeyError, near):
                        reader.resolve_unit(ref)
                with self.assertRaises(KeyError):
                    reader.resolve_unit(KEY + '/par-3')
                with self.assertRaises(KeyError):
                    reader.resolve_unit(KEY + '/par-30-abs-2-nr-3')
            self.package_import(after, join.manifest(after, order, review), source)
            # a wrong relation of an admitted statute can be withdrawn later, only with the admitted file
            row = fx.request(new, 'withdraw', rev, None, [self.witness(new, source, member), fx.source(new, DIRECTIVE)])
            row['as_of'] = '2027-01-03'
            for field, value in (('source_sha256', g.sha('another build')), ('official_url', delta.GII + 'tkg_2021/xml.zip'), ('published_on', '2025-12-06')):
                bad = deepcopy(row)
                bad['sources'][0][field] = value
                with self.subTest(field=field), self.assertRaises(ValueError):
                    r.apply(new, [fx.review(bad)], g.sha('later'))
            r.apply(new, [fx.review(row)], g.sha('later'))
            self.assertEqual(new.nodes[rev][1]['status'], 'historical')
            # a judgment of a later release still finds every earlier file
            fx.finish(new, g.sha('later'))
            judgments.apply(new, [dict(test_judgments.proposal(new), predecessor=new.fingerprint())], g.sha('judgment'), new.fingerprint())

    def test_a_package_cannot_hide_the_limit_or_move_an_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db, parent = sealed.prior(root)
            G = g.open_graph(db)
            order = join.order(G, parent, [], [join.instrument(G, G.fingerprint(), statute())])
            order.update(version='3.0.0', notes=order['notes'].replace('v1.1.0', 'v3.0.0'))
            order = test_batch.seal({k: v for k, v in order.items() if k not in ('qa', 'operation_id')})
            for field, ref in ((None, None), ('applicability', 'par-66-ne0071-abs-1'), ('segments', 'par-30-abs-2'), ('norm_number', 'par-30-abs-1')):
                new = batch.extend(db, order, parent)
                if field:
                    unit = new.nodes[f'{KEY}/{ref}'][1]
                    unit['details'] = g.enc(dict(g.parse(unit['details']), **{field: ''}))
                    new.nodes['release'][1]['logical_sha256'] = new.fingerprint()
                files = sealed.package(root / str(field), new, order)
                check = lambda: sealed_package.verify(files, sealed.raw(parent) + b'\n', sealed.COMMIT, order['run_id'])
                with self.subTest(field=field):
                    if field:
                        with self.assertRaisesRegex(ValueError, 'member unit drift'):
                            check()
                    else:
                        self.assertEqual(check()['version'], '3.0.0')

    def package_import(self, path, manifest, ref):
        """Readers import the published files as a package, not from the folder itself."""
        root = Path(__file__).resolve().parent
        code = ('import json,sys,types;p=sys.modules["graph_reader"]=types.ModuleType("graph_reader");p.__path__=[sys.argv[1]];from graph_reader.reader import Reader\n'
                'with Reader(sys.argv[2],json.loads(sys.argv[3])) as r: print(r.resolve_unit(sys.argv[4])["passage_locator"])')
        done = subprocess.run([sys.executable, '-B', '-c', code, str(root), str(path), g.enc(manifest), ref + '-nr-1'],
                              capture_output=True, text=True, encoding='utf-8', cwd=path.parent, env=dict(os.environ, PYTHONPATH='', PYTHONIOENCODING='utf-8'))
        self.assertEqual((done.returncode, done.stdout.strip()), (0, '§ 30 Abs. 2 Nr. 1 BSIG'), done.stderr[-600:])

    @staticmethod
    def witness(G, ref, member):
        text = G.nodes[ref][1]['text']
        return dict(prior=r.prior(G, ref), celex='', published_on='2025-12-05', official_url=member['official_url'],
                    source_sha256=member['source_sha256'], locator=G.nodes[ref][1]['locator'], quote=text, quote_sha256=g.sha(text),
                    official_verified=True, public=True, rights_cleared=True, privacy_checked=True)


class Bundles(unittest.TestCase):
    """Several transcription errors of one kind, one issue, relations with sound quotations untouched."""

    def setUp(self):
        self.G = fx.fixture()
        row = fx.relation(self.G)
        r.apply(self.G, [row], g.sha('first'))
        self.rev = next(u for u, (k, p) in self.G.nodes.items() if k == 'RelationAssertion')
        fx.finish(self.G, g.sha('first'))

    def dirty(self, text, quote):
        """A stored text with layout code and a confirmed relation that quotes QUOTE."""
        G = g.Graph()
        body = {fx.A: text, fx.B: 'Report changes.', fx.C: 'Conditions for making reports.'}
        data = {'units': [{'text': t} for t in body.values()]}
        units = {ref: dict(i=0, ptr=f'/units/{n}', doc=ref.split('/')[0], local=ref.split('/')[1], type='article_paragraph', text=t, locator=f'Article {n + 1}')
                 for n, (ref, t) in enumerate(body.items())}
        G = g.materialize([data], [g.source('fixture.json', data)], units, {}, [], [], {})
        g.seal(G, g.sha('baseline'), None, {})
        row = fx.relation(G)
        a = row['proposal']['evidence'][0]
        start = text.index(quote)
        a.update(quote=quote, quote_sha256=g.sha(quote), char_start=start, char_end=start + len(quote))
        row['sources'][0] = fx.source(G, fx.A, quote)
        r.apply(G, [fx.review(row)], g.sha('first'))
        fx.finish(G, g.sha('first'))
        return G, next(u for u, (k, p) in G.nodes.items() if k == 'RelationAssertion')

    def bundle(self, G, ref, *pairs, name='layout-residue', **change):
        text, edits, at = G.nodes[ref][1]['text'], [], 0
        for old, new in pairs:
            at = text.index(old, at)
            edits.append(dict(start=at, end=at + len(old), before_sha256=g.sha(old), after=new))
            at += len(old)
        proposal = dict(edits=edits, bundle=name, incident=r.incident(G, ref), application='This corrects the transcription only.')
        proposal.update(change)
        try:
            result = r._splice(text, proposal['edits'])
        except ValueError:
            result = text
        row = fx.request(G, 'source_correction', ref, proposal, [fx.source(G, ref, result)])
        return row

    def test_untouched_quotation_keeps_the_relation_byte_for_byte(self):
        G, rev = self.dirty('| (a) | Apply Article 2 in three cases. | See [note](https://example.test/x) too.', 'Article 2 in three cases.')
        before = g.enc(G.nodes[rev])
        r.apply(G, [self.bundle(G, fx.A, ('| (a) | ', '(a) '), (' | See', ' See'), ('[note](https://example.test/x)', 'note'))], g.sha('second'))
        self.assertEqual(G.nodes[fx.A][1]['text'], '(a) Apply Article 2 in three cases. See note too.')
        self.assertEqual(g.enc(G.nodes[rev]), before)
        self.assertEqual(len(fx.projections(G)), 1)
        fx.finish(G, g.sha('second'))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.rl'
            g.store(G, path)
            again = g.open_graph(path)
            self.assertEqual(r.history(again)[-1]['previous']['text'][:7], '| (a) |')
            self.assertEqual(g.recover(path)[1][0]['units'][0]['text'][:7], '| (a) |')

    def test_quotation_that_meets_an_edit_needs_its_own_decision(self):
        text = 'Apply Article 2 | in three cases. Article 2 applies.'
        for body, quote, pairs in [(text, 'Article 2 | in three', [(' | in', ' in')]),     # the edit lies inside
                                   (text, 'Apply Article 2 |', [(' | in', ' in')]),        # it overlaps the end
                                   ('| Apply Article 2. Yes.', '| Apply', [('| ', '')]),   # it changes the beginning
                                   (text, 'Apply Article 2', [('Article 2 |', 'Article 2')]),  # it rewrites quoted words without a visible change
                                   ('Article 2 | applies. Article 2 applies. Yes.', 'Article 2 applies', [(' |', '')]),  # a second place makes it ambiguous
                                   ('Report it now. Unless exempt.', 'Report it now', [(' Unless exempt.', '')])]:     # the removed tail followed it
            G, _ = self.dirty(body, quote)
            before = G.fingerprint()
            with self.subTest(quote=quote), self.assertRaisesRegex(ValueError, 'explicit replacement'):
                r.apply(G, [self.bundle(G, fx.A, *pairs)], g.sha('second'))
            self.assertEqual(G.fingerprint(), before)
        G, rev = self.dirty(text, 'Article 2 | in three')
        fixed = text.replace(' | in', ' in')
        row = fx.relation(G, prior_uid=rev, current={fx.A: fixed}, reason='The quotation no longer contains layout code.')
        row['sources'][0] = fx.source(G, fx.A, fixed)
        r.apply(G, [self.bundle(G, fx.A, (' | in', ' in')), fx.review(row)], g.sha('second'))
        self.assertEqual(len(fx.projections(G)), 1)
        self.assertEqual(G.nodes[rev][1]['status'], 'historical')

    def test_a_bundle_never_changes_or_moves_a_word(self):
        url = 'https://example.test/x'
        logs, clean = 'Keep logs| for one year.', 'Keep logs for one year.'
        for old, new in [('May | report.', 'May not report.'), ('May | | report.', 'May not report.'), ('May report.', 'May not report.'),
                         ('May, | report.', 'Shall not report.'), ('May, report.', 'Must, report.'), ('If x < 5 > report.', 'If x < 9 > report.'),
                         ('May](not) report.', 'May report.'), ('[May](not) report.', 'May report.'), ('At 1.5 report.', 'At 15 report.'), ('Article 3(1) report.', 'Article 31 report.'),
                         ('It is now here.', 'It is nowhere.'), ('It is now|here.', 'It is nowhere.'), (f'See [Article 2]({url}) now.', 'See Article 3 now.'),
                         (f'See [Article 2]({url}) now.', 'See now.'), ('| Report. Daily.', 'Daily.'), ('Report incidents.', 'Report incident'),
                         ('Report.', '|'), ('Report.', 'Report. Daily.'), ('Report.', 'Report. |'), ('Report now.', 'Report<br>now.'),
                         # code left behind a quotation would hide the removed tail
                         ('Report it now.<br> Unless exempt.', 'Report it now.<br>'), ('Report it now. | Unless exempt.', 'Report it now. |'),
                         (f'(a) {logs} (b) Delete data.', f'(a) Delete data. (b) {clean}'), ('(a) Keep\nlogs| now. (b) Delete data.', '(a) Delete data. (b) Keep logs now.'),
                         ('(a) Keep ( 1 )| logs. (b) Delete.', '(a) Delete. (b) Keep (1) logs.'), (f'(a) {logs} (b) {logs} (c) Delete.', f'(a) {clean} (b) Delete. (c) {clean}')]:
            G, _ = self.dirty(old, next(w for w in old.split() if any(map(str.isalnum, w))))
            with self.subTest(old=old, new=new), self.assertRaisesRegex(ValueError, 'layout code or a tail only'):
                r.apply(G, [self.bundle(G, fx.A, (old, new))], g.sha('second'))
        for old, new in [(f'May[(15)]({url}). | Report. At once.', 'May(15). Report. At once.'), ('May<br>| | Report. At\nonce.', 'May Report. At once.'),
                         (rf'[(\*)]({url}) May. | Report. At once.', '(*) May. Report. At once.'), ('May. Report. At once. ELI: x ISSN 1', 'May. Report. At once.'), ('| May. | Report.', 'May. Report.')]:
            G, rev = self.dirty(old, 'Report.')
            a = old.index('Report.')
            b = new.index('Report.')
            with self.subTest(old=old):
                r.apply(G, [self.bundle(G, fx.A, *[x for x in ((old[:a], new[:b]), (old[a + 7:], new[b + 7:])) if x[0] != x[1]])], g.sha('second'))
                self.assertEqual((G.nodes[fx.A][1]['text'], G.nodes[rev][1]['status']), (new, 'confirmed'))

    def test_an_opening_goes_to_its_own_point(self):
        """"3. Training:" was stored at the end of point 2 and belongs in front of the first unit of point 3."""
        def graph(donor, receiver, third='Conditions for making reports.'):
            body = {fx.A: donor, fx.B: third, fx.A + '-subunit-1': receiver, fx.C: 'Training is a national matter.'}
            data = {'units': [{'text': t} for t in body.values()]}
            units = {ref: dict(i=0, ptr=f'/units/{n}', doc=ref.split('/')[0], local=ref.split('/')[1], type='article_paragraph', text=t, locator=f'Article {n + 1}')
                     for n, (ref, t) in enumerate(body.items())}
            G = g.materialize([data], [g.source('fixture.json', data)], units, {}, [], [], {})
            g.seal(G, g.sha('baseline'), None, {})
            return G
        point = fx.A + '-subunit-1'
        front = lambda words, **change: [dict(dict(start=0, end=0, before_sha256=g.sha(''), after=words), **change)]
        cut = ((' | 3. Training:', ''),)
        G = graph('Supply of water. | 3. Training:', 'Systems for access to schools.')
        row = fx.relation(G, src=point, dst=fx.B)
        row['proposal']['evidence'][0].update(quote='Systems for access to schools.', quote_sha256=g.sha('Systems for access to schools.'), char_start=0, char_end=30)
        r.apply(G, [fx.review(row)], g.sha('first'))
        fx.finish(G, g.sha('first'))
        rev = next(u for u, (k, p) in G.nodes.items() if k == 'RelationAssertion')
        kept = g.enc(G.nodes[rev])
        rows = [self.bundle(G, fx.A, *cut), self.bundle(G, point, edits=front('3. Training:\n'))]
        r.apply(G, rows, g.sha('second'))
        self.assertEqual((G.nodes[fx.A][1]['text'], G.nodes[point][1]['text']), ('Supply of water.', '3. Training:\nSystems for access to schools.'))
        self.assertEqual(g.enc(G.nodes[rev]), kept)  # a quotation of the whole earlier text stays
        fx.finish(G, g.sha('second'))
        with tempfile.TemporaryDirectory() as tmp:
            g.store(G, Path(tmp) / 'x.rl')
            self.assertEqual(g.open_graph(Path(tmp) / 'x.rl').nodes[point][1]['text'][:12], '3. Training:')
        H = graph('Supply of water. | 3. Training:', 'Systems for schools.')  # the opening of the next point does not qualify the quotation before it
        row = fx.relation(H, src=fx.A, dst=fx.B)
        row['proposal']['evidence'][0].update(quote='Supply of water', quote_sha256=g.sha('Supply of water'), char_start=0, char_end=15)
        row['sources'][0] = fx.source(H, fx.A, 'Supply of water.')
        r.apply(H, [fx.review(row)], g.sha('first'))
        fx.finish(H, g.sha('first'))
        r.apply(H, [self.bundle(H, fx.A, *cut), self.bundle(H, point, edits=front('3. Training:\n'))], g.sha('second'))
        self.assertEqual(len(fx.projections(H)), 1)
        # the end of a sentence that looks like an opening still counts as a shortened quotation
        anchor = dict(quote='Report it by', details='{}')
        for text, end, kept in (('Report it by 2. August except here:', 12, False), ('Report it by then. | 3. Training:', 18, True), ('Report it by then. 3. Training:', 18, False)):
            edit = [dict(start=end, end=len(text), before_sha256=g.sha(text[end:]), after='')]
            with self.subTest(text=text):
                self.assertEqual(r._unaffected(text, [dict(anchor, quote=text[:end].rstrip('.'))], edit, text[:end]), kept)
        for name, donor, edits, words, message in [
                ('lost', 'Water. | 3. Training:', cut, None, 'leave one unit'), ('invented', 'Water. | 3. Training:', None, '3. Training:\n', 'leave one unit'),
                ('changed', 'Water. | 3. Training:', cut, '3. Work:\n', 'leave one unit'), ('no opening', 'Water. | not', ((' | not', ''),), 'Not\n', 'layout code'),
                ('sentence', 'Water. | 3. Be good. Training:', ((' | 3. Be good. Training:', ''),), '3. Be good. Training:\n', 'layout code'),
                ('letters', 'Water. | 3. Training; work:', ((' | 3. Training; work:', ''),), '3. Training; work:\n', 'layout code'),
                ('long number', 'Water. | 103. Training:', ((' | 103. Training:', ''),), '103. Training:\n', 'layout code'),
                ('end of a sentence', 'Report it by 2. August except here:', ((' 2. August except here:', ''),), '2. August except here:\n', 'own line'),
                ('unfinished', 'Report it under Article | 12. Providers must:', ((' | 12. Providers must:', ''),), '12. Providers must:\n', 'own line'),
                ('word joined', 'Water. | 3. Training:', cut, '3. Training:', 'layout code'), ('code left', 'Water. | 3. Training:', cut, '3. Training: | ', 'layout code')]:
            H = graph(donor, 'Systems for schools.')
            rows = ([self.bundle(H, fx.A, *edits)] if edits else []) + ([self.bundle(H, point, edits=front(words))] if words else [])
            with self.subTest(name), self.assertRaisesRegex(ValueError, message):
                r.apply(H, rows, g.sha('second'))
        H = graph('Water. | 3. Training:', 'Systems for schools.', 'Reports.')
        donor = self.bundle(H, fx.A, *cut)
        for rows in ([donor, self.bundle(H, point, edits=front('3. Training:\n')), self.bundle(H, fx.B, edits=front('3. Training:\n'))],  # two receivers
                     [donor, self.bundle(H, point, edits=front('3. Training:\n'), name='page-footer')],                                    # another kind of error
                     [donor, self.bundle(H, fx.C, edits=front('3. Training:\n'))]):                                                          # another act
            with self.assertRaisesRegex(ValueError, 'leave one unit'):
                r.apply(H, rows, g.sha('second'))
        for edits in (front('3. Training:\n') * 2, front('3. Training:\n', before_sha256=g.sha('S')), front('3. Training:\n', start=5, end=5, before_sha256=g.sha('')), front(''), front('\n'), front('\xa0')):
            with self.subTest(edits=edits), self.assertRaisesRegex(ValueError, 'correction span'):
                r.apply(H, [donor, self.bundle(H, point, edits=edits)], g.sha('second'))

    def test_odd_text_is_read_in_linear_time(self):
        self.assertEqual(r._plain('[' + r'\a' * 4000), '[' + r'\a' * 4000)

    def test_old_anchor_without_position(self):
        text = 'Alpha rule. | Beta. Alpha rule. Gamma.'
        anchor = dict(quote='Alpha rule.', details='{}')
        for start, end, after, kept in [(12, 14, '', True), (20, 31, '', False), (0, 11, '', False), (31, 38, '', False)]:
            edits = [dict(start=start, end=end, before_sha256=g.sha(text[start:end]), after=after)]
            with self.subTest(start=start):
                self.assertEqual(r._unaffected(text, [anchor], edits, r._splice(text, edits)), kept)
        self.assertFalse(r._unaffected(text, [dict(quote='Not there.', details='{}')], [], text))

    def nested(self, parent, child):
        part = fx.A + '-subunit-1'
        body = {fx.A: parent, part: child, fx.C: 'Conditions for making reports.'}
        data = {'units': [{'text': t} for t in body.values()], 'h': [{}]}
        units = {ref: dict(i=0, ptr=f'/units/{n}', doc=ref.split('/')[0], local=ref.split('/')[1], type='article_paragraph', text=t, locator=f'Article {n + 1}')
                 for n, (ref, t) in enumerate(body.items())}
        G = g.materialize([data], [g.source('fixture.json', data)], units, {}, [dict(i=0, ptr='/h/0', src=part, dst=fx.A)], [], {})
        g.seal(G, g.sha('baseline'), None, {})
        return G, part

    def test_copies_stay_in_place(self):
        G, part = self.nested('(a) Keep logs| for one year. (b) | Delete data.', 'Keep logs| for one year.')
        before = G.fingerprint()
        for rows in ([self.bundle(G, fx.A, ('|', ''), ('| Delete', 'Delete'))], [self.bundle(G, part, ('|', ''))]):  # only the parent; only the child
            with self.assertRaisesRegex(ValueError, 'overlap'):
                r.apply(G, rows, g.sha('second'))
            self.assertEqual(G.fingerprint(), before)
        for parent, child, above, below in [
                ('(a) Keep logs for one year. (b) | Delete.', 'Keep logs for one year.', [('| ', '')], [(' for one year.', '')]),  # a tail cut in the child only
                ('(a) Keep | logs for one year.', 'Keep logs for one year.', [('| ', ''), (' for one year.', '')], None),           # in the parent only
                ('(a) Keep logs for one year.', 'Keep | logs for one year.', None, [('| ', ''), (' for one year.', '')]),
                ('(a) Keep ( 1 ) logs for one year. (b) | Delete.', 'Keep (1) logs for one year.', [('| ', '')], [(' for one year.', '')]),  # spaced number
                ('Keep logs. (a) Keep| logs.', 'Keep| logs.', [(' Keep| logs.', '')], [('|', '')])]:                               # the parent loses one of two copies
            H, section = self.nested(parent, child)
            rows = [self.bundle(H, ref, *pairs) for ref, pairs in ((fx.A, above), (section, below)) if pairs]
            with self.subTest(parent=parent, child=child), self.assertRaisesRegex(ValueError, 'overlap'):
                r.apply(H, rows, g.sha('second'))
        for parent, child, above, below in [
                ('(a) Keep logs. ELI: x', 'Keep logs. ELI: x', [(' ELI: x', '')], [(' ELI: x', '')]),
                ('(a) Keep| logs. ELI: x', 'Keep| logs.', [('|', ''), (' ELI: x', '')], [('|', '')])]:  # a footer in both or in the parent only
            H, section = self.nested(parent, child)
            r.apply(H, [self.bundle(H, fx.A, *above), self.bundle(H, section, *below)], g.sha('second'))
            self.assertEqual((H.nodes[fx.A][1]['text'], H.nodes[section][1]['text']), ('(a) Keep logs.', 'Keep logs.'))
        r.apply(G, [self.bundle(G, fx.A, ('|', ''), ('| Delete', 'Delete')), self.bundle(G, part, ('|', ''))], g.sha('second'))
        self.assertEqual((G.nodes[fx.A][1]['text'], G.nodes[part][1]['text']),
                         ('(a) Keep logs for one year. (b) Delete data.', 'Keep logs for one year.'))
        G, part = self.nested('(a) | | Keep logs. (b) Delete.', '| Keep logs.')  # one edit crosses the beginning of the copy
        r.apply(G, [self.bundle(G, fx.A, ('| | ', '')), self.bundle(G, part, ('| ', ''))], g.sha('second'))
        self.assertEqual(G.nodes[fx.A][1]['text'], '(a) Keep logs. (b) Delete.')

    def test_a_release_of_bundles_only_can_be_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            before, after = Path(tmp) / 'before.rl', Path(tmp) / 'after.rl'
            G, parent = join.parent(before)
            order = join.order(G, parent, [self.bundle(G, fx.A, (' in three cases.', ''))], [])
            order.update(version='1.0.1', notes=order['notes'].replace('v1.1.0', 'v1.0.1'))
            order = test_batch.seal({k: v for k, v in order.items() if k not in ('qa', 'operation_id')})
            new, want = batch.extend(before, order, parent), delta_reader.expected(order)
            g.store(new, after)
            self.assertEqual(delta_reader.verify(after, join.manifest(after, order, passed(new, order)), order, want)['uid'], fx.A)

            class Altered(Reader):  # right event and digest, wrong text
                def resolve_unit(self, ref):
                    return dict(super().resolve_unit(ref), text='Apply Article 3', text_sha256=g.sha('Apply Article 3'))
            with Altered(after, join.manifest(after, order, passed(new, order))) as client, self.assertRaisesRegex(ValueError, 'text drift'):
                delta_reader._nonpositive(client, want, order['revisions'][0])

    def test_the_old_form_stays_strict(self):
        G, _ = self.dirty('Apply Article 2 in three cases. Wrong word.', 'Article 2')
        with self.assertRaisesRegex(ValueError, 'explicit replacement'):
            r.apply(G, [fx.repair(G, fx.A, 'Wrong', 'Right', incident=r.incident(G, fx.A))], g.sha('second'))

    def test_malformed_edits(self):
        G, _ = self.dirty('| (a) | Apply Article 2 in three cases. |', 'Article 2')
        good = self.bundle(G, fx.A, ('| (a) | ', '(a) '), (' |', ''))['proposal']['edits']
        text, (first, last) = G.nodes[fx.A][1]['text'], good
        # every other edit is sound, so that each case fails for its own reason
        for edits in ([], good[::-1], [first, first, last], [dict(first, before_sha256='0' * 64), last], [dict(first, end=0), last],
                      [first, dict(last, end=999)], [dict(first, start=True), last], [dict(first, note='x'), last],
                      [first, dict(start=15, end=16, before_sha256=g.sha(text[15:16]), after=text[15:16]), last],
                      [dict(start=0, end=len(text), before_sha256=g.sha(text), after='')]):
            with self.subTest(edits=edits), self.assertRaisesRegex(ValueError, 'edit|correction|layout code'):
                r.apply(G, [self.bundle(G, fx.A, edits=edits)], g.sha('second'))
        H, _ = self.dirty('Apply Article 2.', 'Article 2')  # two edits that cancel each other
        with self.assertRaisesRegex(ValueError, 'layout code'):
            r.apply(H, [self.bundle(H, fx.A, edits=[dict(start=0, end=1, before_sha256=g.sha('A'), after=''),
                                                    dict(start=1, end=2, before_sha256=g.sha('p'), after='Ap')])], g.sha('second'))
        for change in (dict(bundle='X'), dict(bundle=None), dict(before='a'), dict(incident=[])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.apply(G, [self.bundle(G, fx.A, ('| (a) | ', '(a) '), (' |', ''), **change)], g.sha('second'))
        wrong = self.bundle(G, fx.A, ('| (a) | ', '(a) '), (' |', ''))
        wrong['sources'][0] = fx.source(G, fx.A, 'Another sentence.')
        with self.assertRaisesRegex(ValueError, 'original OJ witness'):
            r.apply(G, [fx.review(wrong)], g.sha('second'))

    def test_one_issue_per_kind_of_error_and_act(self):
        G = self.G
        rows = [self.bundle(G, ref, (word, 'Xx')) for ref, word in ((fx.A, 'Apply'), (fx.B, 'Report'), (fx.C, 'making'))]
        other = self.bundle(G, fx.CITE, ('Having', 'Xx'), name='page-footer')
        scopes = batch.revision_scopes([*rows, other])
        a, b, c, d = (scopes[x['issue_key']] for x in (*rows, other))
        self.assertEqual(a, b)
        self.assertEqual(len({a, c, d}), 3)  # another act and another kind of error
        single = fx.repair(G)
        self.assertEqual(batch.revision_scopes([single]), {single['issue_key']: single['issue_key']})
        with self.assertRaisesRegex(ValueError, 'bundle'):
            batch.revision_scopes([dict(rows[0], proposal={k: v for k, v in rows[0]['proposal'].items() if k != 'bundle'})])
        repair = dict(action='replace', issue_key='relation', prior=dict(uid=self.rev), proposal={})
        self.assertEqual(batch.revision_scopes([*rows, repair])['relation'], a)

    def test_official_reference_in_a_corrected_passage_but_no_other_address(self):
        G, _ = self.dirty('Apply Article 2. (see [note](https://example.test/a))', 'Article 2')
        r._public(self.bundle(G, fx.A, ('[note](https://example.test/a)', 'ELI: http://data.europa.eu/eli/reg/2024/1689/oj')) | dict(
            proposal=None, sources=[fx.source(G, fx.A, 'Apply Article 2. (ELI: http://data.europa.eu/eli/reg/2024/1689/oj)')]))
        eli = 'http://data.europa.eu/eli/reg/2024/1689/oj'
        for end in (').', ').’;', ').’;"', '’.', ');’,'):
            delta.public_json(dict(quote='(OJ L, ELI: ' + eli + end), change_evidence=True)
        for end in (').’;x', '/private', '?a=b', '#note', ').’;/x', ')))))))', '@host.test'):
            with self.subTest(end=end), self.assertRaisesRegex(ValueError, 'private or unsafe'):
                delta.public_json(dict(quote='(OJ L, ELI: ' + eli + end), change_evidence=True)
        with self.assertRaisesRegex(ValueError, 'private or unsafe'):
            delta.public_json(dict(reason=eli), change_evidence=True)  # an explanation is no quotation
        with self.assertRaisesRegex(ValueError, 'private or unsafe'):
            r._public(self.bundle(G, fx.A, ('Apply', 'Use')))  # the corrected unit would still contain the foreign address


if __name__ == '__main__':
    unittest.main()
