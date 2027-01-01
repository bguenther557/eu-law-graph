"""Reviewed overlays on a pinned graph; no I/O, authorization, sealing or publication."""
from collections import ChainMap, Counter, defaultdict
import re
import unicodedata
from urllib.parse import unquote

import delta as d
import graph as g
from graph import digest, enc, parse, require, sha

SCHEMA = 'akn4eu/revision@1'
CHECKS = ('official_text expression_and_date evidence prior_and_lineage '
          'dependencies omissions reasoning rights_and_privacy').split()
TEXT = ('source_correction', 'corrigendum')
UNIT = TEXT + ('locator_correction',)
PRIVATE = re.compile(r'(?<![\w-])1[\w-]{30,34}(?![\w-])|\b(?:legal[ _-]?opinions?|'
                     r'(?:google|shared)[ _-]?drive|file[ _-]?id|internal[ _-]?only)\b', re.I)

# Revision evidence, not a document-admission allowlist. The three notices are
# independent English OJ items; neither their URLs nor dates derive from the acts.
# CELEX -> exact CELLAR item, SHA-256 of XHTML bytes, OJ publication date.
REVISION_XHTML = {
    '32024R2690': (
        '28f15de8-8ce9-11ef-a130-01aa75ed71a1.0006.03/DOC_1',
        '1d10f42c31a2b3c6b929b4696a04093ee1d84a298c0c0437a22f8718a9ffb3cd', '2024-10-18'),
    '32024R1774': (
        'dc25b21e-328d-11ef-a61b-01aa75ed71a1.0006.03/DOC_1',
        '3fbf45496164c4951eb66c56de0f08c3b8c9749a00532fd6f1ee7a831f037920', '2024-06-25'),
    '32024R1774R(02)': (
        'd43ebba5-3124-11f0-8a44-01aa75ed71a1.0006.03/DOC_1',
        '7d372558c4b301e53fa52e086b19392469564de8a9eca1bd2d6d501088f3ff02', '2025-05-15'),
    '32024R2847': (
        '21b7d4eb-a6e2-11ef-85f0-01aa75ed71a1.0006.03/DOC_1',
        'fe0cca4a0caec50e7cf5a91432b94a19b211f86be8584fdba56372bdcea571ed', '2024-11-20'),
    '32024R2847R(02)': (
        '696c22ec-56e1-11f0-a9d0-01aa75ed71a1.0006.03/DOC_1',
        '8fb5f7dad72e6d9211b28ee3daf88eb85df0c64c33382c8568b586e6d31c1bd9', '2025-07-02'),
    '32024R2847R(04)': (
        '0ac89423-aaf2-11f0-89c6-01aa75ed71a1.0006.03/DOC_1',
        '56458cbf1c09f57ac261cd785d15c345309177d9b5d487cb08c30051d320cc9c', '2025-10-17'),
}


# One predecessor only. The first hash commits to the qualified prior, exact
# edit (including incidence), ordered OJ witnesses and date, not permissions.
# The second binds the original occurrence, including its artifact and cells.
_ERRATA_PREDECESSOR = 'a4f5d03d67f5812587ba154970b0996b9a8ce0f0b058195bff51b8bcebb42804'
_ERRATA_XHTML = {
    '32024R1689': (
        'dc8116a1-3fe6-11ef-865a-01aa75ed71a1.0006.03/DOC_1',
        '8f0b656302f9864cc87e040c371f209a9d65ae1a6cecc25ca5eb737e872d721a', '2024-07-12'),
    '32024R2690': REVISION_XHTML['32024R2690'],
    '32025R2392': (
        '2d4a6388-ce5f-11f0-8da2-01aa75ed71a1.0006.03/DOC_1',
        '8dd48c7990527289ea46b5bd2f3c4dbbac95a89d99de2f3aa5388c3bc9398e0e', '2025-12-01'),
}
_REGISTERED = 'celex:32025R2392@oj:eng/annex-II-point-3'
_ALTERNATE = 'celex:32025R2392@oj:eng~alternative/annex-II-Point3'
_DEPENDENT = 'f1e7441711f7b726c5c9e9141c3ae2d898d5915e16328ee63184db16e84d3218'
_ORIGINAL_SUPPORT = '44888673ca7d4035564881f810d45d62eb8ec7266940b7e9d5a6c33b8ce7bc3b'
_PROJECTED_SUPPORT = ('3b2251e871054ece74d23d3712079f5aa129bad0ecdb7720a98a6320d8c9734f',
                      'a89e65f81903274b8c0bc0a28542155bcae86b9a345610c6f03c70e1d5151732',
                      '3893b3c36746be53e797835d96ba643cfbe25ffc3c27e549e01ccaf9ba19406f')
_ERRATA = {
    'celex:32024R1689@oj:eng/article-Art41-Para1-subunit-3': (
        'c0de1c6e5bedf98032b7355e525ee41da08e651c81b7e6a3412d0f9411a88f55',
        '2d65e9fd6dcf183909924e8a7f2f9727903b7e2b553d7cd04063773f7289d546'),
    'celex:32024R2690@oj:eng/annex-Point10-3': (
        '8cac6607014f6529133c7a4d84036f1fb1c3c75e905d0453eac2c7490dc4f9c4',
        '361b035242d816b1d855dd090b4d60874d222d823f7fd8c7a6cee17b989e7608'),
    'celex:32024R2690@oj:eng/preamble-citation-1': (
        '20c388e6442ac1177ce51680345db21dd0159faed1677e947eac2c5fb7a3a412',
        '29e0950778d14ff444b1898a0af9d16581ef7817d0ae9e5c1fc6dec8be1739ad'),
    'celex:32024R2690@oj:eng/recital-28': (
        '2c10c6839b7566cc8a11f12aeabd20efcd1c822cc9903da34cee89dca3e2dc98',
        'f6e144912865494862e00492e981a04d125d676c3ad557d00077e341afb1db96'),
    'celex:32025R2392@oj:eng~alternative/annex-II-Point3': (
        '06a9c44ac334ccaf760d4c2f78e06284c28ebbfdbc60948e9c833854bad1a63b',
        '340e8ed909e4c3bb2858d2c606bdc38aa9f0a0363661c0ac290045eb54383df9'),
    'celex:32025R2392@oj:eng/annex-II-point-3': (
        'fd507c57a1974188bb5a4fa13babaff298563844cedc94ffe5f06dec39039bce',
        '25c4a078843e7216a4de4fb244471bc66a6c9be8dff3a55023685ea3f0929564'),
    'f1e7441711f7b726c5c9e9141c3ae2d898d5915e16328ee63184db16e84d3218': (
        '41387f761944ae17d51095e39048c86eed615f1b6a710b935583da3a2a7934ce',
        '97f5b870b331ba303f1c680e143d7e7e8fd3ddaa1cb2c118272ca49f330648bf'),
}


_FLAGS = ('official_verified', 'public', 'rights_cleared', 'privacy_checked')


def _scoped(row):
    uid = (row.get('prior') or {}).get('uid')
    if row.get('predecessor') != _ERRATA_PREDECESSOR or uid not in _ERRATA:
        return False
    sources = [{k: v for k, v in w.items() if k not in _FLAGS} for w in row['sources']]
    proposal = row['proposal']
    if row['action'] == 'replace':
        # _verify_edge independently requires the complete review declaration.
        proposal = {k: v for k, v in proposal.items() if k != 'review'}
    material = [row['action'], row['prior'], proposal, sources, row['as_of']]
    require(digest(material) == _ERRATA[uid][0], 'erratum outside scope')
    return True


def _paired(rows):
    # Distinct text, origins and offsets. A single registered replacement;
    # no promotion, withdrawal or retargeting of the retained hints.
    edits = {(x['prior'] or {}).get('uid'): x for x in rows if x['predecessor'] == _ERRATA_PREDECESSOR}
    for uid in (edits.keys() & _ERRATA.keys()) - {_DEPENDENT}:
        for prior_item in edits[uid]['proposal']['incident']:
            require(prior_item['uid'] == _DEPENDENT or prior_item['uid'] not in edits, 'retained hint')
    pair = {_REGISTERED, _ALTERNATE, _DEPENDENT}
    if pair.intersection(edits):
        require(pair.issubset(edits) and
                edits[_REGISTERED]['proposal']['incident'] == [edits[_DEPENDENT]['prior']],
                'paired renderings and registered replacement required')
        for row in rows:
            if (row['prior'] or {}).get('uid') not in pair:
                require(not any(w['prior']['uid'] in pair for w in row['sources']), 'extra paired dependency')


# Official English instructions (© European Union): OJ L 2025/90420,
# 2025/90555 and 2025/90828. Bind the complete notice excerpt, not merely a
# substring common to both readings. No source-row, author or review identifiers.
_DORA_PARENT = 'celex:32024R1774@oj:eng/article-Art22-Para1'
_DORA_POINT = _DORA_PARENT + '-subunit-7'
_NOTICES = {
    '32024R1774R(02)': (
        (_DORA_POINT, _DORA_PARENT),
        'Article 15 of Commission Delegated Regulation (EU) 2024/1772',
        'Article 8(2) of Commission Delegated Regulation (EU) 2024/1772',
        '5462480dd54f0324002b30beeec7a560ed705754e7285125e8ab4ac2d7874d36'),
    '32024R2847R(02)': (
        ('celex:32024R2847@oj:eng/article-Art64-Para10',),
        'By way of derogation from paragraphs 3 to 9, the administrative fines referred to in those paragraphs '
        'shall not apply to the following:',
        'By way of derogation from paragraphs 2 to 9, the administrative fines referred to in those paragraphs '
        'shall not apply to the following:',
        'b5e4b72a120b24003642b8b9b1f28bfc6ddacd4209a4fbd4bb560dedc21789a9'),
    '32024R2847R(04)': (
        ('celex:32024R2847@oj:eng/article-Art67-Para1',),
        '69. Regulation (EU) 2024/2847 of the European Parliament and of the Council',
        '72. Regulation (EU) 2024/2847 of the European Parliament and of the Council',
        'bf1729f928c6f549e822a15025eea8e416128601a8ab8bea150cea0492dd5fa5'),
}


def prior(G, uid):
    """The complete precondition for one existing assertion or text-bearing unit."""
    require(isinstance(uid, str) and uid in G.nodes, 'unknown prior')
    label, p = G.nodes[uid]
    require(label in ('LegalUnit', 'RelationAssertion'), 'prior type')
    content = p['text_sha256'] if label == 'LegalUnit' else p['content_sha256']
    return dict(uid=uid, origin=p['origin'], row_sha256=digest(p), content_sha256=content)


# A mapping correction changes visibility, never source text or legal effect. It
# must not run through the generic assertion-retirement or text-splice paths.
MAPPING = 'canonicalize_mapping'
_ARCHIVE = {'LegalExpression': 'HistoricalExpression', 'LegalUnit': 'HistoricalUnit',
            'RelationAssertion': 'HistoricalAssertion'}


def expression_prior(G, doc):
    label, p = G.nodes['expr:' + doc]
    require(label == 'LegalExpression' and p['doc'] == doc and p['language'] == 'eng'
            and not p['derived'] and p['celex'], 'mapping expression')
    refs = sorted((uid, u['origin']) for uid, (kind, u) in G.nodes.items()
                  if kind == 'LegalUnit' and u['doc'] == doc)
    files = {G.nodes[o][1]['artifact'] for _, o in refs}
    require(len(files) == 1, 'ambiguous mapping origin')
    blob = files.pop()
    root = 'o:' + blob + ':'
    require(G.nodes[root][0] == 'Occurrence' and G.nodes[root][1]['ptr'] == '', 'mapping root')
    return dict(uid=p['uid'], origin=root, row_sha256=digest(p), content_sha256=digest(refs))


def _mapping_origin(G, p):
    kind, o = G.nodes[p['origin']]
    artifact = G.nodes['file:' + o['artifact']][1]
    require(kind == 'Occurrence' and g.occ(artifact, o['ptr']) == p['origin'], 'mapping occurrence')
    return dict(path=artifact['path'], blob=artifact['blob'], pointer='json-pointer:' + o['ptr'])


def mapping_inventory(G, canonical, alternate):
    """Produce unadjudicated rows. There is deliberately no default decision."""
    code, language = d.expression(canonical)
    require(code and canonical == 'celex:' + code + '@oj:eng' and language == 'en'
            and alternate == canonical + '~alternative', 'different work, edition or language')
    primary, other = (expression_prior(G, doc) for doc in (canonical, alternate))
    require(primary['origin'] != other['origin'] and all(G.nodes[p['uid']][1]['celex'] == code
            for p in (primary, other)), 'mapping identity')
    docs = {canonical, alternate}
    units = {uid: p for uid, (kind, p) in G.nodes.items() if kind == 'LegalUnit' and p['doc'] in docs}
    for uid, p in units.items():
        require(uid == p['doc'] + '/' + p['local'] and p['celex'] == code and not p['ecli']
                and p['text_sha256'] == sha(p['text']), 'invalid mapping unit')
    revisions = {uid for uid, (kind, p) in G.nodes.items() if kind == 'RelationAssertion'
                 and (p['src'] in units or p['dst'] in units)}
    links = []
    for s, k, t, props in G.edges:
        if k == 'ANCHORS_IN' and t in units:
            revisions.add(G.nodes[s][1]['revision'])
        if k in ('PART_OF', 'UNIT') and (t in units or s in units):
            require((k == 'UNIT' and t in units and s == 'expr:' + units[t]['doc']) or
                    (k == 'PART_OF' and s in units and t in units and units[s]['doc'] == units[t]['doc']),
                    'unaccounted mapping hierarchy')
            links.append([s, k, t, props])
    require(Counter(t for s,k,t,_ in links if k == 'UNIT') == Counter(units.keys()), 'mapping membership')
    support = defaultdict(list)
    for kind, p in G.nodes.values():
        if kind in ('Rationale', 'EvidenceAnchor', 'ReviewDecision') and p.get('revision') in revisions:
            support[p['revision']].append([kind, p])
    compares = [p for l, p in G.nodes.values() if l == 'Comparison' and any(x + '/' in p['details'] for x in docs)]
    require(compares, 'missing mapping comparison')
    proposal = dict(canonical=primary, alternate=other, hierarchy_sha256=digest(sorted(links, key=enc)),
                    comparisons_sha256=digest(sorted(compares, key=enc)), units=[], assertions=[])
    for uid in sorted(units):
        p = units[uid]
        proposal['units'].append(dict(prior=prior(G, uid), occurrence=_mapping_origin(G,p),
            unit_type=p['type'], locator=p['locator'], decision=None, targets=[], official_locator=None, reason=None))
    for uid in sorted(revisions):
        p = G.nodes[uid][1]
        require(G.nodes[p['origin']][1]['revision'] == uid, 'mapping assertion occurrence')
        proposal['assertions'].append(dict(prior=prior(G, uid), occurrence=_mapping_origin(G,p),
            **{k:p[k] for k in ('src','dst','kind','direction','family','scope','status','identity')},
            support_sha256=digest(sorted(support[uid], key=enc)), decision=None, official_locator=None, reason=None))
    return proposal


def _address(unit):
    # Normalize known label spellings, never the boundaries between numbers.
    kind, local = unit['type'], unit['local']
    if kind == 'annex_point':
        annex = re.fullmatch(r'annex-(?:([IVXLCDM]+)-)?(?:(?:Class|class-)([IVXLCDM]+)-)?'
                             r'(?:Point|point-)([0-9]+(?:-[0-9]+)*)', local)
        if annex:
            return kind, annex[1], annex[2], tuple(annex[3].split('-'))
    if kind in ('article_paragraph', 'point', 'subunit'):
        article = (re.fullmatch(r'article-Art([0-9]+)-Para([0-9]+)(?:-subunit-([0-9]+))?', local) or
                   re.fullmatch(r'article-([0-9]+)-paragraph-([0-9]+)(?:-subunit-([0-9]+))?', local))
        if article:
            return kind, article[1], article[2], article[3]
    return kind, local


def mapping_check(G, row):
    """Data preflight only. No approval or new relation can be inferred from it."""
    p = row['proposal']
    canonical, alternate = (p[k]['uid'].removeprefix('expr:') for k in ('canonical','alternate'))
    expected = mapping_inventory(G, canonical, alternate)
    require(row['action'] == MAPPING and row['prior'] == expected['alternate'], 'mapping precondition')
    require(len(row['sources']) == 1, 'mapping source count')
    witness = row['sources'][0]
    ref = witness['prior']['uid']
    unit = G.nodes[ref][1]
    code = unit['celex']
    require(code in _ERRATA_XHTML and unit['doc'] == canonical and witness['celex'] == code
            and witness['prior'] == prior(G, ref) and witness['locator'] == unit['locator']
            and witness['quote'] and witness['quote'] in unit['text'] and sha(witness['quote']) == witness['quote_sha256'],
            'mapping witness')
    item, h, date = _ERRATA_XHTML[code]
    require((witness['official_url'], witness['source_sha256'], witness['published_on']) == (d.CELLAR + item, h, date),
            'mapping manifestation')
    for part in ('units', 'assertions'):
        require(len(d.array(p[part], part)) == len(expected[part]), 'mapping census')
        for entry, blank in zip(p[part], expected[part]):
            fields = ('reason', 'official_locator', 'decision') + (('targets',) if part == 'units' else ())
            for k in fields:
                blank[k] = entry[k]
            for k in ('reason', 'official_locator'):
                d.prose(entry[k], 'missing mapping ' + k)
    require(enc(p) == enc(expected), 'mapping ledger drift')
    alt = set()
    active = {x['prior']['uid'] for x in p['units'] if G.nodes[x['prior']['uid']][1]['doc'] == canonical}
    # Legacy typed points may have a container pointer but no PART_OF edge.
    by_origin = {x['prior']['origin']: x['prior']['uid'] for x in p['units']}
    children = defaultdict(set)
    for origin, uid in by_origin.items():
        if '/akn4eu_sub_units/' in origin:
            parent = by_origin.get(origin.rsplit('/akn4eu_sub_units/', 1)[0])
            require(parent is not None, 'ambiguous aggregate')
            children[parent].add(uid)
    for s,k,t,_ in G.edges:
        if k == 'PART_OF' and G.nodes[s][1]['doc'] == alternate:
            children[t].add(s)

    # Cross-type aliases are exceptions for these public baseline occurrences,
    # not a rule that a point number can stand in for its parent paragraph.
    def at(origin, ref, kind):
        return by_origin.get(origin) == ref and G.nodes[ref][1]['type'] == kind

    exceptions, splits = {}, {}
    if code == '32025R2392':
        legacy = 'o:57db24da2ee12b82b4002e31bc01650b95ec2235:'
        registered = 'o:90b7fa31dd0bff5634a352c2db9614ebdec39325:'
        citation = alternate + '/preamble-citation-1'
        basis = canonical + '/preamble-legal-basis'
        if (at(legacy + '/metadata/akn4eu_preamble/akn4eu_citations/0', citation, 'preamble_citation') and
                at(registered + '/preamble/0', basis, 'preamble_legal_basis')):
            exceptions[citation] = basis
        aggregate = alternate + '/article-Art1-Para1'
        origin = legacy + '/recitals_and_articles/9'
        if at(origin, aggregate, 'article_paragraph'):
            points = {aggregate + f'-subunit-{n}': canonical + f'/article-1-paragraph-{n}' for n in (1, 2)}
            require(children[aggregate] == points.keys() and
                    not any(points.keys() & ids for ref, ids in children.items() if ref != aggregate) and
                    all(at(origin + f'/akn4eu_sub_units/{i}', child, 'point') and
                        at(registered + f'/article_paragraphs/{i}', target, 'article_paragraph')
                        for i, (child, target) in enumerate(points.items())), 'ambiguous aggregate')
            splits[aggregate] = set(points.values())
            exceptions.update(points)
    for entry in p['units']:
        uid = entry['prior']['uid']
        u = G.nodes[uid][1]
        decision, targets = entry['decision'], d.array(entry['targets'], 'mapping targets')
        require(len(set(targets)) == len(targets) and set(targets) <= active, 'invalid mapping targets')
        if uid in active:
            require(decision == 'retain' and not targets, 'registered unit change')
            continue
        alt.add(uid)
        if u['type'] in ('article','annex_header','annex_class','preamble_acting_entity','preamble_enacting_formula'):
            require(decision == 'archive' and not targets, 'unmatched structure needs explicit archive')
        elif uid in splits or (u['type'] == 'article_paragraph' and children[uid]):
            require(decision == 'split' and set(targets) == splits.get(uid), 'ambiguous aggregate')
        elif uid in exceptions:
            require(decision == 'alias' and targets == [exceptions[uid]], 'wrong alias')
        else:
            require(decision == 'alias' and len(targets) == 1 and
                    _address(u) == _address(G.nodes[targets[0]][1]), 'wrong alias')
    hints = set()
    for entry in p['assertions']:
        uid = entry['prior']['uid']
        ends = {entry['src'], entry['dst']}
        if ends & alt:
            require(ends <= alt and entry['status'] == 'hint' and entry['decision'] == 'archive_hint',
                    'alternate assertion requires an unpromoted historical hint')
            hints.add(uid)
        else:
            require(ends & active and ((entry['status'] == 'historical' and entry['decision'] == 'preserve_history') or
                    (entry['status'] in ('confirmed','hint','open','structure') and entry['decision'] == 'retain')),
                    'unsupported registered assertion change')
    require(all(G.nodes[s][1]['revision'] in hints for s,k,t,_ in G.edges if k == 'ANCHORS_IN' and t in alt),
            'alternate evidence outside historical hints')
    return alt, hints


def _mapping_conflicts(rows):
    for mapping in rows:
        if mapping['action'] != MAPPING:
            continue
        touched = {r['prior']['uid'] for k in ('units','assertions') for r in mapping['proposal'][k]}
        touched.add(mapping['prior']['uid'])
        for row in rows:
            if row is not mapping:
                require((row['prior'] or {}).get('uid') not in touched and
                        not any(w['prior']['uid'] in touched for w in row['sources']),
                        'simultaneous mapping edit requires separate review')


def _mapping_labels(row):
    p = row['proposal']
    return {p['alternate']['uid']: 'HistoricalExpression',
            **{x['prior']['uid']: 'HistoricalUnit' for x in p['units'] if x['decision'] != 'retain'},
            **{x['prior']['uid']: 'HistoricalAssertion' for x in p['assertions'] if x['decision'] == 'archive_hint'}}


def _project_mapping(work, row, event, op, number, order):
    # Use the same event, witnesses and two independent review records as any
    # other correction. The properties of both original mappings stay intact.
    mapping_check(work, row)
    before = work.nodes[row['prior']['uid']][1]
    result = work.nodes[row['proposal']['canonical']['uid']][1]
    archived = _mapping_labels(row)
    expected = ('act:' + before['doc'].split('@')[0], 'EXPRESSION', before['uid'], {})
    require(work.edges.count(expected) == 1, 'mapping expression link')
    work.edges.remove(expected)
    work.link(expected[0], 'HISTORICAL_EXPRESSION', before['uid'])
    for uid, label in archived.items():
        old, p = work.nodes[uid]
        require(_ARCHIVE.get(old) == label, 'unexpected mapping record')
        work.nodes[uid] = label, p
        work.link(uid, 'MAPPING_EVENT', event)
    _record(work, row, before, result, event, op, number, order)
    # Change has no global sequence. Keep the operation prefix as a replay
    # hint only: the reviewed predecessor digest must authenticate it below.
    work.nodes[event][1]['prior_changes'] = enc(sorted(uid for uid, (kind, _) in work.nodes.items()
                                                      if kind == 'Change'))


def _mapping_suffix(G, event):
    """Join both event sequences and admitted members at the operation boundary."""
    import judgments
    from provenance import GraphAccess, Replay
    checkpoint = G.nodes[event['uid']][1].get('prior_changes')
    require(type(checkpoint) is str, 'missing mapping operation prefix')
    prefix = parse(checkpoint)
    changes = {uid: p for uid, (kind, p) in G.nodes.items() if kind == 'Change'}
    require(type(prefix) is list and all(type(k) is str and k in changes for k in prefix)
            and prefix == sorted(set(prefix)) and 'change:' + event['operation_id'] not in prefix,
            'ambiguous mapping operation prefix')
    prefix = set(prefix)
    removed = changes.keys() - prefix
    parents = {}
    members = {}
    for uid, change in changes.items():
        op, parent = change['operation_id'], change['predecessor']
        require(uid == 'change:' + op and parent not in parents, 'ambiguous mapping operation')
        parents[parent] = op
        data = parse(change['details'])
        for item in data.get('members', [data] if 'artifact' in data else []):
            blob = item['artifact']
            require(blob not in members, 'ambiguous mapping member')
            members[blob] = parent, item.get('operation_id', op), item['request_sha256']
    # Before seal the one pending operation has no Change yet. Its members
    # and judgments still share the unmodified predecessor (batch.fold).
    edits, cases = history(G), judgments.history(G)
    pending = {e['uid'] for e in edits + cases if 'change:' + e['operation_id'] not in changes}
    operations = {(e['operation_id'], e['request']['predecessor']) for e in edits + cases if e['uid'] in pending}
    require(len(operations) <= 1, 'ambiguous mapping pending operation')
    op, pending_parent = next(iter(operations), (None, None))
    require(pending_parent not in parents, 'mapping event operation')
    g.reviewed_rows(G, (op, pending_parent, {}) if operations else None)
    for events in (edits, cases):
        phases = [0 if 'change:' + e['operation_id'] in prefix else 2 if e['uid'] in pending else 1
                  for e in events]
        require(phases == sorted(phases), 'mapping event sequence')
        removed.update(e['uid'] for e, phase in zip(events, phases) if phase)
    replay = None
    for label, desc in G.nodes.values():
        if label != 'SourceArtifact' or desc.get('schema') != 'akn4eu/change@1':
            continue
        if replay is None:
            replay = Replay(GraphAccess(G), [])
        req = replay.source_data(desc)
        op, parent = req['operation_id'], req['predecessor']
        require(req['schema'] == desc['schema'] and op == d.digest(req, 'operation_id'), 'mapping member operation')
        if parent in parents:
            require(members.pop(desc['blob'], None) == (parent, op, digest(req)), 'mapping member binding')
            if 'change:' + parents[parent] in prefix:
                continue
        else:
            require(desc['blob'] not in members and 'release' not in G.nodes and
                    pending_parent in (None, parent), 'mapping pending member')
            pending_parent = parent
        doc = req['document_key']
        owned = {desc['uid'], 'expr:' + doc, 'act:' + doc.split('@')[0]}
        removed.update(owned)
        if parent == pending_parent:
            pending.update(owned)
    require(not members, 'unbound mapping member')
    if pending and event['uid'] not in pending:
        staged = _mapping_rewind(G, pending, [e for e in edits if e['uid'] in pending])
        require(staged.fingerprint() == pending_parent, 'mapping pending predecessor')
    return removed, [e for e in edits if e['uid'] in removed]


def _mapping_prestate(G, event, later):
    """Reconstruct the exact predecessor, independently of the claimed census."""
    row = event['request']
    p = row['proposal']
    require(event['previous'] == G.nodes[p['alternate']['uid']][1] and
            event['result'] == G.nodes[p['canonical']['uid']][1], 'mapping expression snapshots')
    removed, edits = _mapping_suffix(G, event)
    require(type(event['index']) is int and event['index'] >= 0 and
            edits[event['index']:] == [event, *later], 'mapping revision sequence')
    pre = _mapping_rewind(G, removed, edits)
    require(pre.fingerprint() == row['predecessor'], 'mapping predecessor drift')
    return pre


def _mapping_rewind(G, removed, edits):
    """Undo whole operations, including virtual occurrences and later retirements."""
    removed = removed | {'release'}
    removed |= {uid for uid, (kind, rec) in G.nodes.items() if kind in ('Occurrence', 'AnalysisRun')
                and 'file:' + rec.get('artifact', '') in removed}
    removed |= {s for s, k, t, _ in G.edges if k == 'ANALYSIS' and t in removed}
    removed |= {t for s, k, t, _ in G.edges if k == 'MANIFESTATION' and s in removed}
    removed |= {uid for uid, (_, rec) in G.nodes.items() if rec.get('origin') in removed}
    pre = g.Graph()
    pre.nodes = {uid: value for uid, value in G.nodes.items() if uid not in removed}
    original = {v:k for k,v in _ARCHIVE.items()}
    restored = set()
    for change in reversed(edits):
        old = change['previous']
        if change['request']['action'] == MAPPING:
            restored.add(old['uid'])
            for uid, expected in _mapping_labels(change['request']).items():
                label, record = G.nodes[uid]
                require(label == expected, 'mapping historical label')
                pre.nodes[uid] = original[label], record
        elif old and old['uid'] not in removed:
            uid = old['uid']
            pre.nodes[uid] = G.nodes[uid][0], old
            if change['request']['action'] not in UNIT:
                origin = old['origin']
                occurrence = G.nodes[origin][1].copy()
                for key in ('retired_by', 'prior_status', 'superseded_by', 'retirement_reason'):
                    occurrence.pop(key, None)
                pre.nodes[origin] = 'Occurrence', dict(occurrence, status=old['status'])
                if old['status'] == 'confirmed':
                    pre.link(old['src'], 'CANONICAL_RELATION', old['dst'], revision=uid,
                             kind=old['kind'], family=old['family'], effect=old['effect'])
    for s, k, t, props in G.edges:
        if s in removed or t in removed or props.get('revision') in removed:
            continue
        if k == 'HISTORICAL_EXPRESSION' and t in restored:
            k = 'EXPRESSION'
        pre.edges.append((s, k, t, props))
    return pre


def _mapping_assertions(G, row):
    # Judicial projections are not editorial overlays. Replay those against
    # their own complete ledger, never just a judgment-looking event ID.
    import judgments
    claims = {item['prior']['uid'] for item in row['proposal']['assertions']}
    judicial = {uid for event in judgments.history(G) for uid in event['revisions']}
    if claims & judicial:
        judgments.audit_history(G)
    return claims - judicial


def _mapping_closure(G, events):
    claimed, wanted = {}, []
    for n, event in enumerate(events):
        row = event['request']
        if row['action'] != MAPPING:
            continue
        labels = _mapping_labels(row)
        require(not claimed.keys() & labels.keys(), 'overlapping mapping ledger')
        claimed.update(labels)
        alternate = row['prior']['uid']
        canonical = row['proposal']['canonical']['uid']
        act = 'act:' + G.nodes[canonical][1]['doc'].split('@')[0]
        wanted.append((act, 'HISTORICAL_EXPRESSION', alternate, {}))
        wanted.extend((uid, 'MAPPING_EVENT', event['uid'], {}) for uid in labels)
        require([e for e in G.edges if e[1] == 'EXPRESSION' and e[2] in (alternate,canonical)] ==
                [(act, 'EXPRESSION', canonical, {})], 'mapping active expression inventory')
        pre = _mapping_prestate(G, event, events[n+1:])
        mapping_check(pre, row)
        yield event, pre
    actual = {uid:l for uid,(l,_) in G.nodes.items() if l in _ARCHIVE.values()}
    edges = [e for e in G.edges if e[1] in ('HISTORICAL_EXPRESSION','MAPPING_EVENT')]
    require(actual == claimed and Counter(map(enc, edges)) == Counter(map(enc, wanted)),
            'unclaimed or disconnected historical mapping')


def review_priors(G, rows):
    """Project selected assertions and every anchor from the verified parent only."""
    records = {}
    for row in rows:
        refs = [p['prior'] for p in row['sources'] if p['prior'] is not None]
        if row['prior'] is not None:
            refs.append(row['prior'])
        if row['action'] in UNIT:
            refs.extend(row['proposal']['incident'])
        for ref in refs:
            uid = ref['uid']
            require(ref == prior(G, uid), 'stale revision prior')
            label, p = G.nodes[uid]
            if label == 'RelationAssertion':
                require(p['status'] != 'historical' and not p.get('retired_by'), 'not current')
                records[uid] = dict(assertion=p, anchors=[])
    if records:
        for source, kind, target, _ in G.edges:
            if kind == 'ANCHOR' and source in records:
                label, anchor = G.nodes[target]
                require(label == 'EvidenceAnchor' and anchor['revision'] == source, 'prior anchor drift')
                records[source]['anchors'].append(anchor)
        for record in records.values():
            record['anchors'].sort(key=lambda p: p['position'])
    return records


def _conditional_edge(edge):
    require(type(edge) is dict and 'review' not in edge, 'preaccepted revision edge')
    return dict(edge, review=dict(status='accepted', independent_qa_rounds=2))


def issue_key(row):
    # The issue must identify the same proposal before and after the reviews.
    # The conditional marker participates in the digest, never an actual vote.
    proposal = row['proposal']
    if (row['action'] in ('replace', 'densify') and type(proposal) is dict
            and 'review' not in proposal and 'reviews' not in row):
        proposal = _conditional_edge(proposal)
    return 'revision:' + digest([row['action'], row['prior'], proposal])


def conditional(row, predecessor):
    """Exact prospective subject only. No submitted votes, no reviewed event."""
    d.fields(row, 'schema predecessor action prior proposal sources as_of author reason issue_key', 'revision draft')
    _public(row)
    require(row['schema'] == SCHEMA and row['predecessor'] == predecessor, 'revision predecessor')
    d.check_sha(row['author'], 'author commitment')
    d.prose(row['reason'], 'revision reason')
    d.date(row['as_of'])
    d.array(row['sources'], 'revision sources', True)
    action, proposal = row['action'], row['proposal']
    require(action in (*UNIT, 'replace', 'withdraw', 'densify', 'judgment'), 'unsupported revision draft')
    require((row['prior'] is None) == (action in ('densify', 'judgment')), 'revision draft prior')
    if action == 'judgment':
        import judgments
        require(row['issue_key'] == judgments.issue_key(row), 'judgment issue')
        proposal = dict(proposal, links=[_conditional_edge(e) for e in d.array(proposal['links'], 'links', True)])
    else:
        if action in ('replace', 'densify'):
            proposal = _conditional_edge(proposal)
        elif action == 'withdraw':
            require(proposal is None, 'withdrawal proposal')
        require(row['issue_key'] == issue_key(dict(row, proposal=proposal)), 'revision issue')
    return dict(row, proposal=proposal)


def subject(row):
    return d.digest(row, 'reviews')


def _public(row):
    d.public_json(row, change_evidence=True)  # official references printed in a quoted passage
    value = enc(row)
    for _ in range(4):
        value = unicodedata.normalize('NFKC', value)
        require(not g.PRIVATE.search(value) and not PRIVATE.search(value), 'unsafe revision')
        decoded = unquote(value)
        if decoded == value:
            return
        value = decoded
    raise ValueError('excessive encoding')


def _validate_reviews(row):
    d.check_sha(row['author'], 'author commitment')
    people, reports = {row['author']}, set()
    require(len(d.array(row['reviews'], 'revision reviews')) == 2, 'two reviews')
    previous = None
    for n, report in enumerate(row['reviews'], 1):
        d.fields(report, 'round reviewer outcome subject_sha256 previous_sha256 report_sha256 checks', 'revision review')
        d.check_sha(report['reviewer'], 'reviewer commitment')
        d.check_sha(report['report_sha256'], 'report commitment')
        require(type(report['round']) is int and report['round'] == n and
                report['outcome'] == 'pass' and report['checks'] == dict.fromkeys(CHECKS, 'pass') and
                report['subject_sha256'] == subject(row) and report['previous_sha256'] == previous,
                'revision review binding')
        require(report['reviewer'] not in people and report['report_sha256'] not in reports,
                'independent revision reviews')
        people.add(report['reviewer'])
        reports.add(report['report_sha256'])
        previous = digest(report)


def _envelope(row, predecessor):
    d.fields(row, 'schema predecessor action prior proposal sources as_of author reason issue_key reviews', 'revision')
    _public(row)
    require(row['schema'] == SCHEMA and row['predecessor'] == predecessor, 'revision predecessor')
    require(row['issue_key'] == issue_key(row), 'revision issue')
    d.prose(row['reason'], 'revision reason')
    d.date(row['as_of'])
    d.array(row['sources'], 'revision sources', True)
    _validate_reviews(row)


_LINKS = ('replace', 'withdraw', 'densify')
_CREDIT = '/instrument/metadata/source_attributions/records/0'
_MEDIA_UNIT = re.compile(r'o:([a-f0-9]{40}):(/instrument/(?:nodes|headings)/(?:0|[1-9][0-9]*))')
_MEDIA_FIELDS = ('document_key celex document document_date publication_date akn4eu_frbr_language '
                 'akn4eu_document_name akn4eu_root_element akn4eu_frbrprescriptive source_attributions')


def _link_media(row, proof):
    """Classify an official route; this alone never authenticates the source."""
    if row.get('action') not in _LINKS or _scoped(row) or proof['celex'] in REVISION_XHTML:
        return None
    key = proof['prior']['uid'].split('/')[0]
    url, h = proof['official_url'], proof['source_sha256']
    media = d._oj_media(key, url)
    if media:
        d.official(key, url)
        d.check_sha(h, 'OJ witness digest')
        d.bind_pdf_source(key, url, h)
        require(row.get('schema') == SCHEMA and _MEDIA_UNIT.fullmatch(proof['prior']['origin'])
                and proof['celex'] not in _ERRATA_XHTML and all(proof[k] is True for k in _FLAGS),
                'unbound OJ link witness')
        require(all(h != pin[1] and not url.startswith(d.CELLAR + pin[0][:36])
                    for pin in (*REVISION_XHTML.values(), *_ERRATA_XHTML.values())), 'reserved OJ witness')
    return media


def _origin_media(G, row, proof):
    if row.get('action') not in _LINKS:
        return False
    unit = G.nodes[proof['prior']['uid']][1]
    origin = _MEDIA_UNIT.fullmatch(unit['origin'])
    admitted = (origin and (unit['doc'].startswith('celex:') or d.federal(unit['doc'])) and
                'o:' + origin[1] + ':' + _CREDIT + '/manifestation' in G.nodes)
    route = _link_media(row, proof)
    require(not admitted or route, 'displaced admitted OJ witness')
    return bool(route)


def _frozen_media(G, row, proof, u, projection, replay=None):
    """Replay the admitted native artifact, not a document-key lookup or a proposed URL."""
    from provenance import GraphAccess, Replay
    if replay is None:
        replay = Replay(GraphAccess(G), [])
    blob, ptr = _MEDIA_UNIT.fullmatch(u['origin']).groups()
    doc, ref = u['doc'], u['uid']
    desc = replay.node('SourceArtifact', 'file:' + blob)
    require(desc['blob'] == blob and 'edition' not in desc and desc['schema'] == 'akn4eu/change@1',
            'OJ source artifact')
    member = replay.source_data(desc)
    op = member['operation_id']
    require(member['schema'] == desc['schema'] and desc['path'] == 'change-' + op + '.json'
            and op == d.digest(member, 'operation_id') and member['document_key'] == doc
            and d.bind_pdf_member(member), 'admitted OJ member')
    meta = member['instrument']['metadata']
    credit = g.at(member, _CREDIT)
    url, h = member['official_url'], member['source_sha256']
    require((proof['official_url'], proof['source_sha256'], proof['published_on'], proof['celex']) ==
            (url, h, meta['publication_date'], meta['celex'] or ''), 'admitted OJ identity')
    expr = replay.node('LegalExpression', 'expr:' + doc)
    src = g.occ(desc, _CREDIT)
    mid = 'meta:' + src
    require(expr['doc'] == doc and not expr['derived'] and expr['language'] == doc.rsplit(':', 1)[1] and
            expr['celex'] == u['celex'] and replay.node('SourceManifestation', mid) ==
            dict(uid=mid, origin=src, url=url, sha256=h, details=enc(credit)), 'OJ manifestation')
    replay.links(expr['uid'], 'MANIFESTATION', [mid], 'OJ expression source')
    replay.links(mid, 'ORIGIN', [src], 'OJ attribution origin')
    replay.links(ref, 'ORIGIN', [u['origin']], 'OJ unit origin')
    node = g.at(member, ptr)
    require((node['canonical_ref'], node['id'], node['locator'], node['type'], node['text'], node['text_sha256']) ==
            (ref, u['local'], u['locator'], u['type'], u['text'], u['text_sha256']) and
            sha(node['text']) == u['text_sha256'] and proof['quote'] in node['text'], 'admitted OJ passage')
    admissions = []
    for label, change in G.nodes.values():
        if label == 'Change':
            details = parse(change['details'])
            for entry in details.get('members', []):
                if entry.get('artifact') == blob:
                    require(change['predecessor'] == member['predecessor'] and entry['operation_id'] == op
                            and entry['document_key'] == doc and entry['source_sha256'] == h
                            and entry['request_sha256'] == digest(member), 'OJ admission member')
                    admissions.append(details['date'])
    require(len(admissions) == 1 and d.date(credit['verified_on']) <= d.date(admissions[0]) <= d.date(row['as_of']),
            'OJ admission date')
    if projection is not None:
        fields = {k:meta[k] for k in _MEDIA_FIELDS.split()}
        bound = projection.setdefault(doc, dict(date=admissions[0], metadata=fields, units={}))
        require(bound['date'] == admissions[0] and bound['metadata'] == fields, 'conflicting OJ admissions')
        bound['units'][ref] = dict(prior=prior(G, ref), id=node['id'], locator=node['locator'],
                                   first=node.get('source_page_start'), last=node.get('source_page_end'))


def review_media(G, rows):
    """Private projection from a verified predecessor; no author-supplied media or new public fields."""
    result, replay = {}, None
    for row in rows:
        if row['action'] not in _LINKS:
            continue
        for proof in row['sources']:
            if _origin_media(G, row, proof):
                if replay is None:
                    from provenance import GraphAccess, Replay
                    replay = Replay(GraphAccess(G), [])
                _source(G, row, proof, proof['prior']['uid'], projection=result, replay=replay)
    return result


def _validate(G, row, predecessor):
    _envelope(row, predecessor)
    previous = _prestate(G, row)
    review_media(G, [row])  # Also on isolated recovery, which does not apply the revision.
    return previous


def _prestate(G, row):
    if row['action'] == MAPPING:
        mapping_check(G, row)
        _source(G, row, row['sources'][0], row['sources'][0]['prior']['uid'])
        return G.nodes[row['prior']['uid']][1]
    if row['action'] == 'densify':
        require(row['prior'] is None, 'unexpected prior')
        return None
    uid = row['prior']['uid']
    require(row['prior'] == prior(G, uid), 'stale revision')
    label, p = G.nodes[uid]
    require(label == ('LegalUnit' if row['action'] in UNIT else 'RelationAssertion'), 'wrong prior type')
    scoped = _scoped(row)
    require(scoped or row['action'] != 'locator_correction', 'unsupported locator correction')
    if p.get('revision_event'):
        last = parse(G.nodes[p['revision_event']][1]['details'])['request']
        require(last['as_of'] <= row['as_of'], 'backdated assertion edit')
    return p


def _admitted_pdf(G, doc, proof):
    """An issuer PDF has no CELEX number. Its only evidence is the exact file admitted with the document."""
    issued = d.FINAL_GUIDANCE[doc][2] if doc in d.FINAL_GUIDANCE else d._COMMISSION.fullmatch(doc)[1]
    require(proof['published_on'] >= issued, 'evidence older than the PDF')
    files = (G.nodes[t][1] for s, kind, t, _ in G.edges if s == 'expr:' + doc and kind == 'MANIFESTATION')
    return any((p.get('url'), p.get('sha256')) == (proof['official_url'], proof['source_sha256']) for p in files)


def _source(G, row, proof, ref, *, notice=False, projection=None, replay=None):
    d.fields(proof, 'prior celex published_on official_url source_sha256 locator quote quote_sha256 ' + ' '.join(_FLAGS),
             'official evidence')
    require(proof['prior'] == prior(G, ref), 'evidence prior')
    label, u = G.nodes[ref]
    require(label == 'LegalUnit' and u['text'].strip() and u['locator'] == proof['locator'], 'unit evidence')
    d.prose(proof['locator'], 'pinpoint')
    require(row['as_of'] >= max(u.get('text_as_of', ''), u.get('locator_as_of', '')), 'backdated witness')
    require(all(proof[k] is True for k in _FLAGS), 'unapproved evidence')
    d.check_sha(proof['source_sha256'], 'manifestation digest')
    require(sha(d.prose(proof['quote'], 'witness')) == proof['quote_sha256'], 'witness hash')
    pub = d.date(proof['published_on'])
    require(pub <= d.date(row['as_of']), 'future evidence')
    code = proof['celex']
    doc = u['doc']
    scoped = _scoped(row)
    # Only this alternative occurrence can cite the underlying English OJ.
    # Its graph address and all relation endpoints remain unmodified.
    identity = doc.removesuffix('~alternative') if scoped and ref == _ALTERNATE else doc
    statute = d.federal(doc)
    require(ref.startswith(doc + '/') and (identity.endswith(':eng') or statute) and not u.get('ecli') and
            u['type'] not in ('judicial_decision', 'case_law'), 'unsupported text expression')
    base, lang = d.expression(identity)
    require(lang == ('de' if statute else 'en') and (base or '') == u['celex'] and
            (not base or pub.year >= int(base[1:5])), 'expression identity')
    require(base or not notice and (statute or _admitted_pdf(G, doc, proof)), 'admitted PDF')
    if notice:
        require(re.fullmatch(re.escape(base) + r'R\((?!00\))[0-9]{2}\)', code), 'corrigendum identity')
    else:
        require(code == (base or ''), 'official identity')
    url, h = proof['official_url'], proof['source_sha256']
    # Source-only checks may supply just as_of. Full revision validation requires action.
    mapping_source = row.get('action') == MAPPING and not notice
    if scoped or mapping_source or code in REVISION_XHTML:
        item, expected, published = (_ERRATA_XHTML if scoped or mapping_source else REVISION_XHTML)[code]
        require(url == d.CELLAR + item, 'CELLAR binding')
        require(h == expected, 'CELLAR digest')
        require(proof['published_on'] == published, 'CELLAR publication')
    else:
        require(all(h != pin[1] for pin in REVISION_XHTML.values()), 'CELLAR identity')
        if notice:
            prefix = 'https://eur-lex.europa.eu/legal-content/EN/TXT/'
            require(url in [prefix + f + '?uri=CELEX:' + code for f in ('', 'HTML/', 'PDF/')],
                    'corrigendum URL')
        else:
            d.official(doc, url)
            if _origin_media(G, row, proof):
                _frozen_media(G, row, proof, u, projection, replay)
            elif url.startswith(d.CELLAR):
                require(code in d.XHTML and h == d.XHTML[code][1], 'CELLAR digest')
    return pub


def _incidence(G):
    result = defaultdict(set)
    for uid, (label, p) in G.nodes.items():
        if label == 'RelationAssertion' and p['status'] != 'historical':
            for k in ('src', 'dst'):
                if p[k]:
                    result[p[k]].add(uid)
    for anchor, kind, ref, _ in G.edges:
        if kind == 'ANCHORS_IN':
            rev = G.nodes[anchor][1]['revision']
            if G.nodes[rev][1]['status'] != 'historical':
                result[ref].add(rev)
    return result


def incident(G, ref):
    """Include noncanonical leads and secondary evidence, not just projected edges."""
    return [prior(G, uid) for uid in sorted(_incidence(G)[ref])]


def _pinned_instruction(row, ref, text, result, original):
    if ref == 'celex:32024R2690@oj:eng/preamble-citation-2':
        # The same original enabling citation used by delta.endpoint.
        require(sha(original) == 'e01c5bfde008fa55d4a0358137db9fad49d57a293c75986823e63b89dad0515e',
                'pinned instruction: original OJ citation')
    proof, p = row['sources'][-1], row['proposal']
    for code, (targets, before, after, instruction_hash) in _NOTICES.items():
        if proof['celex'] == code:
            require(ref in targets and text.count(before) == 1 and
                    (p['before'], p['after']) == (before, after) and proof['quote_sha256'] == instruction_hash,
                    'pinned instruction: target, readings or notice')
        elif ref in targets:
            # Neither a different notice nor a transcription can enact this correction.
            require(text.count(before) == result.count(before), 'pinned instruction: notice required')


def _locator(G, row, unit, event):
    # The printed parent is not a new graph node. Never change source cells.
    p = row['proposal']
    field, old, new = p['field'], p['before'], p['after']
    details = parse(unit['details'])
    require(len(row['sources']) == 1 and row['sources'][0]['quote'] == unit['text'], 'locator witness')
    _source(G, row, row['sources'][0], unit['uid'])
    if field == 'locator':
        require(unit['locator'] == old, 'original pinpoint')
        details.update(locator=new, parent_locator=new.rsplit('(', 1)[0],
                       structure_gap='Printed parent has no separate graph unit')
    else:
        origin = G.nodes[unit['origin']][1]
        cells = dict(zip(origin['names'], origin['cells'], strict=True))
        require(field == 'annex_header_ref' and parse(cells['akn4eu_headerofannex_ref']) == old,
                'original annex header')
        details['akn4eu_headerofannex_ref'] = new
    return dict(unit, **{field: new, 'original_' + field: old}, details=enc(details),
                locator_revision=event, locator_as_of=row['as_of'], locator_source_celex=unit['celex'])


def _splice(text, edits):
    """Apply ordered edits. The removed wording is bound by digest; the preceding snapshot keeps it."""
    parts, at = [], 0
    for e in d.array(edits, 'edits', True):
        d.fields(e, 'start end before_sha256 after', 'edit')
        a, b, new = e['start'], e['end'], e['after']
        require(type(a) is type(b) is int and (at <= a < b <= len(text) or a == b == 0 and not parts and type(new) is str and new.strip()) and type(new) is str
                and sha(text[a:b]) == e['before_sha256'] and new != text[a:b], 'correction span')
        parts += [text[at:a], new]
        at = b
    return ''.join(parts) + text[at:]


def _plain(text):
    """The wording without link code, table code and line structure."""
    text = re.sub(r'\[((?:[^\[\]\\]|\\.)*)\]\(https?://[^)\s]+\)', r'\1', text).replace('\\*', '*')
    return ' '.join(re.sub(r'<br>|\|', ' ', text).split())


# The printed number and words that open a list, such as "3. Education and vocational training:".
OPENING = re.compile(r'[0-9]{1,2}\. \w[^|<>.;:]*:')


def _shift(before, after):
    """Words that a bundle takes from the end of a unit or puts in front of it: (removed tail, added opening)."""
    before, after = _plain(before), _plain(after)
    return (before[len(after):].strip() if (before + ' ').startswith(after + ' ') else None,
            after[:-len(before)].strip() if after.endswith(' ' + before) else None)


def _own_line(before, opening):
    """An opening starts a line or cell of its own after a finished point. The end of a sentence with a number does not."""
    words = r'[\s|]+'.join(map(re.escape, opening.split()))
    return bool(re.search(r'[.;]\s*(?:\||<br>|\n)[\s|]*' + words + r'[\s|]*$', before))


def _moved(G, work, bundles):
    """An opening stored with the preceding point goes to its own point: it leaves one unit and enters one other."""
    gone, come = Counter(), Counter()
    for (doc, name), refs in bundles.items():
        for ref in refs:
            tail, front = _shift(G.nodes[ref][1]['text'], work.nodes[ref][1]['text'])
            if tail and OPENING.fullmatch(tail):
                require(_own_line(G.nodes[ref][1]['text'], tail), 'an opening must stand on its own line')
                gone[doc, name, tail] += 1
            if front:
                come[doc, name, front] += 1
    require(gone == come, 'an opening must leave one unit and enter another')


def _unaffected(text, anchors, edits, result):
    """A confirmed relation stays as it is if no quotation in this unit meets an edit.

    A bundle never changes a word, so only a removed tail can follow a quotation. The opening of the next point
    does not belong to this unit and never qualified the quotation.
    """
    tail = _shift(text, result)[0]
    shortened = bool(tail) and not (OPENING.fullmatch(tail) and _own_line(text, tail))
    for anchor in anchors:
        quote, where = anchor['quote'], parse(anchor['details'])
        a = where.get('char_start')
        spans = ([(a, where['char_end'])] if a is not None and text[a:where['char_end']] == quote else
                 [m.span() for m in re.finditer(re.escape(quote), text)])
        if not spans or text.count(quote) != result.count(quote) or any(
                a < e['end'] and e['start'] < b for a, b in spans for e in edits):
            return False
        last = result.rfind(quote) + len(quote)
        if shortened and not re.search(r'\w', result[last:]):
            return False
    return True


def _unit(G, row, unit, event):
    proposal = row['proposal']
    locator = row['action'] == 'locator_correction'
    bundled = row['action'] == 'source_correction' and 'edits' in proposal
    d.fields(proposal, ('edits bundle' if bundled else ('field' if locator else 'start') + ' before after')
             + ' incident application', 'unit correction')
    ref = unit['uid']
    require('@oj:eng' in unit['doc'], 'only the exact OJ expression can be corrected')
    d.prose(proposal['application'], 'temporal limits')
    if locator:
        return _locator(G, row, unit, event)
    text = unit['text']
    if bundled:
        require(type(proposal['bundle']) is str and re.fullmatch('[a-z][a-z0-9-]{2,39}', proposal['bundle']), 'bundle')
        result = _splice(text, proposal['edits'])
        # All code of a web page or table goes, and a tail may go. The opening of this point may come back from the
        # preceding unit, see _moved. All other words stay as they are and where they are.
        tail, front = _shift(text, result)
        require(result != text and _plain(result) == ' '.join(result.split()) and
                (tail is not None or front and OPENING.fullmatch(front)), 'a bundle removes layout code or a tail only')
    else:
        old, new, i = proposal['before'], proposal['after'], proposal['start']
        require(type(i) is int and i >= 0 and type(old) is type(new) is str and old.strip() and new.strip()
                and old != new and text[i:i+len(old)] == old, 'correction span')
        result = text[:i] + new + text[i+len(old):]
    notice = row['action'] == 'corrigendum'
    sources = d.array(row['sources'], 'text witnesses')
    require(len(sources) == (2 if notice else 1), 'text witness count')
    original = _source(G, row, sources[0], ref)
    if notice:
        publication = _source(G, row, sources[1], ref, notice=True)
        require(original < publication and publication.isoformat() > unit.get('notice_date', '') and
                sources[1]['source_sha256'] != sources[0]['source_sha256'], 'notice chronology')
        instruction = re.search(r'\b(?:for|instead of)\b(.*?)\bread\b(.*)', sources[1]['quote'], re.I | re.S)
        require(instruction and sources[0]['quote'] == old and old in unit.get('oj_text', text) and
                old in instruction[1] and new in instruction[2], 'corrigendum witnesses')
        basis = dict(text_basis='derived_corrigendum', oj_text=unit.get('oj_text', text),
                     notice_date=publication.isoformat())
    else:
        require('notice_date' not in unit and sources[0]['quote'] == result, 'original OJ witness')
        basis = dict(text_basis='original_oj', oj_text=result)
    _pinned_instruction(row, ref, text, result, basis['oj_text'])
    return dict(unit, **basis, text=result, text_sha256=sha(result), oj_text_sha256=sha(basis['oj_text']),
                text_revision=event, text_source_celex=sources[-1]['celex'], text_as_of=row['as_of'])


def _record(G, row, previous, result, event, op, number, order):
    data = dict(operation_id=op, index=number, request=row, previous=previous, result=result)
    G.put('AnalysisRun', event, schema=SCHEMA, sequence=order, details=enc(data),
          request_sha256=digest(row), operation_id=op)
    if previous:
        G.link(event, 'DERIVED_FROM', previous['uid'])
    if result:
        G.link(event, 'PROJECTS', result['uid'])
    for n, source in enumerate(row['sources']):
        ref = source['prior']['uid']
        origin = source['prior']['origin']
        mid = G.put('SourceManifestation', f'manifest:{event}:{n}', origin=origin,
                    identifier=source['celex'], url=source['official_url'],
                    sha256=source['source_sha256'], details=enc(source))
        G.link(event, 'MANIFESTATION', mid)
        G.link(mid, 'ORIGIN', origin)
        G.link(mid, 'REFERS_TO', ref)
    for report in row['reviews']:
        uid = (result or previous)['uid']
        rd = G.put('ReviewDecision', f"review:{event}:{report['round']}", origin=event,
                   revision=uid, disposition=row['action'], why=row['reason'], details=enc(report))
        G.link(event, 'DECISION', rd)
        G.link(uid, 'REVIEW', rd)
        if result and previous and previous['uid'] != uid:
            G.link(previous['uid'], 'REVIEW', rd)


def history(graph_or_reader, uid=None):
    """Ordered immutable events from a loaded Graph or a verified read-only Reader."""
    if isinstance(graph_or_reader, g.Graph):
        events = [p for l, p in graph_or_reader.nodes.values() if l == 'AnalysisRun' and p.get('schema') == SCHEMA]
    else:
        rows = graph_or_reader._rows('MATCH (n:AnalysisRun) WHERE n.schema=$schema RETURN properties(n) AS p',
                                     schema=SCHEMA)
        events = [x['p'] for x in rows]
    result = []
    for n, p in enumerate(sorted(events, key=lambda x: x['sequence'])):
        event = parse(p['details'])
        require(p['sequence'] == n and p['request_sha256'] == digest(event['request']) and
                p['operation_id'] == event['operation_id'] and
                p['uid'] == f"revision:{event['operation_id']}:{event['index']}", 'revision history drift')
        if (uid is None or uid == p['uid'] or any(x and uid == x['uid'] for x in (event['previous'], event['result']))
                or (event['request']['action'] == MAPPING and any(x['prior']['uid'] == uid for k in ('units','assertions')
                    for x in event['request']['proposal'][k]))):
            result.append(dict(event, uid=p['uid']))
    return result


def _semantic(src, dst, kind, role):
    if kind == 'narrower_than':
        src, dst, kind = dst, src, 'broader_than'
    if kind == 'builds_upon':
        kind = 'builds_on'
    if kind in d.SYMMETRIC or kind == 'contrasts_with':
        src, dst = sorted((src, dst))
    return src, dst, kind, role


def _tuple(p):
    return _semantic(p['src'], p['dst'], p['kind'], parse(p['details']).get('reference_role'))


def _index(G, retiring):
    keys, reasons, retired = set(), set(), set()
    for uid, (label, p) in G.nodes.items():
        if label != 'RelationAssertion':
            continue
        if uid in retiring or p.get('retired_by'):
            retired.add(_tuple(p))
        elif p['status'] in ('confirmed', 'hint'):
            keys.add(_tuple(p))
            if p['status'] == 'confirmed':
                reasons.add(' '.join(p['reasoning'].casefold().split()))
    return keys, reasons, retired


def _basis_target(G, source, target):
    # Historical preambles also identify proposals and procedure; a citation alone
    # is not an enabling clause. Check the original role and the named legal object.
    origin = G.nodes[source['origin']][1]
    cells = dict(zip(origin['names'], origin['cells'], strict=True))
    require(parse(cells['akn4eu_citation_role']) in ('legalBasis', 'enablingAct'), 'citation role')
    eli = parse(cells['akn4eu_target_uri'])
    match = re.fullmatch(r'https?://data\.europa\.eu/eli/(reg|dir|dec)/(\d{4})/([1-9]\d{0,3})/oj', eli)
    require(match, 'unverified enabling target')
    kind = {'reg': 'R', 'dir': 'L', 'dec': 'D'}[match[1]]
    expected = '3' + match[2] + kind + match[3].zfill(4)
    require(d.work(target['doc']) == expected, 'enabling target mismatch')
    return 'preamble-legal-basis'


def _verify_edge(G, work, row, previous, keys, reasons, retired):
    # The source witnesses commit to prestate units; the anchors to the final, amended view.
    e = row['proposal']
    require(type(e) is dict and 'edge_id' not in e, 'editorial edge')
    e = dict(e, edge_id='rev-' + digest(e))
    src, dst = (e[k]['canonical_ref'] for k in ('source', 'target'))
    require(src != dst, 'self relation')
    if previous:
        require({src, dst} & {previous['src'], previous['dst']}, 'unrelated replacement')
        require(previous['content_sha256'] != digest(e), 'unchanged relation')
    ends = []
    for key, ref in [('source', src), ('target', dst)]:
        d.fields(e[key], 'document_key canonical_ref', 'revision endpoint')
        label, unit = work.nodes[ref]
        require(label == 'LegalUnit' and e[key]['document_key'] == unit['doc'], 'endpoint binding')
        node = dict(unit, canonical_ref=ref)
        if unit['doc'].startswith('celex:5') or d.commission(unit['doc']) or unit['doc'] in d.FINAL_GUIDANCE:
            node['guidance_point_number'] = unit['local']
        ends.append(node)
    left, right = ends
    require(e['confidence'] == 'high' and e['review'] == {'status': 'accepted', 'independent_qa_rounds': 2},
            'unreviewed or weak assertion')
    if left['doc'] == right['doc']:
        d.fields(e, 'edge_id source target relation relation_family scope confidence directionality '
                 'assertion_mode legal_effect reasoning evidence review', 'local relation')
        require(e['relation_family'] in d.LOCAL_RULES, 'unsupported local family')
        d.local_semantics(dict(e, family=e['relation_family']), left, right)
        roles = ('source', 'target')
    else:
        require(d.work(left['doc']) != d.work(right['doc']), 'cross expression of same work')
        kinds = {'legal_act': 'act', 'preamble_legal_basis': 'preamble-legal-basis',
                 'article_paragraph': 'article_paragraph', 'annex_point': 'annex_point', 'recital': 'recital'}
        # As on admission, an annex of an issuer PDF is guidance, never a binding annex.
        a, b = ('guidance' if 'guidance_point_number' in unit and
                (unit['type'] == 'article_paragraph' or unit['type'] == 'annex_point' and not unit['celex'])
                else kinds.get(unit['type']) for unit in ends)
        if left['type'] == 'preamble_citation':
            a = _basis_target(G, left, right)
        require(a and b, 'unsupported cross endpoint')
        roles = d.cross_semantics(e, a, b)
        if a == 'guidance':
            roles = (*roles, 'source_status')
    evidence = d.array(e['evidence'], 'relation anchors')
    require(len(evidence) == len(row['sources']) == len(roles), 'anchor count')
    units = {}
    for i, (a, role, proof) in enumerate(zip(evidence, roles, row['sources'])):
        ep = e['source' if not i else 'target'] if i < 2 else dict(
            canonical_ref=a['canonical_ref'], document_key=left['doc'])
        ref = ep['canonical_ref']
        u = units[ref] = work.nodes[ref][1]
        _source(G, row, proof, ref)
        require(ep['document_key'] == u['doc'] and row['as_of'] >= max(u.get('text_as_of', ''), u.get('locator_as_of', '')),
                'anchor version')
        d.cross_anchor(a, ep, role, {ref: u['text']}, {ref: u['locator']})
        original = u.get('oj_text', u['text'])
        require(proof['quote'] in original, 'unbound original witness')
        if a['quote'] in original:
            require(a['quote'] in proof['quote'], 'witness does not cover anchor')
        else:
            require(u.get('text_basis') == 'derived_corrigendum' and u['text_revision'] in work.nodes,
                    'missing correction lineage')
    require(not g.qualification(e, src, dst, units), 'unqualified assertion')
    key = _semantic(src, dst, e['relation'], e.get('reference_role'))
    require(key not in keys, 'duplicate semantic relation; review the existing revision')
    require(key not in retired or (previous and key == _tuple(previous)),
            'retired relation; must replace existing prior')
    keys.add(key)
    normalized = ' '.join(d.prose(e['reasoning'], 'reasoning').casefold().split())
    require(normalized not in reasons, 'duplicate rationale')
    reasons.add(normalized)
    return e


def edge_identity(e):
    ends = [e[k]['canonical_ref'] for k in ('source', 'target')]
    return digest([sorted(ends) if e['directionality'] == 'symmetric' else ends,
                       e['directionality'], e['scope'], e['relation_family'], e['relation'],
                       e.get('reference_role'), e.get('qualifiers'), e['assertion_mode'], e['legal_effect']])


def _project(work, row, e, previous, event):
    src, dst = (e[k]['canonical_ref'] for k in ('source', 'target'))
    identity = edge_identity(e)
    # Virtual scalar occurrences belong to a review, not to the immutable source JSON.
    # The artifact is the contextual source file. Never reuse an original pointer or edge ID.
    anchor = work.nodes[src][1]['origin']
    artifact = work.nodes[anchor][1]['artifact']
    ptr = '/@revision/' + event + '/proposal'
    origin = 'o:' + artifact + ':' + ptr
    uid = digest([identity, origin, e])
    assessment = dict(status='confirmed', why=row['reason'], src=src, dst=dst, event=event)
    work.put('Occurrence', origin, artifact=artifact, ptr=ptr, shape='scalar', names=[], cells=[enc(e)],
             status='confirmed', why=row['reason'], links='[]', reasoning=e['reasoning'], edge_id=e['edge_id'],
             revision=uid, assessment=enc(assessment), overlay=True, source_occurrence=anchor)
    work.link(origin, 'REFERS_TO', anchor)
    work.link(origin, 'ANALYSIS', event)
    details = {k: v for k, v in e.items() if k not in ('evidence', 'reasoning')}
    work.put('RelationAssertion', uid, identity=identity, status='confirmed', src=src, dst=dst,
             kind=e['relation'], family=e['relation_family'], effect=e['legal_effect'], mode=e['assertion_mode'],
             direction=e['directionality'], scope=e['scope'], confidence='high', reasoning=e['reasoning'],
             gap='', origin=origin, edge_id=e['edge_id'], details=enc(details), assessment=enc(assessment),
             content_sha256=digest(e), revision_event=event, replaces=previous['uid'] if previous else '')
    for kind, target in [('SOURCE', src), ('TARGET', dst), ('ORIGIN', origin), ('ANALYSIS', event)]:
        work.link(uid, kind, target)
    if previous:
        work.link(uid, 'DERIVED_FROM', previous['uid'])
    rid = work.put('Rationale', 'reason:' + origin, origin=origin, revision=uid, reasoning=e['reasoning'])
    work.link(uid, 'REASON', rid)
    for n, a in enumerate(e['evidence']):
        ref = a['canonical_ref']
        aid = work.put('EvidenceAnchor', f'anchor:{uid}:{n}', revision=uid, origin=origin, position=n,
                       quote=a['quote'], role=a['anchor_role'], locator=a['locator'], details=enc(a))
        work.link(uid, 'ANCHOR', aid)
        work.link(aid, 'ANCHORS_IN', ref)
        work.link(aid, 'MANIFESTATION', f'manifest:{event}:{n}')
        if 'text_revision' in work.nodes[ref][1]:
            work.link(aid, 'DERIVED_FROM', work.nodes[ref][1]['text_revision'])
    work.link(src, 'CANONICAL_RELATION', dst, revision=uid, kind=e['relation'],
              family=e['relation_family'], effect=e['legal_effect'])
    return work.nodes[uid][1]


def _retire(G, work, row, previous, result, event):
    uid, origin = previous['uid'], previous['origin']
    require(previous['status'] in ('confirmed', 'hint') and not previous.get('retired_by'), 'not current')
    if not result:
        require(row['proposal'] is None and len(row['sources']) == 2, 'withdrawal witnesses')
        for ref, proof in zip((previous['src'], previous['dst']), row['sources']):
            _source(G, row, proof, ref)
            u = G.nodes[ref][1]
            require(proof['quote'] in u.get('oj_text', u['text']), 'withdrawal witness')
    disposition = dict(status='historical', prior_status=previous['status'], retired_by=event,
                       superseded_by=result['uid'] if result else '', retirement_reason=row['reason'])
    work.nodes[uid] = ('RelationAssertion', dict(previous, **disposition))
    label, occurrence = G.nodes[origin]
    require(label == 'Occurrence' and occurrence['revision'] == uid, 'incorrect retirement origin')
    work.nodes[origin] = (label, dict(occurrence, **disposition))


def _overlap_binding(row):
    # Unit-specific priors and locators differ, and a transcription witness covers
    # the complete corrected unit. The original and any notice must still agree.
    files = tuple((w['celex'], w['official_url'], w['source_sha256'], w['published_on'])
                  for w in row['sources'])
    binding = (row['action'], row['as_of'], files)
    if row['action'] == 'corrigendum':
        p = row['proposal']
        binding += (p['before'], p['after'], row['sources'][1]['quote_sha256'])
    return binding


def _layout(text):
    # Comparison only: retain every number, marker, word and punctuation mark.
    return re.sub(r'\( *([0-9]+) *\)', r'(\1)', ' '.join(text.split()))


def _overlaps(G, work, changed, bundled=frozenset()):
    """Check every stored copy along PART_OF, including numeric call spacing."""
    if not changed:
        return
    parents = defaultdict(set)
    for child, kind, parent, _ in G.edges:
        if kind == 'PART_OF':
            parents[child].add(parent)
    if any(work.nodes[ref][1]['text_source_celex'] == '32024R1774R(02)' for ref in changed):
        # This notice has two known representations. Missing ancestry or a lost
        # copy cannot make the general overlap scan vacuously succeed.
        require(_DORA_PARENT in changed and _DORA_POINT in changed and
                _DORA_PARENT in parents[_DORA_POINT] and
                all(_layout(graph.nodes[_DORA_POINT][1]['text']) in _layout(graph.nodes[_DORA_PARENT][1]['text'])
                    for graph in (G, work)), 'incomplete DORA overlap')
    for child in parents:
        previous = G.nodes[child][1]['text']
        if not previous:
            continue
        todo, seen = list(parents[child]), set()
        while todo:
            parent = todo.pop()
            if parent in seen:
                continue
            seen.add(parent)
            todo.extend(parents.get(parent, ()))
            if child not in changed and parent not in changed:
                continue
            current = work.nodes[child][1]['text']
            pair = (previous, current, G.nodes[parent][1]['text'], work.nodes[parent][1]['text'])
            if child in bundled or parent in bundled:
                # Copies can differ in code. A tail removed from one copy must be gone from the other.
                old, new, enclosing, result = (_layout(_plain(x)) for x in pair)
                require(not old or old not in enclosing or
                        (enclosing.replace(old, new) == result if old != new else
                         result.count(old) == enclosing.count(old)), 'unreconciled overlapping text')
            # Layout comparison is additive: never waive an exact-copy mismatch.
            for old, new, enclosing, result in (pair, tuple(map(_layout, pair))):
                if not old or old not in enclosing:
                    continue
                require(new and result.count(new) == enclosing.count(old), 'unreconciled overlapping text')
                if previous != current:
                    require(parent in changed and child in changed and changed[parent] == changed[child],
                            'inconsistent overlap provenance')
                    # A second, pre-existing occurrence of the new wording is not
                    # evidence that the old copy was corrected in place. A bundle can
                    # correct several copies and the code between them, but moves no word.
                    require(parent in bundled or enclosing.replace(old, new) == result, 'misplaced overlapping text')


def _support_stage(desc, previous):
    # A single reviewed editorial projection of the registered occurrence.
    # The source descriptor selects the expected hashes, not the assertion itself.
    import public_view
    require(previous['uid'] == _DEPENDENT, 'unrelated support')
    if 'edition' not in desc:
        require('edition_sha256' not in desc, 'unbound source edition')
        return _ORIGINAL_SUPPORT, None
    descriptor, support, content = _PROJECTED_SUPPORT
    require(desc['edition'] == public_view.DIGEST and digest(desc) == descriptor, 'registered source edition')
    return support, content


def _audit_errata(G, events, links, replay):
    # Reconstruct the common prestate, not the current text or another
    # operation's copy. Incidence is committed in each scoped request.
    groups = defaultdict(list)
    for e in events:
        row = e['request']
        if row['action'] == 'locator_correction' or _scoped(row):
            require(_scoped(row), 'unsupported locator history')
            groups[e['operation_id']].append(e)
    for group in groups.values():
        _paired([e['request'] for e in group])
        snapshots = {e['previous']['uid']: ('LegalUnit' if e['request']['action'] in UNIT else 'RelationAssertion',
                                                e['previous']) for e in group}
        require(len(snapshots) == len(group), 'duplicate erratum')
        start = replay.positions[group[0]['uid']]
        for ref, edits in replay.units.items():
            later = next((e for e in edits if replay.positions[e['uid']] >= start), None)
            if later:
                snapshots.setdefault(ref, ('LegalUnit', later['previous']))
        pre = g.Graph()
        pre.nodes = ChainMap(snapshots, G.nodes)
        for e in group:
            row, previous, result, key = e['request'], e['previous'], e['result'], e['uid']
            uid = previous['uid']
            require(_validate(pre, row, _ERRATA_PREDECESSOR) == previous, 'erratum prestate')
            for n, proof in enumerate(row['sources']):
                mid = f'manifest:{key}:{n}'
                require(links[mid, 'ORIGIN'] == [proof['prior']['origin']] and
                        links[mid, 'REFERS_TO'] == [proof['prior']['uid']], 'erratum evidence origin')
            label, origin = G.nodes[previous['origin']]
            if uid == _DEPENDENT:
                # The only authorized changes to its source occurrence are the
                # retirement fields. Retain the original evidence and decisions.
                origin = origin.copy()
                for field in ('retired_by', 'prior_status', 'superseded_by', 'retirement_reason'):
                    require(origin.pop(field, None) == G.nodes[uid][1][field], 'retired origin')
                origin['status'] = previous['status']
                support = [p for l, p in G.nodes.values() if l in ('Rationale', 'ReviewDecision', 'EvidenceAnchor')
                           and p.get('revision') == uid]
                desc = replay.node('SourceArtifact', 'file:' + origin['artifact'])
                required, _ = _support_stage(desc, previous)
                require(digest(sorted(support, key=lambda x: x['uid'])) == required, 'retired support')
                anchors = [f'anchor:{uid}:{i}' for i in (0, 1)]
                require(links[uid, 'ANALYSIS'] == ['run:' + origin['artifact']] and
                        sorted(links[uid, 'ANCHOR']) == anchors and
                        sorted(links[uid, 'REVIEW']) == sorted(['review:' + previous['origin'],
                                                               *links[key, 'DECISION']]) and
                        all(links[a, 'ANCHORS_IN'] == [previous[k]]
                            for a, k in zip(anchors, ('src', 'dst'))), 'retired support links')
                proposal = row['proposal']
                require(result and result['replaces'] == uid and result['identity'] == previous['identity'] and
                        result['content_sha256'] == digest(dict(proposal, edge_id='rev-' + digest(proposal))),
                        'registered correction drift')
                for n, a in enumerate(proposal['evidence']):
                    ref = a['canonical_ref']
                    _source(pre, row, row['sources'][n], ref)
                    aid = f"anchor:{result['uid']}:{n}"
                    anchor = G.nodes[aid][1]
                    require(anchor['locator'] == a['locator'] and anchor['role'] == a['anchor_role'] and
                            anchor['quote'] == a['quote'] and links[aid, 'DERIVED_FROM'] ==
                            ([replay.unit(_REGISTERED, e)['text_revision']] if n else []), 'registered anchor')
            else:
                require(_unit(pre, row, previous, key) == result, 'erratum projection')
                for prior_item in row['proposal']['incident']:
                    affected = prior_item['uid']
                    if affected == _DEPENDENT:
                        continue
                    hint = replay.node('RelationAssertion', affected)
                    require(hint['origin'] == prior_item['origin'] and
                            hint['content_sha256'] == prior_item['content_sha256'] and
                            hint.get('prior_status', hint['status']) in ('hint', 'open', 'historical'),
                            'retained hint provenance')
                    replay.original(hint, replay.node('Occurrence', hint['origin']))
            require(label == 'Occurrence' and digest(origin) == _ERRATA[uid][1], 'erratum original')


def audit_history(G):
    """Additional ledger closure check, complementary to graph.audit's projection audit."""
    rows = history(G)
    for event, pre in _mapping_closure(G, rows):
        row = event['request']
        require(_validate(pre, row, row['predecessor']) == event['previous'], 'mapping ledger prestate')
        proof = row['sources'][0]['prior']
        mid = 'manifest:' + event['uid'] + ':0'
        require(sorted((k,t) for s,k,t,_ in G.edges if s == mid) ==
                [('ORIGIN', proof['origin']), ('REFERS_TO', proof['uid'])], 'mapping witness links')
    ids = {e['uid'] for e in rows}
    for uid in _ERRATA.keys() & G.nodes.keys():
        unit = G.nodes[uid][1]
        for field in ('locator_revision', 'text_revision'):
            if field in unit:
                require(unit[field] in ids, 'orphan erratum')
    if not rows:
        return
    from provenance import GraphAccess, Replay
    replay = Replay(GraphAccess(G), rows)
    links = defaultdict(list)
    for s, k, t, _ in G.edges:
        if (k in ('REVIEW', 'DECISION', 'PROJECTS', 'DERIVED_FROM', 'MANIFESTATION', 'ANCHOR', 'ANCHORS_IN')
                or (s == _DEPENDENT and k == 'ANALYSIS')
                or (s.startswith('manifest:revision:') and k in ('ORIGIN', 'REFERS_TO'))):
            links[s, k].append(t)
    _audit_errata(G, rows, links, replay)
    last, retired = {}, set()
    assertions = set()
    for event in rows:
        key, row = event['uid'], event['request']
        previous, result = event['previous'], event['result']
        require(links[key, 'PROJECTS'] == ([result['uid']] if result else []) and
                links[key, 'DERIVED_FROM'] == ([previous['uid']] if previous else []), 'revision targets')
        if previous and row['action'] != MAPPING:
            uid = previous['uid']
            require(uid not in retired and digest(previous) == row['prior']['row_sha256'] and
                    row['prior']['uid'] == uid and last.get(uid, previous) == previous, 'revision fork')
            if row['action'] not in UNIT:
                current = G.nodes[uid][1]
                expected = dict(previous, status='historical', prior_status=previous['status'],
                                retired_by=key, superseded_by=result['uid'] if result else '',
                                retirement_reason=row['reason'])
                if uid == _DEPENDENT and _scoped(row):
                    occurrence = replay.node('Occurrence', previous['origin'])
                    desc = replay.node('SourceArtifact', 'file:' + occurrence['artifact'])
                    _, content = _support_stage(desc, previous)
                    if content is not None:
                        import public_view
                        for field in ('reasoning', 'details', 'assessment', 'gap'):
                            expected[field] = public_view.encoded(expected[field])
                        expected['edition_content_sha256'] = content
                require(current == expected, 'retirement drift')
                retired.add(uid)
                assertions.add(uid)
        if result and row['action'] != MAPPING:
            uid = result['uid']
            require(uid not in retired and (row['action'] in UNIT or uid not in last), 'revision cycle')
            last[uid] = result
            if row['action'] not in UNIT:
                assertions.add(uid)
        _validate_reviews(row)
        require(len(links[key, 'DECISION']) == 2, 'revision review count')
        for report in row['reviews']:
            rid = f"review:{key}:{report['round']}"
            require(rid in links[key, 'DECISION'] and G.nodes[rid][1]['details'] == enc(report) and
                    all(links[x['uid'], 'REVIEW'].count(rid) == 1 for x in (previous, result) if x),
                    'revision review drift')
        require(len(links[key, 'MANIFESTATION']) == len(row['sources']), 'revision source count')
        for n, proof in enumerate(row['sources']):
            mid = f'manifest:{key}:{n}'
            label, p = G.nodes[mid]
            require(label == 'SourceManifestation' and mid in links[key, 'MANIFESTATION'] and
                    p['details'] == enc(proof) and p['identifier'] == proof['celex'] and
                    p['url'] == proof['official_url'] and p['sha256'] == proof['source_sha256'] and
                    p['origin'] == proof['prior']['origin'], 'revision source drift')
    for uid in last.keys() - retired:
        require(G.nodes[uid][1] == last[uid], 'current revision drift')
    for event in rows:
        if event['request']['action'] == MAPPING:
            assertions.update(_mapping_assertions(G, event['request']))
    for uid in sorted(assertions):
        p = replay.node('RelationAssertion', uid)
        occurrence = replay.node('Occurrence', p['origin'])
        if 'revision_event' in p:
            replay.overlay(p, occurrence)
        else:
            desc = replay.node('SourceArtifact', 'file:' + occurrence['artifact'])
            pinned = _PROJECTED_SUPPORT if uid == _DEPENDENT and 'edition' in desc else None
            replay.original(p, occurrence, pinned=pinned)


def augment_view(G, view):
    """Extend graph.current_view's immutable source ledger with cross-act overlays."""
    events = history(G)
    if not events:
        return view
    audit_history(G)
    edges = list(view['edges'])
    for event in events:
        result = event['result']
        if not result or result.get('scope') != 'inter_document':
            continue
        rev = result['uid']
        p = G.nodes[rev][1]
        e = event['request']['proposal']
        edges.append(dict(e, edge_id='xact-rev-' + rev, source_edge_id=p['edge_id'], origin=p['origin'],
                          revision=rev, status=p['status'], evidence_gap=p['gap']))
    require(len({x['revision'] for x in edges}) == len(edges), 'duplicate cross revision')
    return dict(view, edges=edges, delta_count=view['delta_count'] + len(edges) - len(view['edges']),
                dispositions=dict(Counter(a['status'] for a in edges)), revision_history=events)


def _apply(G, rows, op):
    d.array(rows, 'revisions')
    d.check_sha(op, 'operation digest')
    if not rows:
        return
    predecessor = G.fingerprint()
    if 'release' in G.nodes:
        require(G.nodes['release'][1]['logical_sha256'] == predecessor, 'predecessor drift')
    require('change:' + op not in G.nodes, 'operation replay')
    g.audit(G)
    old = history(G)
    keys = {x['request']['issue_key'] for x in old}
    seen, retiring, events = set(), set(), []
    publications, files = {}, {}
    for i, row in enumerate(rows):
        p = _validate(G, row, predecessor)
        require(row['issue_key'] not in keys, 'duplicate revision issue')
        keys.add(row['issue_key'])
        for source in row['sources']:
            code, url = source['celex'] or source['prior']['uid'].split('/')[0], source['official_url']
            require(publications.setdefault(code, source['published_on']) == source['published_on'] and
                    files.setdefault(url, source['source_sha256']) == source['source_sha256'],
                    'inconsistent source binding')
        if p:
            require(p['uid'] not in seen, 'multiple edits to a prior')
            seen.add(p['uid'])
            if row['action'] not in UNIT and row['action'] != MAPPING:
                retiring.add(p['uid'])
        events.append((row, p, f'revision:{op}:{i}'))
    _paired(rows)
    _mapping_conflicts(rows)
    # Copy on write. Even the last rejected row leaves the caller's graph untouched.
    work = g.Graph()
    work.nodes, work.edges = G.nodes.copy(), G.edges.copy()
    incidence, quoted = _incidence(G), defaultdict(list)
    if any(row['action'] in TEXT and 'edits' in row['proposal'] for row, _, _ in events):
        for s, kind, t, _ in G.edges:
            if kind == 'ANCHORS_IN':
                quoted[G.nodes[s][1]['revision'], t].append(G.nodes[s][1])
    for i, (row, p, event) in enumerate(events):
        if row['action'] == MAPPING:
            _project_mapping(work, row, event, op, i, len(old) + i)
        elif row['action'] in UNIT:
            ref = p['uid']
            affected = incidence[ref]
            require(row['proposal']['incident'] == [prior(G, x) for x in sorted(affected)], 'incident inventory')
            result = _unit(G, row, p, event)
            edits = row['proposal'].get('edits')
            require(all(x in retiring or G.nodes[x][1]['status'] != 'confirmed' or
                        edits and _unaffected(p['text'], quoted[x, ref], edits, result['text']) for x in affected),
                    'incident confirmed assertion needs explicit replacement or withdrawal')
            work.nodes[ref] = ('LegalUnit', result)
            _record(work, row, p, result, event, op, i, len(old) + i)
    bundles = defaultdict(list)
    for row, p, _ in events:
        if row['action'] in TEXT and 'edits' in row['proposal']:
            bundles[p['doc'], row['proposal']['bundle']].append(p['uid'])
    _moved(G, work, bundles)
    _overlaps(G, work, {p['uid']: _overlap_binding(row) for row, p, _ in events if row['action'] in TEXT},
              set().union(*bundles.values()))
    work.edges = [edge for edge in work.edges if not (edge[1] == 'CANONICAL_RELATION' and
                                                      edge[3]['revision'] in retiring)]
    index = _index(G, retiring)
    additions = []
    for i, (row, p, event) in enumerate(events):
        if row['action'] in UNIT or row['action'] == MAPPING:
            continue
        require(row['action'] in ('replace', 'withdraw', 'densify'), 'unsupported revision action')
        result = None
        if row['action'] != 'withdraw':
            edge = _verify_edge(G, work, row, p, *index)
            additions.append(edge)
            result = _project(work, row, edge, p, event)
        if p:
            _retire(G, work, row, p, result, event)
        _record(work, row, p, result, event, op, i, len(old) + i)
    d.reasons(additions)
    g.audit(work)
    audit_history(work)
    G.nodes, G.edges = work.nodes, work.edges


def apply(G, revisions, op):
    """Apply to a disposable candidate only. The batch owner removes Release and seals once."""
    try:
        _apply(G, revisions, op)
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError('malformed revision or graph') from exc