"""Unsigned, in-memory mapping preflight with independent source occurrences."""
import unittest

import delta as d
import graph as g
import revisions as rv


def check(pairs, *, parent=None, code='32025R2392'):
    """Materialize both sides and rebuild the inventory for each address pair."""
    doc = 'celex:' + code + '@oj:eng'
    alt = doc + '~alternative'
    docs = [dict(mapping=key, rows=[]) for key in (doc, alt)]
    units, bindings, hierarchy = {}, {}, []

    def add(i, kind, local):
        data = docs[i]
        key = data['mapping']
        ref = key + '/' + local
        ptr = '/rows/' + str(len(data['rows']))
        data['rows'].append(dict(id=local, text='Synthetic provision'))
        units[ref] = dict(i=i, ptr=ptr, doc=key, local=local, type=kind,
                          locator=local, text='Synthetic provision')
        return ref

    if parent:
        aggregate = add(1, 'article_paragraph', parent)
        bindings[aggregate] = ('split', [])
    for kind, source, target_kind, target in pairs:
        src = add(1, kind, source)
        dst = add(0, target_kind, target)
        bindings[src] = ('alias', [dst])
        if parent:
            hierarchy.append(dict(src=src, dst=aggregate, i=1, ptr=units[src]['ptr']))
            bindings[aggregate][1].append(dst)
    files = [g.source(f'fixture-{i}.json', data) for i, data in enumerate(docs)]
    graph = g.materialize(docs, files, units, {}, hierarchy, [], {})
    graph.put('Comparison', 'fixture', details=g.enc(list(units)))
    proposal = rv.mapping_inventory(graph, doc, alt)
    for entry in proposal['units']:
        decision, targets = bindings.get(entry['prior']['uid'], ('retain', []))
        entry.update(decision=decision, targets=targets, official_locator=entry['locator'],
                     reason='Check the complete test address')
    path, pin, date = rv._ERRATA_XHTML[code]
    quote = units[dst]['text']
    witness = dict(prior=rv.prior(graph, dst), celex=code, official_url=d.CELLAR + path,
                   source_sha256=pin, published_on=date, locator=units[dst]['locator'],
                   quote=quote, quote_sha256=g.sha(quote))
    row = dict(action=rv.MAPPING, prior=proposal['alternate'], proposal=proposal, sources=[witness])
    row['issue_key'] = rv.issue_key(row)
    return rv.mapping_check(graph, row)


class MappingAddresses(unittest.TestCase):
    def test_annex_path_and_class(self):
        for source, good, bad in (
                ('annex-Point1-1', 'annex-point-1-1', 'annex-Point11'),
                ('annex-Point1-12', 'annex-point-1-12', 'annex-Point11-2'),
                ('annex-I-ClassI-Point1', 'annex-I-class-I-point-1', 'annex-I-class-II-point-1'),
                ('annex-II-Point3', 'annex-II-point-3', 'annex-I-point-3')):
            with self.subTest(source=source):
                check([('annex_point', source, 'annex_point', good)])
                with self.assertRaisesRegex(ValueError, 'wrong alias'):
                    check([('annex_point', source, 'annex_point', bad)])

    def test_subunit_preserves_parent(self):
        source = 'article-Art2-Para1-subunit-1'
        check([('point', source, 'point', source)])
        check([('article_paragraph', 'article-Art2-Para1', 'article_paragraph', 'article-2-paragraph-1')])
        with self.assertRaisesRegex(ValueError, 'wrong alias'):
            check([('point', source, 'point', 'article-Art2-Para2-subunit-1')])

    def test_no_generic_point_to_paragraph(self):
        for article, paragraph in ((2, 1), (1, 2), (1, 1)):
            with self.subTest(article=article, paragraph=paragraph), self.assertRaisesRegex(ValueError, 'wrong alias'):
                check([('point', f'article-Art{article}-Para{paragraph}-subunit-1',
                        'article_paragraph', f'article-{article}-paragraph-1')])

    def test_split_requires_verified_parent_and_children(self):
        for parent, child_parent, code in (('2', '2', '32025R2392'), ('1', '2', '32025R2392'),
                                            ('1', '1', '32024R2690')):
            pairs = [('point', f'article-Art1-Para{child_parent}-subunit-{n}',
                      'article_paragraph', f'article-1-paragraph-{n}') for n in (1, 2)]
            with self.subTest(parent=parent, children=child_parent, code=code), \
                    self.assertRaisesRegex(ValueError, 'ambiguous aggregate'):
                check(pairs, parent='article-Art1-Para' + parent, code=code)

    def test_citation_is_not_a_generic_legal_basis_alias(self):
        for code, n in (('32025R2392', 2), ('32024R2690', 1)):
            with self.subTest(code=code, citation=n), self.assertRaisesRegex(ValueError, 'wrong alias'):
                check([('preamble_citation', f'preamble-citation-{n}',
                        'preamble_legal_basis', 'preamble-legal-basis')], code=code)


if __name__ == '__main__':
    unittest.main()
