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


def issue_key(row):
    return 'revision:' + digest([row['action'], row['prior'], row['proposal']])


def subject(row):
    return d.digest(row, 'reviews')


def _public(row):
    d.public_json(row)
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


def _validate(G, row, predecessor):
    d.fields(row, 'schema predecessor action prior proposal sources as_of author reason issue_key reviews', 'revision')
    _public(row)
    require(row['schema'] == SCHEMA and row['predecessor'] == predecessor, 'revision predecessor')
    require(row['issue_key'] == issue_key(row), 'revision issue')
    d.prose(row['reason'], 'revision reason')
    d.date(row['as_of'])
    d.array(row['sources'], 'revision sources', True)
    _validate_reviews(row)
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


def _source(G, row, proof, ref, *, notice=False):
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
    require(ref.startswith(doc + '/') and identity.endswith(':eng') and not u.get('ecli') and
            u['type'] not in ('judicial_decision', 'case_law'), 'unsupported text expression')
    base, lang = d.expression(identity)
    require(lang == 'en' and base == u['celex'] and pub.year >= int(base[1:5]), 'expression identity')
    if notice:
        require(re.fullmatch(re.escape(base) + r'R\((?!00\))[0-9]{2}\)', code), 'corrigendum identity')
    else:
        require(code == base, 'official identity')
    url, h = proof['official_url'], proof['source_sha256']
    if scoped or code in REVISION_XHTML:
        item, expected, published = (_ERRATA_XHTML if scoped else REVISION_XHTML)[code]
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
            if url.startswith(d.CELLAR):
                require(h == d.XHTML[code][1], 'CELLAR digest')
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


def _unit(G, row, unit, event):
    proposal = row['proposal']
    locator = row['action'] == 'locator_correction'
    d.fields(proposal, ('field' if locator else 'start') + ' before after incident application', 'unit correction')
    ref = unit['uid']
    require('@oj:eng' in unit['doc'], 'only the exact OJ expression can be corrected')
    d.prose(proposal['application'], 'temporal limits')
    if locator:
        return _locator(G, row, unit, event)
    old, new, i = proposal['before'], proposal['after'], proposal['start']
    text = unit['text']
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
        if uid is None or uid == p['uid'] or any(x and uid == x['uid'] for x in (event['previous'], event['result'])):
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
        if unit['doc'].startswith('celex:5'):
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
        a, b = ('guidance' if 'guidance_point_number' in unit and unit['type'] == 'article_paragraph'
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


def _project(work, row, e, previous, event):
    src, dst = (e[k]['canonical_ref'] for k in ('source', 'target'))
    ends = [src, dst]
    identity = digest([sorted(ends) if e['directionality'] == 'symmetric' else ends,
                       e['directionality'], e['scope'], e['relation_family'], e['relation'],
                       e.get('reference_role'), e.get('qualifiers'), e['assertion_mode'], e['legal_effect']])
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


def _overlaps(G, work, changed):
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
            # Layout comparison is additive: never waive an exact-copy mismatch.
            for old, new, enclosing, result in (pair, tuple(map(_layout, pair))):
                if not old or old not in enclosing:
                    continue
                require(new and result.count(new) == enclosing.count(old), 'unreconciled overlapping text')
                if previous != current:
                    require(parent in changed and child in changed and changed[parent] == changed[child],
                            'inconsistent overlap provenance')
                    # A second, pre-existing occurrence of the new wording is not
                    # evidence that the old copy was corrected in place.
                    require(enclosing.replace(old, new) == result, 'misplaced overlapping text')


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
        snapshots = {e['previous']['uid']: (G.nodes[e['previous']['uid']][0], e['previous']) for e in group}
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
        if previous:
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
        if result:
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
            code, url = source['celex'], source['official_url']
            require(publications.setdefault(code, source['published_on']) == source['published_on'] and
                    files.setdefault(url, source['source_sha256']) == source['source_sha256'],
                    'inconsistent source binding')
        if p:
            require(p['uid'] not in seen, 'multiple edits to a prior')
            seen.add(p['uid'])
            if row['action'] not in UNIT:
                retiring.add(p['uid'])
        events.append((row, p, f'revision:{op}:{i}'))
    _paired(rows)
    # Copy on write. Even the last rejected row leaves the caller's graph untouched.
    work = g.Graph()
    work.nodes, work.edges = G.nodes.copy(), G.edges.copy()
    incidence = _incidence(G)
    for i, (row, p, event) in enumerate(events):
        if row['action'] in UNIT:
            ref = p['uid']
            affected = incidence[ref]
            require(row['proposal']['incident'] == [prior(G, x) for x in sorted(affected)], 'incident inventory')
            require(all(x in retiring or G.nodes[x][1]['status'] != 'confirmed' for x in affected),
                    'incident confirmed assertion needs explicit replacement or withdrawal')
            result = _unit(G, row, p, event)
            work.nodes[ref] = ('LegalUnit', result)
            _record(work, row, p, result, event, op, i, len(old) + i)
    _overlaps(G, work, {p['uid']: _overlap_binding(row)
                        for row, p, _ in events if row['action'] in TEXT})
    work.edges = [edge for edge in work.edges if not (edge[1] == 'CANONICAL_RELATION' and
                                                      edge[3]['revision'] in retiring)]
    index = _index(G, retiring)
    additions = []
    for i, (row, p, event) in enumerate(events):
        if row['action'] in UNIT:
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
