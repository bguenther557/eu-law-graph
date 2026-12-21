"""Synthetic scoped revisions only. No official records, reviews or network."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import delta
import graph as g
import revisions as r
import test_revisions as f

DOC = 'celex:32024R9997@oj:eng'
POINT, HEADER = DOC + '/point', DOC + '/header'
CELLAR = ('synthetic-item', g.sha('test bytes'), '2024-06-01')
FLAGS = ('public', 'official_verified', 'privacy_checked', 'rights_cleared')


def source(G, ref, quote=None):
    return dict(f.source(G, ref, quote), official_url=delta.CELLAR + CELLAR[0], source_sha256=CELLAR[1])


def pin(row):
    proposal = {k: v for k, v in row['proposal'].items() if k != 'review'}
    sources = [{k: v for k, v in w.items() if k not in FLAGS} for w in row['sources']]
    return g.digest([row['action'], row['prior'], proposal, sources, row['as_of']])


class Support(unittest.TestCase):
    def bind(self, G, rows, **extra):
        pins = {row['prior']['uid']: (pin(row), g.digest(G.nodes[row['prior']['origin']][1]))
                for row in rows}
        self.enterContext(patch.multiple(
            r, create=True, _ERRATA_PREDECESSOR=G.fingerprint(), _ERRATA=pins,
            _ERRATA_XHTML={'32024R9997': CELLAR}, **extra))
        self.G, self.rows = G, rows

    def reject(self, rows, message=None):
        old = self.G.fingerprint()
        guard = self.assertRaisesRegex(ValueError, message) if message else self.assertRaises(ValueError)
        with guard:
            r.apply(self.G, rows, f.OP)
        self.assertEqual(self.G.fingerprint(), old)

    def locators(self):
        data = dict(units=[dict(text='One branch.'),
                           dict(text='A heading.', akn4eu_headerofannex_ref='OLD')])
        units = {ref: dict(doc=DOC, local=ref.split('/')[1], i=0, ptr=f'/units/{i}',
                            locator=f'Unit {i}', text=data['units'][i]['text'], type='annex_point')
                 for i, ref in enumerate((POINT, HEADER))}
        G = g.materialize([data], [g.source('units.json', data)], units, {}, [], [], {})
        g.seal(G, g.sha('baseline'), None, {})
        rows = [f.request(G, 'locator_correction', ref,
                          dict(field=field, before=old, after=new, incident=[],
                               application='Only the printed address changes.'), [source(G, ref)])
                for ref, field, old, new in [(POINT, 'locator', 'Unit 0', 'Unit (a)(i)'),
                                             (HEADER, 'annex_header_ref', 'OLD', 'NEW')]]
        self.bind(G, rows)
        return data

    def test_locator_overlays_are_not_text_splices(self):
        data = self.locators()
        G = self.G
        original = deepcopy(G.nodes)
        r.apply(G, self.rows, f.OP)
        point, header = (G.nodes[ref][1] for ref in (POINT, HEADER))
        self.assertEqual((point['locator'], point['original_locator']), ('Unit (a)(i)', 'Unit 0'))
        self.assertEqual(g.parse(point['details'])['parent_locator'], 'Unit (a)')
        self.assertEqual((header['annex_header_ref'], header['original_annex_header_ref']), ('NEW', 'OLD'))
        self.assertEqual(g.parse(header['details'])['akn4eu_headerofannex_ref'], 'NEW')
        self.assertEqual(header['locator'], 'Unit 1')
        for ref in (POINT, HEADER):
            unit = G.nodes[ref][1]
            self.assertNotIn('text_revision', unit)
            self.assertEqual(unit['text_sha256'], original[ref][1]['text_sha256'])
            self.assertEqual(r.history(G, ref)[0]['previous'], original[ref][1])
        self.assertFalse(any(k == 'PART_OF' for _, k, _, _ in G.edges))
        f.finish(G)
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / 'units.rl'
            g.store(G, db)
            fresh = g.open_graph(db)
            g.audit(fresh)
            r.audit_history(fresh)
            self.assertEqual(r.history(fresh), r.history(G))
            self.assertEqual(g.recover(db)[1], [data])

    def test_only_exact_locator_witnesses_and_no_waivers(self):
        self.locators()
        for i, key, value in [(0, 'after', 'Unit (b)(i)'), (1, 'before', 'OTHER'),
                              (1, 'field', 'locator'), (0, 'incident', [{}])]:
            rows = deepcopy(self.rows)
            rows[i]['proposal'][key] = value
            f.review(rows[i])
            self.reject(rows)
        for field in FLAGS:
            rows = deepcopy(self.rows)
            rows[0]['sources'][0][field] = False
            self.reject([f.review(rows[0])], 'unapproved evidence')
        rows = deepcopy(self.rows)
        rows[0]['reviews'] = []
        self.reject(rows, 'two reviews')

    def paired(self):
        recital, body = DOC + '/recital', DOC + '/body'
        alt = DOC + '~alternative/body'
        alt_recital = DOC + '~alternative/recital'
        citation, punctuation = DOC + '/citation', DOC + '/punctuation'
        original, fixed, heading = 'Only SLOT 4 in _ silicon.', 'Only SLOT_4 in silicon.', 'Card\n'
        texts = {body: original, alt: heading + original, recital: 'The SLOT scale explains the grade.',
                 alt_recital: 'The grade is illustrative.', citation: 'See Treaty and section 2.',
                 punctuation: "The entity's controls."}
        units = {ref: dict(doc=ref.split('/')[0], local=ref.split('/')[1], i=0, ptr=f'/units/{i}',
                            locator=f'Unit {i}', text=value,
                            type='annex_point' if ref in (body, alt) else
                                 'preamble_citation' if ref == citation else 'recital')
                 for i, (ref, value) in enumerate(texts.items())}
        data = dict(units=[dict(text=v) for v in texts.values()], canonical_edges=[])
        semantics = dict(relation='refines', relation_family='recital_to_annex',
                         assertion_mode='explicit_recital', legal_effect='interpretive')
        decisions = {}
        for n, (src, dst, status) in enumerate([(recital, body, 'confirmed'), (alt_recital, alt, 'hint')]):
            anchors = [dict(quote=q, quote_sha256=g.sha(q), role=k)
                       for k, q in [('source', texts[src]), ('target', texts[dst])]]
            data['canonical_edges'].append(dict(semantics, source=src, target=dst, confidence='high',
                                                status='accepted', directionality='directed',
                                                reasoning=f'SLOT 4 reading for fixture {n}.',
                                                scope='intra_expression', evidence=anchors))
            decisions[0, f'/canonical_edges/{n}'] = dict(status=status, why='Fixture only.', src=src, dst=dst)
        G = g.materialize([data], [g.source('paired.json', data)], units, {}, [], [], decisions)
        g.seal(G, g.sha('test baseline'), None, {})
        (old,), (hint,) = r.incident(G, body), r.incident(G, alt)
        self.old, self.hint, self.alt, self.body = old['uid'], hint['uid'], alt, body
        rows = []
        for ref, before, after in [(alt, 'SLOT 4 in _', 'SLOT_4 in'), (body, 'SLOT 4 in _', 'SLOT_4 in'),
                                   (citation, 'Treaty and section 2', 'Treaty'), (punctuation, "'", '’')]:
            row = f.repair(G, ref, before, after, incident=r.incident(G, ref))
            row['sources'] = [source(G, ref, texts[ref].replace(before, after))]
            rows.append(f.review(row))
        replacement = f.relation(G, recital, body, self.old, 'The fixture clarifies SLOT_4.', {body: fixed})
        replacement['proposal'].update(semantics)
        replacement['sources'] = [source(G, recital), source(G, body, fixed)]
        rows.append(f.review(replacement))
        support = [p for label, p in G.nodes.values() if label in ('Rationale', 'ReviewDecision', 'EvidenceAnchor')
                   and p.get('revision') == self.old]
        self.bind(G, rows, _ALTERNATE=alt, _REGISTERED=body, _DEPENDENT=self.old,
                  _ORIGINAL_SUPPORT=g.digest(sorted(support, key=lambda x: x['uid'])))
        return data

    def test_paired_layouts_in_both_orders_and_recovered_originals(self):
        data = self.paired()
        for rows in (self.rows, self.rows[::-1]):
            G = deepcopy(self.G)
            before = deepcopy(G.nodes)
            r.apply(G, rows, f.OP)
            self.assertEqual(G.nodes[self.old][1]['status'], 'historical')
            self.assertEqual(G.nodes[self.hint], before[self.hint])
            self.assertEqual(G.nodes[self.alt][1]['text'], 'Card\n' + G.nodes[self.body][1]['text'])
            self.assertEqual(G.nodes[DOC + '/citation'][1]['text'], 'See Treaty.')
            self.assertEqual(G.nodes[DOC + '/punctuation'][1]['text'], 'The entity’s controls.')
            (src, dst, current), = f.projections(G)
            self.assertEqual((src, dst), (DOC + '/recital', self.body))
            self.assertEqual(G.nodes[current][1]['replaces'], self.old)
            self.assertIn((f'anchor:{current}:1', 'DERIVED_FROM',
                           G.nodes[self.body][1]['text_revision'], {}), G.edges)
            f.finish(G)
            with tempfile.TemporaryDirectory() as td:
                db = Path(td) / 'paired.rl'
                g.store(G, db)
                fresh = g.open_graph(db)
                g.audit(fresh)
                r.audit_history(fresh)
                self.assertEqual(r.history(fresh), r.history(G))
                self.assertEqual(g.recover(db)[1], [data])

    def test_scoped_support_editions_are_distinct(self):
        import public_view
        self.paired()
        G = deepcopy(self.G)
        r.apply(G, self.rows, f.OP)
        r.audit_history(G)
        origin = G.nodes[self.old][1]['origin']
        origin_blob = G.nodes[origin][1]['artifact']
        desc, = [p for l,p in G.nodes.values() if l == 'SourceArtifact' and p['blob'] == origin_blob]
        anchor = G.nodes['anchor:'+self.old+':0'][1]
        before = anchor['details']
        anchor['details'] = g.enc(dict(g.parse(before), note='Editorial fixture.'))
        support = [p for l,p in G.nodes.values() if l in ('Rationale','ReviewDecision','EvidenceAnchor') and p.get('revision') == self.old]
        pin = g.digest(sorted(support, key=lambda x:x['uid']))
        self.assertNotEqual(pin,r._ORIGINAL_SUPPORT)
        with self.assertRaisesRegex(ValueError,'retired support'):r.audit_history(G)
        desc.update(edition=public_view.DIGEST,edition_sha256=g.sha('fixture'))
        content = g.sha('projected');G.nodes[self.old][1]['edition_content_sha256']=content
        stage = (g.digest(desc),pin,content)
        with patch.object(r,'_PROJECTED_SUPPORT',stage,create=True):
            r.audit_history(G)
            with tempfile.TemporaryDirectory() as td:
                f.finish(G); path=Path(td)/'edition.rl';g.store(G,path); fresh=g.open_graph(path);r.audit_history(fresh)
            for field,value,obj in [('details',before,anchor),('quote','swapped',anchor),('edition_sha256',g.sha('other'),desc),('edition_content_sha256',g.sha('other'),G.nodes[self.old][1])]:
                with self.subTest(field=field),patch.dict(obj,{field:value}),self.assertRaises(ValueError):r.audit_history(G)

    def test_pair_is_atomic_and_retains_hints(self):
        self.paired()
        alternate, registered, _, _, replacement = self.rows
        for rows in ([alternate], [registered], [registered, alternate], [registered, replacement],
                     [alternate, replacement], [replacement]):
            self.reject(rows, 'paired')
        self.reject(self.rows + [f.withdrawal(self.G, self.hint)], 'hint')
        self.reject(self.rows[:-1] + [f.withdrawal(self.G, self.old)])

    def test_wrong_semantics_layout_or_manifestation_rejected_after_rehash(self):
        self.paired()
        for i in range(len(self.rows)):
            for change in ('quote', 'url', 'hash', 'date', 'proposal'):
                rows = deepcopy(self.rows)
                row = rows[i]
                proof = row['sources'][-1]
                if change == 'quote':
                    proof['quote'] += ' extra'
                    proof['quote_sha256'] = g.sha(proof['quote'])
                elif change == 'url':
                    proof['official_url'] += '?query'
                elif change == 'hash':
                    proof['source_sha256'] = g.sha('another version')
                elif change == 'date':
                    proof['published_on'] = '2024-06-02'
                elif i == len(rows) - 1:
                    row['proposal']['relation'] = 'concretizes'
                else:
                    row['proposal']['after'] = 'other reading'
                    proof['quote'] = self.G.nodes[row['prior']['uid']][1]['text'].replace(
                        row['proposal']['before'], 'other reading')
                    proof['quote_sha256'] = g.sha(proof['quote'])
                f.review(row)
                self.reject(rows, 'erratum outside scope')
        rows = deepcopy(self.rows)
        rows[-1]['proposal']['review']['independent_qa_rounds'] = 1
        f.review(rows[-1])
        self.reject(rows, 'unreviewed')
        rows = deepcopy(self.rows)
        rows[0]['proposal']['start'] = rows[1]['proposal']['start']
        f.review(rows[0])
        self.reject(rows, 'erratum outside scope')

    def test_coordinated_projection_or_source_edit_fails_history_replay(self):
        self.locators()
        r.apply(self.G, self.rows, f.OP)
        for mode in ('projection', 'origin', 'manifest', 'review'):
            G = deepcopy(self.G)
            event = r.history(G, POINT)[0]['uid']
            record = G.nodes[event][1]
            data = g.parse(record['details'])
            if mode == 'projection':
                G.nodes[POINT][1]['locator'] = data['result']['locator'] = 'Different'
            elif mode == 'origin':
                G.nodes[G.nodes[POINT][1]['origin']][1]['cells'][0] = g.enc('Edited')
            elif mode == 'manifest':
                mid = 'manifest:' + event + ':0'
                G.edges = [edge for edge in G.edges if edge[:2] != (mid, 'REFERS_TO')]
            else:
                request = data['request']
                request['reviews'][1]['subject_sha256'] = g.sha('other')
                record['request_sha256'] = g.digest(request)
                G.nodes['review:' + event + ':2'][1]['details'] = g.enc(request['reviews'][1])
            record['details'] = g.enc(data)
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                g.audit(G)

    def test_paired_replay_must_preserve_source_support_and_ledger(self):
        self.paired()
        r.apply(self.G, self.rows, f.OP)
        for mode in ('anchor', 'decision', 'new_anchor', 'origin', 'orphan', 'lineage'):
            G = deepcopy(self.G)
            old = G.nodes[self.old][1]
            new = old['superseded_by']
            if mode == 'anchor':
                anchor = G.nodes[f'anchor:{self.old}:1'][1]
                q = anchor['quote'] = 'SLOT'
                anchor['details'] = g.enc(dict(g.parse(anchor['details']), quote=q, quote_sha256=g.sha(q)))
            elif mode == 'decision':
                G.nodes['review:' + old['origin']][1]['details'] = '{}'
            elif mode == 'origin':
                G.nodes[old['origin']][1]['links'] = '[[0,"/units/0"]]'
            elif mode == 'orphan':
                event = G.nodes[self.alt][1]['text_revision']
                G.nodes[event][1]['schema'] = 'other'
            elif mode == 'lineage':
                G.edges = [e for e in G.edges if e[:2] != (f'anchor:{new}:1', 'DERIVED_FROM')]
            else:
                G.nodes[f'anchor:{new}:1'][1]['locator'] = 'Different'
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                g.audit(G)

    def test_last_locator_event_cannot_be_hidden(self):
        self.locators()
        r.apply(self.G, self.rows, f.OP)
        last = self.G.nodes[HEADER][1]['locator_revision']
        self.G.nodes[last][1]['schema'] = 'other'
        with self.assertRaises(ValueError):
            g.audit(self.G)

    def test_retirement_keeps_original_links(self):
        self.paired()
        r.apply(self.G, self.rows, f.OP)
        for source_uid, kind in [(self.old, 'REVIEW'), (self.old, 'ANALYSIS'), (self.old, 'ANCHOR'),
                                 (f'anchor:{self.old}:1', 'ANCHORS_IN')]:
            G = deepcopy(self.G)
            index = next(i for i, edge in enumerate(G.edges) if edge[:2] == (source_uid, kind))
            G.edges.pop(index)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                g.audit(G)

    def test_no_extension_for_historical_or_unlisted_records(self):
        self.locators()
        row = deepcopy(self.rows[0])
        proof = row['sources'][0]
        proof['identifier'] = proof.pop('celex')
        self.reject([f.review(row)])
        other = f.fixture()
        bad = f.request(other, 'locator_correction', f.A, self.rows[0]['proposal'], [f.source(other, f.A)])
        with self.assertRaisesRegex(ValueError, 'unsupported locator'):
            r.apply(other, [bad], f.OP)
        r.apply(other, [f.repair(other)], f.OP)
        g.audit(other)


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Support)
    result = unittest.TextTestRunner().run(suite)
    assert result.wasSuccessful() and not result.skipped
