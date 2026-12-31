"""Local admission fixtures only, never submissions or evidence of review."""
from copy import deepcopy
import json
import unittest

import delta as d
import test_delta as fx


def validate(r):
    return d.validate(fx.project(r), fx.PREV, fx.REG, fx.TEXT)


def guidance(code='52023XC0914(01)', published='2023-09-14'):
    r = fx.linked(True)
    r = json.loads(json.dumps(r).replace('52027XC09999', code))
    meta = r['instrument']['metadata']
    meta.update(publication_date=published, document_date=published)
    for p in r['cross']['pairs']:
        p['document_pair'].sort()
    return r


class Guidance(unittest.TestCase):
    def test_numeric_publication_date_is_not_a_serial(self):
        for code, day in [('52023XC0914(01)', '14'), ('52023XC0918(01)', '18')]:
            with self.subTest(code=code):
                self.assertIsNone(validate(guidance(code, '2023-09-'+day)))
                self.assertEqual(d.expression(f'celex:{code}@oj:eng'), (code, 'en'))
        for code in ('52023XC0931(01)', '52023XC0914(00)', '52023XC0914(1)',
                     '52023XC1014(01)', '52023XC0914', '52023XC091401', '52023XC0914%2801%29'):
            with self.subTest(code=code), self.assertRaises(ValueError):
                validate(guidance(code))
        with self.assertRaisesRegex(ValueError, 'publication date'):
            validate(guidance(published='2023-09-18'))

    def test_exact_url_and_alias(self):
        r = guidance()
        r['official_url'] = r['official_url'].replace('0914', '0918')
        with self.assertRaisesRegex(ValueError, 'official_url'):
            validate(r)
        with self.assertRaisesRegex(ValueError, 'already registered'):
            validate(guidance('52026XC06013', '2026-11-17'))
        self.assertEqual(d.work(fx.OTHER), d.work('celex:52026XC06013@oj:eng'))

    def test_exact_xhtml_only(self):
        r = guidance()
        url = ('https://publications.europa.eu/resource/cellar/'
               '183d538e-5299-11ee-9220-01aa75ed71a1.0006.03/DOC_1')
        source(r, url, 'f4f9ca965ed4d5f2635cfce89c2b66d04a39ec6a406d11e8694717179d43fb01')
        self.assertIsNone(validate(r))
        for changed in (url.replace('0006', '0004'), url + '#other', url + '?language=de'):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError, 'official_url'):
                source(r, changed, r['source_sha256'])
                validate(r)
        with self.assertRaisesRegex(ValueError, 'source_sha256'):
            source(r, url, 'a'*64)
            validate(r)

    def test_final_without_celex(self):
        for key in ('enisa-guidance:ISBN9789292047047-V1.0@final:eng',
                    'commission-guidance:C2025-5053-FINAL@final:eng'):
            r = final(key)
            with self.subTest(key=key):
                self.assertEqual((None, 'en'), d.expression(key))
                self.assertIsNone(validate(r))
                self.assertNotEqual(d.work(key), d.work(fx.OTHER))
                meta = r['instrument']['metadata']
                for field, value in [('celex', '52025XC05053'), ('document_date', '2025-01-01'),
                                     ('akn4eu_document_name', 'REG')]:
                    with self.subTest(field=field), self.assertRaises(ValueError):
                        bad = deepcopy(r)
                        bad['instrument']['metadata'][field] = value
                        validate(bad)
                for url in (r['official_url'] + '?extra=1', fx.example(True)['official_url'],
                            'https://ec.europa.eu/newsroom/dae/redirection/document/112367'):
                    with self.subTest(url=url), self.assertRaisesRegex(ValueError, 'official_url'):
                        bad = deepcopy(r)
                        source(bad, url, r['source_sha256'])
                        validate(bad)
                with self.assertRaisesRegex(ValueError, 'source_sha256'):
                    source(r, r['official_url'], 'a'*64)
                    validate(r)
        # A new final identifier is valid syntax, not authority to reuse a registered file.
        new = key.replace('5053', '9999')
        self.assertEqual(d.expression(new), (None, 'en'))
        with self.assertRaises(ValueError):
            validate(final(new))
        for bad in (key.replace('FINAL', 'DRAFT'), key.replace('5053', '09999'),
                    key.replace('eng', 'deu'), key.replace('final:', 'oj:')):
            with self.assertRaisesRegex(ValueError, 'expression'):
                d.expression(bad)


def source(r, url, digest):
    r.update(official_url=url, source_sha256=digest)
    r['publication']['source_sha256'] = digest
    r['instrument']['metadata']['source_attributions']['records'][0].update(
        official_url=url, source_sha256=digest)


def final(key):
    r = fx.linked(True)
    r = json.loads(json.dumps(r).replace(r['document_key'], key))
    m = r['instrument']['metadata']
    m.update(celex=None, akn4eu_document_name='COMMUNIC',
             document_date='2025-07-29', publication_date='2025-07-29')
    if key.startswith('enisa-guidance:'):
        m.update(akn4eu_document_name='REPORT', document_date='2025-06-26', publication_date='2025-06-26')
        m['source_attributions']['records'][0]['provider'] = 'European Union Agency for Cybersecurity'
        source(r, 'https://www.enisa.europa.eu/sites/default/files/2025-06/'
               'ENISA_Technical_implementation_guidance_on_cybersecurity_risk_management_measures_version_1.0.pdf',
               'f03186edb047ece269ab9deeb3f0ec6172582ccc577617f0eb79e9bf96a7021b')
    else:
        source(r, 'https://ec.europa.eu/newsroom/dae/redirection/document/112455',
               'fe39f41d061184a913c32f1f92aaaa30a096858fa168c6053e22a19eef58910e')
    for p in r['cross']['pairs']:
        p['document_pair'].sort()
    return r


def unnumbered(annex=False):
    r = guidance()
    local = 'annex-table-A' if annex else 'guidance-unnumbered-001'
    r = json.loads(json.dumps(r).replace('guidance-point-001', local).replace('Point 1', 'Table A, first row'))
    i = r['instrument']
    n = i['nodes'][0]
    n['guidance_point_number'] = None
    if annex:
        n['type'] = 'annex_point'
        i['canonical_edges'][0].update(source_type='annex_point', family='annex_to_provision',
                                       relation='gives_effect_to')
    return r


class Units(unittest.TestCase):
    def test_technical_ids_not_printed_numbers(self):
        for annex in (True, False):
            with self.subTest(annex=annex):
                r = unnumbered(annex)
                self.assertIsNone(validate(r))
                i = r['instrument']
                i['nodes'][0]['guidance_point_number'] = 1
                with self.assertRaisesRegex(ValueError, 'guidance'):
                    validate(r)
                i['nodes'][0]['guidance_point_number'] = None
                i['canonical_edges'][0]['legal_effect'] = 'binding'
                with self.assertRaisesRegex(ValueError, 'legal effect'):
                    validate(r)
        for local in ('guidance-unnumbered-000', 'guidance-unnumbered-01', 'guidance-point-001'):
            with self.subTest(local=local), self.assertRaisesRegex(ValueError, 'guidance'):
                validate(json.loads(json.dumps(unnumbered()).replace('guidance-unnumbered-001', local)))


def cited(literal):
    r = fx.linked(True)
    i = r['instrument']
    n = i['nodes'][1]
    text = 'See the publication (' + literal + ').'
    n.update(text=text, text_sha256=d.sha(text))
    e = i['canonical_edges'][0]
    e['target_quote'] = text
    e['evidence_anchors'][1].update(quote_verbatim=text, quote_sha256=d.sha(text), char_end=len(text))
    r['cross']['edges'][0]['evidence'][0] = fx.evidence(n['canonical_ref'], 'guidance_source', text, n['locator'])
    return r


class Evidence(unittest.TestCase):
    def test_only_literal_official_references_with_verified_slices(self):
        eli = 'http://data.europa.eu/eli/reg_del/2023/2450/oj'
        for literal in (eli, 'https://data.europa.eu/eli/C/2025/4990/oj',
                        'https://www.enisa.europa.eu/publications/nis2-technical-implementation-guidance',
                        'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:52023XC0914(01)'):
            with self.subTest(literal=literal):
                r = cited(literal)
                self.assertIsNone(validate(r))
                r['instrument']['canonical_edges'][0]['reasoning'] += ' ' + literal
                with self.assertRaisesRegex(ValueError, 'private|unsafe'):
                    validate(r)
        for bad in (eli+'?a=1', eli+'/../x', eli+'#x', eli+'%0a', eli+'@other.invalid', eli+'.x',
                    eli+' extra@example.invalid', eli.replace('.eu/', '.eu.invalid/'),
                    eli.replace('data.', 'u@data.'), 'https://example.invalid/',
                    'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32016R0679&next=1',
                    'https://www.enisa.europa.eu/other', 'http%3A//data.europa.eu/eli/C/2025/4990/oj',
                    '%2525252Fhome%2525252Fname%2525252Fnotes'):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'private|unsafe'):
                validate(cited(bad))
        r = cited(eli)
        r['cross']['edges'][0]['evidence'][0]['char_start'] = 1
        with self.assertRaisesRegex(ValueError, 'offsets'):
            validate(r)

# Public identifiers for checking syntax and official routes. All relationships,
# evidence text and reviews below are synthetic, NOT claims about these judgments.
DE = [
    ('BGH', 'VI ZR 10/24', '2024-11-18', 'ECLI:DE:BGH:2024:181124UVIZR10.24.0',
     'https://www.bundesgerichtshof.de/SharedDocs/Entscheidungen/DE/Zivilsenate/VI_ZS/2024/'
     'VI_ZR__10-24A.pdf?__blob=publicationFile&v=1'),
    ('BAG', '8 AZR 117/24', '2025-06-05', 'ECLI:DE:BAG:2025:050625.U.8AZR117.24.0',
     'https://www.bundesarbeitsgericht.de/entscheidung/8-azr-117-24/'),
    ('BVerwG', '10 C 4.20', '2022-02-25', 'ECLI:DE:BVerwG:2022:250222U10C4.20.0',
     'https://www.bverwg.de/entscheidungen/pdf/250222U10C4.20.0.pdf'),
]


def german(index=0):
    court, docket, day, ecli, url = DE[index]
    r = fx.judicial()
    i = r['instrument']
    n = i['case_law'][0]
    text = 'Dies ist ein synthetischer Test ohne rechtliche Bedeutung.'
    local = 'judgment-' + ecli
    n.update(id=local, canonical_ref=r['document_key']+'/'+local, text=text,
             text_sha256=d.sha(text), locator='Rn. 7')
    n['decision'].pop('celex')
    n['decision'].update(court=court, ecli=ecli, decision_date=day, docket=docket,
                         decision_type='judgment', source_language='de', analysis_language='en',
                         official_url=url, holding='A synthetic test holding.',
                         procedural_posture='A synthetic appeal.', notice='Court source, test only.')
    e = i['canonical_edges'][1]
    e.update(source=local, source_canonical_ref=n['canonical_ref'], source_quote=text)
    e['evidence_anchors'][0].update(node_id=local, canonical_ref=n['canonical_ref'],
        quote_verbatim=text, quote_sha256=d.sha(text), char_end=len(text), source_pinpoint=n['locator'],
        source_attribution_id=local)
    return fx.project(r)


class Judgments(unittest.TestCase):
    def test_de_routes_and_exact_evidence(self):
        for k, (court, docket, day, ecli, url) in enumerate(DE):
            with self.subTest(court=court):
                r = german(k)
                self.assertIsNone(validate(r))
                n = r['instrument']['case_law'][0]
                for field, value in [('docket', docket+'1'), ('decision_date', day[:-2]+'01'),
                        ('court', 'Other'), ('ecli', ecli.replace(':DE:', ':EU:')),
                        ('celex', '62024CJ0001'), ('source_language', 'en'),
                        ('analysis_language', 'de'), ('holding', n['text']), ('decision_type', 'order'),
                        ('official_url', url+'#frames'), ('official_url', url.replace('.de/', '.de.invalid/')),
                        ('official_url', url.replace('https://', 'https://user@')),
                        ('official_url', 'https://openjur.de/'), ('official_url', DE[(k+1)%len(DE)][4])]:
                    with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                        bad = deepcopy(r)
                        bad['instrument']['case_law'][0]['decision'][field] = value
                        validate(bad)
                e = r['instrument']['canonical_edges'][1]
                e['source_quote'] = 'This is a synthetic test without legal significance.'
                e['evidence_anchors'][0].update(quote_verbatim=e['source_quote'],
                    quote_sha256=d.sha(e['source_quote']), char_end=len(e['source_quote']))
                with self.assertRaisesRegex(ValueError, 'offsets'):
                    validate(r)

    def test_no_de_eu_validity_ruling_or_wrong_scope(self):
        for change, gate in [(dict(relation='reviews_validity_of', validity_outcome='invalid'), 'validity'),
                             (dict(scope='intra_expression'), 'scope'),
                             (dict(assertion_mode='analytical'), 'mode')]:
            r = german()
            r['instrument']['canonical_edges'][1].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, gate):
                validate(r)

    def test_de_dedup_without_changing_original_identifier(self):
        n = german()['instrument']['case_law'][0]
        meta = fx.judicial()['instrument']['metadata']
        seen = set()
        d.judgment(n, seen, meta)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            d.judgment(n, seen, meta)
        other = deepcopy(n)
        other['decision']['ecli'] = other['decision']['ecli'][:-1] + '1'
        other['id'] = 'judgment-' + other['decision']['ecli']
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            d.judgment(other, seen, meta)

    def test_eu_filing_year_and_case_number(self):
        r = fx.judicial()
        n = r['instrument']['case_law'][0]
        n['decision'].update(docket='C-9999/27', decision_type='judgment',
                             source_language='en', analysis_language='en')
        self.assertIsNone(validate(r))
        for court, suffix in [('C', ''), ('T', '')]:
            case = json.loads(json.dumps(r).replace('62027CJ9999', '62026'+court+'J9999')
                              .replace('ECLI:EU:C:', 'ECLI:EU:'+court+':'))
            info = case['instrument']['case_law'][0]['decision']
            info.update(court=court, docket=court+'-9999/26'+suffix)
            self.assertIsNone(validate(case))
            for k, v in [('docket', 'C-9999/27'), ('ecli', f'ECLI:EU:{court}:2027:0'),
                         ('decision_type', 'opinion'), ('source_language', 'de')]:
                with self.subTest(court=court, field=k), self.assertRaises(ValueError):
                    bad = deepcopy(case)
                    bad['instrument']['case_law'][0]['decision'][k] = v
                    validate(bad)
        for text in ['62028CJ9999', '62027CO9999', '62027CJ0000']:
            with self.subTest(celex=text), self.assertRaisesRegex(ValueError, 'CELEX'):
                validate(json.loads(json.dumps(fx.judicial()).replace('62027CJ9999', text)))

    def test_existing_decisions_are_not_new_nodes(self):
        for r, ref in [(german(), 'case-BGH-VIZR10-24'), (fx.judicial(), 'judgment-62027CJ9999'),
                       (fx.judicial(), 'case-ECLI-EU-C-2027-9999')]:
            with self.subTest(local=ref), self.assertRaisesRegex(ValueError, 'already registered'):
                d.validate(r, fx.PREV, fx.REG, {**fx.TEXT, fx.OLD + '/' + ref: 'Different selection.'})
        r = fx.judicial()
        for existing in ({'ecli': 'ECLI:EU:C:2027:9999', 'celex': ''},
                         {'ecli': 'ECLI:EU:C:2027:1', 'celex': '62027CJ9999'}):
            with self.subTest(existing=existing), self.assertRaisesRegex(ValueError, 'already registered'):
                d.validate(r, fx.PREV, fx.REG, fx.TEXT, existing_judgments=[existing])

class IdentityBoundaries(unittest.TestCase):
    def test_notice_serial_not_backfilled_for_pre_act_by_act_oj(self):
        with self.assertRaisesRegex(ValueError, 'expression'):
            d.expression('celex:52022XC00001@oj:eng')
        for code, day in [('52023XC00914', '2023-09-14'), ('52025XC04990', '2026-01-10')]:
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, 'publication date'):
                validate(guidance(code, day))

    def test_evidence_url_has_a_recognised_celex_shape(self):
        for bad in ('52023ZZ1000', '62024QJ1234', '32016R00679', '52023XC0914(00)'):
            with self.subTest(code=bad), self.assertRaisesRegex(ValueError, 'private|unsafe'):
                validate(cited('https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:'+bad))

    def test_all_pdf_pins_are_unique(self):
        self.assertEqual(len({v[0] for v in d.FINAL_GUIDANCE.values()}), len(d.FINAL_GUIDANCE))
        self.assertEqual(len({v[1] for v in d.FINAL_GUIDANCE.values()}), len(d.FINAL_GUIDANCE))
        for key, (url, digest, date) in d.FINAL_GUIDANCE.items():
            r = final(key)
            source(r, url, digest)
            r['instrument']['metadata'].update(document_date=date, publication_date=date)
            with self.subTest(key=key):
                self.assertIsNone(validate(r))

    def test_all_xhtml_pins_are_celex_and_language_specific(self):
        for code, (suffix, digest) in d.XHTML.items():
            with self.subTest(code=code):
                url = d.CELLAR + suffix
                self.assertIsNone(d.official(f'celex:{code}@oj:eng', url))
                with self.assertRaisesRegex(ValueError, 'official_url'):
                    d.official(f'celex:{code}@oj:deu', url)
                with self.assertRaisesRegex(ValueError, 'official_url'):
                    d.official('celex:32027R9999@oj:eng', url)
