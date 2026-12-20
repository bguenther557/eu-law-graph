"""Occurrence dispositions for instrument mappings, never a new legal assessment.

Keys are (manifest position, RFC 6901 pointer). An edge ID has no authority
outside its own artifact. Links identify source occurrences, not equivalence.
"""


from collections import defaultdict
from hashlib import sha256
import json
import re


def _row(status, why, src='', dst='', links=()):
    row = dict(status=status, why=why, src=src, dst=dst)
    if links:
        row['links'] = [list(k) for k in links]
    return row


_PRIMARY = {'canonical_edges', 'structural_edges', 'akn4eu_hierarchy_edges',
            'unresolved_article_level_references'}


def _objects(obj, ptr=''):
    if isinstance(obj, dict):
        yield ptr, obj
        for k, item in obj.items():
            if (isinstance(item, (list, dict)) and
                    k not in ('cross_document_relations', 'relation_allowlist', 'relation_allowlists')):
                yield from _objects(item, ptr + '/' + k.replace('~', '~0').replace('/', '~1'))
    elif isinstance(obj, list):
        for j, item in enumerate(obj):
            yield from _objects(item, f'{ptr}/{j}')


def _occurrences(g, names):
    for path, obj in _objects(g):
        for name, items in obj.items():
            if name in names and isinstance(items, list):
                for j, item in enumerate(items):
                    ptr = f'{path}/{name}/{j}'
                    if not isinstance(item, dict):
                        raise ValueError(f'not a relation object: {ptr}')
                    yield ptr, name, item, obj


def _nodes(g):
    # Source-local reference index only. Do not equate ids across expressions,
    # and never search an entire document for a misplaced quotation.
    found = {}
    for key in ('nodes', 'recitals', 'article_paragraphs', 'recitals_and_articles', 'annex_points',
                'case_law', 'preamble'):
        group = g.get(key, [])
        if isinstance(group, dict):
            groups = (group.get('recitals', []), group.get('article_paragraphs', []))
        else:
            groups = (group,)
        for items in groups:
            for node in items:
                if isinstance(node, dict) and node.get('id'):
                    uid = node['id']
                    found[uid] = node if uid not in found else None
    return found


def _nonblank(x):
    return isinstance(x, str) and bool(x.strip())


def _hash(text):
    return sha256(text.encode('utf-8')).hexdigest()


def _digest(obj):
    return _hash(json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':')))


def _review(g):
    meta = g.get('metadata', {})
    checks = meta.get('consistency_check', {})
    required = ('status', 'endpoint_integrity', 'quote_fidelity', 'confidence_gate')
    if (not isinstance(checks, dict) or any(checks.get(k) != 'pass' for k in required) or
            any(v not in ('pass', 'pass_vacuous_no_edges', 'pass_zero_edges_bounded_non_exhaustive',
                          'pass_vacuous_no_retained_provider_items') for v in checks.values()) or
            meta.get('qa', {}).get('status', 'pass') != 'pass'):
        return 'Missing or unsuccessful consistency review.'
    lineage = g.get('qa_lineage')
    if not isinstance(lineage, dict) or not any('qa' in k for k in lineage) or not all(
            isinstance(v, str) and re.fullmatch('[a-f0-9]{64}', v) for v in lineage.values()):
        return 'Missing or invalid QA lineage.'
    return ''


# Authored intra-instrument predicates only. A passive view can never pass.
_KINDS = {
    'recital_to_provision': {'refines', 'provides_guidance_for', 'restricts',
                             'defines', 'concretizes', 'applies_to'},
    'recital_to_annex': {'refines', 'provides_guidance_for', 'defines', 'concretizes'},
    'recital_to_recital': {'builds_on', 'qualifies', 'provides_context_for', 'contrasts_with',
                           'elaborates_on', 'complements'},
    'annex_to_provision': {'gives_effect_to'},
    'provision_to_provision': {'references', 'depends_on', 'qualifies', 'excludes'},
}


def _compatible(e, guidance):
    family, kind = e.get('family'), e.get('relation')
    if kind not in _KINDS.get(family, ()) or e.get('derived') or e.get('scope') != 'intra_expression':
        return False
    if e.get('directionality') != ('symmetric' if kind == 'contrasts_with' else 'directed'):
        return False
    names = {'recital': 'recital', 'article_paragraph': 'provision', 'annex_point': 'annex',
             'annex': 'annex', 'annex_section': 'annex'}
    if family != '_to_'.join(names.get(e.get(side + '_type'), '') for side in ('source', 'target')):
        return False
    mode, effect = e.get('assertion_mode'), e.get('legal_effect')
    if family == 'recital_to_recital':
        # Intra-recital mode, not the cross-act analytical relation family.
        return mode == 'analytical' and effect in ('none_asserted', 'interpretive')
    if family.startswith('recital_to_'):
        return mode == 'explicit_recital' and effect == 'interpretive'
    if kind in ('references', 'gives_effect_to'):
        return mode == 'explicit_normative' and effect == ('none_asserted' if guidance else 'binding')
    return mode == 'analytical' and effect == 'none_asserted'


def _evidence_gap(e, nodes, guidance):
    if not _nonblank(e.get('reasoning')) or not _nonblank(e.get('edge_id')):
        return 'Missing original reasoning or edge identifier.'
    if (e.get('status') != 'accepted' or e.get('confidence') != 'high' or
            e.get('qa_status', 'accepted') not in ('accepted', 'accepted_after_textual_verification') or
            e.get('review_status', 'accepted') != 'accepted' or
            e.get('verification_status', 'verified') != 'verified'):
        return 'Missing or inconsistent accepted/high review.'
    if not _compatible(e, guidance):
        return 'Incompatible dimensions or derived predicate; passive views cannot be authored.'
    anchors = e.get('evidence_anchors')
    if (not isinstance(anchors, list) or len(anchors) != 2 or
            not all(isinstance(a, dict) for a in anchors) or
            {a.get('role') for a in anchors} != {'source', 'target'}):
        return 'Requires one source and one target evidence anchor.'
    for a in anchors:
        role = a['role']
        node = nodes[e[role]]
        quote = e.get(role + '_quote')
        ref = node.get('canonical_ref')
        if node.get('unit_type') in ('annex', 'annex_section') and node.get('text') == node.get('title'):
            return (f'{role}: annex heading only; edge type {e[role + "_type"]}, node type '
                    f'{node["type"]}. No operative child anchor; no inferred replacement.')
        if (a.get('node_id') != node['id'] or not _nonblank(ref) or
                not a.get('canonical_ref') == ref == e.get(role + '_canonical_ref') or
                not _nonblank(e.get(role + '_type')) or
                e[role + '_type'] != node.get('type')):
            return f'{role}: anchor identity, reference or type mismatch.'
        text = node.get('text')
        start, end = a.get('char_start'), a.get('char_end')
        if (not _nonblank(quote) or not _nonblank(text) or quote != a.get('quote_verbatim') or
                a.get('quote_sha256') != _hash(quote) or type(start) is not int or type(end) is not int or
                not 0 <= start < end <= len(text) or text[start:end] != quote or
                ('text_sha256' in node and node['text_sha256'] != _hash(text))):
            return f'{role}: quote, endpoint text, offset or digest mismatch.'
        pin = a.get('source_pinpoint')
        if not (_nonblank(pin) or type(pin) is int and pin > 0) or not _nonblank(a.get('source_attribution_id')):
            return f'{role}: missing pinpoint or attribution.'
    if _digest({k: v for k, v in e.items() if k != 'content_sha256'}) != e.get('content_sha256'):
        return 'Assertion content digest mismatch.'
    return ''


def _primary(name, e, g, nodes, review_gap):
    if name == 'unresolved_article_level_references':
        return _row('open', e['status'] + ': no approved paragraph; candidates are not targets.',
                    e['source'])
    fields = ('from', 'to') if name == 'akn4eu_hierarchy_edges' else ('source', 'target')
    src, dst = (e[k] if _nonblank(e.get(k)) else '' for k in fields)
    if not src or not dst:
        return _row('open', 'Missing source or target identifier.', src, dst)
    if e.get('relation') == 'part_of':
        return _row('structure', 'Explicit part_of; not a legal assertion.', src, dst)
    if e.get('source_type') == 'case_law':
        return _row('hint', 'Legacy judicial assertion: verification quotes are not dual '
                    'source and target anchors; no accepted two-sided revision.', src, dst)
    if g.get('contract_profile') == 'legacy_syntax_only':
        return _row('hint', 'Legacy assertion: missing accepted review status and dual '
                    'source and target anchors.', src, dst)
    if not nodes.get(src) or not nodes.get(dst):
        return _row('open', 'Missing or ambiguous source or target unit.', src, dst)
    if (str(e.get('source_canonical_ref', '')).startswith('celex:32025R2392') and
            g.get('metadata', {}).get('celex') != '32025R2392'):
        return _row('hint', '2025/2392 artifact identity not established.', src, dst)
    cra = (g.get('schema') == 'eu-legal-to-json/layer-2@3.6.2' and
           g.get('metadata', {}).get('celex') == '32024R2847' and 'contract_profile' not in g)
    if not cra and g.get('contract_profile') != 'native_full':
        return _row('hint', 'Unrecognized instrument profile.', src, dst)
    status = g.get('metadata', {}).get('document_status', {})
    guidance = isinstance(status, dict) and status.get('binding_status') == 'non-binding guidance'
    gap = review_gap or _evidence_gap(e, nodes, guidance)
    if gap:
        return _row('hint', gap, src, dst)
    why = 'Stored accepted/high review, QA lineage and two exact, hash-bound anchors.'
    if cra:
        why += ' CRA transition: per-edge review and passed final checks; metadata.relation_mapping_status=' + str(
            g['metadata'].get('relation_mapping_status')) + '.'
    return _row('confirmed', why, src, dst)


_JUDICIAL = {'judicial_canonical_edges', 'case_law_relations', 'canonical_case_law_edges'}
_LISTS = {'annex_hierarchy', 'annex_to_article', 'article_to_article', 'recital_to_recital'}
_VIEWS = {'inbound_relations', 'outbound_relations'}
_INVERSE = {'interprets': 'interpreted_by', 'applies': 'applied_by',
            'reviews_validity_of': 'validity_reviewed_by', 'references': 'referenced_by'}
_CORE = {'edge_id', 'source', 'target', 'relation', 'reasoning'}
_TYPED = _CORE | {'confidence', 'source_type', 'target_type'}
_REFS = {'source_canonical_ref', 'target_canonical_ref'}
_META = {'family', 'assertion_mode', 'directionality', 'scope', 'legal_effect', 'status'}


def _project(primary, name, g):
    if name not in _VIEWS:
        return primary
    direction = name.split('_')[0]
    if primary.get('source_type') == 'case_law':
        keys = _TYPED | _REFS | {'pinpoints', 'holding', 'verification_status'}
        view = {k: primary[k] for k in keys if k in primary}
        view.update(direction=direction, canonical_relation=primary['relation'])
        if direction == 'inbound':
            view['relation'] = _INVERSE.get(primary['relation'])
        return view
    if 'judicial_canonical_edges' in g:  # GDPR internal views add perspective.
        return dict(primary, direction=direction)
    celex = g.get('metadata', {}).get('celex')
    if celex == '32026R1744':
        return {k: primary[k] for k in _CORE if k in primary}
    if celex == '32025R2392':
        fields = _TYPED | _META
        if 'recitals_and_articles' in g:
            fields |= _REFS
        return {k: primary[k] for k in fields if k in primary}
    return primary


def _key(e):
    if 'edge_id' in e:
        return 'id', e['edge_id']
    return 'tuple', e.get('source'), e.get('target'), e.get('relation')


_FAMILIES = {
    'recital_to_recital': ('recital', 'recital'),
    'article_to_article': ('article_paragraph', 'article_paragraph'),
    'annex_to_article': ('annex_point', 'article_paragraph'),
    'annex_hierarchy': ('annex_point', 'annex_point'),
}
_LOCATORS = {'article_paragraph': {'article': 'article_number', 'paragraph': 'paragraph_number'},
             'recital': {'recital': 'recital_number'}, 'annex_point': {'point': 'point'}}


def _compact_fields(name, owner, primary, nodes, local_ids):
    # Compare against fields on actual nodes, not punctuation substitutions
    # or unverified strings reconstructed from a legacy edge ID.
    src, dst = primary['source'], primary['target']
    left, right = nodes.get(src), nodes.get(dst)
    if not left or not right:
        return None
    if name in _LISTS:
        if _FAMILIES[name] != (left['type'], right['type']):
            return None
        ends = [('from', left), ('to', right)]
    elif name == 'inbound_relations' and owner.get('id') == dst:
        ends = [('source', left)]
    elif name == 'outbound_relations' and owner.get('id') == src:
        ends = [('target', right)]
    else:
        return None
    fields = {k: v for k, v in primary.items()
              if k in ('relation', 'reasoning', 'confidence') or k.startswith('akn4eu_')}
    if local_ids:
        fields['edge_id'] = primary['edge_id']
    for prefix, node in ends:
        if name in _VIEWS:
            fields[prefix + '_type'] = node['type']
        for suffix, key in _LOCATORS[node['type']].items():
            fields[prefix + '_' + suffix] = node[key]
    return fields


def _equal(left, right):
    # Python equates True, 1 and 1.0; a projection must preserve JSON types.
    return left == right and json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def _compact(name, view, owner, candidates, nodes, local_ids):
    matches = []
    for key, primary in candidates:
        expected = _compact_fields(name, owner, primary, nodes, local_ids)
        problem = ''
        if expected is None and name == 'inbound_relations':
            expected = _compact_fields('outbound_relations', owner, primary, nodes, False)
            problem = 'Inbound mirror at the source owner, not the target.'
        if expected is None:
            continue
        if not _equal(view, expected):
            # Known NIS2 discrepancy. Preserve the observed address and the
            # unique primary candidate, without promoting it to an alias.
            differences = [k for k in expected if expected[k] != view.get(k)]
            if (set(view) != set(expected) or not differences or problem or
                    not all(k.endswith('_paragraph') and expected[k] is None and view[k] == '1'
                            for k in differences)):
                continue
            problem = 'Locator says paragraph 1, but the canonical unit is unnumbered.'
        matches.append((key, primary, problem))
    if len(matches) != 1:
        return _row('hint', 'Missing, ambiguous or non-identical compact projection.')
    key, primary, problem = matches[0]
    if problem:
        return _row('hint', problem + ' Candidate only: ' + key[1], primary['source'], primary['target'])
    return _row('mirror', 'Matched local locators, predicate and all projected fields.',
                primary['source'], primary['target'], [key])


def _view(name, view, owner, candidates, g, nodes):
    src, dst = (view[k] if _nonblank(view.get(k)) else '' for k in ('source', 'target'))
    if name in _LISTS:
        types = tuple((nodes.get(v) or {}).get('type') for v in (src, dst))
        if types != _FAMILIES[name]:
            return _row('hint', 'Secondary list has incompatible endpoint types.', src, dst)
    if name in _VIEWS and owner.get('id') != (src if name == 'outbound_relations' else dst):
        return _row('hint', 'Mirror owner conflicts with its direction.', src, dst)
    matches = []
    for key, primary in candidates:
        if name in _JUDICIAL and primary.get('source_type') != 'case_law':
            continue
        if _equal(_project(primary, name, g), view):
            matches.append(key)
    if len(matches) != 1:
        return _row('hint', 'Missing, ambiguous or non-identical local projection.', src, dst)
    return _row('mirror', 'Exact local projection of a single source occurrence.', src, dst, matches)

def _roles_2392(d, m):
    instruments = [i for i, g in enumerate(d) if g.get('metadata', {}).get('celex') == '32025R2392']
    registry = [doc for g in d if g.get('schema') == 'akn4eu/cross-relations-selected@1.0'
                for doc in g.get('documents', []) if doc.get('document_key') == 'celex:32025R2392@oj:eng']
    selected = []
    if len(registry) == 1:
        entry = registry[0]
        selected = [i for i in instruments
                    if m[i].get('source', '').removeprefix('original/') == entry.get('artifact_path')
                    and 'sha256:' + m[i].get('source_sha256', '') == entry.get('artifact_sha256')
                    and 'article_paragraphs' in d[i]]
    return instruments, selected[0] if len(selected) == 1 else None


def _alignment(a, b):
    # Bind the actual PDF and ELI first. No punctuation normalization and
    # no text-only matching of provisions that might use the same wording.
    left, right = a['metadata'], b['metadata']
    pdf = left.get('official_source', {}).get('source_pdf_sha256')
    if (not pdf or pdf != right.get('source_manifestation', {}).get('manifestation_sha256') or
            not left.get('eli') or left.get('eli') != right.get('source_eli')):
        return {}, False
    old, other = _nodes(a), _nodes(b)
    mapping = {}
    for key, unit in other.items():
        if not unit:
            continue
        candidate = None
        if unit['type'] == 'recital' and key == f"recital-{unit['recital_number']}":
            candidate = key
        elif unit['type'] == 'article_paragraph' and unit['article_number'] in (2, 3):
            article, para = unit['article_number'], unit['paragraph_number']
            if key == f'article-Art{article}-Para{para}':
                candidate = f'article-{article}-paragraph-{para}'
        elif unit['type'] == 'annex_point':
            annex, point = unit['annex'], unit['point']
            cls = unit.get('class_name')
            if annex == 'I' and cls in ('Class I', 'Class II'):
                group = cls.removeprefix('Class ')
                if key == f'annex-I-Class{group}-Point{point}':
                    candidate = f'annex-I-class-{group}-point-{point}'
            if annex == 'II' and cls is None and key == f'annex-II-Point{point}':
                candidate = f'annex-II-point-{point}'
        reg = old.get(candidate)
        if not reg or reg['type'] != unit['type']:
            continue
        expected = reg['text']
        if unit['type'] == 'annex_point':
            if reg['title'] != unit.get('title'):
                continue
            expected = reg['title'] + '\n' + expected
        if unit['text'] == expected:
            mapping[key] = candidate
    whole = other.get('article-Art1-Para1') or {}
    parts = [old.get(f'article-1-paragraph-{n}') for n in (1, 2)]
    split = all(p and p['text'] and whole.get('text', '').count(p['text']) == 1 for p in parts)
    return mapping, split


def compare_2392(d, m):
    """One comparison per primary occurrence. References are comparisons, never merges."""
    instruments, reg = _roles_2392(d, m)
    mapping, split = {}, False
    if reg is not None and len(instruments) == 2:
        alt = next(i for i in instruments if i != reg)
        mapping, split = _alignment(d[reg], d[alt])
    groups = defaultdict(list)
    rows = []
    for i in instruments:
        for j, edge in enumerate(d[i]['canonical_edges']):
            pair = edge.get('source'), edge.get('target')
            if i != reg:
                pair = tuple(mapping.get(k) for k in pair)
            ptr = f'/canonical_edges/{j}'
            groups[pair].append((i, ptr, edge))
            rows.append((i, ptr, edge, pair))
    result = []
    for i, ptr, edge, pair in rows:
        other = [(n, p, e) for n, p, e in groups[pair] if n != i and None not in pair]
        role = 'registered' if i == reg else 'alternative'
        changed = []
        if not mapping:
            category, detail = 'unverified', 'No proven registry/manifestation comparison.'
        elif len(other) == 1:
            _, path, peer = other[0]
            changed = sorted(k for k in edge.keys() | peer.keys()
                             if k not in edge or k not in peer or edge[k] != peer[k])
            if 'relation' in changed:
                category = 'predicate_difference'
            elif set(changed) & (_META | {'confidence', 'source_type', 'target_type'}):
                category = 'dimension_difference'
            else:
                category = 'same_tuple'
            detail = (f"Other {path}: {peer['relation']}; changed fields: " + ', '.join(changed) + '.')
        elif other:
            category, detail = 'ambiguous', 'Multiple endpoint matches, no unique peer.'
        elif i != reg and split and edge.get('target') == 'article-Art1-Para1':
            category, detail = 'split_target', 'Article 1 combines two registered units; no exact target alias.'
        elif i != reg and pair in (('recital-6', 'article-2-paragraph-1'),
                                    ('recital-6', 'article-2-paragraph-2')) and (
                'Two Recital-6 edges were removed' in d[reg]['metadata'].get('qa', {}).get('round_1_summary', '')):
            category = 'alternative_qa_tension'
            detail = ('No registered pair. Registered /metadata/qa/round_1_summary reports Recital 6 '
                      'removals, not a row-level review of this variant.')
        elif None in pair or not all(k in mapping.values() for k in pair):
            category, detail = 'unaligned', 'Unproved unit correspondence; no assertion identity inferred.'
        else:
            category, detail = role + '_only', 'No other assertion with these two aligned endpoints.'
        why = f'2025/2392 {role}, {category}. {detail} Separate occurrences; no merge.'
        result.append(dict(i=i, ptr=ptr, registered=i == reg, category=category, why=why,
                           matches=[[n, p] for n, p, e in other], different_fields=changed))
    return result

def classify(d, m):
    out = {}
    for i, g in enumerate(d):
        if g.get('schema') == 'akn4eu/cross-relations-selected@1.0':
            continue
        nodes, gap = _nodes(g), _review(g)
        index = defaultdict(list)
        secondary = []
        for ptr, name, e, owner in _occurrences(g, _PRIMARY | _JUDICIAL | _VIEWS | _LISTS):
            if name in _PRIMARY:
                out[i, ptr] = _primary(name, e, g, nodes, gap)
                index[_key(e)].append(((i, ptr), e))
                if name == 'canonical_edges' and e.get('reasoning'):
                    index['reason', e['reasoning']].append(((i, ptr), e))
            else:
                secondary.append((ptr, name, e, owner))
        for kind, primary_rows in index.items():
            if kind[0] == 'id' and len(primary_rows) > 1:
                for key, _ in primary_rows:
                    if out[key]['status'] == 'confirmed':
                        out[key].update(status='hint', why='Ambiguous edge ID within this artifact.')
        local_ids = g.get('metadata', {}).get('celex') in ('32022R2554', '32024R1774')
        for ptr, name, e, owner in secondary:
            if (g.get('contract_profile') == 'legacy_syntax_only' and name in _LISTS | _VIEWS
                    and 'source' not in e and 'target' not in e):
                candidates = index.get(('reason', e.get('reasoning')), [])
                out[i, ptr] = _compact(name, e, owner, candidates, nodes, local_ids)
            else:
                out[i, ptr] = _view(name, e, owner, index.get(_key(e), []), g, nodes)
    for item in compare_2392(d, m):
        row = out[item['i'], item['ptr']]
        row['why'] = item['why'] + ' ' + row['why']
        if not item['registered'] and row['status'] == 'confirmed':
            row['status'] = 'hint'
            row['why'] += ' No central registration for this artifact; no promotion.'
    return out
