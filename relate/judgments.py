"""Append-only court decisions about existing units. No I/O, authorization or sealing."""
from collections import Counter, defaultdict
import re

import delta as d
import graph as g
import revisions as r
from successor import registered
from graph import digest, enc, parse, require, sha

EVENT = 'akn4eu/judgment@1'
FAMILY = 'judicial_to_legislation'
CHECKS = r.CHECKS + ['identity_and_aliases', 'authority_and_history', 'narrowest_target', 'direction_and_effect']
subject = r.subject


def issue_key(row):
    return row['proposal']['decision']['ecli']


def unit_ref(row):
    info = row['proposal']['decision']
    return info['ecli'] + '/judgment-' + info.get('celex', info['ecli'])


def _registry(G):
    known, cases, seen = {}, [], set()
    for uid, (label, p) in G.nodes.items():
        if label == 'LegalUnit':
            known[uid] = p['text']
            if p.get('ecli'):
                seen.add(('ecli', p['ecli'].casefold()))
            if p.get('celex') and p['celex'].startswith('6'):
                seen.add(('celex', p['celex'].upper()))
        elif label == 'SourceManifestation':
            seen.add(('source', p.get('sha256', '').removeprefix('sha256:')))
            seen.add(('url', p.get('url', '')))
        elif label == 'JudicialDecision':
            cases.append(p)
            info = parse(p.get('details', '{}'))
            # Legacy case records use date/file_number and sometimes a provider
            # number in a field named celex. Never promote it to a case CELEX.
            for record in (p, info):
                if record.get('ecli'):
                    seen.add(('ecli', record['ecli'].casefold()))
                code = (record.get('celex') or '').upper()
                if re.fullmatch('6[0-9]{4}[CT]J[0-9]{4}', code):
                    seen.add(('celex', code))
                if record.get('source_sha256'):
                    seen.add(('source', record['source_sha256'].removeprefix('sha256:')))
                if record.get('official_url'):
                    seen.add(('url', record['official_url']))
            when = info.get('decision_date') or info.get('date')
            if when:
                parts = (p.get('ecli') or info.get('ecli') or '').split(':')
                court = parts[2] if len(parts) == 5 else info.get('court', p.get('court'))
                for key in ('docket', 'file_number', 'case_number'):
                    if info.get(key):
                        docket = info[key].replace('‑', '-').removesuffix(' P').removesuffix(' PPU')
                        seen.add(('judgment', court, d.date(when), docket))
    return known, cases, seen


def validate_member(G, request, predecessor, registry):
    """Use the staged graph, not the submitter's inventory, before materializing a member."""
    known, cases, seen = _registry(G)
    d.validate(request, predecessor, registry, known, existing_judgments=cases)
    # delta.validate checks the member internally and the trusted local, ECLI and
    # CELEX keys. Check the same URL, file and docket keys as standalone intake
    # across previous releases, earlier members, and this member's own act.
    source = ('source', request['source_sha256'])
    url = ('url', request['official_url'])
    require(source not in seen and url not in seen, 'duplicate instrument source')
    seen.update((source, url))
    for witness in d.first_admission_sources(request).values():
        source, url = ('source', witness['source_sha256']), ('url', witness['official_url'])
        require(source not in seen and url not in seen, 'duplicate first-admission witness')
        seen.update((source, url))
    inst = request['instrument']
    for node in inst['case_law']:
        d.judgment(node, seen, inst['metadata'])
    return known


def _decision(row, seen):
    prop = row['proposal']
    d.fields(prop, 'decision text text_sha256 locator authority links', 'judgment proposal')
    info = prop['decision']
    links = d.array(prop['links'], 'judgment links', True)
    require(len(row['sources']) == 1 + len(links), 'judgment witness count')
    d.prose(prop['authority'], 'authority')
    d.prose(prop['locator'], 'court pinpoint')
    require(sha(d.prose(prop['text'], 'court text')) == prop['text_sha256'], 'court text digest')
    require('docket' in info, 'extended judgment docket required')
    node = dict(id=unit_ref(row).split('/', 1)[1], type='judicial_decision', decision=info, text=prop['text'])
    meta = dict(akn4eu_frbr_language='en', case_law_research=dict(cutoff_date=row['as_of']))
    d.judgment(node, seen, meta)
    proof = row['sources'][0]
    flags = 'official_verified public rights_cleared privacy_checked'
    d.fields(proof, 'prior ecli published_on official_url source_sha256 locator quote quote_sha256 ' + flags,
             'court witness')
    require(proof['prior'] is None and all(proof[k] is True for k in flags.split()) and
            all(proof[k] == info[k] for k in ('ecli', 'official_url', 'source_sha256')) and
            proof['locator'] == prop['locator'] and proof['quote'] == prop['text'] and
            proof['quote_sha256'] == prop['text_sha256'] and
            d.date(info['decision_date']) <= d.date(proof['published_on']) <= d.date(info['verified_on']),
            'court witness')
    return node


def _bind(files, code, proof):
    url, h, date = proof['official_url'], proof['source_sha256'], proof['published_on']
    for key, value in [(('url', url), h), (('bytes', h), code), (('published', code), date)]:
        require(files.setdefault(key, value) == value, 'inconsistent source binding')
    if code in r.REVISION_XHTML:
        item, expected, published = r.REVISION_XHTML[code]
        require((url,h,date)==(d.CELLAR+item,expected,published), 'source binding: correction witness')
    elif url.startswith(d.CELLAR):
        require(code in d.XHTML and (url,h)==(d.CELLAR+d.XHTML[code][0],d.XHTML[code][1]), 'source binding: XHTML')


def _file_registry(G):
    """Reserve known manifestations in both directions, including embedded decisions."""
    files = {}
    def reserve(key, value):
        if files.setdefault(key, value) != value:
            files[key] = None  # Hold ambiguous earlier bytes only if reused.
    for label, p in G.nodes.values():
        if label == 'SourceManifestation' and p.get('url') and p.get('sha256'):
            reserve(('url', p['url']), p['sha256'].removeprefix('sha256:'))
        elif (label == 'Occurrence' and p['ptr'] == '/instrument/metadata' and
              G.nodes['file:' + p['artifact']][1]['schema'] == 'akn4eu/change@1'):
            # The attribution's verified_on is not the publication date.
            fields = dict(zip(p['names'], p['cells'], strict=True))
            code = parse(fields['celex'])
            if code:
                reserve(('published', code), parse(fields['publication_date']))
    for owner, kind, witness, _ in G.edges:
        if kind != 'MANIFESTATION':
            continue
        label, subject = G.nodes[owner]
        if label in ('LegalExpression', 'JudicialDecision'):
            proof = G.nodes[witness][1]
            if proof.get('sha256'):
                code = subject.get('ecli') or subject.get('celex') or subject['uid']
                reserve(('bytes', proof['sha256'].removeprefix('sha256:')), code)
    return files


def _target(G, row, ep, proof, registry, known, files):
    kind = d.endpoint(ep, registry, known)
    doc, ref = ep['document_key'], ep['canonical_ref']
    label, u = G.nodes[ref]
    require(label == 'LegalUnit' and u['doc'] == doc and u['ref'] == ref == doc + '/' + u['local']
            and doc.endswith('@oj:eng') and not u.get('retired') and not u.get('ecli')
            and u.get('text_basis', 'original_oj') == 'original_oj', 'unsupported judgment target')
    require(u['type'] in ('article_paragraph', 'annex_point', 'recital') and
            (u['type'] == kind or kind == 'guidance'), 'target endpoint')
    origin = G.nodes[u['origin']][1]
    require(u['origin'] == g.occ({'blob': origin['artifact']}, origin['ptr']) and
            G.nodes['file:' + origin['artifact']][0] == 'SourceArtifact', 'target origin')
    pub = r._source(G, row, proof, ref)
    require(pub <= d.date(row['proposal']['decision']['decision_date']), 'target chronology')
    _bind(files, proof['celex'], proof)
    return dict(u, guidance_point_number=u['local']) if kind == 'guidance' else u


def _narrow(G, ref, quote, children):
    todo, seen = list(children.get(ref, ())), set()
    while todo:
        child = todo.pop()
        if child not in seen:
            seen.add(child)
            unit = G.nodes[child][1]
            require(unit.get('retired') or quote not in unit['text'], 'narrower target requires review')
            todo.extend(children.get(child, ()))


def _link(G, row, node, e, proof, registry, known, files, children):
    prop, src = row['proposal'], unit_ref(row)
    kind = e['relation']
    require(e['source'] == dict(document_key=issue_key(row), canonical_ref=src), 'source endpoint')
    target = _target(G, row, e['target'], proof, registry, known, files)
    dst = target['uid']
    extra = ''
    if kind == 'reviews_validity_of':
        extra = (' validity_outcome validity_subject_ref validity_subject_evidence_id '
                 'validity_subject_quote separable_norm')
    elif kind == 'interprets' and target['type'] == 'recital':
        extra = ' interpretation_quote'
    d.fields(e, 'source target relation relation_family scope directionality assertion_mode confidence '
             'legal_effect review reasoning narrowness evidence' + extra, 'judgment link')
    require(e['relation_family'] == FAMILY, 'judicial family')
    require(e['confidence'] == 'high' and e['review'] == dict(status='accepted', independent_qa_rounds=2),
            'unreviewed or weak judgment link')
    d.prose(e['reasoning'], 'reasoning')
    d.prose(e['narrowness'], 'narrowness')
    d.local_semantics(dict(e, family=FAMILY), node, target)
    require(len(d.array(e['evidence'], 'evidence')) == 2, 'anchor count')
    left, right = e['evidence']
    d.cross_anchor(left, e['source'], 'judicial_source', {src: prop['text']}, {src: prop['locator']})
    d.cross_anchor(right, e['target'], 'referenced_target', known, {dst: target['locator']})
    require(right['quote'] == proof['quote'], 'target witness')
    _narrow(G, dst, right['quote'], children)
    if kind == 'reviews_validity_of':
        require(e['separable_norm'] is True and e['validity_subject_ref'] == dst and
                e['validity_subject_evidence_id'] == digest(left) and
                d.prose(e['validity_subject_quote'], 'validity subject') in left['quote'], 'validity subject')
    elif 'interpretation_quote' in e:
        require(d.prose(e['interpretation_quote'], 'interpretation') in left['quote'], 'recital interpretation')
    require(not g.qualification(e, src, dst, {src: prop, dst: target}), 'unqualified judgment link')


def _envelope(row):
    d.fields(row, 'schema predecessor action prior proposal sources as_of author reason issue_key reviews', 'judgment')
    r._public(row)
    require(row['schema'] == r.SCHEMA, 'judgment schema')
    require(row['action'] == 'judgment', 'judgment action')
    require(row['prior'] is None, 'unexpected prior')
    d.check_sha(row['predecessor'], 'judgment predecessor')
    require(type(row['proposal']) is dict and type(row['proposal'].get('decision')) is dict and
            type(row['proposal']['decision'].get('ecli')) is str, 'judgment decision')
    require(row['issue_key'] == issue_key(row), 'judgment issue')
    d.date(row['as_of'])
    d.prose(row['reason'], 'judgment reason')
    d.array(row['sources'], 'witnesses', True)
    d.check_sha(row['author'], 'author commitment')
    require(len(d.array(row['reviews'], 'reviews')) == 2, 'two reviews')
    previous, target = None, subject(row)
    actors, reports = {row['author']}, set()
    for i, q in enumerate(row['reviews'], 1):
        d.fields(q, 'round reviewer outcome checks subject_sha256 previous_sha256 report_sha256', 'judgment QA')
        d.check_sha(q['reviewer'], 'reviewer commitment')
        d.check_sha(q['report_sha256'], 'report commitment')
        require(type(q['round']) is int and q['round'] == i and q['outcome'] == 'pass' and
                q['checks'] == dict.fromkeys(CHECKS, 'pass') and q['subject_sha256'] == target and
                q['previous_sha256'] == previous, 'judgment review binding')
        require(q['reviewer'] not in actors and q['report_sha256'] not in reports, 'independent reviews')
        actors.add(q['reviewer'])
        reports.add(q['report_sha256'])
        previous = digest(q)


def verify_bindings(row, *, author, reports, sources):
    """Private controller only: match independently authenticated records and raw bytes.

    This does not establish identity, rights, authenticity or permission by itself.
    Never derive the trusted arguments from an incoming request.
    """
    _envelope(row)
    _decision(row, set())
    require(author == row['author'], 'authenticated author')
    for ledger, actual, field in ((reports, row['reviews'], 'report_sha256'),
                                  (sources, row['sources'], 'source_sha256')):
        require(type(ledger) is list and len(ledger) == len(actual), 'authenticated inventory')
        for pair, item in zip(ledger, actual):
            require(type(pair) in (tuple, list) and len(pair) == 2, 'authenticated record')
            expected, raw = pair
            require(type(expected) is dict and enc(expected) == enc(item) and type(raw) is bytes and
                    raw.strip() and sha(raw) == item.get(field), 'authenticated record or bytes')
    return digest(row)


def view(assertion, owner):
    """Derive a perspective; Reader itself always returns the active kind."""
    kind = assertion['kind']
    require(assertion['family'] == FAMILY and assertion['status'] == 'confirmed' and
            kind in d.INVERSE and owner in (assertion['src'], assertion['dst']), 'judgment perspective')
    return dict(assertion, canonical_relation=kind,
                relation=kind if owner == assertion['src'] else d.INVERSE[kind])


def _overlay(out, event, source, pointer, value, status, reason, **fields):
    # The contextual artifact supplies an existing target, not the judgment text.
    artifact = source['prior']['origin'].split(':', 2)[1]
    path = '/@judgment/' + event + '/proposal' + pointer
    uid = out.put('Occurrence', 'o:' + artifact + ':' + path, artifact=artifact, ptr=path,
                  shape='scalar', overlay=True, names=[], cells=[enc(value)], links='[]',
                  source_occurrence=source['prior']['origin'], status=status, why=reason, **fields)
    out.link(uid, 'REFERS_TO', source['prior']['origin'])
    out.link(uid, 'ANALYSIS', event)
    return uid


def _project(out, event, row, index, link):
    src, dst = unit_ref(row), link['target']['canonical_ref']
    prop = row['proposal']
    edge = dict(link, edge_id='judgment-' + digest(link), authority=prop['authority'],
                procedural_posture=prop['decision']['procedural_posture'],
                pinpoints=[a['locator'] for a in link['evidence']], ecli=issue_key(row))
    kind, effect = edge['relation'], edge['legal_effect']
    origin = _overlay(out, event, row['sources'][index+1], '/links/' + str(index), edge,
                      'confirmed', row['reason'], reasoning=edge['reasoning'], edge_id=edge['edge_id'])
    identity = digest([[src, dst], 'directed', 'inter_document', FAMILY, kind, None, None, 'judicial', effect])
    details = {k: v for k, v in edge.items() if k not in ('evidence', 'reasoning')}
    assessment = enc(dict(status='confirmed', why=row['reason'], src=src, dst=dst, event=event))
    rev = out.put('RelationAssertion', digest([identity, origin, edge]), identity=identity,
                  status='confirmed', kind=kind, src=src, dst=dst, family=FAMILY, effect=effect,
                  direction='directed', mode='judicial', scope='inter_document', confidence='high',
                  reasoning=edge['reasoning'], gap='', origin=origin, edge_id=edge['edge_id'],
                  assessment=assessment, details=enc(details), content_sha256=digest(edge), revision_event=event)
    out.nodes[origin][1].update(revision=rev, assessment=assessment)
    reason = out.put('Rationale', 'reason:' + origin, origin=origin, revision=rev, reasoning=edge['reasoning'])
    for key, uid in [('SOURCE', src), ('TARGET', dst), ('ORIGIN', origin), ('REASON', reason), ('ANALYSIS', event)]:
        out.link(rev, key, uid)
    for n, a in enumerate(edge['evidence']):
        anchor = out.put('EvidenceAnchor', f'anchor:{rev}:{n}', revision=rev, origin=origin, position=n,
                         quote=a['quote'], role=a['anchor_role'], locator=a['locator'], details=enc(a))
        out.link(rev, 'ANCHOR', anchor)
        out.link(anchor, 'ANCHORS_IN', a['canonical_ref'])
        out.link(anchor, 'MANIFESTATION', f'manifest:{event}:{index+1 if n else 0}')
    for report in row['reviews']:
        uid = out.put('ReviewDecision', f"review:{rev}:{report['round']}", revision=rev,
                      origin=event, disposition='confirmed', why=row['reason'], details=enc(report))
        out.link(event, 'DECISION', uid)
        out.link(rev, 'REVIEW', uid)
    out.link(src, 'CANONICAL_RELATION', dst, revision=rev, kind=kind, family=FAMILY, effect=effect)
    out.link(event, 'PROJECTS', rev)
    return rev


def _render(out, row, op, index, sequence):
    """Derive only new rows; no edits to historical nodes, edges or source JSON."""
    event = f'judgment-event:{op}:{index}'
    prop, ref = row['proposal'], unit_ref(row)
    info = prop['decision']
    ecli, celex = info['ecli'], info.get('celex', '')
    unit = {k: v for k, v in prop.items() if k != 'links'}
    origin = _overlay(out, event, row['sources'][1], '', unit, 'review', row['reason'], reasoning='', edge_id='')
    out.put('LegalUnit', ref, ref=ref, origin=origin, doc=ecli, local=ref.split('/')[1],
            type='judicial_decision', locator=prop['locator'], celex=celex, ecli=ecli,
            text=prop['text'], text_sha256=prop['text_sha256'], details=enc(info))
    case = out.put('JudicialDecision', 'judgment:' + ref, origin=origin, ecli=ecli, celex=celex,
                   court=info['court'], holding=info['holding'], details=enc(info))
    out.link(case, 'UNIT', ref)
    out.link(ref, 'ORIGIN', origin)
    out.link(case, 'ORIGIN', origin)
    out.link(event, 'PROJECTS', ref)
    for n, proof in enumerate(row['sources']):
        who = proof['prior']['origin'] if n else origin
        mid = out.put('SourceManifestation', f'manifest:{event}:{n}', origin=who,
                      identifier=proof['celex'] if n else ecli, url=proof['official_url'],
                      sha256=proof['source_sha256'], details=enc(proof))
        out.link(event, 'MANIFESTATION', mid)
        out.link(mid, 'ORIGIN', who)
        out.link(mid, 'REFERS_TO', proof['prior']['uid'] if n else ref)
        if not n:
            out.link(case, 'MANIFESTATION', mid)
            aid = out.put('Attribution', 'attribution:' + event, origin=origin, identifier=ecli,
                          url=info['official_url'], sha256=info['source_sha256'], details=enc(info))
            out.link(case, 'ATTRIBUTION', aid)
            out.link(aid, 'ORIGIN', origin)
    revisions = [_project(out, event, row, n, link) for n, link in enumerate(prop['links'])]
    details = dict(operation_id=op, index=index, request=row, unit=ref, revisions=revisions)
    out.put('AnalysisRun', event, schema=EVENT, sequence=sequence, operation_id=op,
            request_sha256=digest(row), details=enc(details))


def history(graph_or_reader, uid=None):
    """Read exact reviewed events by event, ECLI, unit, target or revision."""
    if isinstance(graph_or_reader, g.Graph):
        events = [p for l, p in graph_or_reader.nodes.values() if l == 'AnalysisRun' and p.get('schema') == EVENT]
    else:
        events = [x['p'] for x in graph_or_reader._rows(
            'MATCH (n:AnalysisRun) WHERE n.schema=$schema RETURN properties(n) AS p', schema=EVENT)]
    result = []
    for i, p in enumerate(sorted(events, key=lambda x: x['sequence'])):
        data = parse(p['details'])
        row = data['request']
        require(i == p['sequence'] and p['request_sha256'] == digest(row) and p['operation_id'] == data['operation_id']
                and p['uid'] == f"judgment-event:{data['operation_id']}:{data['index']}", 'judgment event drift')
        targets = [link['target']['canonical_ref'] for link in row['proposal']['links']]
        if uid is None or uid in (p['uid'], issue_key(row), data['unit'], *targets, *data['revisions']):
            result.append(dict(data, uid=p['uid']))
    return result


def audit_history(G):
    """Regenerate the deterministic overlay and compare nodes and directed multiplicities."""
    expected = g.Graph()
    edits = r.history(G)
    authors = defaultdict(set)
    used = {review['report_sha256'] for edit in edits for review in edit['request']['reviews']}
    events = history(G)
    for data in edits + events:
        authors[data['operation_id']].add(data['request']['author'])
    for i, data in enumerate(events):
        row = data['request']
        _envelope(row)
        for review in row['reviews']:
            require(review['reviewer'] not in authors[data['operation_id']], 'independent judgment reviews')
            require(review['report_sha256'] not in used, 'duplicate judgment report')
            used.add(review['report_sha256'])
        for witness in row['sources'][1:]:
            uid = witness['prior']['uid']
            require(uid in G.nodes and witness['prior'] == r.prior(G, uid), 'judgment target drift')
        _render(expected, row, data['operation_id'], data['index'], i)
    for uid, (label, p) in G.nodes.items():
        if (uid.startswith(('judgment-event:', 'ECLI:', 'judgment:ECLI:', 'manifest:judgment-event:',
                            'attribution:judgment-event:')) or
                (label == 'Occurrence' and p['ptr'].startswith('/@judgment/'))):
            require(uid in expected.nodes, 'judgment event inventory drift')
    for uid, item in expected.nodes.items():
        require(uid in G.nodes and enc(G.nodes[uid]) == enc(item), 'judgment overlay drift')
    actual = [edge for edge in G.edges if edge[0] in expected.nodes or edge[2] in expected.nodes]
    require(Counter(map(enc, actual)) == Counter(map(enc, expected.edges)), 'judgment relationship drift')


def _apply(G, rows, op, predecessor):
    d.array(rows, 'judgments')
    d.check_sha(op, 'operation digest')
    d.check_sha(predecessor, 'predecessor')
    if not rows:
        return
    if 'release' in G.nodes:
        require(G.nodes['release'][1]['logical_sha256'] == predecessor == G.fingerprint(), 'predecessor drift')
    old = history(G)
    require('change:' + op not in G.nodes and not any(x['operation_id'] == op for x in old), 'operation replay')
    known, cases, seen = _registry(G)
    used = {q['report_sha256'] for x in old for q in x['request']['reviews']}
    registry = set(registered(G))
    files, children = _file_registry(G), defaultdict(set)
    for event in old + r.history(G):
        for proof in event['request']['sources']:
            # an issuer PDF and a statute have neither number; _file_registry holds them under their expression
            _bind(files, proof.get('celex') or proof.get('ecli') or 'expr:' + proof['prior']['uid'].split('/')[0], proof)
    for child, kind, parent, _ in G.edges:
        if kind == 'PART_OF':
            children[parent].add(child)
    for ref in known:
        if '-subunit-' in ref:
            children[ref.rsplit('-subunit-', 1)[0]].add(ref)
    reasons = {' '.join(p['reasoning'].casefold().split()) for label, p in G.nodes.values()
               if label == 'RelationAssertion' and p['status'] == 'confirmed'}
    links = []
    authors, reviewers = set(), set()
    additions = g.Graph()
    for index, row in enumerate(rows):
        _envelope(row)
        require(row['predecessor'] == predecessor, 'judgment predecessor')
        node = _decision(row, seen)
        d.new_judgments([node], known, cases)
        authors.add(row['author'])
        for q in row['reviews']:
            reviewers.add(q['reviewer'])
            require(q['report_sha256'] not in used, 'duplicate judgment report')
            used.add(q['report_sha256'])
        _bind(files, issue_key(row), row['sources'][0])
        predicates = defaultdict(set)
        for e, proof in zip(row['proposal']['links'], row['sources'][1:], strict=True):
            _link(G, row, node, e, proof, registry, known, files, children)
            kinds = predicates[e['target']['canonical_ref']]
            require(e['relation'] not in kinds, 'duplicate judgment link')
            kinds.add(e['relation'])
            require('references' not in kinds or len(kinds) == 1, 'citation and substantive link')
            reason = ' '.join(e['reasoning'].casefold().split())
            require(reason not in reasons, 'duplicate rationale')
            reasons.add(reason)
            links.append(e)
        _render(additions, row, op, index, len(old) + index)
    require(authors.isdisjoint(reviewers), 'independent judgment authors and reviewers')
    d.reasons(links)
    require(G.nodes.keys().isdisjoint(additions.nodes), 'judgment collision')
    work = g.Graph()
    work.nodes, work.edges = G.nodes | additions.nodes, G.edges + additions.edges
    g.audit(work)
    G.nodes, G.edges = work.nodes, work.edges


def apply(G, rows, op, predecessor):
    """Stage all decisions atomically on a disposable predecessor. Caller owns the seal."""
    try:
        _apply(G, rows, op, predecessor)
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError('malformed judgment or graph') from exc
