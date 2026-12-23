"""Reconstruct assertion support from source positions, not mutable support rows.

Read-only; no new graph fields, no migration, and no release-wide Reader gate.
"""
from collections import Counter, defaultdict
import re

import graph as g
from graph import enc, parse, require


# Ordered (original blob, digest of {source pointer: nonempty target pairs}).
# Derived by the migration adapters from the byte-verified baseline originals,
# before materialization or the historical editorial view. Legacy releases
# carry no separate inventory and must not supply their own expected digest.
_BASE_REFERENCES = (
    ('3f6cea566efed91ae5b0146e2b3e834a460a4618', '5525e95efb132e1b83b916d4aecf5e1fba8ab2836e4c145f2919a48debcd20cd'),
    ('fe19adf935bad8445cbd387c52a1a0ae627b27da', '24159c9b3f41b97509b5fba610aed5e9a221e0b98ac623f77dc965bbb41dd434'),
    ('83b2307d17fc73a3b170b8048cce930ea3ec356a', 'b40dc4dd3914714b3bf7e59601266c29a046ec09ed2df3d10b939b1dd731531d'),
    ('06ea3ea2b5115e7d17641d57919fd2d5e3f45b15', '140be4dba9f917041fcd5e4cfa93365bd765a4145eae15a25e2928c07b080176'),
    ('c5f20d94719de7a1c0835f2858deab61b3a70abd', '1ab4fbfe2a54b5657587d52566f0d0b65f6c599ac1428b470c1d2a203c7ef768'),
    ('fbdd931503d58ee107cef88fb07a9c12b7f3406c', '5f5733a42ea4a8f1cde653df20121708b3d22b50f79d5b79bdeb73ffabed91fc'),
    ('90b7fa31dd0bff5634a352c2db9614ebdec39325', '4d9a8a14acdc867f8bb21280155056d2766733df035c1b860dd1561e07afeab8'),
    ('57db24da2ee12b82b4002e31bc01650b95ec2235', 'd307b65517cf70ff46f6f952d602c1f828441aa70d4f42d566ef53753f1d96c9'),
    ('04e8e599352a4e3e299ea5a8f959602d984b72d9', '1cb0bc597ee037dae8f33dc74f2062091dd1741478f115824a22956c3c4d28f4'),
    ('f69044740a6156a48f64eb0c74e3497d1f8ab2a7', 'b5fe5cc2157164952076f4696454dcc602fb96b17f585fba5546d10bf86b9d64'),
    ('e427092d67eea6de6b82ac14912b433920c08401', '55a28437a3768c060f04325ccf68a1cc6e0c5e343cfaf310809bd430027557fa'),
    ('fda595865d195ef20523e5f4ff9f8024456144ee', 'cf4a18517e4a82b8600afa9f64aa0bf5838a0c384b5b79f26f7bda05e681d64f'),
)
_BASE_BY_BLOB = {blob: (i, digest) for i, (blob, digest) in enumerate(_BASE_REFERENCES)}
_MEMBER = 'akn4eu/change@1'
_MEMBER_VERDICTS = {'edges': 'accepted', 'pairs': 'assessed', 'unresolved': 'withheld', 'rejected': 'rejected'}


class GraphAccess:
    def __init__(self, graph):
        self.graph = graph
        self.out = defaultdict(list)
        self.support = defaultdict(list)
        self.files = defaultdict(list)
        self.occurrences = defaultdict(list)
        for uid, (label, p) in graph.nodes.items():
            if label == 'SourceArtifact':
                self.files[p['ordinal']].append(p)
            if label == 'Occurrence' and 'artifact' in p:
                self.occurrences[p['artifact']].append(p)
            if label in ('EvidenceAnchor', 'Rationale', 'ReviewDecision'):
                self.support[label, p.get('revision')].append(uid)
        for s, kind, t, props in graph.edges:
            if kind in ('ANALYSIS', 'ANCHOR', 'ANCHORS_IN', 'DECISION', 'DERIVED_FROM',
                        'MANIFESTATION', 'MAPPING_EVENT', 'ORIGIN', 'REASON', 'REFERS_TO', 'REVIEW', 'SOURCE', 'TARGET'):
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

    def reference_rows(self, artifact):
        return (p for p in self.occurrences[artifact] if p['links'] != '[]')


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

    def reference_rows(self, artifact):
        return self.reader._rows("MATCH (n:Occurrence {artifact:$artifact}) WHERE n.links <> '[]' "
                                 "RETURN n.uid AS uid, n.ptr AS ptr, n.links AS links LIMIT 10001", artifact=artifact)


class Replay:
    def __init__(self, access, events):
        self.a = access
        self.events = {e['uid']: e for e in events}
        self.positions = {e['uid']: i for i, e in enumerate(events)}
        self.units = defaultdict(list)
        self.revisions = defaultdict(list)
        self.incidents = defaultdict(list)
        self.members = {}
        self.member_edges = {}
        self.sources = {}
        self.reference_indexes = {}
        self.schemas = {}
        self.analyses = set()
        self.editions = set()
        self.decisions = {}
        for event in events:
            snapshots = [x['uid'] for x in (event['previous'], event['result']) if x is not None]
            if event['request']['action'] == 'canonicalize_mapping':
                continue  # An expression event is not a revision of either original assertion.
            if event['request']['action'] in ('source_correction', 'corrigendum', 'locator_correction'):
                self.units[snapshots[0]].append(event)
                for item in event['request']['proposal']['incident']:
                    self.incidents[item['uid']].append((event, item))
            else:
                for uid in dict.fromkeys(snapshots):
                    self.revisions[uid].append(event)

    def node(self, label, uid):
        row = self.a.get(uid)
        # Read original historical records for anchor/review replay only.
        historic = {'LegalUnit': 'HistoricalUnit', 'RelationAssertion': 'HistoricalAssertion'}
        require(row is not None and (row[0] == label or row[0] == historic.get(label)),
                'missing or wrong provenance node: ' + label)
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

    def source_data(self, desc):
        artifact = desc['blob']
        if artifact not in self.sources:
            data = self.source_row(self.occurrence(artifact, ''))
            if 'edition' in desc:
                self.edition_source(desc)
            else:
                raw = g.raw(desc, data)
                require(g.blob(raw) == artifact and g.sha(raw) == desc['source_sha256'], 'source artifact bytes')
            self.sources[artifact] = data
        return self.sources[artifact]

    def source_schema(self, desc):
        artifact = desc['blob']
        if artifact not in self.schemas:
            root = self.occurrence(artifact, '')
            schema = self.values(root, ('schema',)).get('schema', '')
            require(schema == desc['schema'], 'source artifact schema')
            self.schemas[artifact] = schema
        return self.schemas[artifact]

    def baseline_references(self, desc):
        artifact = desc['blob']
        if artifact not in self.reference_indexes:
            ordinal, expected = _BASE_BY_BLOB[artifact]
            require(desc['ordinal'] == ordinal, 'source occurrence reference artifact order')
            pairs = {}
            for row in self.a.reference_rows(artifact):
                ptr = row['ptr']
                require(row['uid'] == g.occ(desc, ptr) and ptr not in pairs and len(pairs) < 10000,
                        'source occurrence reference inventory')
                pairs[ptr] = parse(row['links'])
            require(g.digest(pairs) == expected, 'source occurrence reference inventory')
            self.reference_indexes[artifact] = pairs
        return self.reference_indexes[artifact]

    def original_references(self, desc, occurrence, assessment, datum=None):
        artifact, ptr = desc['blob'], occurrence['ptr']
        baseline = artifact in _BASE_BY_BLOB
        if baseline:
            pairs = self.baseline_references(desc).get(ptr, [])
        elif self.source_schema(desc) == _MEMBER:
            data = self.source_data(desc)
            if re.fullmatch(r'/cross/reviews/[0-9]+', ptr):
                pairs = [[0, g.at(data, ptr)['subject']]]
            elif re.fullmatch(r'/instrument/(nodes|headings|case_law)/[0-9]+/(inbound_relations|outbound_relations)/[0-9]+', ptr):
                if artifact not in self.member_edges:
                    edges = data['instrument']['canonical_edges']
                    index = {e['edge_id']: f'/instrument/canonical_edges/{i}' for i, e in enumerate(edges)}
                    require(len(index) == len(edges), 'source occurrence reference member inventory')
                    self.member_edges[artifact] = index
                pairs = [[0, self.member_edges[artifact][g.at(data, ptr)['edge_id']]]]
            else:
                pairs = []
        else:
            if datum is None and 'source_occurrence_references' in occurrence['names']:
                datum = self.source_row(occurrence)
            pointers = datum.get('source_occurrence_references', []) if isinstance(datum, dict) else []
            require(type(pointers) is list, 'source occurrence reference evidence')
            if pointers:
                require(g.at(self.source_data(desc), ptr)['source_occurrence_references'] == pointers,
                        'source occurrence reference evidence')
            pairs = [[0, target] for target in pointers]
        require(assessment.get('links', []) == pairs, 'source occurrence reference assessment')
        self.source_references(occurrence, pairs, local=None if baseline else desc)

    def source_references(self, occurrence, pairs, *, local):
        require(parse(occurrence['links']) == pairs, 'source occurrence reference declaration')
        targets = []
        for ordinal, ptr in pairs:
            require(type(ordinal) is int and ordinal >= 0 and type(ptr) is str, 'source occurrence reference locator')
            if local is None:
                desc = self.a.file(ordinal)
                require(ordinal < len(_BASE_REFERENCES) and desc['blob'] == _BASE_REFERENCES[ordinal][0],
                        'source occurrence reference baseline target')
            else:
                require(ordinal == 0, 'source occurrence reference member locator')
                desc = local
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
        match = re.fullmatch(r'/cross/(edges|pairs|unresolved|rejected)/[0-9]+', ptr)
        require([p['round'] for _, p in reports] == ([1, 2] if match else []), 'source member review coverage')
        expected = []
        run = self.analysis(desc)
        for origin, report in reports:
            require(report['row_sha256'] == g.digest(datum) and report['decision'] == _MEMBER_VERDICTS[match[1]],
                    'source member review subject')
            self.source_references(origin, [[0, ptr]], local=desc)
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

    def first_reading(self):
        """Replay the admitted unit and the two exact ledger rows, also after later revisions."""
        import delta as d
        ref = d.NIS_UNIT
        unit = self.unit(ref)
        origin = self.node('Occurrence', unit['origin'])
        artifact = origin['artifact']
        desc = self.node('SourceArtifact', 'file:' + artifact)
        require(self.source_schema(desc) == _MEMBER and
                re.fullmatch(r'/instrument/nodes/[0-9]+', origin['ptr']) and
                self.occurrence(artifact, origin['ptr']) == origin and unit['doc'] == d.NIS_KEY and
                unit['ref'] == ref and unit['celex'] == '32022L2555' and unit['local'] == 'article-Art19-Para1',
                'NIS2: admission origin')
        self.links(ref, 'ORIGIN', [origin['uid']], 'NIS2: origin link')
        row = self.values(origin, ('canonical_ref', 'type', 'locator', 'text', 'text_sha256'))
        path = '/instrument/metadata/source_attributions/records'
        records = self.source_row(self.occurrence(artifact, path))
        basis = d.nis_reading(records, row)
        mids = []
        for i, source in enumerate(records):
            src = self.occurrence(artifact, path + '/' + str(i))['uid']
            mid = 'meta:' + src
            mids.append(mid)
            require(self.node('SourceManifestation', mid) == dict(uid=mid, origin=src,
                    url=source['official_url'], sha256=source['source_sha256'], details=enc(source)),
                    'NIS2: witness drift')
            self.links(mid, 'ORIGIN', [src], 'NIS2: witness provenance')
        self.links(ref, 'MANIFESTATION', mids, 'NIS2: missing or duplicate unit witness')
        self.links('expr:' + d.NIS_KEY, 'MANIFESTATION', mids, 'NIS2: expression witnesses')
        notice = self.occurrence(artifact, path + '/1')['uid']
        self.links(ref, 'DERIVED_FROM', [notice], 'NIS2: derivation link')
        require(unit.get('text_revision') == notice and
                all(unit.get(k) == v for k,v in basis.items()) and
                all(unit.get(k) == row[k] for k in ('locator', 'text', 'text_sha256', 'type')),
                'NIS2: derived unit drift')
        return dict(sources=records, witness_ids=mids, notice_origin=notice)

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
        self.original_references(desc, occurrence, assessment, datum)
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
                    label = (self.a.get(other) or ('',))[0]
                    if label == 'HistoricalUnit':
                        binding = self.a.links(other, 'MAPPING_EVENT')
                        require((self.a.get(uid) or ('',))[0] == 'HistoricalAssertion' and
                                len(binding) == 1 and binding[0][1] == {} and
                                binding == self.a.links(uid, 'MAPPING_EVENT'),
                                'secondary anchor outside archived mapping')
                        ref = other
                    elif label == 'LegalUnit':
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


def audit_sources(graph):
    """Verify source references and standalone decisions at native reopen."""
    access = GraphAccess(graph)
    replay = Replay(access, [])
    standalone = set()
    assertion_reviews = {t for s, kind, t, _ in graph.edges if kind == 'REVIEW'
                         and graph.nodes[s][0] == 'RelationAssertion'}
    for label, desc in graph.nodes.values():
        if label != 'SourceArtifact':
            continue
        artifact = desc['blob']
        baseline = replay.baseline_references(desc) if artifact in _BASE_BY_BLOB else {}
        member = replay.source_schema(desc) == _MEMBER
        if member:
            data = replay.source_data(desc)
            import delta
            if delta.first_admission_sources(data):
                require(graph.nodes[delta.NIS_UNIT][1]['origin'].startswith('o:' + artifact + ':'),
                        'NIS2: foreign admission source')
            subjects = set()
            for group in _MEMBER_VERDICTS:
                for i, datum in enumerate(data['cross'][group]):
                    ptr = f'/cross/{group}/{i}'
                    subjects.add(ptr)
                    row = replay.occurrence(artifact, ptr)
                    revision = row.get('revision', '')
                    if group in ('pairs', 'rejected'):
                        require(not revision, 'source member review subject unexpectedly has an assertion')
                    else:
                        require(replay.node('RelationAssertion', revision)['origin'] == row['uid'],
                                'source member review subject assertion')
                    ids = replay.member_reviews(desc, row, datum, revision)
                    if not revision:
                        standalone.update(ids)
            require(set(replay.member_records(artifact)) == subjects, 'source member review inventory')
        for occurrence in access.occurrences[artifact]:
            ptr = occurrence['ptr']
            if occurrence.get('overlay') or ptr.startswith(('/@revision/', '/@judgment/')):
                continue
            if ('assessment' in occurrence or ptr in baseline or occurrence['links'] != '[]'
                    or 'source_occurrence_references' in occurrence['names']):
                assessment = parse(occurrence.get('assessment', '{}'))
                if occurrence.get('revision'):
                    assertion = replay.node('RelationAssertion', occurrence['revision'])
                    require(assertion['origin'] == occurrence['uid'] and parse(assertion['assessment']) == assessment,
                            'source occurrence assessment')
                replay.original_references(desc, occurrence, assessment)
            if member and re.fullmatch(r'/cross/reviews/[0-9]+', ptr):
                continue  # These decisions were replayed against their subjects above.
            if occurrence['status'] in ('review', 'historical') and not occurrence.get('revision'):
                rid = 'review:' + occurrence['uid']
                replay.decision(replay.analysis(desc), rid, origin_edge=True, origin=occurrence['uid'],
                                revision='', details=enc(replay.source_row(occurrence)))
                standalone.add(rid)
    require(not standalone.intersection(assertion_reviews), 'source decision unexpectedly linked to assertion')
    require(set(access.records('ReviewDecision', '')) == standalone, 'source standalone decision inventory')
