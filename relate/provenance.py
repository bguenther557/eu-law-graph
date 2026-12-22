"""Reconstruct assertion support from source positions, not mutable support rows.

Read-only; no new graph fields, no migration, and no release-wide Reader gate.
"""
from collections import Counter, defaultdict
import re

import graph as g
from graph import enc, parse, require


class GraphAccess:
    def __init__(self, graph):
        self.graph = graph
        self.out = defaultdict(list)
        self.support = defaultdict(list)
        self.files = defaultdict(list)
        for uid, (label, p) in graph.nodes.items():
            if label == 'SourceArtifact':
                self.files[p['ordinal']].append(p)
            if label in ('EvidenceAnchor', 'Rationale', 'ReviewDecision'):
                self.support[label, p.get('revision')].append(uid)
        for s, kind, t, props in graph.edges:
            if kind in ('ANALYSIS', 'ANCHOR', 'ANCHORS_IN', 'DECISION', 'DERIVED_FROM',
                        'MANIFESTATION', 'ORIGIN', 'REASON', 'REFERS_TO', 'REVIEW', 'SOURCE', 'TARGET'):
                self.out[s, kind].append((t, props))

    def warm(self, ids):
        pass

    def get(self, uid):
        return self.graph.nodes.get(uid)

    def links(self, uid, kind):
        return self.out[uid, kind]

    def records(self, label, revision):
        return self.support[label, revision]

    def file(self, ordinal):
        rows = self.files[ordinal]
        require(len(rows) == 1, 'ambiguous or missing source artifact ordinal')
        return rows[0]


class ReaderAccess:
    def __init__(self, reader):
        self.reader = reader
        self.nodes = {}
        self.out = {}

    def warm(self, ids):
        missing = [uid for uid in dict.fromkeys(ids) if uid not in self.nodes]
        for start in range(0, len(missing), 500):
            chunk = missing[start:start + 500]
            rows = self.reader._rows('MATCH (n:Item) WHERE n.uid IN $ids '
                                     'RETURN labels(n) AS labels, properties(n) AS p', ids=chunk)
            self.nodes.update(dict.fromkeys(chunk))
            for row in rows:
                p = row['p']
                labels = set(row['labels']) - {'Item'}
                require(len(labels) == 1 and self.nodes[p['uid']] is None, 'ambiguous provenance node')
                self.nodes[p['uid']] = (labels.pop(), p)

    def get(self, uid):
        self.warm([uid])
        return self.nodes[uid]

    def links(self, uid, kind):
        key = uid, kind
        if key not in self.out:
            require(kind in g.TYPES, 'invalid provenance predicate')
            rows = self.reader._rows(f'MATCH (s:Item {{uid:$uid}})-[r:{kind}]->(t) '
                                     'RETURN t.uid AS target, properties(r) AS p', uid=uid)
            self.out[key] = [(x['target'], x['p']) for x in rows]
        return self.out[key]

    def records(self, label, revision):
        require(label in ('EvidenceAnchor', 'Rationale', 'ReviewDecision'), 'invalid support type')
        rows = self.reader._rows(f'MATCH (n:{label} {{revision:$rev}}) RETURN n.uid AS uid LIMIT 10001',
                                 rev=revision)
        require(len(rows) <= 10000, f'Excessive {label} count; refusing a partial explanation')
        return [x['uid'] for x in rows]

    def file(self, ordinal):
        rows = self.reader._rows('MATCH (n:SourceArtifact {ordinal:$ordinal}) RETURN properties(n) AS p LIMIT 2',
                                 ordinal=ordinal)
        require(len(rows) == 1, 'ambiguous or missing source artifact ordinal')
        return rows[0]['p']


class Replay:
    def __init__(self, access, events):
        self.a = access
        self.events = {e['uid']: e for e in events}
        self.positions = {e['uid']: i for i, e in enumerate(events)}
        self.units = defaultdict(list)
        self.revisions = defaultdict(list)
        self.incidents = defaultdict(list)
        self.members = {}
        self.analyses = set()
        self.editions = set()
        self.decisions = {}
        for event in events:
            snapshots = [x['uid'] for x in (event['previous'], event['result']) if x is not None]
            if event['request']['action'] in ('source_correction', 'corrigendum', 'locator_correction'):
                self.units[snapshots[0]].append(event)
                for item in event['request']['proposal']['incident']:
                    self.incidents[item['uid']].append((event, item))
            else:
                for uid in dict.fromkeys(snapshots):
                    self.revisions[uid].append(event)

    def node(self, label, uid):
        row = self.a.get(uid)
        require(row is not None and row[0] == label, 'missing or wrong provenance node: ' + label)
        return row[1]

    def links(self, uid, kind, expected, message):
        require(Counter((t, enc(props)) for t, props in self.a.links(uid, kind)) ==
                Counter((t, '{}') for t in expected), message)

    def occurrence(self, artifact, ptr):
        row = self.node('Occurrence', g.occ({'blob': artifact}, ptr))
        require(row['artifact'] == artifact and row['ptr'] == ptr, 'source occurrence locator')
        return row

    def fields(self, row):
        cells, names, shape = row['cells'], row['names'], row['shape']
        require((shape == 'object' and len(names) == len(cells) == len(set(names))) or
                (shape == 'array' and not names), 'source field layout')
        keys = names if shape == 'object' else range(len(cells))
        return {key: (cell, row['ptr'] + '/' + g.esc(key)) for key, cell in zip(keys, cells)}

    def values(self, row, keys=None):
        artifact = row['artifact']
        fields = self.fields(row)
        if keys is not None:
            fields = {k: v for k, v in fields.items() if k in keys}
        self.a.warm([g.occ({'blob': artifact}, ptr) for cell, ptr in fields.values() if not cell])
        values = {k: parse(cell) if cell else self.values(self.occurrence(artifact, ptr))
                  for k, (cell, ptr) in fields.items()}
        return list(values.values()) if row['shape'] == 'array' else values

    def source_row(self, occurrence):
        if occurrence['shape'] == 'scalar':
            return parse(occurrence['cells'][0])
        return self.values(occurrence)

    def analysis(self, desc):
        artifact = desc['blob']
        run = 'run:' + artifact
        if artifact not in self.analyses:
            fields = ('qa_lineage', 'migration', 'validation', 'ontology', 'target_schema_contract')
            root = self.occurrence(artifact, '')
            data = self.values(root, (*fields, 'producer'))
            producer = data.pop('producer', None)
            if 'producer' not in root['names'] and 'metadata' in root['names']:
                field, ptr = self.fields(root)['metadata']
                meta = parse(field) if field else self.values(self.occurrence(artifact, ptr), ('producer',))
                producer = meta.get('producer')
            p = self.node('AnalysisRun', run)
            require(p == dict(uid=run, artifact=artifact, origin=root['uid'],
                              producer=enc(producer), details=enc(data)), 'source analysis content')
            self.links(desc['uid'], 'ANALYSIS', [run], 'source analysis artifact link')
            self.analyses.add(artifact)
        return run

    def edition_source(self, desc):
        artifact = desc['blob']
        if artifact not in self.editions:
            data = self.source_row(self.occurrence(artifact, ''))
            require(g.sha(g.raw(desc, data)) == desc['edition_sha256'], 'source editorial bytes')
            self.editions.add(artifact)

    def source_references(self, occurrence, assessment, *, local=None):
        pairs = assessment.get('links', [])
        require(parse(occurrence['links']) == pairs, 'source occurrence reference declaration')
        targets = []
        for ordinal, ptr in pairs:
            require(type(ordinal) is int and ordinal >= 0 and type(ptr) is str, 'source occurrence reference locator')
            desc = local if local is not None and ordinal == 0 else self.a.file(ordinal)
            require(desc is not None and desc['uid'] == 'file:' + desc['blob'], 'source occurrence reference artifact')
            targets.append(self.occurrence(desc['blob'], ptr)['uid'])
        self.links(occurrence['uid'], 'REFERS_TO', targets, 'source occurrence reference links')

    def member_records(self, artifact):
        if artifact not in self.members:
            raw = self.source_row(self.occurrence(artifact, '/cross/reviews'))
            rounds = self.source_row(self.occurrence(artifact, '/qa/aggregate'))
            by_subject, by_round = defaultdict(list), defaultdict(list)
            for i, report in enumerate(raw):
                n = report['round']
                require(type(n) is int and n in (1, 2) and report['reviewer'] == rounds[n-1]['reviewer'],
                        'source member review round')
                occurrence = self.occurrence(artifact, f'/cross/reviews/{i}')
                by_subject[report['subject']].append((occurrence, report))
                by_round[n].append(report)
            require(len(rounds) == 2 and all(r['round'] == n and r['reviews_sha256'] == g.digest(by_round[n])
                        for n, r in enumerate(rounds, 1)), 'source member review digest')
            self.members[artifact] = by_subject
        return self.members[artifact]

    def member_reviews(self, desc, occurrence, datum, revision):
        artifact, ptr = desc['blob'], occurrence['ptr']
        reports = sorted(self.member_records(artifact).get(ptr, []), key=lambda x: x[1]['round'])
        verdicts = {'edges': 'accepted', 'pairs': 'assessed', 'unresolved': 'withheld', 'rejected': 'rejected'}
        match = re.fullmatch(r'/cross/(edges|pairs|unresolved|rejected)/[0-9]+', ptr)
        require([p['round'] for _, p in reports] == ([1, 2] if match else []), 'source member review coverage')
        expected = []
        run = self.analysis(desc)
        for origin, report in reports:
            require(report['row_sha256'] == g.digest(datum) and report['decision'] == verdicts[match[1]],
                    'source member review subject')
            self.source_references(origin, {'links': [[0, ptr]]}, local=desc)
            rid = 'review:' + origin['uid']
            self.decision(run, rid, origin_edge=True, origin=origin['uid'], revision=revision, details=enc(report))
            expected.append(rid)
        return expected

    def decision(self, run, uid, *, origin_edge=False, **fields):
        require(self.node('ReviewDecision', uid) == dict(uid=uid, **fields), 'source decision content')
        if run not in self.decisions:
            grouped = defaultdict(list)
            for target, props in self.a.links(run, 'DECISION'):
                grouped[target].append(props)
            self.decisions[run] = grouped
        require(self.decisions[run][uid] == [{}], 'source decision analysis link')
        self.links(uid, 'ORIGIN', [fields['origin']] if origin_edge else [], 'source decision origin link')

    def decision_history(self, uid):
        from revisions import _validate_reviews
        expected, owned = [], []
        for event in self.revisions[uid]:
            row, key = event['request'], event['uid']
            _validate_reviews(row)
            owner = (event['result'] or event['previous'])['uid']
            ids = [f'review:{key}:{p["round"]}' for p in row['reviews']]
            self.links(key, 'DECISION', ids, 'revision review inventory')
            for rid, report in zip(ids, row['reviews'], strict=True):
                self.decision(key, rid, origin=key, revision=owner, disposition=row['action'],
                              why=row['reason'], details=enc(report))
            expected.extend(ids)
            if owner == uid:
                owned.extend(ids)
        return expected, owned

    def support(self, label, uid, ids, owned=None):
        require(Counter(self.a.records(label, uid)) == Counter(ids if owned is None else owned),
                'source support inventory: ' + label)
        self.a.warm(ids)
        return [self.node(label, x) for x in ids]

    def unit(self, uid, event=None):
        """View after the unit edits in the creating operation, not today's text."""
        if not self.units[uid]:
            return self.node('LegalUnit', uid)
        p = self.units[uid][0]['previous']
        if event is not None:
            for e in self.units[uid]:
                if (e['operation_id'] == event['operation_id'] or
                        self.positions[e['uid']] < self.positions[event['uid']]):
                    p = e['result']
        return p

    def bound_ref(self, ref, quote, a, member):
        if not ref or not quote:
            return []
        original = self.unit(ref)
        if member and self.units[ref]:
            h = a.get('node_text_sha256') or a.get('node_content_sha256')
            if h:
                values = [original, *(e['result'] for e in self.units[ref])]
                texts = [p['text'] for p in values if p['text_sha256'] == h.removeprefix('sha256:')]
                if texts:
                    return [ref] if quote in texts[0] else []
        return [ref] if quote in original['text'] else []

    def retirement(self, assertion, occurrence, *, edition=False):
        uid = assertion['uid']
        key = assertion.get('retired_by')
        if not key:
            require(not any(e['previous'] and e['previous']['uid'] == uid for e in self.revisions[uid]),
                    'missing assertion retirement')
            return assertion
        event = self.events.get(key)
        require(event is not None and event['previous'] is not None, 'missing assertion retirement history')
        previous, row = event['previous'], event['request']
        require(previous['uid'] == uid and row['prior']['uid'] == uid and
                row['prior']['row_sha256'] == g.digest(previous), 'assertion retirement history binding')
        flags = dict(status='historical', prior_status=previous['status'], retired_by=key,
                     superseded_by=event['result']['uid'] if event['result'] else '', retirement_reason=row['reason'])
        for field, value in flags.items():
            require(assertion.get(field) == occurrence.get(field) == value, 'assertion retirement disposition')
        for field in ('identity', 'content_sha256', 'origin', 'src', 'dst', 'kind', 'assessment'):
            value = previous[field]
            if edition and field == 'assessment':
                from public_view import encoded
                value = encoded(value)
            require(assertion[field] == value, 'source occurrence reference prestate' if field == 'assessment'
                    else 'assertion retirement prestate')
        return previous

    def original(self, assertion, occurrence, *, pinned=None):
        uid, origin, artifact = assertion['uid'], occurrence['uid'], occurrence['artifact']
        desc = self.node('SourceArtifact', 'file:' + artifact)
        require(desc['blob'] == artifact and origin == g.occ(desc, occurrence['ptr']) and
                occurrence['revision'] == uid and occurrence['status'] == assertion['status'],
                'source occurrence binding')
        require(('edition' in desc) == ('edition_sha256' in desc), 'source editorial stage')
        if 'edition' in desc:
            from public_view import DIGEST
            require(desc['edition'] == DIGEST, 'source editorial stage')
        previous = self.retirement(assertion, occurrence, edition='edition' in desc)
        if assertion.get('retired_by'):
            from revisions import _DEPENDENT, _scoped, _support_stage
            event = self.events[assertion['retired_by']]
            if uid == _DEPENDENT and _scoped(event['request']):
                _, content = _support_stage(desc, previous)
                require(assertion.get('edition_content_sha256') == content, 'registered source edition content')
        if self.incidents[uid]:
            from revisions import _scoped
            for event, item in self.incidents[uid]:
                if _scoped(event['request']):
                    require(item['origin'] == origin and item['content_sha256'] == assertion['content_sha256'],
                            'scoped occurrence provenance')
                    if 'edition' not in desc:
                        require(item['row_sha256'] == g.digest(previous), 'scoped occurrence reference prestate')
        datum = self.source_row(occurrence)
        e = datum if isinstance(datum, dict) else {}
        if pinned is None:
            checksum = g.digest(e)
            if 'edition' in desc and checksum != assertion['content_sha256']:
                # The historical edition indexed only four top-level relation
                # collections. Legacy nested items have no per-row edition hash.
                indexed = re.fullmatch(r'/(canonical_edges|edges|cross_document_relations|judicial_canonical_edges)/[0-9]+',
                                       occurrence['ptr'])
                if indexed:
                    require(assertion.get('edition_content_sha256') == checksum, 'source assertion edition content')
                else:
                    require('edition_content_sha256' not in assertion, 'source assertion edition content')
                self.edition_source(desc)
            else:
                require('edition_content_sha256' not in assertion and assertion['content_sha256'] == checksum and
                        uid == g.digest([assertion['identity'], origin, e]), 'source assertion content')
        self.links(uid, 'ORIGIN', [origin], 'source assertion origin link')
        for field, kind in (('src', 'SOURCE'), ('dst', 'TARGET')):
            self.links(uid, kind, [assertion[field]] if assertion[field] else [], 'source assertion endpoint link')
        run = self.analysis(desc)
        self.links(uid, 'ANALYSIS', [run], 'source analysis path')
        self.links(origin, 'ANALYSIS', [], 'source analysis occurrence path')
        assessment = parse(assertion['assessment'])
        require(parse(occurrence['assessment']) == assessment, 'source occurrence assessment')
        self.source_references(occurrence, assessment, local=desc if desc.get('schema') == 'akn4eu/change@1' else None)
        reasons = []
        if occurrence['reasoning']:
            rid = 'reason:' + origin
            require(self.node('Rationale', rid) == dict(uid=rid, origin=origin, revision=uid,
                        reasoning=occurrence['reasoning']) and assertion['reasoning'] == occurrence['reasoning'],
                    'source rationale content')
            reasons = [rid]
        self.links(uid, 'REASON', reasons, 'source rationale link')
        anchors = self.anchors(assertion, g.anchors(e), member=desc.get('schema') == 'akn4eu/change@1',
                               pinned=pinned)
        rid = 'review:' + origin
        review = {k: e[k] for k in ('review', 'qa_provenance', 'status', 'verification_status',
                                   'mapping_partition', 'producer') if k in e}
        self.decision(run, rid, origin=origin, revision=uid, details=enc(review),
                      disposition=occurrence.get('prior_status', occurrence['status']), why=occurrence['why'])
        original = [rid]
        if desc.get('schema') == 'akn4eu/change@1':
            original += self.member_reviews(desc, occurrence, datum, uid)
        later, owned = self.decision_history(uid)
        self.links(uid, 'REVIEW', original + later, 'source review inventory')
        return dict(anchors=anchors, rationales=self.support('Rationale', uid, reasons),
                    reviews=self.support('ReviewDecision', uid, original + later, original + owned))

    def anchors(self, assertion, anchors, *, event=None, member=False, pinned=None):
        uid, origin = assertion['uid'], assertion['origin']
        ids = [f'anchor:{uid}:{n}' for n in range(len(anchors))]
        self.links(uid, 'ANCHOR', ids, 'source anchor inventory')
        for n, (aid, a) in enumerate(zip(ids, anchors, strict=True)):
            if not isinstance(a, dict):
                a = {'unparsed': a}
            quote = g.text(g.quotation(a))
            locator = g.text(a.get('locator') or a.get('source_pinpoint') or
                             a.get('target_pinpoint') or a.get('pinpoint'))
            p = self.node('EvidenceAnchor', aid)
            expected = dict(uid=aid, revision=uid, origin=origin, position=n, quote=quote,
                            locator=locator, role=g.role(a), details=enc(a))
            if pinned is not None:
                # The historical registered edition has a separate, independently
                # pinned support inventory (including serialized editorial fields).
                expected['details'] = p['details']
            require(p == expected, 'source anchor position or content')
            if event is None:
                side = g.side(a, assertion['src'])
                ref = assertion[side] if side else ''
                if 'anchor_role' in a and a.get('canonical_ref'):
                    other = a['canonical_ref']
                    if (self.a.get(other) or ('',))[0] == 'LegalUnit':
                        ref = other
                target = self.bound_ref(ref, quote, a, member)
                manifestation, derivation = [], []
            else:
                ref = a['canonical_ref']
                unit = self.unit(ref, event)
                target = [ref]
                manifestation = [f'manifest:{event["uid"]}:{n}']
                derivation = [unit['text_revision']] if 'text_revision' in unit else []
            self.links(aid, 'ANCHORS_IN', target, 'source anchor reference binding')
            self.links(aid, 'MANIFESTATION', manifestation, 'source anchor manifestation binding')
            self.links(aid, 'DERIVED_FROM', derivation, 'source anchor historical binding')
        return self.support('EvidenceAnchor', uid, ids)

    def overlay(self, assertion, occurrence):
        uid, origin = assertion['uid'], occurrence['uid']
        event = self.events.get(assertion['revision_event'])
        require(event is not None and event['result'] is not None and event['result']['uid'] == uid and
                event['result']['origin'] == origin, 'missing assertion revision history')
        require(self.retirement(assertion, occurrence) == event['result'], 'assertion revision prestate')
        row = event['request']
        key = event['uid']
        self.links(uid, 'ANALYSIS', [key], 'revision analysis link')
        self.links(uid, 'ORIGIN', [origin], 'revision origin link')
        self.links(origin, 'ANALYSIS', [key], 'revision analysis occurrence link')
        source = self.unit(assertion['src'], event)['origin']
        require(occurrence['source_occurrence'] == source and parse(occurrence['links']) == [],
                'revision source occurrence')
        self.links(origin, 'REFERS_TO', [source], 'revision occurrence reference link')
        self.links(uid, 'SOURCE', [assertion['src']], 'revision source link')
        self.links(uid, 'TARGET', [assertion['dst']], 'revision target link')
        rid = 'reason:' + origin
        require(self.node('Rationale', rid) == dict(uid=rid, origin=origin, revision=uid,
                    reasoning=row['proposal']['reasoning']), 'revision rationale content')
        self.links(uid, 'REASON', [rid], 'revision rationale link')
        anchors = self.anchors(assertion, row['proposal']['evidence'], event=event)
        reviews, owned = self.decision_history(uid)
        self.links(uid, 'REVIEW', reviews, 'revision review inventory')
        return dict(anchors=anchors, rationales=self.support('Rationale', uid, [rid]),
                    reviews=self.support('ReviewDecision', uid, reviews, owned))
