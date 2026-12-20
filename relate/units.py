"""Expression-qualified inventory of the AKN4EU migration corpus.

This is an index into the inputs, not an extract of official law. Only a
stored text field is a body; a holding, heading or external-reference label
cannot replace it. /act addresses title metadata only. For derived targets
the stored quote must match the full target digest. Binding issues record
source drift; neither the instrument nor the quoted projection is repaired.

Indices 6, 7 and 11 denote the registry-bound variant, its unregistered
sibling and the central mapping respectively. The sibling's suffix labels a
mapping namespace, not a distinct legal edition. Synthetic local keys denote
source-backed structure, never new official addresses or substantive links.
"""
from collections import defaultdict
import hashlib
import re


def _sha(text):
    return 'sha256:' + hashlib.sha256(text.encode('utf-8')).hexdigest()


def _expressions(d, m):
    if len(d) != len(m):
        raise ValueError('Manifest and graph population differ')
    registry = d[11]['documents']
    by_path = {row['artifact_path']: row for row in registry}
    if len(by_path) != len(registry):
        raise ValueError('Duplicate registry path')
    docs = {}
    for i, item in enumerate(m):
        if i in (7, 11):
            continue
        reg = by_path.pop(item['source'].removeprefix('original/'), None)
        if not reg or reg['artifact_sha256'] != 'sha256:' + item['source_sha256']:
            raise ValueError(f'Unbound instrument: {i}')
        docs[i] = reg['document_key']
    if by_path or len(set(docs.values())) != len(docs):
        raise ValueError('Incomplete or ambiguous document registry')
    if docs[6] != 'celex:32025R2392@oj:eng' or any(
            d[i]['metadata']['celex'] != '32025R2392' for i in (6, 7)):
        raise ValueError('Unexpected variant identity')
    docs[7] = docs[6] + '~alternative'
    return docs


def _blocks(g):
    for name in ('recitals_and_articles', 'recitals', 'article_paragraphs',
                 'annex_points', 'nodes', 'case_law', 'preamble'):
        rows = g.get(name, [])
        if name == 'recitals_and_articles' and isinstance(rows, dict):
            for group in ('recitals', 'articles', 'article_paragraphs'):
                for j, x in enumerate(rows.get(group, [])):
                    yield f'/{name}/{group}/{j}', x
        elif isinstance(rows, list):
            for j, x in enumerate(rows):
                yield f'/{name}/{j}', x
    for name in ('act_node', 'expression_node'):
        if name in g.get('document_structure', {}):
            yield '/document_structure/' + name, g['document_structure'][name]


def _locator(x):
    for field in ('source_pinpoint', 'official_source_locator', 'ecli'):
        if isinstance(x.get(field), str) and x[field]:
            return x[field]
    if 'guidance_point_number' in x:
        return f"Point {x['guidance_point_number']}"
    if x.get('type') == 'recital':
        n = x.get('recital_number', x.get('number'))
        if n is not None:
            return f'Recital {n}'
    if 'article_number' in x:
        article = f"Article {x['article_number']}"
        n = x.get('paragraph_number')
        if x.get('akn4eu_paragraph_kind') == 'numbered' and n is not None:
            return f'{article}({n})'
        if x.get('akn4eu_paragraph_kind') == 'single' or 'paragraph_number' not in x:
            return article
        return article + ' [' + x['id'] + ']'
    if x.get('type') == 'annex_point':
        return x['id']
    return x.get('title') or x['id']


class _Index:
    def __init__(self):
        self.units = {}
        self.aliases = {}
        self.parents = {}

    def alias(self, i, key, ref):
        if key and self.aliases.setdefault((i, key), ref) != ref:
            raise ValueError(f'Ambiguous alias in instrument {i}: {key}')

    def add(self, i, doc, ptr, local, kind, locator, text='', **extra):
        ref = doc + '/' + local
        if ref in self.units or not local or not kind or not isinstance(text, str):
            raise ValueError(f'Duplicate or malformed unit: {ref} at {ptr}')
        self.units[ref] = dict(doc=doc, local=local, type=kind, locator=locator,
                               text=text, i=i, ptr=ptr, **extra)
        self.alias(i, local, ref)
        self.alias(i, ref, ref)
        return ref

    def instrument(self, i, doc, g):
        for ptr, x in _blocks(g):
            kind = x.get('type') or x['unit_type']
            attrs = {'semantic_type': x.get('semantic_type') or x.get('unit_type') or kind}
            heading = x.get('heading') or x.get('title') or x.get('title_verbatim')
            if heading:
                attrs['heading'] = heading
            if kind == 'annex_point' and not x.get('text'):
                attrs['text_gap'] = 'No body in this mapping; a title is not operative text.'
            if kind == 'case_law':
                if not x.get('text'):
                    attrs['text_gap'] = 'No decision text; holding and pinpoints remain source fields.'
                matches = [j for j, y in enumerate(g.get('judgments', [])) if y == x]
                if len(matches) == 1:
                    attrs['mirror_ptr'] = f'/judgments/{matches[0]}'
                # The legacy DE row repeats the provider ID in its CELEX field.
                celex = x.get('celex') or ''
                attrs.update(ecli=x.get('ecli', ''),
                             celex=celex if re.fullmatch(r'6[0-9]{4}[A-Z]{2}[0-9]{4}', celex) else '',
                             source_celex=celex)
            ref = self.add(i, doc, ptr, x['id'], kind, _locator(x), x.get('text', ''), **attrs)
            self.alias(i, x.get('canonical_ref'), ref)
            self.subunits(i, doc, ptr, x, ref)
        for name in ('canonical_edges', 'structural_edges', 'cross_document_relations'):
            sides = ('source',) if name == 'cross_document_relations' else ('source', 'target')
            for n, edge in enumerate(g.get(name, [])):
                for side in sides:
                    local = edge.get(side)
                    ref = self.aliases.get((i, local))
                    canonical = edge.get(side + '_canonical_ref')
                    if (not ref or self.units[ref]['local'] != local
                            or canonical is not None and self.aliases.get((i, canonical)) != ref):
                        raise ValueError(f'Unresolved instrument endpoint: {i} /{name}/{n} {side}')

    def metadata(self, i, doc, g):
        meta = g['metadata']
        # Central /act hashes bind title metadata, not the operative document.
        title_key = next((k for k in ('official_title', 'official_long_title',
                          'title', 'document_title', 'document') if meta.get(k)), None)
        if title_key:
            title = meta[title_key]
            if title_key != 'document_title':
                self.add(i, doc, '/metadata', 'act', 'legal_act', 'Act (metadata only)',
                         title, text_field=title_key)
                name = 'act-title'
            else:
                name = 'document-title'
            self.add(i, doc, '/metadata/' + title_key, name, 'document_title',
                     'Title (mapping metadata)', title)

        def parts(ptr, name, label, rows):
            many = isinstance(rows, list)
            for n, x in enumerate(rows if many else [rows]):
                suffix = f'-{n+1}' if many else ''
                source = f'{ptr}/{n}' if many else ptr
                text = x['text'] if isinstance(x, dict) else x
                self.add(i, doc, source, name + suffix, name.replace('-', '_'),
                         f'{label} {n+1}' if many else label, text)

        structure = g.get('document_structure', {})
        for path, obj in (('/preamble', g.get('preamble')),
                          ('/metadata/akn4eu_preamble', meta.get('akn4eu_preamble')),
                          ('/document_structure/preamble', structure.get('preamble'))):
            if not isinstance(obj, dict):
                continue
            for key, x in obj.items():
                role = key.removeprefix('akn4eu_')
                if role in ('title_parts', 'acting_entity', 'citations', 'whereas_formula',
                            'recital_introducer', 'enacting_formula'):
                    role = role.removesuffix('s') if role in ('title_parts', 'citations') else role
                    parts(path + '/' + key, 'preamble-' + role.replace('_', '-'),
                          'Preamble ' + role.replace('_', ' '), x)
        for key in ('preamble_text', 'enacting_formula'):
            if key in structure:
                parts('/document_structure/' + key, key.replace('_', '-'),
                      key.replace('_', ' '), structure[key])
        if 'binding_formula' in structure.get('conclusions', {}):
            parts('/document_structure/conclusions/binding_formula', 'binding-formula',
                  'Binding formula', structure['conclusions']['binding_formula'])
        parts('/conclusions', 'conclusion', 'Conclusion', g.get('conclusions', []))
        parts('/metadata/akn4eu_conclusions', 'conclusion', 'Conclusion',
              meta.get('akn4eu_conclusions', []))
        parts('/official_journal_footnotes', 'footnote', 'OJ footnote',
              g.get('official_journal_footnotes', []))
        for n, case in enumerate(g.get('case_law', [])):
            for j, clause in enumerate(case.get('operative_clauses', [])):
                self.add(i, doc, f'/case_law/{n}/operative_clauses/{j}',
                         case['id'] + f'-operative-{j+1}', 'operative_clause',
                         f"{_locator(case)} operative clause {clause['number']}", clause['text'])

    def derived(self, j, edge):
        target = edge['target']
        doc = target['document_key']
        ref = target['canonical_ref']
        src = edge['source']['canonical_ref']
        origin = self.units.get(src)
        status = edge['qualifiers'].get('derived_target_status')
        anchors = [(k, a) for k, a in enumerate(edge['evidence'])
                   if a['canonical_ref'] == ref and a['anchor_role'] == 'referenced_target']
        if (doc != 'celex:32024R1689@derived-post-amendment-32026R1744:eng'
                or not ref.startswith(doc + '/') or edge['relation'] != 'amends'
                or not origin or origin['doc'] != 'celex:32026R1744@oj:eng'
                or status != 'non-official-derived-projection' or len(anchors) != 1):
            raise ValueError(f'Unbound derived expression: {ref}')
        k, a = anchors[0]
        text = a['quote']
        digest = _sha(text)
        # Never turn a partial extract into the full unit. All three hashes
        # must independently designate the exact same bytes.
        if not text or not (digest == a['quote_sha256'] == a['node_content_sha256']
                            == target['node_content_sha256']):
            raise ValueError(f'Derived target is not a full unit: {ref}')
        if ref in self.units:
            if self.units[ref]['text'] != text or self.units[ref]['source_ref'] != src:
                raise ValueError(f'Conflicting derived provenance: {ref}')
            return
        issue = ''
        if text not in origin['text'] or _sha(origin['text']) != edge['source']['node_content_sha256']:
            issue = 'Projection does not match preserved amendment text; inspect central correction history.'
        local = ref.removeprefix(doc + '/')
        self.add(11, doc, f'/edges/{j}/evidence/{k}', local, 'derived_unit', a['locator'],
                 text, expression_status=status, source_ref=src, text_field='quote',
                 disclaimer=edge['qualifiers']['derived_target_disclaimer'], binding_issue=issue)

    def central(self, central):
        for j, edge in enumerate(central['edges']):
            if '@derived-' in edge['target']['document_key']:
                self.derived(j, edge)
            for x in (edge['source'], edge['target'], *edge['evidence']):
                ref = x['canonical_ref']
                u = self.units.get(ref)
                if (not u or x.get('document_key', u['doc']) != u['doc']
                        or x.get('local_node_id', u['local']) != u['local']):
                    raise ValueError(f'Unknown or conflicting central address: {ref}')
                if u['i'] == 7:
                    raise ValueError(f'Central reference to unregistered variant: {ref}')
                self.alias(11, ref, ref)
                for name in ('artifact_canonical_ref', 'node_ref'):
                    alias = x.get(name)
                    if not alias:
                        continue
                    if u['local'] == 'act' and alias == u['doc']:
                        self.alias(u['i'], alias, ref)
                    elif (u['local'] in ('act-title', 'preamble-citation-2')
                          and alias == u['doc'].split('@')[0] + '/' + u['local']):
                        self.alias(u['i'], alias, ref)
                    if self.aliases.get((u['i'], alias)) != ref:
                        raise ValueError(f'Conflicting artifact reference: {alias} != {ref}')
                    self.alias(11, alias, ref)
                if _sha(u['text']) != x['node_content_sha256']:
                    u['binding_issue'] = 'Central hash differs from instrument; original body retained.'

    def parent(self, i, child, parent, ptr):
        src = self.aliases.get((i, child))
        dst = self.aliases.get((i, parent))
        if not src or not dst or self.units[src]['doc'] != self.units[dst]['doc']:
            raise ValueError(f'Unresolved structure in {i} at {ptr}: {child} -> {parent}')
        if src in self.parents:
            if self.parents[src]['dst'] != dst:
                raise ValueError(f'Conflicting immediate parent of {src}: {dst}')
            return
        cursor = dst
        while cursor in self.parents:
            cursor = self.parents[cursor]['dst']
        if cursor == src:
            raise ValueError(f'Cyclic hierarchy: {src}')
        self.parents[src] = dict(src=src, dst=dst, i=i, ptr=ptr)

    def structure(self, i, doc, g):
        meta = g['metadata']
        hierarchy = meta.get('akn4eu_hierarchy', [])
        for j, x in enumerate(hierarchy):
            self.add(i, doc, f'/metadata/akn4eu_hierarchy/{j}',
                     x.get('id', f'hierarchy-{j+1}'), x['type'], x['num'],
                     heading=x.get('heading') or '')
        for key in ('canonical_edges', 'structural_edges'):
            for j, edge in enumerate(g.get(key, [])):
                if edge['relation'] == 'part_of':
                    self.parent(i, edge['source'], edge['target'], f'/{key}/{j}')
        for j, edge in enumerate(meta.get('akn4eu_hierarchy_edges', [])):
            if edge['relation'] == 'part_of':
                self.parent(i, edge['from'], edge['to'], f'/metadata/akn4eu_hierarchy_edges/{j}')
        for j, x in enumerate(g.get('article_index', [])):
            local = f"index-article-{x['article']}"
            ptr = f'/article_index/{j}'
            self.add(i, doc, ptr, local, 'article', f"Article {x['article']}", heading=x['heading'])
            for kid in x['paragraph_ids']:
                self.parent(i, kid, local, ptr)
        for ptr, x in _blocks(g):
            for kid in x.get('paragraph_ids', []):
                self.parent(i, kid, x['id'], ptr)

    def headings(self, i, doc, g):
        headings = {x['code']: x for x in g.get('headings', [])}
        for j, x in enumerate(g.get('headings', [])):
            ptr = f'/headings/{j}'
            code = x['code']
            self.add(i, doc, ptr, 'heading-' + code, 'heading',
                     code + ' ' + x['title'], heading=x['title'])
            if x['depth'] > 1:
                outer = code.rpartition('.')[0]
                if outer not in headings or headings[outer]['depth'] + 1 != x['depth']:
                    raise ValueError(f'Unresolved heading: {code}')
                self.parent(i, 'heading-' + code, 'heading-' + outer, ptr)
        for j, node in enumerate(g.get('nodes', [])):
            path = node.get('section_path', [])
            if path:
                for n, x in enumerate(path):
                    if (headings.get(x['code']) != x or x['depth'] != n+1
                            or n and x['code'].rpartition('.')[0] != path[n-1]['code']):
                        raise ValueError(f'Conflicting guidance path: {node["id"]}')
                self.parent(i, node['id'], 'heading-' + path[-1]['code'], f'/nodes/{j}')

    def ancestry(self, i, doc, g):
        # Repeated labels (e.g. "Section 1") require an exact parent path.
        paths = {}
        ids = {}
        for j, x in enumerate(g['metadata'].get('akn4eu_hierarchy', [])):
            ptr = f'/metadata/akn4eu_hierarchy/{j}'
            local = x.get('id', f'hierarchy-{j+1}')
            outer = ()
            if x.get('parent'):
                candidates = [p for p, token in paths.items() if p[-1] == x['parent']
                              and (not x.get('parent_id') or token == x['parent_id'])]
                if len(candidates) != 1:
                    raise ValueError(f'Unresolved metadata ancestry: {ptr}')
                outer = candidates[0]
                self.parent(i, local, paths[outer], ptr)
            path = outer + (x['num'],)
            if path in paths:
                raise ValueError(f'Ambiguous metadata ancestry: {path}')
            paths[path] = local

        for j, x in enumerate(g.get('article_index', [])):
            ptr = f'/article_index/{j}'
            path = ()
            for key in ('chapter', 'section'):
                block = x.get(key)
                if not block:
                    continue
                outer = path
                path = outer + (block['label'],)
                if path not in paths:
                    local = 'index-' + '-'.join(path)
                    self.add(i, doc, ptr + '/' + key, local, key, block['label'],
                             heading=block['title'])
                    paths[path] = local
                    if outer:
                        self.parent(i, local, paths[outer], ptr)
                elif self.units[self.aliases[i, paths[path]]]['heading'] != block['title']:
                    raise ValueError(f'Conflicting heading: {path}')
            if path:
                self.parent(i, f"index-article-{x['article']}", paths[path], ptr)

        for ptr, x in _blocks(g):
            local = x['id']
            path = tuple(x.get('ancestry', []))
            if x.get('type') == 'article_paragraph' and 'article_number' in x:
                if self.aliases[i, local] in self.parents:
                    continue  # Explicit article index or native article wins.
                number = str(x['article_number'])
                heading = x.get('akn4eu_heading') or ''
                if number not in ids:
                    # No producer ID: label a structural grouping only. Never
                    # fabricate a body or use a missing native article ID.
                    group = 'group-article-' + number
                    self.add(i, doc, ptr + '/article_number', group, 'article',
                             'Article ' + number, heading=heading)
                    ids[number] = (group, heading, path)
                group, saved, ancestry = ids[number]
                if (heading, path) != (saved, ancestry):
                    raise ValueError(f'Inconsistent article grouping: {local}')
                self.parent(i, local, group, ptr)
                local = group
            elif (x.get('type') or x.get('unit_type')) != 'article':
                continue
            if path:
                if path not in paths:
                    raise ValueError(f'Unknown article ancestry: {path}')
                self.parent(i, local, paths[path], ptr)

    def annex_headers(self, i, doc, g):
        meta = g['metadata']
        headers = [(f'/metadata/akn4eu_annexes/{j}', x)
                   for j, x in enumerate(meta.get('akn4eu_annexes', []))]
        if meta.get('akn4eu_annex'):
            headers.append(('/metadata/akn4eu_annex/akn4eu_annex_headerofannex',
                            meta['akn4eu_annex']['akn4eu_annex_headerofannex']))
        # CRA and AI Act already have explicit annex root nodes. Do not
        # project their section header metadata as a second hierarchy.
        points = g.get('annex_points', [])
        by_id = {p['id']: p for p in points}
        for p in points:
            if 'parent_point' not in p:
                continue
            # Legacy parent_point denotes a printed point, while the CRA
            # stores an ID. Check the actual target; don't rewrite either.
            link = self.parents.get(self.aliases[i, p['id']])
            target = by_id.get(self.units[link['dst']]['local']) if link else None
            parent = p['parent_point']
            if ((target is None and parent is not None) or
                    (target is not None and parent not in (target['id'], target.get('point')))):
                raise ValueError(f"Conflicting annex parent for {p['id']}: {parent}")
        labels = {p.get('akn4eu_headerofannex_ref') for p in points
                  if p.get('akn4eu_annex_element') == 'doc' or p.get('unit_type') == 'annex'}
        roots = {}
        for ptr, h in headers:
            label = h.get('num') or h['akn4eu_annex_headerofannex']['num']
            if label not in labels:
                local = 'header-' + label
                self.add(i, doc, ptr, local, 'annex_header', label, heading=h['heading'])
                roots[label] = local
        groups = {}
        for j, x in enumerate(points):
            label = x.get('akn4eu_headerofannex_ref')
            if label not in roots or x.get('parent_point') is not None:
                continue
            ptr = f'/annex_points/{j}'
            local = roots[label]
            cls = x.get('class_name')
            if cls:
                if (label, cls) not in groups:
                    group = local + '-' + cls
                    self.add(i, doc, ptr + '/class_name', group, 'annex_class', cls)
                    self.parent(i, group, local, ptr)
                    groups[label, cls] = group
                local = groups[label, cls]
            self.parent(i, x['id'], local, ptr)

    def subunits(self, i, doc, ptr, node, container):
        stack = []
        for j, sub in enumerate(node.get('akn4eu_sub_units', [])):
            path = f'{ptr}/akn4eu_sub_units/{j}'
            local = node['id'] + f'-subunit-{j+1}'
            depth = sub.get('depth')
            marker = sub['marker']
            locator = f"{_locator(node)}, {sub.get('path', marker)} [subunit {j+1}]"
            # Some legacy arrays flatten nested points, including duplicate
            # markers. The containing paragraph alone is not proof of depth.
            gap = 'No immediate parent recorded' if depth is None else ''
            self.add(i, doc, path, local, sub.get('type', 'subunit'), locator,
                     sub['text'], container=container, structure_gap=gap)
            if depth is None:
                continue
            if type(depth) is not int or depth < 1 or depth > len(stack) + 1:
                raise ValueError(f'Invalid subunit depth: {path}')
            del stack[depth-1:]
            parent, expected = stack[-1] if stack else (node['id'], None)
            if sub.get('parent_marker') != expected:
                raise ValueError(f'Unresolved parent marker: {path}')
            self.parent(i, local, parent, path)
            stack.append((local, marker))


def _variant_addresses(d, index):
    """Comparison keys only. Never feed these back into the alias table."""
    result = {}
    for i in (6, 7):
        def locate(key, local):
            if (i, key) in result:
                raise ValueError(f'Ambiguous comparison address: {key}')
            result[i, key] = index.aliases[i, local]

        for key in ('act', 'act-title'):
            if (i, key) in index.aliases:
                locate((key,), key)
        for ptr, x in _blocks(d[i]):
            local = x['id']
            if x['type'] == 'recital':
                locate(('recital', local), local)
            elif i == 6 and x['type'] == 'preamble_legal_basis':
                locate(('legal-basis',), local)
            elif i == 6 and x['type'] == 'annex_point':
                match = re.fullmatch(r'annex-(I|II)(?:-class-(I|II))?-point-([0-9]+)', local)
                if match:
                    locate(('annex',) + match.groups(), local)
            elif i == 7 and x['type'] == 'annex_point':
                cls = x.get('class_name')
                locate(('annex', x['annex'], cls.removeprefix('Class ') if cls else None,
                        str(x['point'])), local)
            elif i == 6 and x['type'] == 'article_paragraph':
                match = re.fullmatch(r'article-([123])-paragraph-([12])', local)
                if match:
                    locate(('article',) + match.groups(), local)
            elif i == 7 and x['type'] == 'article_paragraph':
                article = str(x['article_number'])
                if article == '1':
                    for j, sub in enumerate(x['akn4eu_sub_units']):
                        if sub['marker'] in ('(1)', '(2)'):
                            locate(('article', '1', sub['marker'][1]), local + f'-subunit-{j+1}')
                else:
                    locate(('article', article, str(x['paragraph_number'])), local)
    for j, citation in enumerate(d[7]['metadata']['akn4eu_preamble']['akn4eu_citations']):
        if citation.get('akn4eu_citation_role') == 'legalBasis':
            locate(('legal-basis',), f'preamble-citation-{j+1}')
    return result


def _variant_units(d, index):
    pdf = {6: d[6]['metadata']['official_source']['source_pdf_sha256'],
           7: d[7]['metadata']['source_manifestation']['manifestation_sha256']}
    addresses = _variant_addresses(d, index)
    slots = {ref: key for (_, key), ref in addresses.items()}
    titles = {(i, x['id']): x['title'] for i in (6, 7) for x in d[i]['annex_points']}
    for ref, u in index.units.items():
        i = u['i']
        if i not in (6, 7):
            continue
        key = slots.get(ref)
        opposite = 7 if i == 6 else 6
        other = addresses.get((opposite, key))
        components = []
        if pdf[6] != pdf[7] or not re.fullmatch('[a-f0-9]{64}', pdf[6]):
            status, reason = 'source_conflict', 'Source PDF binding differs or is invalid.'
            other = None
        elif i == 7 and u['local'] == 'article-Art1-Para1':
            components = [addresses[6, ('article', '1', n)] for n in ('1', '2')
                          if (6, ('article', '1', n)) in addresses]
            if len(components) == 2 and all(index.units[r]['text'] in u['text'] for r in components):
                status = 'combined_definitions'
                reason = 'One Article 1 block contains both separately indexed definition texts.'
            else:
                status, reason = 'different_text', 'Article 1 does not contain both definitions.'
        elif not other:
            status, reason = 'no_counterpart', 'No separately addressed counterpart in the other mapping.'
        else:
            a, b = [index.units[addresses[n, key]] for n in (6, 7)]
            if key[0] == 'annex' and (titles[6, a['local']] == titles[7, b['local']]
                    and b['text'] == titles[6, a['local']] + '\n' + a['text']):
                status, reason = 'title_plus_body', 'Alternative embeds identical title, LF and exact body.'
            elif a['text'] and a['text'] == b['text']:
                if key[:2] == ('article', '1'):
                    status, reason = 'split_definition', 'Exact text, paragraph in one mapping and point in the other.'
                else:
                    status, reason = 'exact_text', 'Same comparison address and exact text; not a legal identity finding.'
            else:
                status, reason = 'different_text', 'Comparable address but unequal stored text; retain both verbatim.'
        yield dict(kind='unit', i=i, ptr=u['ptr'], ref=ref, locator=u['locator'],
                   counterparts=[other] if other else [], components=components,
                   source_pdf_sha256=pdf[i], text_sha256=_sha(u['text']),
                   status=status, reason=reason,
                   disposition='preserve_registered' if i == 6 else 'preserve_separately')


def _variant_ledger(d, index):
    rows = list(_variant_units(d, index))
    counterparts = {r['ref']: r['counterparts'][0] for r in rows if r['counterparts']}
    incidents = defaultdict(list)
    links = defaultdict(list)
    canonical = []
    for i in (6, 7):
        for j, e in enumerate(d[i]['canonical_edges']):
            src, dst = (index.aliases[i, e[k]] for k in ('source', 'target'))
            ptr = f'/canonical_edges/{j}'
            canonical.append((i, ptr, src, dst, e))
            links[src, dst].append((i, ptr, e))
            incidents[src].append([i, ptr])
            incidents[dst].append([i, ptr])
    # Compare directed neighborhoods before comparing predicates. Keep
    # evidence, rationale and all other payload differences independently.
    for i, ptr, src, dst, e in canonical:
        peers = links.get((counterparts.get(src), counterparts.get(dst)), [])
        diff = []
        if not peers:
            status, reason = 'only_here', 'No corresponding directed endpoints in the other mapping.'
        elif len(peers) > 1:
            status, reason = 'ambiguous', 'Multiple links between corresponding directed endpoints.'
        else:
            other = peers[0][2]
            diff = sorted(k for k in e.keys() | other.keys()
                          if k not in e or k not in other or e[k] != other[k])
            if e['relation'] == other['relation']:
                status, reason = 'same_predicate', 'Same directed addresses and predicate; not identical evidence by implication.'
            else:
                status, reason = 'different_predicate', 'Different predicates at corresponding directed addresses.'
        rows.append(dict(kind='link', i=i, ptr=ptr, src=src, dst=dst, relation=e['relation'],
                         status=status, reason=reason, differences=diff,
                         counterparts=[[n, p] for n, p, _ in peers],
                         disposition='preserve_registered' if i == 6 else 'preserve_separately'))
    for i in (6, 7):
        for ptr, x in _blocks(d[i]):
            for field, role in (('inbound_relations', 'target'), ('outbound_relations', 'source')):
                for j, view in enumerate(x.get(field, [])):
                    src, dst = (index.aliases.get((i, view.get(k)), '') for k in ('source', 'target'))
                    matches = [[n, p] for n, p, e in links.get((src, dst), [])
                               if x['id'] == view[role] and all(k in e and e[k] == v for k, v in view.items())]
                    matched = len(matches) == 1
                    rows.append(dict(kind='mirror', i=i, ptr=f'{ptr}/{field}/{j}', src=src, dst=dst,
                                     status='view_match' if matched else 'view_conflict',
                                     reason=('One matching local link and owner; all disclosed fields equal.'
                                             if matched else 'No unambiguous owner and content match.'),
                                     counterparts=matches, disposition='preserve_view'))
    for j, edge in enumerate(d[11]['edges']):
        src, dst = (edge[k]['canonical_ref'] for k in ('source', 'target'))
        if not any(index.units[r]['i'] in (6, 7) for r in (src, dst)):
            continue
        ptr = f'/edges/{j}'
        for ref in (src, dst):
            incidents[ref].append([11, ptr])
        rows.append(dict(kind='cross', i=11, ptr=ptr, src=src, dst=dst, relation=edge['relation'],
                         status='registry_only', reason='Central registry binds the first mapping only.',
                         disposition='do_not_duplicate_to_alternative'))
    for r in rows:
        if r['kind'] == 'unit':
            r['incident'] = incidents[r['ref']]
    return rows


def inventory(d, m):
    """Return units, source-scoped aliases, immediate structure and variant ledger."""
    index = _Index()
    for i, doc in sorted(_expressions(d, m).items()):
        index.instrument(i, doc, d[i])
        index.metadata(i, doc, d[i])
        index.structure(i, doc, d[i])
        index.headings(i, doc, d[i])
        index.ancestry(i, doc, d[i])
        index.annex_headers(i, doc, d[i])
    index.central(d[11])
    return index.units, index.aliases, list(index.parents.values()), _variant_ledger(d, index)
