"""One precommitted probe of an authenticated native batch, not a release permit.

The caller authenticates the request and active manifest and supplies the fresh
asset. No network, staging fallback, rebuild or choice based on query results.
"""
from pathlib import Path

import delta
import graph as g
import reader
from graph import digest, require


def _edge(edge, origin):
    # The revision key includes the qualified source occurrence. Local edge IDs
    # can repeat across members, and replacements can keep a semantic identity.
    native = 'source_canonical_ref' in edge
    ends = [edge[k + '_canonical_ref'] if native else edge[k]['canonical_ref'] for k in ('source', 'target')]
    status = edge['status'] if native else edge['review']['status']
    require(status == 'accepted' and edge['confidence'] == 'high' and ends[0] != ends[1], 'not a positive link')
    direction, family = edge['directionality'], edge.get('relation_family') or edge['family']
    identity = digest([sorted(ends) if direction == 'symmetric' else ends, direction, edge['scope'], family,
                       edge['relation'], edge.get('reference_role'), edge.get('qualifiers'),
                       edge['assertion_mode'], edge['legal_effect']])
    details = {k: v for k, v in edge.items() if k not in ('evidence', 'evidence_anchors', 'reasoning')}
    return dict(mode='confirmed', uid=digest([identity, origin, edge]), origin=origin, src=ends[0], dst=ends[1],
                kind=edge['relation'], direction=direction, family=family, effect=edge['legal_effect'],
                assertion_mode=edge['assertion_mode'], scope=edge['scope'], content_sha256=digest(edge),
                details_sha256=digest(details), reasoning_sha256=g.sha(edge['reasoning']),
                evidence_sha256=digest(g.anchors(edge)))


def _select(request):
    # Prefer an accepted cross-link, then a native one, in authenticated array
    # order. A valid admission has at least one native link. Never sample mirrors.
    for group in ('/cross/edges', '/instrument/canonical_edges'):
        for member in request['changes']:
            edges = g.at(member, group)
            if edges:
                desc = g.source('change-' + member['operation_id'] + '.json', g.parse(g.enc(member)))
                return _edge(edges[0], g.occ(desc, group + '/0'))
    op, rows = request['operation_id'], request['revisions']
    require(rows and not request['changes'], 'no probeable delta')
    # The two event streams have separate indices. Before the first positive
    # row there can only be non-judicial edits: every judgment creates links.
    for i, row in enumerate(rows):
        action, p = row['action'], row['proposal']
        if action == 'judgment':
            link = p['links'][0]
            edge = dict(link, edge_id='judgment-' + digest(link), authority=p['authority'],
                        procedural_posture=p['decision']['procedural_posture'], ecli=row['issue_key'],
                        pinpoints=[a['locator'] for a in link['evidence']])
            artifact = row['sources'][1]['prior']['origin'].split(':', 2)[1]
            return _edge(edge, f'o:{artifact}:/@judgment/judgment-event:{op}:0/proposal/links/0')
        if action in ('replace', 'densify'):
            artifact = row['sources'][0]['prior']['origin'].split(':', 2)[1]
            return _edge(dict(p, edge_id='rev-' + digest(p)), f'o:{artifact}:/@revision/revision:{op}:{i}/proposal')
    i = next((i for i, row in enumerate(rows) if row['action'] == 'withdraw'), 0)
    row = rows[i]
    action, uid = row['action'], row['prior']['uid']
    if action == 'canonicalize_mapping':
        changed = next((x for x in row['proposal']['units'] if x['decision'] != 'retain'), None)
        require(changed, 'no changed address')
        uid = changed['prior']['uid']
    else:
        require(action in ('withdraw', 'source_correction', 'corrigendum', 'locator_correction'), 'unsupported delta')
    return dict(mode=action, uid=uid, index=i, event=f'revision:{op}:{i}', change_sha256=digest(row))


def expected(request: dict) -> dict:
    """Compute before building; keep this independent of any graph or manifest."""
    require(request['schema'] == 'akn4eu/batch@1' and request['operation_id'] == delta.digest(request, 'operation_id'),
            'unbound reader request')
    return dict(_select(request), operation_id=request['operation_id'], request_sha256=digest(request))


def _neighbor(client, want, ref, peer, perspective):
    offset = 0
    while True:
        page = client.neighbors(ref, status='confirmed', offset=offset, limit=200)
        for item in page['items']:
            if item['uid'] == want['uid']:
                require(item['status'] == 'confirmed' and item['peer_ref'] == peer and item['perspective'] == perspective
                        and all(item[k] == want[k] for k in ('src', 'dst', 'kind', 'origin')), 'neighbor drift')
                return
        require(page['has_more'] and page['next_offset'] > offset, 'missing confirmed neighbor')
        offset = page['next_offset']


def _confirmed(client, want):
    src, dst, uid = want['src'], want['dst'], want['uid']
    result = client.explain(uid)  # includes the directed CANONICAL_RELATION projection check
    a, occurrence = result['assertion'], result['occurrence']
    fields = ('uid', 'origin', 'src', 'dst', 'kind', 'direction', 'scope', 'family', 'effect', 'content_sha256')
    require(a['status'] == occurrence['status'] == 'confirmed' and occurrence['revision'] == uid
            and occurrence['uid'] == want['origin'] and all(a[k] == want[k] for k in fields)
            and a['mode'] == want['assertion_mode'] and digest(a['details']) == want['details_sha256'], 'link drift')
    require(result['reviews'] and [r['reasoning'] for r in result['rationales']] == [a['reasoning']]
            and g.sha(a['reasoning']) == want['reasoning_sha256'], 'rationale drift')
    anchors = result['anchors']
    require(digest([x['details'] for x in anchors]) == want['evidence_sha256']
            and [x['details']['canonical_ref'] for x in anchors[:2]] == [src, dst], 'evidence drift')
    for i, anchor in enumerate(anchors):
        proof = anchor['details']
        ref = proof['canonical_ref']
        unit = client.resolve_unit(ref)
        require(unit['uid'] == ref and unit['text_sha256'] == g.sha(unit['text'])
                and unit['text_sha256'] == proof.get('node_text_sha256', unit['text_sha256'])
                and unit['locator'] == anchor['locator'] == (proof.get('locator') or proof.get('source_pinpoint'))
                and anchor['revision'] == uid and anchor['position'] == i and anchor['role'] == g.role(proof)
                and anchor['quote'] == g.quotation(proof), 'unbound endpoint')
        delta.check_quote(proof, anchor['quote'], unit['text'])
    _neighbor(client, want, src, dst, 'outbound')
    _neighbor(client, want, dst, src, 'inbound')


def _nonpositive(client, want, row):
    uid, event, action = want['uid'], want['event'], want['mode']
    p, prior = row['proposal'], row['prior']
    if action == 'withdraw':
        # explain checks that this revision has *no* remaining canonical projection.
        a = client.explain(uid)['assertion']
        require(a['uid'] == uid and a['origin'] == prior['origin'] and a['content_sha256'] == prior['content_sha256']
                and [a['src'], a['dst']] == [s['prior']['uid'] for s in row['sources']]
                and a['status'] == 'historical' and a['retired_by'] == event and a['superseded_by'] == ''
                and a['retirement_reason'] == row['reason'], 'withdrawal drift')
        return
    unit = client.resolve_unit(uid)
    if action == 'canonicalize_mapping':
        history = client.mapping_history(uid)
        entry, = [x for x in p['units'] if x['prior']['uid'] == uid]
        require(history['request_sha256'] == want['change_sha256'] and history['disposition'] == entry
                and history['mapping_event'] == unit['mapping_event'] == event and unit['requested_ref'] == uid
                and unit['mapping_decision'] == entry['decision'] and unit['mapping_targets'] == entry['targets']
                and (unit['uid'] == entry['targets'][0] if entry['decision'] == 'alias' else unit['resolved'] is False),
                'mapping drift')
        return
    text = unit['text']
    require(unit['uid'] == uid and unit['origin'] == prior['origin'] and unit['text_sha256'] == g.sha(text), 'unit drift')
    if action == 'locator_correction':
        field = p['field']
        require(unit['locator_revision'] == event and unit[field] == p['after'] and unit['original_' + field] == p['before']
                and unit['text_sha256'] == prior['content_sha256'], 'locator drift')
    else:
        # Recover the *entire* preimage, not just a hit on the replacement text.
        if 'edits' in p:
            import revisions
            old, = [e['previous'] for e in revisions.history(client, event)]
            require(unit['text_revision'] == event and g.sha(old['text']) == prior['content_sha256']
                    and revisions._splice(old['text'], p['edits']) == text, 'text drift')
            return
        start = p['start']
        end = start + len(p['after'])
        require(unit['text_revision'] == event and text[start:end] == p['after']
                and g.sha(text[:start] + p['before'] + text[end:]) == prior['content_sha256'], 'text drift')


def verify(path: Path, manifest: dict, request: dict, expect: dict) -> dict:
    """Read the named download and return a small private, delivery-specific receipt."""
    want = expected(request)
    require(g.enc(want) == g.enc(expect), 'changed reader expectation')
    keys = ('operation_id', 'predecessor', 'run_id', 'parent_manifest_sha256', 'version', 'date', 'document_key', 'source_sha256')
    require(all(manifest[k] == request[k] for k in keys) and manifest['request_sha256'] == want['request_sha256']
            and [manifest['reviews'][k] for k in ('qa1', 'qa2')] == list(map(digest, request['qa']['aggregate'])),
            'reader delivery mismatch')
    with reader.Reader(path, manifest) as client:
        if want['mode'] == 'confirmed':
            _confirmed(client, want)
        else:
            _nonpositive(client, want, request['revisions'][want['index']])
    keys = ('release_id', 'asset_id', 'commit', 'sha256', 'size', 'logical_sha256', 'operation_id', 'request_sha256')
    return dict({k: manifest[k] for k in keys}, manifest_sha256=g.sha(g.enc(manifest) + '\n'),
                mode=want['mode'], uid=want['uid'], expect_sha256=digest(want))
