"""Validate one immutable EU Law Graph append request. No I/O or authorization."""
import hashlib
import json
import re
import datetime as dt
import unicodedata
from urllib.parse import unquote


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(obj, names, context):
    require(type(obj) is dict and obj.keys() == set(names.split()), context + ': fields')


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def digest(value, *excluded):
    if excluded:
        value = {k: v for k, v in value.items() if k not in excluded}
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False))


def check_sha(value, context):
    require(type(value) is str and re.fullmatch('[a-f0-9]{64}', value), context)


def validate(request, predecessor, registry, known_units):
    """Return None only on a consistent handoff. Caller supplies a trusted predecessor snapshot."""
    try:
        _validate(request, predecessor, registry, known_units)
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError('malformed change or snapshot') from exc


def _validate(r, predecessor, registry, known):
    fields(r, 'schema operation_id predecessor document_key source_sha256 official_url publication qa instrument cross', 'request')
    require(r['schema'] == 'akn4eu/change@1', 'schema')
    check_sha(predecessor, 'predecessor')
    require(r['predecessor'] == predecessor, 'stale predecessor')
    check_sha(r['source_sha256'], 'source_sha256')
    require(r['operation_id'] == digest(r, 'operation_id'), 'operation_id')
    key = r['document_key']
    require(type(registry) is list and registry and len(set(registry)) == len(registry), 'registry')
    require(key not in registry, 'already registered')
    require(type(known) is dict and all(type(k) is type(v) is str for k, v in known.items()), 'known_units')
    require(not any(k.startswith(key + '/') for k in known), 'unit namespace collision')
    release(r, registry, known)
    nodes = inventory(r)
    native_edges(r['instrument'], nodes)
    cross_edges(r, registry, known, nodes)
    verify_qa(r)


LANGUAGES = dict(zip(
    'bul ces dan deu ell eng est fin fra gle hrv hun ita lav lit mlt nld pol por ron slk slv spa swe'.split(),
    'bg cs da de el en et fi fr ga hr hu it lv lt mt nl pl pt ro sk sl es sv'.split(), strict=True))
DOCUMENT = re.compile(r'celex:(3[0-9]{4}[RLD][0-9]{4}|5[0-9]{4}XC[0-9]{5}|0[0-9]{4}[RLD][0-9]{4}-[0-9]{8})@(oj|consolidated):([a-z]{3})')
LEGACY_GUIDE = 'commission-guidance:C2026-5252-FINAL@final:eng'


def date(value):
    require(type(value) is str and re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', value), 'date')
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValueError('invalid date') from None


def expression(key):
    result = DOCUMENT.fullmatch(key)
    require(result, 'expression')
    celex, edition, language = result.groups()
    require(int(celex[1:5]) >= 1951 and int(celex.split('-')[0][7 if celex[0] == '5' else 6:]) > 0, 'expression')
    require(language in LANGUAGES and celex.startswith('0') == (edition == 'consolidated'), 'expression')
    if edition == 'consolidated':
        d = celex[-8:]
        date(f'{d[:4]}-{d[4:6]}-{d[6:]}')
    return celex, LANGUAGES[language]


def official(key, url):
    celex, lang = expression(key)
    base = 'https://eur-lex.europa.eu/legal-content/' + lang.upper() + '/TXT/'
    require(url in [base + fmt + '?uri=CELEX:' + celex for fmt in ('', 'PDF/', 'HTML/')], 'official_url')


PRIVATE = re.compile(
    r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]'
    r'|(?:https?|file|s?ftp|ssh|mailto|data):(?:/|\S+@)|(?:drive|docs)\.google\.com|(?:^|\s)//\w'
    r'|[\w.%+-]@[\w.-]+\.[a-z]{2,}|(?:^|[\s\"\'(])(?:~?/|[a-z]:[\\/]|\\\\)(?:\w+[\\/])'
    r'|(?:password|secret|confidential|private[_ -]?key|bearer|token|api[_ -]?key|authorization)\s*[:=]|\bbearer\s+\S+'
    r'|gh[pousr]_[a-z\d]{20}|github_pat_|-----BEGIN [\w ]*PRIVATE KEY|\bsk-[a-z\d_-]{20}', re.I)


def public_json(x, field=None, depth=0):
    require(depth < 32, 'unsafe nesting')
    if type(x) is dict:
        for k, v in x.items():
            require(type(k) is str, 'JSON keys')
            public_json(v, k, depth+1)
    elif type(x) is list:
        for item in x:
            public_json(item, None, depth+1)
    elif type(x) is str:
        if field not in ('official_url', 'subject'):  # exact allowlist on every permitted occurrence
            decoded = unicodedata.normalize('NFKC', x)
            for _ in range(3):
                require(not PRIVATE.search(decoded), 'private or unsafe text')
                if '%' not in decoded:
                    break
                decoded = unicodedata.normalize('NFKC', unquote(decoded))
    else:
        require(x is None or type(x) in (bool, int), 'unsafe JSON type')


def release(r, registry, known):
    key = r['document_key']
    expression(key)
    official(key, r['official_url'])
    flags = 'public rights_cleared privacy_checked official_verified'
    grant = r['publication']
    fields(grant, flags + ' source_sha256 document_key', 'publication')
    require(all(grant[k] is True for k in flags.split()) and grant['document_key'] == key and
            grant['source_sha256'] == r['source_sha256'], 'publication')
    for old in registry:
        if old != LEGACY_GUIDE:
            expression(old)
        require(any(ref.startswith(old + '/') and text.strip() for ref, text in known.items()), 'registry text')
    public_json(r)


GATES = ('status endpoint_integrity quote_fidelity semantic_tuple_uniqueness '
         'reasoning_target_coherence cross_edge_reasoning_duplicate template_detection '
         'confidence_gate family_contract_0_2_0 structural_gate').split()
ACT_TYPES = {'R': ('REG', 'REG_IMPL', 'REG_DELEG'), 'L': ('DIR', 'DIR_IMPL', 'DIR_DELEG'),
             'D': ('DEC', 'DEC_IMPL', 'DEC_DELEG')}
NODE_IDS = {'recital': r'recital-[0-9]+[a-z]?', 'article_paragraph': r'article-Art[0-9]+[a-z]*-Para[0-9]+[a-z]*',
            'annex_point': r'annex-[A-Za-z0-9_.-]+', 'heading': r'heading-[A-Za-z0-9_.-]+'}


def array(value, context, nonempty=False):
    require(type(value) is list and (not nonempty or value), context + ': list')
    return value


def prose(value, context):
    require(type(value) is str and any(c.isalnum() for c in value) and value.strip().casefold()
            not in ('todo', 'tbd', 'n/a', 'unknown', 'placeholder'), context)
    return value


def strings(values, context, required=False):
    for value in array(values, context, required):
        prose(value, context)


def metadata(r):
    inst, key = r['instrument'], r['document_key']
    celex, lang = expression(key)
    guide = celex.startswith('5')
    fields(inst, 'schema contract_profile producer ontology target_schema_contract metadata nodes headings '
           'structural_edges case_law canonical_edges intentional_absences qa_lineage', 'instrument')
    require(inst['schema'] == 'akn4eu/legal-mapping@1.0.0' and inst['contract_profile'] == 'native_full', 'profile')
    prod = inst['producer']
    fields(prod, 'name version', 'producer')
    require(prod['name'] == 'eu-legal-to-json' and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', prod['version']), 'producer version')
    meta = inst['metadata']
    fields(meta, 'document celex document_key document_date publication_date akn4eu_frbr_language '
           'akn4eu_frbrprescriptive akn4eu_root_element akn4eu_document_name producer_version ontology_version '
           'target_schema_contract_version consistency_check source_attributions case_law_research', 'metadata')
    require(meta['producer_version'] == prod['version'], 'producer version')
    for typ, version in [('ontology','aura-legal-ontology@1.3.0-review-integrated'), ('target_schema_contract','0.2.0')]:
        require(inst[typ] == {'version': version} and meta[typ+'_version'] == version, typ + ' version')
    require(meta['consistency_check'] == dict.fromkeys(GATES, 'pass'), 'consistency')
    prose(meta['document'], 'document')
    require(meta['celex'] == celex and meta['document_key'] == key and meta['akn4eu_frbr_language'] == lang
            and meta['akn4eu_root_element'] == ('doc' if guide else 'act') and meta['akn4eu_document_name'] in
            (('NOTICE', 'COMMUNIC') if guide else ACT_TYPES[celex[5]]), 'source identity')
    require(meta['akn4eu_frbrprescriptive'] is (not guide), 'prescriptive')
    published = date(meta['publication_date'])
    require(date(meta['document_date']) <= published, 'chronology')
    if celex.startswith('0'):
        require(published.isoformat().replace('-', '') == celex[-8:], 'edition date')
    ledger = meta['source_attributions']
    fields(ledger, 'schema records', 'attributions')
    require(ledger['schema'] == 'eu-legal-to-json/source-attribution@1.0', 'attribution schema')
    require(len(array(ledger['records'], 'attributions')) == 1, 'source attribution')
    src = ledger['records'][0]
    fields(src, 'id provider official_url source_sha256 verified_on notice', 'attribution')
    require(src['id'] == 'official' and src['provider'] == 'European Union' and src['official_url'] == r['official_url']
            and src['source_sha256'] == r['source_sha256'] and date(src['verified_on']) >= published, 'source attribution')
    prose(src['notice'], 'attribution notice')
    audit = meta['case_law_research']
    fields(audit, 'cutoff_date non_exhaustive result', 'case law')
    require(audit['non_exhaustive'] is True and date(audit['cutoff_date']) >= date(meta['document_date']), 'case law audit')
    prose(audit['result'], 'case law audit')
    return guide


def inventory(r):
    guide = metadata(r)
    inst, key = r['instrument'], r['document_key']
    nodes, decisions_seen = {}, set()
    for group in ('nodes', 'headings', 'case_law'):
        for node in array(inst[group], group, group == 'nodes'):
            point = guide and group == 'nodes'
            fields(node, 'id type canonical_ref text text_sha256 locator source_page_start source_page_end '
                   'section_path outbound_relations inbound_relations' +
                   (' semantic_type guidance_point_number' if point else ' decision' if group == 'case_law' else ''), 'node')
            local, kind = node['id'], node['type']
            require(local not in nodes, 'duplicate node')
            require(node['canonical_ref'] == key+'/'+local, 'node expression')
            if group == 'case_law':
                judgment(node, decisions_seen, inst['metadata'])
            elif point:
                n = node['guidance_point_number']
                require(kind == 'article_paragraph' and node['semantic_type'] == 'guidance_point' and type(n) is int
                        and n > 0 and local == f'guidance-point-{n:03d}', 'guidance point')
            else:
                require(kind in NODE_IDS and re.fullmatch(NODE_IDS[kind], local)
                        and (group == 'headings') == (kind == 'heading'), 'node type')
            text = node['text']
            require(type(text) is str and text.strip() and node['text_sha256'] == sha(text), 'node text')
            a, b = node['source_page_start'], node['source_page_end']
            require(type(a) is type(b) is int and 1 <= a <= b, 'node page')
            prose(node['locator'], 'locator')
            strings(node['section_path'], 'section path')
            nodes[local] = node
    parents = {}
    for e in array(inst['structural_edges'], 'structure'):
        fields(e, 'source target relation reasoning', 'structure')
        s, t = e['source'], e['target']
        require(e['relation'] == 'part_of' and s in nodes and t in nodes and s not in parents
                and nodes[s]['type'] != 'judicial_decision' and (nodes[t]['type'] == 'heading' or
                nodes[t]['type'] == nodes[s]['type'] == 'annex_point'), 'structure')
        prose(e['reasoning'], 'structure reasoning')
        parents[s] = t
    for local in parents:
        seen = set()
        while local in parents:
            require(local not in seen, 'structure cycle')
            seen.add(local)
            local = parents[local]
    edges = array(inst['canonical_edges'], 'canonical edges', True)
    accounted = {e['source'] for e in edges}
    for item in array(inst['intentional_absences'], 'absence'):
        fields(item, 'source reasoning', 'absence')
        require(item['source'] in nodes and 'decision' not in nodes[item['source']], 'absence source')
        require(item['source'] not in accounted, 'absence overlap')
        prose(item['reasoning'], 'absence reasoning')
        accounted.add(item['source'])
    require(accounted == {k for k, v in nodes.items() if v['type'] != 'heading'}, 'absence coverage')
    return nodes


LOCAL_RULES = {
    'recital_to_provision': ('recital', 'article_paragraph', 'applies_to concretizes defines provides_guidance_for refines restricts'),
    'recital_to_annex': ('recital', 'annex_point', 'concretizes defines provides_guidance_for refines'),
    'recital_to_recital': ('recital', 'recital', 'builds_on complements contrasts_with elaborates_on provides_context_for qualifies'),
    'provision_to_provision': ('article_paragraph', 'article_paragraph', 'depends_on excludes qualifies references'),
    'annex_to_provision': ('annex_point', 'article_paragraph', 'gives_effect_to'),
}


def identifier(value):
    require(type(value) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}', value), 'identifier')
    return value


def check_quote(anchor, quote, text):
    require(type(quote) is str and any(c.isalnum() for c in quote)
            and sha(quote) == anchor['quote_sha256'], 'quote hash')
    a, b = anchor['char_start'], anchor['char_end']
    require(type(a) is type(b) is int and 0 <= a < b <= len(text) and text[a:b] == quote, 'quote offsets')


def direction(e, s, t, symmetric):
    require(e['directionality'] == ('symmetric' if symmetric else 'directed') and (not symmetric or s < t), 'direction')


def reasons(edges):
    unique, samples, sources = set(), {}, set()
    for e in edges:
        text = ' '.join(prose(e['reasoning'], 'reasoning').lower().split())
        require(text not in unique, 'duplicate reasoning')
        unique.add(text)
        for side in ('source','target'):
            local = e[side] if type(e[side]) is str else e[side]['canonical_ref']
            if side == 'source':
                src = local
                sources.add(src)
            text = text.replace(local.lower(), '<'+side+'>')
        pattern = re.sub(r'\b(?:article|art\.?|recital|annex|point|part)\s*[ivxlcdm\d().-]+', '<unit>', text)
        pattern = re.sub(r'\b\d+(?:[().-]\d+)*\b', '<n>', pattern)
        samples.setdefault(pattern, set()).add(src)
    require(all(len(s) <= max(2, len(sources) * 3 // 10) for s in samples.values()), 'reasoning template')


def local_semantics(e, source, target):
    s, t = source['type'], target['type']
    family, relation = e['family'], e['relation']
    if family == 'judicial_to_legislation':
        require(s == 'judicial_decision' and t in ('article_paragraph','annex_point','recital')
                and relation in INVERSE, 'judicial family')
        require(e['scope'] == 'inter_document', 'judicial scope')
        require(e['assertion_mode'] == 'judicial', 'judicial mode')
        require(e['directionality'] == 'directed', 'judicial direction')
        if relation in ('applies','reviews_validity_of'):
            require(t != 'recital' and 'guidance_point_number' not in target, 'operative target')
        if relation == 'reviews_validity_of':
            require(e.get('validity_outcome') in ('valid','invalid','partially_invalid'), 'validity outcome')
        require(e['legal_effect'] == ('none_asserted' if relation == 'references' else 'interpretive'), 'judicial effect')
        return
    require(family in LOCAL_RULES, 'family')
    left, right, kinds = LOCAL_RULES[family]
    require((s, t) == (left, right) and relation in kinds.split(), 'family')
    require(e['scope'] == 'intra_expression', 'scope')
    if s == 'recital' and t != 'recital':
        mode, effect = 'explicit_recital', 'interpretive'
    elif relation in ('gives_effect_to', 'references'):
        mode = 'explicit_normative'
        effect = 'none_asserted' if 'guidance_point_number' in source else 'binding'
    else:
        mode, effect = 'analytical', 'none_asserted'
    require(e['assertion_mode'] == mode, 'assertion mode')
    require(e['legal_effect'] == effect, 'legal effect')
    direction(e, source['canonical_ref'], target['canonical_ref'], relation == 'contrasts_with')


def native_edges(inst, nodes):
    ids, tuples = set(), set()
    expected = {(local, side): [] for local in nodes for side in ('outbound_relations', 'inbound_relations')}
    for e in inst['canonical_edges']:
        fields(e, 'edge_id source target source_type target_type source_canonical_ref target_canonical_ref '
               'source_quote target_quote relation family scope assertion_mode confidence directionality legal_effect '
               'status reasoning evidence_anchors content_sha256' + (' validity_outcome' if e.get('relation') ==
               'reviews_validity_of' else ''), 'native edge validity fields')
        eid, s, t = identifier(e['edge_id']), e['source'], e['target']
        require(eid not in ids, 'duplicate identifier')
        ids.add(eid)
        semantic = (s, t, e['relation'])
        require(s != t and semantic not in tuples, 'semantic tuple')
        tuples.add(semantic)
        require(e['content_sha256'] == digest(e, 'content_sha256'), 'content digest')
        require(e['confidence'] == 'high' and e['status'] == 'accepted', 'accepted high only')
        anchors = array(e['evidence_anchors'], 'anchors')
        require(len(anchors) == 2, 'anchor count')
        for side, a in zip(('source','target'), anchors):
            n = nodes.get(e[side])
            require(n and n['canonical_ref'] == e[side+'_canonical_ref'] and n['type'] == e[side+'_type'], 'endpoint')
            fields(a, 'role node_id canonical_ref quote_verbatim quote_sha256 char_start char_end source_pinpoint source_attribution_id', 'anchor')
            require(a['role'] == side, 'anchor role')
            require(a['node_id'] == n['id'] and a['canonical_ref'] == n['canonical_ref'] and
                    a['source_pinpoint'] == n['locator'], 'anchor binding')
            require(a['source_attribution_id'] == (n['id'] if 'decision' in n else 'official'), 'attribution')
            require(a['quote_verbatim'] == e[side+'_quote'], 'quote')
            check_quote(a, e[side+'_quote'], n['text'])
        local_semantics(e, nodes[s], nodes[t])
        expected[s, 'outbound_relations'].append(e)
        view = e
        if e['family'] == 'judicial_to_legislation':
            view = {**e, 'relation':INVERSE[e['relation']], 'canonical_relation':e['relation']}
        expected[t, 'inbound_relations'].append(view)
    for (local, side), projections in expected.items():
        require(digest(nodes[local][side]) == digest(projections), 'projection')
    reasons(inst['canonical_edges'])


FAMILIES = {
    'formal': 'explicitly_references amends repeals implements delegated_under has_legal_basis_in',
    'coordination': ('deems_compliance_with applies_procedure_of derogates_from '
                     'assigns_authority_designated_under makes_eligible_for references_with_role'),
    'analytical': ('scope_overlaps_with requirement_corresponds_to complements co_applies_with '
                   'control_evidence_relevant_to potentially_conflicts_with'),
    'terminological': 'concept_maps_to broader_than narrower_than partially_overlaps_with not_equivalent_to',
}
SYMMETRIC = {'scope_overlaps_with', 'requirement_corresponds_to', 'co_applies_with',
             'potentially_conflicts_with', 'partially_overlaps_with', 'not_equivalent_to'}
REFERENCE_ROLES = ('scope_condition classification_condition evidence_requirement procedure '
                   'complementary_assessment definition authority exception_condition').split()
DISCLAIMER = 'No compliance, equivalence, displacement or priority is asserted.'


def work(doc):
    if doc == LEGACY_GUIDE:
        return doc
    code = expression(doc)[0]
    return '3'+code[1:].split('-')[0] if code[0] == '0' else code


def endpoint(ep, registry, texts):
    fields(ep, 'document_key canonical_ref', 'endpoint')
    doc, ref = ep['document_key'], ep['canonical_ref']
    require(doc in registry and ref.startswith(doc+'/') and ref in texts and texts[ref].strip(), 'endpoint')
    local = ref.split('/', 1)[1]
    guide = doc == LEGACY_GUIDE or doc.startswith('celex:5')
    if guide:
        require(re.fullmatch('guidance-point-[0-9]+', local), 'guidance endpoint')
        return 'guidance'
    for kind in ('article_paragraph','recital','annex_point'):
        if re.fullmatch(NODE_IDS[kind], local):
            return kind
    # Also accept these historical spellings, only if the literal unit was resolved above.
    if re.fullmatch('recital-R[0-9]+', local):
        return 'recital'
    if re.fullmatch('article-(?:Art[0-9]+-UN[0-9]+|[0-9]+-paragraph-[0-9]+)', local):
        return 'article_paragraph'
    if local in ('act', 'preamble-legal-basis'):
        return local
    raise ValueError('unsupported endpoint type')


def cross_anchor(a, ep, role, texts, locators):
    fields(a, 'document_key canonical_ref anchor_role quote locator char_start char_end quote_sha256 node_text_sha256', 'cross anchor')
    ref = ep['canonical_ref']
    require(a['canonical_ref'] == ref and a['document_key'] == ep['document_key'], 'anchor endpoint')
    require(a['anchor_role'] == role, 'anchor role')
    require(ref not in locators or a['locator'] == locators[ref], 'anchor locator')
    prose(a['locator'], 'anchor locator')
    require(a['node_text_sha256'] == sha(texts[ref]), 'anchor text')
    check_quote(a, a['quote'], texts[ref])


def cross_semantics(e, source_kind, target_kind):
    family, relation = e['relation_family'], e['relation']
    require(family in FAMILIES and relation in FAMILIES[family].split(), 'cross family')
    comparison = family in ('analytical','terminological')
    extra = ''
    if comparison:
        extra = (' bridge_proposition comparison_dimensions counterevidence_search residual_differences '
                 'no_legal_effect_disclaimer')
    if relation == 'references_with_role':
        extra = ' reference_role'
        require(e.get('reference_role') in REFERENCE_ROLES, 'reference role')
    fields(e, 'edge_id source target relation relation_family scope confidence directionality assertion_mode '
           'legal_effect reasoning qualifiers evidence review' + extra, 'cross edge')
    require(e['review'] == {'status':'accepted','independent_qa_rounds':2}, 'review')
    require(e['confidence'] == 'high', 'confidence')
    require(e['scope'] == 'inter_document', 'scope')
    direction(e, e['source']['canonical_ref'], e['target']['canonical_ref'], relation in SYMMETRIC)
    q = e['qualifiers']
    fields(q, 'conditions exceptions residual_requirements', 'qualifiers')
    for values in q.values():
        strings(values, 'qualifiers')
    require(source_kind != 'act' and target_kind != 'preamble-legal-basis', 'non-operative endpoint')
    if target_kind == 'act':
        require(family == 'formal', 'act-level target')
    if source_kind == 'preamble-legal-basis':
        require(relation == 'has_legal_basis_in' and target_kind not in ('guidance','recital'), 'formal source')
    if comparison:
        prose(e['bridge_proposition'], 'bridge')
        strings(e['comparison_dimensions'], 'dimensions', True)
        prose(e['counterevidence_search'], 'counterevidence')
        strings(e['residual_differences'], 'residual differences', True)
        require(e['no_legal_effect_disclaimer'] == DISCLAIMER, 'disclaimer')
        mode, effect = 'analytical', 'none_asserted'
        roles = 'analytical_source', 'analytical_target'
    else:
        if source_kind == 'preamble-legal-basis':
            mode, effect, role = 'formal_metadata', 'binding', 'formal_source'
        elif source_kind == 'guidance':
            mode, effect, role = 'formal_metadata', 'interpretive', 'guidance_source'
            require(relation in ('explicitly_references', 'references_with_role', 'has_legal_basis_in'), 'guidance relation')
        elif source_kind == 'recital':
            mode, effect, role = 'explicit_recital', 'interpretive', 'explicit_source'
            require(relation in ('explicitly_references', 'references_with_role'), 'recital relation')
        else:
            mode, effect, role = 'explicit_normative', 'binding', 'operative_source'
            if target_kind in ('guidance', 'recital'):
                require(relation in ('explicitly_references','references_with_role'), 'non-operative target')
                effect = 'interpretive'
        roles = role, 'referenced_target'
    require(e['assertion_mode'] == mode, 'assertion mode')
    require(e['legal_effect'] == effect, 'legal effect')
    return roles


def cross_edges(r, registry, known, nodes):
    key, cross = r['document_key'], r['cross']
    fields(cross, 'edges pairs unresolved rejected reviews', 'cross')
    for k in cross:
        array(cross[k], 'cross '+k)
    docs = set(registry) | {key}
    locators = {n['canonical_ref']: n['locator'] for n in nodes.values() if n['type'] not in ('heading','judicial_decision')}
    texts = {**known, **{n['canonical_ref']:n['text'] for n in nodes.values() if n['canonical_ref'] in locators}}
    tuples, ids = set(), set()
    for e in cross['edges']:
        src, dst = e['source'], e['target']
        s, t = endpoint(src, docs, texts), endpoint(dst, docs, texts)
        left, right = src['document_key'], dst['document_key']
        require(key in (left,right) and work(left) != work(right), 'cross endpoint pair')
        require(identifier(e['edge_id']) not in ids, 'duplicate cross identifier')
        ids.add(e['edge_id'])
        roles = cross_semantics(e, s, t)
        x, y = src['canonical_ref'], dst['canonical_ref']
        kind = e['relation']
        if kind == 'narrower_than':
            x, y, kind = y, x, 'broader_than'
        semantic = (x, y, kind, e.get('reference_role'))
        require(semantic not in tuples, 'duplicate cross tuple')
        tuples.add(semantic)
        evidence = array(e['evidence'], 'anchors')
        require(len(evidence) == (3 if s == 'guidance' else 2), 'anchor count or source status')
        for a, ep, role in zip(evidence[:2], (src,dst), roles):
            cross_anchor(a, ep, role, texts, locators)
        if s == 'guidance':
            a = evidence[2]
            status = {'document_key':left,'canonical_ref':a['canonical_ref']}
            endpoint(status, docs, texts)
            cross_anchor(a, status, 'source_status', texts, locators)
    reasons(cross['edges'])
    cross_audit(cross, key, docs, texts, locators, ids)


LANES = ('explicit_forward','explicit_reverse','implicit','terminological')


def same_ids(values, expected, context):
    require(type(values) is list and all(type(i) is str for i in values) and
            len(values) == len(expected) and set(values) == set(expected), context + ' IDs')


def cross_audit(cross, key, docs, texts, locators, ids):
    expected = {tuple(sorted((key, other))): {k: [] for k in ('accepted','unresolved','rejected', *LANES)}
                for other in docs - {key}}
    for e in cross['edges']:
        left, right = e['source']['document_key'], e['target']['document_key']
        pair = expected[tuple(sorted((left, right)))]
        lane = {'analytical':'implicit','terminological':'terminological'}.get(
            e['relation_family'], 'explicit_forward' if left < right else 'explicit_reverse')
        pair['accepted'].append(e['edge_id'])
        pair[lane].append(e['edge_id'])
    for name in ('unresolved','rejected'):
        for item in cross[name]:
            unresolved = name == 'unresolved'
            fields(item, 'source disposition reasoning evidence ' +
                   ('unresolved_id target_document_key target_locator' if unresolved else 'rejected_id target'), name)
            ident = identifier(item[name+'_id'])
            require(ident not in ids, 'duplicate cross identifier')
            ids.add(ident)
            prose(item['reasoning'], name+' reasoning')
            src = item['source']
            kind = endpoint(src, docs, texts)
            left = src['document_key']
            ev = array(item['evidence'], name+' evidence')
            require(len(ev) == (1 if unresolved else 2), name+' evidence count')
            require(kind != 'act', 'non-operative audit endpoint')
            role = {'guidance':'guidance_source','recital':'explicit_source',
                    'preamble-legal-basis':'formal_source'}.get(kind, 'operative_source')
            analytical = ev[0]['anchor_role'] == 'analytical_source'
            cross_anchor(ev[0], src, 'analytical_source' if analytical else role, texts, locators)
            if unresolved:
                right = item['target_document_key']
                prose(item['target_locator'], 'target locator')
                if right not in docs:
                    expression(right)
                    require(left == key and item['disposition'] == 'outside_corpus', 'outside disposition')
                    continue
                require(item['disposition'] in ('target_unit_absent','target_ambiguous','identity_unproven'), 'disposition')
            else:
                require(item['disposition'] == 'rejected', 'disposition')
                dst = item['target']
                endpoint(dst, docs, texts)
                right = dst['document_key']
                cross_anchor(ev[1], dst, 'analytical_target' if analytical else 'referenced_target', texts, locators)
            pair = tuple(sorted((left, right)))
            require(pair in expected, name+' pair')
            expected[pair][name].append(ident)
    observed = set()
    for row in cross['pairs']:
        fields(row, 'document_pair status accepted_edge_ids unresolved_ids rejected_ids ' + ' '.join(LANES), 'pair')
        pair = tuple(array(row['document_pair'], 'pair'))
        require(pair in expected, 'unknown or noncanonical pair')
        require(pair not in observed, 'duplicate pair')
        observed.add(pair)
        wanted = expected[pair]
        for name in ('accepted','unresolved','rejected'):
            same_ids(row['accepted_edge_ids' if name == 'accepted' else name+'_ids'], wanted[name], name)
        for lane in LANES:
            fields(row[lane], 'edge_ids finding', lane)
            prose(row[lane]['finding'], lane+' finding')
            same_ids(row[lane]['edge_ids'], wanted[lane], lane)
        status = ('relations_emitted' if wanted['accepted'] else 'withheld' if wanted['unresolved'] or
                  wanted['rejected'] else 'bounded_zero')
        require(row['status'] == status, 'pair status')
    require(observed == expected.keys(), 'pair coverage')


CHECKS = {
    'instrument':'official_units structure case_law attribution projections absences evidence reasoning',
    'aggregate':('predecessor integrated_selection both_directions footnotes all_units zero_pairs '
                 'implicit terminological inherited_gaps rejected outside_corpus omissions'),
}


def decisions(cross, rounds):
    expected = {}
    verdicts = {'edges':'accepted','pairs':'assessed','unresolved':'withheld','rejected':'rejected'}
    for group, verdict in verdicts.items():
        for i, row in enumerate(cross[group]):
            expected[f'/cross/{group}/{i}'] = (digest(row), verdict)
    observed = [{}, {}]
    for record in cross['reviews']:
        fields(record, 'subject row_sha256 decision round reviewer reasoning', 'decision')
        n, subject = record['round'], record['subject']
        require(type(n) is int and n in (1,2), 'review round')
        require(record['reviewer'] == rounds[n-1]['reviewer'], 'reviewer')
        require(subject in expected, 'subject')
        require(subject not in observed[n-1], 'duplicate decision')
        observed[n-1][subject] = record
        checksum, verdict = expected[subject]
        require(checksum == record['row_sha256'], 'reviewed row')
        require(verdict == record['decision'], 'decision')
        prose(record['reasoning'], 'review reasoning')
    require(all(g.keys() == expected.keys() for g in observed), 'review coverage')
    for group, report in zip(observed, rounds):
        require(digest(list(group.values())) == report['reviews_sha256'], 'reviews digest')


def verify_qa(r):
    qa, inst, cross = r['qa'], r['instrument'], r['cross']
    fields(qa, 'author instrument aggregate', 'qa')
    actors = set()
    for scope in CHECKS:
        require(len(array(qa[scope], 'rounds')) == 2, 'rounds')
    for who in [qa['author']] + [q['reviewer'] for scope in CHECKS for q in qa[scope]]:
        require(re.fullmatch('[a-z][a-z0-9-]{1,63}', who) and who not in actors, 'independent actors')
        actors.add(who)
    for scope, checks in CHECKS.items():
        if scope == 'instrument':
            target = digest(inst, 'qa_lineage')
        else:
            # Avoid any circular hash: row reviews commit separately via each report.
            target = digest({**r, 'cross':{**cross,'reviews':[]}}, 'operation_id', 'qa')
        previous = None
        for number, report in enumerate(qa[scope], 1):
            fields(report, 'round reviewer subject_sha256 previous_sha256 reviews_sha256 outcome checks report', 'QA')
            require(type(report['round']) is int and report['round'] == number, 'QA round')
            require(report['outcome'] == 'pass', 'QA outcome')
            require(report['checks'] == dict.fromkeys(checks.split(),'pass'), 'QA checks')
            prose(report['report'], 'QA report')
            require(report['previous_sha256'] == previous, 'previous report')
            require(report['subject_sha256'] == target, 'QA subject')
            if scope == 'instrument':
                require(report['reviews_sha256'] == digest([]), 'instrument reviews')
            previous = digest(report)
        if scope == 'instrument':
            require(inst['qa_lineage'] == {'qa1':digest(qa[scope][0]), 'qa2':previous}, 'QA lineage')
        else:
            decisions(cross, qa[scope])


INVERSE = {'interprets':'interpreted_by','applies':'applied_by','reviews_validity_of':'validity_reviewed_by',
           'references':'referenced_by'}


def judgment(node, seen, meta):
    info = node['decision']
    fields(info, 'celex ecli court official_url source_sha256 verified_on decision_date holding '
           'procedural_posture later_history notice', 'decision')
    celex, ecli, court = info['celex'], info['ecli'], info['court']
    require(node['type'] == 'judicial_decision' and court in ('C','T') and
            re.fullmatch('6[0-9]{4}'+court+'J[0-9]{4}',celex) and node['id'] == 'judgment-'+celex, 'judgment CELEX')
    require(ecli not in seen and re.fullmatch('ECLI:EU:'+court+':'+str(date(info['decision_date']).year)+':[0-9]+',ecli), 'ECLI')
    seen.add(ecli)
    require(date(info['decision_date']) <= date(info['verified_on']) <= date(meta['case_law_research']['cutoff_date']), 'decision dates')
    lang = meta['akn4eu_frbr_language'].upper()
    require(info['official_url'] == f'https://eur-lex.europa.eu/legal-content/{lang}/TXT/?uri=CELEX:{celex}', 'official_url')
    check_sha(info['source_sha256'], 'judgment source_sha256')
    for k in ('holding','procedural_posture','later_history','notice'):
        prose(info[k], k)
