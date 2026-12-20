"""Synthetic, non-legal examples. No network, repository, or prior release required."""
import hashlib
import importlib.util
import json
from copy import deepcopy
import unittest

PREV = 'b' * 64
OLD = 'celex:32016R0679@oj:eng'
OTHER = 'commission-guidance:C2026-5252-FINAL@final:eng'
REG = [OLD, OTHER]
OLD_REF = OLD + '/article-Art1-Para1'
TEXT = {OLD_REF: 'Controllers shall give notice.', OTHER + '/guidance-point-001': 'Advice only.'}
GATES = ('status endpoint_integrity quote_fidelity semantic_tuple_uniqueness '
         'reasoning_target_coherence cross_edge_reasoning_duplicate template_detection '
         'confidence_gate family_contract_0_2_0 structural_gate').split()


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def digest(x, *exclude):
    if exclude:
        x = {k: v for k, v in x.items() if k not in exclude}
    return sha(json.dumps(x, separators=(',', ':'), sort_keys=True, ensure_ascii=False))


def seal(r):
    r['operation_id'] = digest(r, 'operation_id')
    return r


def review(r):
    inst, cross = r['instrument'], r['cross']
    cross['reviews'] = []
    r['qa'] = {'author': 'editor'}
    for scope in ('instrument', 'aggregate'):
        target = digest(inst, 'qa_lineage') if scope == 'instrument' else digest(r, 'qa', 'operation_id')
        rounds = r['qa'][scope] = []
        for n in (1, 2):
            who = f'{scope}-{n}'
            rows = []
            if scope == 'aggregate':
                for name, result in [('pairs', 'assessed'), ('edges', 'accepted'),
                                     ('unresolved', 'withheld'), ('rejected', 'rejected')]:
                    for i, item in enumerate(cross[name]):
                        rows.append(dict(subject=f'/cross/{name}/{i}', row_sha256=digest(item),
                                         decision=result, round=n, reviewer=who,
                                         reasoning='Both passages or bounded dispositions were rechecked.'))
                cross['reviews'].extend(rows)
            checks = ('official_units structure case_law attribution projections absences evidence reasoning' if scope == 'instrument'
                      else 'predecessor integrated_selection both_directions footnotes all_units zero_pairs '
                           'implicit terminological inherited_gaps rejected outside_corpus omissions')
            rounds.append(dict(round=n, reviewer=who, subject_sha256=target, outcome='pass',
                               checks=dict.fromkeys(checks.split(),'pass'),
                               previous_sha256=digest(rounds[0]) if n == 2 else None,
                               reviews_sha256=digest(rows), report='Source wording and omissions checked.' if n == 1
                               else 'Counterexamples and limits independently tested.'))
        if scope == 'instrument':
            inst['qa_lineage'] = {'qa1': digest(rounds[0]), 'qa2': digest(rounds[1])}
    return seal(r)


def project(r):
    inst = r['instrument']
    nodes = {a['id']: a for a in inst['nodes'] + inst['case_law']}
    for node in nodes.values():
        node.update(outbound_relations=[], inbound_relations=[])
    for e in inst['canonical_edges']:
        e['content_sha256'] = digest(e, 'content_sha256')
        nodes[e['source']]['outbound_relations'].append(deepcopy(e))
        inbound = deepcopy(e)
        if e['family'] == 'judicial_to_legislation':
            inbound['canonical_relation'] = e['relation']
            inbound['relation'] = dict(interprets='interpreted_by',applies='applied_by',references='referenced_by',
                                       reviews_validity_of='validity_reviewed_by')[e['relation']]
        nodes[e['target']]['inbound_relations'].append(inbound)
    return review(r)


def example(guide=False):
    celex = '52027XC09999' if guide else '32027R9999'
    key = f'celex:{celex}@oj:eng'
    url = f'https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}'
    source_hash = sha('synthetic source ' + key)
    attribution = dict(id='official', provider='European Union', official_url=url,
                       source_sha256=source_hash, verified_on='2027-01-03',
                       notice='Source: Official Journal of the European Union; analysis is independent.')
    meta = dict(document='Synthetic test only', celex=celex, document_key=key,
                document_date='2027-01-01', publication_date='2027-01-02',
                akn4eu_frbr_language='en', akn4eu_frbrprescriptive=not guide,
                akn4eu_root_element='doc' if guide else 'act', akn4eu_document_name='NOTICE' if guide else 'REG',
                producer_version='3.8.4', ontology_version='aura-legal-ontology@1.3.0-review-integrated',
                target_schema_contract_version='0.2.0', consistency_check=dict.fromkeys(GATES, 'pass'),
                source_attributions={'schema':'eu-legal-to-json/source-attribution@1.0','records':[attribution]},
                case_law_research=dict(non_exhaustive=True, cutoff_date='2027-01-03',
                                       result='No verified holding within the documented query scope.'))
    if guide:
        data = [('guidance-point-001','article_paragraph','Point 1','Non-binding advice; see point 2.'),
                ('guidance-point-002','article_paragraph','Point 2','Notice under Regulation (EU) 2016/679.')]
    else:
        data = [('recital-1','recital','Recital 1','Clarity is required for naïve readers.'),
                ('article-Art1-Para1','article_paragraph','Article 1','Notice under Regulation (EU) 2016/679.')]
    nodes = []
    for n, (local, kind, loc, text) in enumerate(data, 1):
        node = dict(id=local, type=kind, canonical_ref=key+'/'+local, text=text,
                    text_sha256=sha(text), locator=loc, source_page_start=1, source_page_end=1,
                    section_path=['Introduction'])
        if guide:
            node.update(semantic_type='guidance_point', guidance_point_number=n)
        nodes.append(node)
    edge = dict(edge_id='internal-1', family='provision_to_provision' if guide else 'recital_to_provision',
                relation='references' if guide else 'provides_guidance_for', scope='intra_expression',
                assertion_mode='explicit_normative' if guide else 'explicit_recital',
                directionality='directed', legal_effect='none_asserted' if guide else 'interpretive',
                confidence='high', status='accepted', evidence_anchors=[],
                reasoning='The reader is referred to the notice example.' if guide else
                          'The clarity objective informs the notice obligation.')
    for role, node in zip(('source','target'), nodes):
        text, local, ref = node['text'], node['id'], node['canonical_ref']
        edge.update({role: local, role+'_type': node['type'], role+'_canonical_ref': ref, role+'_quote': text})
        edge['evidence_anchors'].append(dict(role=role, canonical_ref=ref, node_id=local,
            quote_verbatim=text, quote_sha256=sha(text), char_start=0, char_end=len(text),
            source_pinpoint=node['locator'], source_attribution_id='official'))
    inst = dict(schema='akn4eu/legal-mapping@1.0.0', contract_profile='native_full',
                producer=dict(name='eu-legal-to-json', version='3.8.4'), ontology=dict(version=meta['ontology_version']),
                target_schema_contract=dict(version='0.2.0'), metadata=meta, nodes=nodes,
                canonical_edges=[edge], case_law=[], headings=[], structural_edges=[],
                intentional_absences=[dict(source=nodes[1]['id'], reasoning='No further internal reference.')])
    pairs = [dict(document_pair=sorted((key, old)), status='bounded_zero', accepted_edge_ids=[],
                  unresolved_ids=[], rejected_ids=[], explicit_forward='No reference in forward text or notes.',
                  explicit_reverse='No reverse citation in the reviewed edition.',
                  implicit='No actionable shared requirement in the reviewed scope.',
                  terminological='No comparable definitions appear in these extracts.') for old in REG]
    for p in pairs:
        for name in ('explicit_forward','explicit_reverse','implicit','terminological'):
            p[name] = dict(edge_ids=[], finding=p[name])
    return project(dict(schema='akn4eu/change@1', predecessor=PREV, document_key=key,
                        source_sha256=source_hash, official_url=url,
                        publication=dict(public=True, rights_cleared=True, privacy_checked=True,
                                         official_verified=True, source_sha256=source_hash, document_key=key),
                        instrument=inst, cross=dict(edges=[], pairs=pairs, unresolved=[], rejected=[])))


def endpoint(ref):
    return dict(canonical_ref=ref, document_key=ref.split('/')[0])


def evidence(ref, role, text, locator):
    return dict(**endpoint(ref), anchor_role=role, quote=text, locator=locator, char_start=0,
                char_end=len(text), quote_sha256=sha(text), node_text_sha256=sha(text))


def linked(guide=False):
    r = example(guide)
    node = r['instrument']['nodes'][1]
    new = node['canonical_ref']
    e = dict(edge_id='express-1',source=endpoint(new),target=endpoint(OLD_REF),
             relation='explicitly_references', relation_family='formal', scope='inter_document',
             confidence='high',directionality='directed',
             assertion_mode='formal_metadata' if guide else 'explicit_normative',
             legal_effect='interpretive' if guide else 'binding',
             reasoning='The notice passage cites the specific regulation.',
             qualifiers=dict(conditions=[],exceptions=[],residual_requirements=[]),
             evidence=[evidence(new,'guidance_source' if guide else 'operative_source',node['text'],node['locator']),
                       evidence(OLD_REF,'referenced_target', TEXT[OLD_REF], 'Article 1')],
             review=dict(status='accepted',independent_qa_rounds=2))
    if guide:
        status = r['instrument']['nodes'][0]
        e['evidence'].append(evidence(status['canonical_ref'],'source_status',status['text'],status['locator']))
    r['cross']['edges'].append(e)
    pair = r['cross']['pairs'][0]
    pair.update(status='relations_emitted',accepted_edge_ids=['express-1'])
    pair['explicit_reverse'].update(edge_ids=['express-1'],finding='The incoming document expressly cites its counterpart.')
    return review(r)


def mixed():
    r = linked()
    e = deepcopy(r['cross']['edges'][0])
    e.update(edge_id='comparison-1',source=e['target'],target=e['source'],
             relation='scope_overlaps_with',relation_family='analytical', directionality='symmetric',
             assertion_mode='analytical',legal_effect='none_asserted',
             reasoning='The duties both address the situation where notice is required.',
             bridge_proposition='Both regulate notice.',comparison_dimensions=['addressee','notice'],
             counterevidence_search='Not every recipient is a controller.',residual_differences=['Specific actors differ.'],
             no_legal_effect_disclaimer='No compliance, equivalence, displacement or priority is asserted.')
    e['evidence'].reverse()
    for a, role in zip(e['evidence'], ('analytical_source','analytical_target')):
        a['anchor_role'] = role
    r['cross']['edges'].append(e)
    p = r['cross']['pairs'][0]
    p['accepted_edge_ids'].append('comparison-1')
    p['implicit'].update(finding='A limited intersection in notice duties was found.',edge_ids=['comparison-1'])
    return review(r)


def withheld():
    r = example()
    e = linked()['cross']['edges'][0]
    r['cross']['unresolved'].append(dict(unresolved_id='open-1', source=e['source'],
        target_document_key=OLD, target_locator='Article 5', disposition='target_unit_absent',
        reasoning='No exact Article 5 text in this snapshot.', evidence=[e['evidence'][0]]))
    r['cross']['rejected'].append(dict(rejected_id='rejected-1', source=e['source'],target=e['target'],
        disposition='rejected',reasoning='Notice alone cannot show equivalence.',evidence=e['evidence']))
    r['cross']['pairs'][0].update(status='withheld',unresolved_ids=['open-1'],rejected_ids=['rejected-1'])
    return review(r)


def judicial():
    r = example()
    i = r['instrument']
    n = deepcopy(i['nodes'][0])
    text = 'Notice must be understandable by every reader.'
    local = 'judgment-62027CJ9999'
    n.update(id=local, type='judicial_decision', canonical_ref=r['document_key']+'/'+local,
             text=text, text_sha256=sha(text), locator='Judgment, paragraph 7', section_path=[],
             decision=dict(celex='62027CJ9999',ecli='ECLI:EU:C:2027:9999',court='C',
                official_url='https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:62027CJ9999',
                source_sha256=sha('synthetic judgment'), verified_on='2027-01-03',decision_date='2027-01-03',
                holding='Every reader includes non-specialists.',procedural_posture='Preliminary ruling.',
                later_history='No later decision within the review period.',notice='Source: Court of Justice.'))
    i['case_law'] = [n]
    i['metadata']['case_law_research']['result']='One verified decision within the documented query scope.'
    e = deepcopy(i['canonical_edges'][0])
    e.update(edge_id='case-1',source=local,source_type=n['type'], source_canonical_ref=n['canonical_ref'],
             source_quote=text,family='judicial_to_legislation',scope='inter_document',assertion_mode='judicial',
             relation='interprets',legal_effect='interpretive',reasoning='The judgment clarifies the notice standard.')
    e['evidence_anchors'][0].update(node_id=local,canonical_ref=n['canonical_ref'],quote_verbatim=text,
        quote_sha256=sha(text),char_end=len(text),source_pinpoint=n['locator'],source_attribution_id=local)
    i['canonical_edges'].append(e)
    return project(r)


class Change(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('delta'), 'missing change adapter')
        from delta import validate
        self.check = lambda req, prev=PREV, registry=REG, units=TEXT: validate(req, prev, registry, units)

    def test_append_only_envelope(self):
        req = example()
        original = deepcopy(req)
        self.assertIsNone(self.check(req))
        self.assertEqual(original, req)
        for cause, args in [('predecessor', ('a'*64,)), ('registered', (PREV, REG+[req['document_key']])),
                            ('registry', (PREV, REG+REG)), ('collision', (PREV, REG, {**TEXT,req['document_key']+'/old':'X'}))]:
            with self.subTest(cause=cause), self.assertRaisesRegex(ValueError, cause):
                self.check(req, *args)
        for field, value, cause in [('message', 'note', 'fields'), ('operation_id','a'*64,'operation_id'),
                                    ('schema','wrong','schema'), ('source_sha256',False,'source_sha256')]:
            r = deepcopy(req)
            r[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, cause):
                self.check(r if field == 'operation_id' else review(r))

    def mutate(self, path, value, message, build=review, factory=example):
        r = factory()
        keys = [int(p) if p.isdigit() else p for p in path.split('.')]
        at = r
        for k in keys[:-1]:
            at = at[k]
        at[keys[-1]] = value
        with self.subTest(path=path, value=value), self.assertRaisesRegex(ValueError, message):
            self.check(build(r))

    def test_release_scope(self):
        self.assertIsNone(self.check(example(True)))
        for field in ('public', 'privacy_checked', 'rights_cleared', 'official_verified'):
            for fake in (False, 1, 'true', [], None):
                self.mutate('publication.' + field, fake, 'publication')
        for path, replacement, gate in [('publication.source_sha256','a'*64,'publication'),
                ('publication.document_key',OLD,'publication'), ('publication.token',42,'fields'),
                ('document_key', 'celex:32027R9999@derived:eng', 'expression'),
                ('document_key', 'celex:32027R9999@oj:xx', 'expression'),
                ('document_key', 'celex:02027R9999-20270231@consolidated:eng', 'date'),
                ('document_key', 'celex:32027R9999@oj:eng/../../a', 'expression')]:
            self.mutate(path,replacement,gate)
        for base in ['http://eur-lex.europa.eu','https://eur-lex.europa.eu.invalid',
                     'https://eur-lex.europa.eu@invalid.test','https://eur-lex.europa.eu:443']:
            self.mutate('official_url',base+'/legal-content/EN/TXT/?uri=CELEX:32027R9999','official_url')
        for tail in ('#fragment', '&extra=private', '/..', '%0a', ' '):
            self.mutate('official_url',example()['official_url']+tail,'official_url')
        for text in ['https://example.invalid/internal','file:///example', 'Contact: person@example.invalid',
                     'Authorization: Bearer hidden','/home/example/file', 'token=hidden',
                     'C:\\Users\\name', 'xxx\u0000yyy','\u202eattack', 'gH'+'p_'+'a'*36]:
            self.mutate('cross.pairs.0.implicit.finding',text,'private|unsafe')

    def test_native_scope_and_binding(self):
        for path, replacement, gate in [('schema','other','profile'),('contract_profile','legacy_syntax_only','profile'),
                ('producer.version','test','version'),('metadata.producer_version','0.1.0','version'),
                ('metadata.celex','32016R0679','identity'),('metadata.akn4eu_frbr_language','de','identity'),
                ('metadata.akn4eu_frbrprescriptive',1,'prescriptive'),('metadata.akn4eu_document_name','DIR','identity'),
                ('metadata.publication_date','2026-01-03','chronology'),('metadata.consistency_check.status','fail','consistency'),
                ('metadata.source_attributions.records.0.source_sha256','e'*64,'attribution'),
                ('metadata.source_attributions.records.0.official_url','https://invalid.test','attribution'),
                ('metadata.source_attributions.records.0.notice',' ','notice'), ('metadata.internal', 'extra','fields'),
                ('nodes.0.canonical_ref', OLD_REF,'node'), ('nodes.0.id','../old','node'),
                ('nodes.0.text','wrong','text'),('nodes.0.text_sha256','a'*64,'text'),
                ('nodes.0.source_page_start',True,'page'),('nodes.0.source_page_end',0,'page'),
                ('nodes.0.section_path',[{}],'section'),('nodes.0.locator','', 'locator'),
                ('nodes.0.type','article_paragraph','node'),('nodes.0',example()['instrument']['nodes'][1],'duplicate'),
                ('nodes.0.private','extra','fields'),('canonical_edges',[],'canonical'),
                ('cross_document_relations',[],'fields'),('structural_edges',[{'source':'X'}],'structur'),
                ('intentional_absences',[],'absence')]:
            self.mutate('instrument.'+path,replacement,gate)
        for path,value,gate in [('metadata.akn4eu_frbrprescriptive',True,'prescriptive'),
                                ('nodes.0.guidance_point_number',2,'guidance'),('nodes.0.semantic_type','operative','guidance')]:
            self.mutate('instrument.'+path,value,gate, factory=lambda: example(True))

    def test_native_semantics_even_after_rehash(self):
        for path, replacement, gate in [('status','pending','accepted'), ('confidence','medium','accepted'),
                ('family','provision_to_provision','family'),('relation','references','family'),
                ('directionality','symmetric','direction'),('scope','inter_document','scope'),
                ('assertion_mode','analytical','mode'),('legal_effect','binding','effect'),
                ('target_type','recital','endpoint'),('target_canonical_ref',OLD_REF,'endpoint'),
                ('reasoning',' ','reasoning'), ('edge_id','','identifier'), ('source_quote','false','quote'),
                ('evidence_anchors.0.role','target','role'),('evidence_anchors.0.node_id','other','anchor'),
                ('evidence_anchors.1.source_pinpoint','Article 7','anchor'),('evidence_anchors.0.quote_sha256','a'*64,'quote'),
                ('evidence_anchors.0.source_attribution_id','external','attribution'),('evidence_anchors.0.char_start',False,'offset'),
                ('evidence_anchors.1.char_end',-1,'offset'),('evidence_anchors.1.char_end',999,'offset')]:
            self.mutate('instrument.canonical_edges.0.'+path,replacement,gate,project)
        self.mutate('instrument.canonical_edges.0.legal_effect','binding','effect',project,lambda:example(True))
        self.mutate('instrument.canonical_edges.0.content_sha256','f'*64,'content')
        for path,v in [('0.outbound_relations.0.confidence','low'),('0.outbound_relations',[]),
                       ('1.inbound_relations.0.reasoning','Changed'),('0.inbound_relations',[{}])]:
            self.mutate('instrument.nodes.'+path,v,'projection')
        r = example()
        e = r['instrument']['canonical_edges'][0]
        e['source_quote']='Fabricated'
        e['evidence_anchors'][0].update(quote_verbatim='Fabricated', quote_sha256=sha('Fabricated'), char_end=10)
        with self.assertRaisesRegex(ValueError, 'offset|quote'):
            self.check(project(r))
        r = example()
        edges = r['instrument']['canonical_edges']
        edges.append(deepcopy(edges[0]))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.check(project(r))
        edges[-1].update(edge_id='other',reasoning='Another reason for the same assertion.')
        with self.assertRaisesRegex(ValueError, 'tuple'):
            self.check(project(r))

    def test_cross_both_sides_and_force(self):
        for r in (linked(),linked(True),mixed(),withheld()):
            self.assertIsNone(self.check(r))
        for path, replacement, gate in [('target.canonical_ref',OTHER+'/guidance-point-001','endpoint'),
                ('source.document_key',OLD,'endpoint'), ('target.canonical_ref',OLD+'/missing','endpoint'),
                ('source.canonical_ref',OLD_REF,'endpoint'), ('target.document_key',OTHER,'endpoint'),
                ('relation','repealed_by','family'), ('relation_family','analytical','family'),
                ('assertion_mode','explicit_recital','mode'),('directionality','symmetric','direction'),
                ('scope','intra_expression','scope'),('review.status','pending','review'),('confidence','medium','confidence'),
                ('review.independent_qa_rounds',True,'review'), ('qualifiers.conditions',[True],'qualifier'),
                ('edge_id','', 'identifier'), ('reasoning',' ','reasoning'), ('evidence.0.anchor_role','referenced_target','role'),
                ('evidence.1.canonical_ref', 'else','anchor'),('evidence.1.char_end',200,'offset'),
                ('evidence.1.node_text_sha256','a'*64,'text'),('evidence.0.locator','Recital 1','locator'),
                ('evidence.1.quote','fabricated','quote'), ('evidence',[],'anchor')]:
            self.mutate('cross.edges.0.'+path,replacement,gate,factory=linked)
        for path, replacement, gate in [('legal_effect','binding','effect'), ('assertion_mode','explicit_normative','mode'),
                                    ('evidence',linked(True)['cross']['edges'][0]['evidence'][:2],'status')]:
            self.mutate('cross.edges.0.'+path,replacement,gate,factory=lambda:linked(True))
        for path, replacement, gate in [('legal_effect','binding','effect'),('bridge_proposition','','bridge'),
                ('comparison_dimensions',[],'dimensions'), ('residual_differences', [], 'residual'),
                ('no_legal_effect_disclaimer','Compliance is asserted.', 'disclaimer'),
                ('counterevidence_search',{},'counterevidence')]:
            self.mutate('cross.edges.1.'+path,replacement,gate,factory=mixed)
        r = linked()
        r['cross']['edges'][0]['evidence'][1] = evidence(OLD_REF,'referenced_target','Altered source text','Article 1')
        with self.assertRaisesRegex(ValueError,'text'):
            self.check(review(r))
        with self.assertRaisesRegex(ValueError,'text'):
            self.check(linked(), PREV, REG, {**TEXT, OLD_REF:'A new text.'})
        r = mixed()
        r['cross']['edges'][1]['relation_family']='terminological'
        r['cross']['edges'][1]['relation']='partially_overlaps_with'
        p = r['cross']['pairs'][0]
        p['terminological'], p['implicit'] = p['implicit'], p['terminological']
        self.assertIsNone(self.check(review(r)))

    def test_pair_coverage_and_dispositions(self):
        for path, replacement, gate in [('pairs',[], 'coverage'), ('pairs.0',mixed()['cross']['pairs'][1],'duplicate pair'),
                ('pairs.0.document_pair',[OLD,OLD],'pair'),('pairs.0.document_pair',[mixed()['document_key'],OLD],'pair'),
                ('pairs.0.explicit_forward.finding', ' ', 'explicit_forward'),('pairs.1.status','unreviewed','pair'),
                ('pairs.0.explicit_reverse.edge_ids',[],'explicit_reverse'),('pairs.1.implicit.finding',' ', 'implicit'),
                ('pairs.0.terminological.finding','TODO','terminological'),('pairs.0.accepted_edge_ids',['express-1'],'accepted'),
                ('pairs.1.accepted_edge_ids',['express-1'],'accepted'),('pairs.0.implicit.edge_ids',['express-1'],'implicit'),
                ('pairs.0.accepted_edge_ids',['express-1','express-1','comparison-1'],'accepted'),
                ('pairs.0.status','bounded_zero','pair'),('edges',[mixed()['cross']['edges'][0]]*2,'duplicate')]:
            self.mutate('cross.'+path,replacement,gate,factory=mixed)
        for path, replacement, gate in [('unresolved.0.target',OLD_REF,'fields'),('unresolved.0.target_locator',' ','locator'),
                ('unresolved.0.target_document_key',OTHER,'unresolved'),('unresolved.0.disposition','outside_corpus','disposition'),
                ('unresolved.0.evidence',[],'evidence'),('rejected.0.evidence',[],'evidence'),
                ('rejected.0.disposition','accepted','disposition'),('rejected.0.rejected_id','open-1','duplicate'),
                ('pairs.0.status','bounded_zero','pair'),('pairs.0.rejected_ids',[],'rejected')]:
            self.mutate('cross.'+path,replacement,gate,factory=withheld)
        r = withheld()
        r['cross']['unresolved'][0].update(target_document_key='celex:32027L0001@oj:eng',disposition='outside_corpus')
        r['cross']['pairs'][0]['unresolved_ids']=[]
        self.assertIsNone(self.check(review(r)))

    def test_exact_qa_and_independence(self):
        for path, replacement, gate in [('qa.author','instrument-1','independent'),
                ('qa.instrument.1.reviewer','instrument-1','independent'),('qa.aggregate.0.reviewer','editor','independent'),
                ('qa.aggregate.1.reviewer','aggregate-1','independent'),('qa.aggregate.1.round',1,'round'),
                ('qa.aggregate.1.outcome','pending','outcome'),('qa.aggregate.1.report',' ','report'),
                ('qa.aggregate.1.checks.zero_pairs','fail','checks'), ('qa.aggregate.1.checks.footnotes',True,'checks'),
                ('qa.instrument.0.checks.case_law','pending','checks'),('qa.aggregate.1.previous_sha256',None,'previous'),
                ('qa.aggregate.1.subject_sha256','b'*64,'subject'),('qa.instrument.0.subject_sha256','c'*64,'subject'),
                ('instrument.qa_lineage.qa1','f'*64,'lineage'), ('qa.aggregate',[],'round'),
                ('cross.reviews.0.row_sha256','a'*64,'row'),('cross.reviews.0.decision','accepted','decision'),
                ('cross.reviews.0.subject','/cross/pairs/00','subject'),('cross.reviews.0.round',True,'round'),
                ('cross.reviews.0.reviewer','editor','reviewer'),('cross.reviews.0.reasoning',' ','reasoning'),
                ('cross.reviews',[],'coverage'),('cross.reviews.1',mixed()['cross']['reviews'][0],'duplicate'),
                ('cross.pairs.1.implicit.finding','Changed after review.', 'subject|row')]:
            self.mutate(path,replacement,gate,seal,mixed)
        for r in (withheld(), mixed()):
            for i in range(len(r['cross']['reviews'])):
                c = deepcopy(r)
                c['cross']['reviews'].pop(i)
                with self.assertRaisesRegex(ValueError,'coverage'):
                    self.check(seal(c))
        r = mixed()
        r['cross']['reviews'][0]['reasoning']='Later change to the review notes.'
        with self.assertRaisesRegex(ValueError,'reviews'):
            self.check(seal(r))

    def test_judicial_and_structure(self):
        self.assertIsNone(self.check(judicial()))
        for path, replacement, gate in [('case_law.0.decision.official_url',example()['official_url'],'official_url'),
                ('case_law.0.decision.ecli','ECLI:EU:T:2027:9999','ECLI'),
                ('case_law.0.decision.holding','','holding'),('case_law.0.decision.source_sha256','x','source_sha256'),
                ('canonical_edges.1.evidence_anchors.0.source_attribution_id','official','attribution'),
                ('canonical_edges.1.relation','reviews_validity_of','validity'),
                ('canonical_edges.1.scope','intra_expression','scope')]:
            self.mutate('instrument.'+path,replacement,gate,project,judicial)
        self.mutate('instrument.nodes.1.inbound_relations.1.relation','interprets','projection',review,judicial)
        r = example()
        inst = r['instrument']
        title = deepcopy(inst['nodes'][0])
        title.update(id='heading-1',type='heading',text='Introduction',text_sha256=sha('Introduction'),
                     section_path=[],canonical_ref=r['document_key']+'/heading-1',locator='Section 1',outbound_relations=[])
        inst['headings'] = [title]
        inst['structural_edges']=[dict(source=n['id'],target='heading-1',relation='part_of',reasoning='Under the first heading.')
                                  for n in inst['nodes']]
        self.assertIsNone(self.check(review(r)))
        inst['structural_edges'].append(dict(source='heading-1',target='heading-1',relation='part_of',reasoning='Cycle.'))
        with self.assertRaisesRegex(ValueError,'structure'):
            self.check(review(r))

    def test_exact_editions_and_nested_rejections(self):
        def edition(key, factory):
            r = factory()
            r = json.loads(json.dumps(r).replace(r['document_key'],key).replace('32027R9999',key[6:key.index('@')]))
            for p in r['cross']['pairs']:
                p['document_pair'].sort()
            return project(r)
        key = 'celex:02016R0679-20270102@consolidated:eng'
        self.assertIsNone(self.check(edition(key,example)))
        with self.assertRaisesRegex(ValueError,'endpoint pair'):
            self.check(edition(key,linked))
        with self.assertRaisesRegex(ValueError,'edition date'):
            self.check(edition(key.replace('0102','0101'),example))
        for key in ('celex:32016R00679@oj:eng','celex:32027R0000@oj:eng','celex:52027XC9999@oj:eng'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,'expression'):
                self.check(edition(key,example))
        for path, replacement in [('cross.edges.0.relation', []),('instrument.canonical_edges.0.source',{}),
                ('instrument.metadata.source_attributions.records.0.official_url',{}), ('qa.author',{}),
                ('cross.edges.0.target', []),('cross.pairs.0.document_pair',[{}]), ('cross.reviews.0.subject',{}),
                ('instrument.nodes.0.type', []), ('qa.aggregate.0.reviewer',[]), ('cross.edges.0.evidence',[{},None])]:
            self.mutate(path,replacement,'.',seal,mixed)
        for text in ['Confidential: private note', 'private_key: secret', 'sk'+'-proj-'+'x'*26,
                     '%252Fhome%252Fperson%252Fnotes', 'ssh://example.invalid/path', 'user:pass@private.invalid']:
            self.mutate('cross.pairs.0.implicit.finding',text,'private|unsafe')
        for choice in [dict(relation_family='coordination',relation='references_with_role',reference_role='definition'),
                       dict(relation_family='coordination',relation='deems_compliance_with')]:
            r = linked()
            r['cross']['edges'][0].update(choice)
            self.assertIsNone(self.check(review(r)))
        self.mutate('cross.edges.0.reference_role','invented','fields',factory=linked)

    def test_wrong_structural_parent_and_judicial_target(self):
        r = judicial()
        i = r['instrument']
        heading = deepcopy(i['nodes'][1])
        heading.update(id='heading-1',type='heading',canonical_ref=r['document_key']+'/heading-1',inbound_relations=[])
        i['headings'] = [heading]
        i['structural_edges']=[dict(source=i['case_law'][0]['id'],target='heading-1',relation='part_of',reasoning='Not internal.')]
        with self.assertRaisesRegex(ValueError,'structure'):
            self.check(review(r))
        i['structural_edges']=[]
        i['canonical_edges'][1].update(relation='reviews_validity_of',validity_outcome='invalid')
        self.assertIsNone(self.check(project(r)))

    def test_registered_ref_spellings_are_not_rewritten(self):
        for local in ('recital-R18','article-Art1-UN1','article-2-paragraph-1','act'):
            with self.subTest(local=local):
                r = linked()
                e = r['cross']['edges'][0]
                ref = OLD+'/'+local
                e['target']=endpoint(ref)
                e['evidence'][1]=evidence(ref,'referenced_target','Stored extract.',local)
                if local.startswith('recital'):
                    e['legal_effect']='interpretive'
                units={**TEXT,ref:'Stored extract.'}
                with self.assertRaisesRegex(ValueError,'endpoint'):
                    self.check(review(r))
                self.assertIsNone(self.check(review(r),PREV,REG,units))
        e['relation']='implements'
        e['source'],e['target']=e['target'],e['source']
        e['evidence'].reverse()
        for a, role in zip(e['evidence'], ('operative_source','referenced_target')):
            a['anchor_role']=role
        pair=r['cross']['pairs'][0]
        pair['explicit_forward'],pair['explicit_reverse']=pair['explicit_reverse'],pair['explicit_forward']
        with self.assertRaisesRegex(ValueError,'operative'):
            self.check(review(r),PREV,REG,units)
        ref = OLD+'/preamble-legal-basis'
        e.update(source=endpoint(ref),relation='has_legal_basis_in',assertion_mode='formal_metadata')
        e['evidence'][0] = evidence(ref,'formal_source','Having regard to Article 1.', 'Preamble')
        self.assertIsNone(self.check(review(r),PREV,REG,{**TEXT,ref:'Having regard to Article 1.'}))
