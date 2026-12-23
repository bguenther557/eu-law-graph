"""Offline public regressions. All instruments are synthetic, unsigned and on hold."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import batch
import delta as d
import graph as g
import public_view
import publish
import reader
import revisions as rv
import successor
import versioning as v


NIS = 'celex:32022L2555@oj:eng'
UNIT = NIS + '/article-Art19-Para1'
DOC = 'celex:32025R2392@oj:eng'
ALT = DOC + '~alternative'
PDF = 'commission-guidance:C2025-5052-FINAL@final:eng'
PDF_URL = 'https://ec.europa.eu/newsroom/dae/redirection/document/112367'
PDF_SHA = '298bf8677884b333fae6d5f84aac947f45a59dff6027ca038ba08615092fd82f'
PARENT = {'logical_sha256': g.sha('test predecessor')}


def commit(data):
    data['operation_id'] = d.digest(data, 'operation_id')
    return data


def order(*changes):
    run = g.sha('unsigned test')
    return commit(dict(schema='akn4eu/batch@1', lane='weekly', run_id=run, document_key='batch:' + run,
        predecessor=PARENT['logical_sha256'], parent_manifest_sha256=g.sha(g.enc(PARENT) + '\n'),
        source_sha256=g.digest([c['source_sha256'] for c in changes]), changes=list(changes), revisions=[],
        issues={c['document_key']: i for i, c in enumerate(changes, 1)}, date='2026-01-02', version='0.0.0',
        notes='HOLD', qa={}))


def member(key, url, pin, meta, **fields):
    return commit(dict(schema='akn4eu/change@1', document_key=key, predecessor=PARENT['logical_sha256'],
        official_url=url, source_sha256=pin, instrument=dict(metadata=meta, case_law=[], **fields),
        publication=dict(document_key=key, source_sha256=pin, public=False), qa={}, cross={}))


def pdf():
    attr = dict(id='official', provider='European Union', official_url=PDF_URL, source_sha256=PDF_SHA)
    meta = dict(document_key=PDF, celex=None, document_date='2025-07-29', akn4eu_frbr_language='en',
                akn4eu_root_element='doc', akn4eu_document_name='COMMUNIC', akn4eu_frbrprescriptive=False,
                source_attributions=dict(schema='eu-legal-to-json/source-attribution@1.0', records=[attr]))
    return member(PDF, PDF_URL, PDF_SHA, meta)


def nis():
    path, pin = d.XHTML['32022L2555']
    meta = dict(document_key=NIS, celex='32022L2555', document_date='2022-12-14', publication_date='2022-12-27',
                akn4eu_frbr_language='en', akn4eu_document_name='DIR',
                source_attributions=dict(schema='eu-legal-to-json/source-attribution@1.0', records=[]))
    node = dict(canonical_ref=UNIT, id='article-Art19-Para1', type='article_paragraph', locator='Article 19(1)',
                section_path=['Article 19 Peer reviews'], source_page_start=125, source_page_end=125,
                text='x' * 31 + ' on test', outbound_relations=[], inbound_relations=[])
    node['text_sha256'] = g.sha(node['text'])
    return member(NIS, d.CELLAR + path, pin, meta, nodes=[node], headings=[],
                  structural_edges=[dict(source=node['id'], target='heading-article-19')])


def parallel_graph():
    """Two independent source occurrences, two aliases, one unsupported historical hint."""
    docs, units = [], {}
    for i, key in enumerate((DOC, ALT)):
        data = dict(nodes=[], mapping=key)
        for n in (1, 2):
            local = ('article-Art1-Para' if i else 'article-1-paragraph-') + str(n)
            ref, text = key + '/' + local, 'Synthetic row ' + str(n)
            data['nodes'].append(dict(text=text))
            units[ref] = dict(i=i, ptr=f'/nodes/{n-1}', local=local, doc=key, type='article_paragraph',
                              locator=f'Article 1({n})', text=text)
        docs.append(data)
    docs[1]['hints'] = [dict(relation='mentions', reasoning='Test only')]
    decisions = {(1, '/hints/0'): dict(status='hint', why='Unconfirmed', src=ALT + '/article-Art1-Para1',
                                        dst=ALT + '/article-Art1-Para2')}
    files = [g.source(f'test-{i}.json', data) for i, data in enumerate(docs)]
    graph = g.materialize(docs, files, units, {}, [], [], decisions)
    graph.put('Comparison', 'test-comparison', details=g.enc(list(units)))
    return graph


def unsigned_mapping(graph):
    proposal = rv.mapping_inventory(graph, DOC, ALT)
    for binding in proposal['units']:
        uid = binding['prior']['uid']
        targets = [DOC + '/article-1-paragraph-' + uid[-1]] if uid.startswith(ALT + '/') else []
        binding.update(targets=targets, decision='alias' if targets else 'retain',
                       reason='Synthetic alias test', official_locator='Test ' + uid[-1])
    hint, = proposal['assertions']
    hint.update(decision='archive_hint', reason='No promotion', official_locator='Synthetic test')
    ref = DOC + '/article-1-paragraph-1'
    p = graph.nodes[ref][1]
    path, pin, date = rv._ERRATA_XHTML['32025R2392']
    source = dict(prior=rv.prior(graph, ref), celex='32025R2392', official_url=d.CELLAR + path,
                  source_sha256=pin, published_on=date, locator=p['locator'], quote=p['text'],
                  quote_sha256=g.sha(p['text']))
    row = dict(schema=rv.SCHEMA, predecessor=graph.fingerprint(), action='canonicalize_mapping',
               prior=proposal['alternate'], proposal=proposal, sources=[source], as_of='2026-01-02',
               author=None, reviews=[], reason='Synthetic projection only')
    row['issue_key'] = rv.issue_key(row)
    return row


class AdmissionMapping(unittest.TestCase):
    def test_notice_required_before_notes(self):
        with self.assertRaisesRegex(ValueError, 'English release note'):
            batch.validate(order(pdf()), PARENT)
        with self.assertRaisesRegex(ValueError, 'NIS2'):
            batch.validate(order(nis()), PARENT)
        with self.assertRaisesRegex(ValueError, 'NIS2'):
            batch.validate(order(pdf(), nis()), PARENT)

    def test_bound_pdf_across_read_and_write(self):
        good = pdf()
        self.assertEqual(publish.batch_fields(order(good))['documents'], batch.documents(order(good)))
        for mutation in ('wrong-url', 'displaced', 'prescriptive', 'wrong-date', 'foreign-hash'):
            bad = deepcopy(good)
            if mutation == 'wrong-url':
                bad['official_url'] = PDF_URL[:-1] + '6'
            elif mutation == 'displaced':
                bad['document_key'] = NIS
            elif mutation == 'prescriptive':
                bad['instrument']['metadata']['akn4eu_frbrprescriptive'] = 0
            elif mutation == 'wrong-date':
                bad['instrument']['metadata']['document_date'] = '2025-02-04'
            else:
                value = g.sha('wrong manifestation')
                bad['source_sha256'] = bad['publication']['source_sha256'] = value
                bad['instrument']['metadata']['source_attributions']['records'][0]['source_sha256'] = value
            request = order(commit(bad))
            with self.subTest(mutation=mutation, gate='wire'), self.assertRaisesRegex(ValueError, 'PDF'):
                publish.batch_fields(request)
            with self.subTest(mutation=mutation, gate='batch'), self.assertRaisesRegex(ValueError, 'PDF'):
                batch.validate(request, PARENT)
        # Stop at the absence of a review on the good identity; never invent an approval.
        for key, pin, reason in ((PDF, PDF_SHA, 'review binding'), (NIS, PDF_SHA, 'PDF'),
                                 (PDF, g.sha('other PDF'), 'PDF')):
            request = order(good)
            m = dict.fromkeys(reader._MANIFEST_KEYS)
            m.update({k: request[k] for k in ('date','run_id','document_key','version','operation_id',
                                               'parent_manifest_sha256','predecessor')})
            m.update(tag='v0.0.0', documents=[dict(document_key=key, source_sha256=pin)],
                     request_sha256=g.digest(request), source_sha256=g.digest([pin]))
            with self.subTest(key=key, pin=pin), self.assertRaisesRegex(ValueError, reason):
                reader._batch_manifest(m)

    def test_archive_preserves_inherited_evidence(self):
        graph = parallel_graph()
        before = public_view.inherited_text(graph)
        uid, = [u for u, (label, _) in graph.nodes.items() if label == 'RelationAssertion']
        self.assertIn(uid, before)
        p = graph.nodes[uid][1]
        graph.nodes[uid] = 'HistoricalAssertion', p
        self.assertEqual(public_view.inherited_text(graph), before)
        graph.nodes[uid] = 'HistoricalAssertion', dict(p, reasoning='changed')
        self.assertNotEqual(public_view.inherited_text(graph), before)

    def test_one_active_mapping_and_verified_alias(self):
        graph = parallel_graph()
        before = v.inventory(graph)
        self.assertEqual(g.metrics(graph)['labels']['LegalExpression'], 2)
        row = unsigned_mapping(graph)
        self.assertEqual(batch.admissions([], [row]), 0)
        self.assertEqual(batch.admissions([nis()] * 5, [row]), 5)
        with self.assertRaisesRegex(ValueError, 'weekly intake exceeded'):
            batch.validate(order(*([nis()] * 5 + [pdf()])), PARENT)
        op = g.digest(['unsigned test', row])
        with self.assertRaisesRegex(ValueError, 'author commitment'):
            rv.apply(graph, [row], op)
        self.assertEqual(graph.fingerprint(), row['predecessor'])
        for change, error in (('omit', 'mapping census'), ('promote', 'alternate assertion'),
                              ('redirect', 'wrong alias')):
            trial = deepcopy(row)
            p = trial['proposal']
            if change == 'omit':
                p['assertions'].clear()
            elif change == 'promote':
                p['assertions'][0]['decision'] = 'retain'
            else:
                alias = next(x for x in p['units'] if x['decision'] == 'alias')
                alias['targets'] = [DOC + '/article-1-paragraph-2']
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, error):
                rv.mapping_check(graph, trial)
        inherited = public_view.inherited_text(graph)
        rv._project_mapping(graph, row, 'revision:' + op + ':0', op, 0, 0)
        self.assertEqual(public_view.inherited_text(graph), inherited)
        self.assertEqual(successor.registered(graph), [DOC])
        self.assertEqual(len(list(rv._mapping_closure(graph, rv.history(graph)))), 1)
        removed = v.consolidated(graph, [row])
        self.assertEqual(removed, before[0] - v.inventory(graph)[0])
        measured = v.measure(before, v.inventory(graph), '1.0.0', 'same', consolidated=removed)
        v.verify_consolidation(graph, [row], measured)
        with self.assertRaisesRegex(ValueError, 'mapping delta drift'):
            v.verify_consolidation(graph, [row], dict(measured, nodes_consolidated=0))
        with self.assertRaisesRegex(ValueError, 'author commitment'):
            g.audit(graph)
        # Unsealed store, no Release or substitute manifest.
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'projection.rl'
            g.store(graph, path)
            view = object.__new__(reader.Reader)
            view._logical, view._operation, view._provenance = graph.fingerprint(), op, None
            view._predecessor = row['predecessor']
            view._db = g.connect(path)
            with view:
                old, active = ALT + '/article-Art1-Para1', DOC + '/article-1-paragraph-1'
                coverage = view.coverage()
                self.assertEqual(coverage['expressions']['total'], 1)
                self.assertEqual(coverage['historical_assertions'], {'hint': 1})
                self.assertEqual(view.mapping_history(old)['original']['uid'], old)
                self.assertEqual(view.resolve_unit(old)['uid'], active)
                self.assertEqual(view.neighbors(old, 'hint')['total'], 0)
                hint = row['proposal']['assertions'][0]['prior']['uid']
                self.assertEqual(view.mapping_history(hint)['original']['status'], 'hint')

    def test_notice_offset_and_manifestations(self):
        # Pin *only* the two test strings locally: no source files or approvals in this fixture.
        req = nis()
        inst = req['instrument']
        node, = inst['nodes']
        initial = node['text']
        expected = initial[:32] + 'by' + initial[34:]
        self.assertEqual(initial[32:34], 'on')
        with self.assertRaisesRegex(ValueError, 'original Article'):
            d._nis_records(initial, '2026-01-01')
        with patch.multiple(d, NIS_ORIGINAL=g.sha(initial), NIS_READING=g.sha(expected)):
            ledger = inst['metadata']['source_attributions']
            ledger['records'] = d._nis_records(initial, '2026-01-01')
            node.update(text=expected, text_sha256=g.sha(expected))
            commit(req)
            d.validate_attributions(req)
            self.assertEqual(list(d.first_admission_sources(req)), ['32022L2555R(04)'])
            self.assertEqual(batch.admissions([req], []), 1)
            with self.assertRaisesRegex(ValueError, 'English release note'):
                batch.validate(order(req, pdf()), PARENT)
            for start, end, source in ((31, 32, 'official'), (32, 33, 'official-r04'),
                                       (33, 34, 'official-r04'), (34, 36, 'official')):
                anchor = dict(char_start=start, char_end=end, source_attribution_id=source)
                d.native_attribution(anchor, node)
                with self.assertRaisesRegex(ValueError, 'attribution'):
                    d.native_attribution(dict(anchor, source_attribution_id='other'), node)
            broken = deepcopy(req)
            broken['instrument']['metadata']['source_attributions']['records'][1]['after'] = 'in'
            with self.assertRaisesRegex(ValueError, 'NIS2'):
                batch.validate(order(commit(broken)), PARENT)
            # Two manifestations but one unit. Changing a witness breaks replay.
            desc = g.source('unsigned.json', req)
            unit = dict(i=0, ptr='/instrument/nodes/0', doc=NIS, local=node['id'], type=node['type'],
                        text=expected, locator=node['locator'])
            graph = g.materialize([req], [desc], {UNIT: unit}, {}, [], [], {}, previous=g.Graph())
            g.audit(graph)
            self.assertEqual(g.metrics(graph)['labels']['SourceManifestation'], 2)
            self.assertEqual(graph.nodes[UNIT][1]['oj_text'], initial)
            graph.edges.remove(next(e for e in graph.edges if e[:2] == (UNIT, 'MANIFESTATION')))
            with self.assertRaisesRegex(ValueError, 'witness'):
                g.audit(graph)


if __name__ == '__main__':
    unittest.main()
