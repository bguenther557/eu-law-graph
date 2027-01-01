"""Read an immutable EU Law Graph release. Official sources remain authoritative."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager, ExitStack
from datetime import date
import hashlib
import http.client
from importlib import import_module
from importlib.metadata import version
import json
from pathlib import Path
import re
import stat
import sys
import tempfile
from threading import RLock
from urllib.parse import urlsplit

import relate


_STATUSES = ('confirmed', 'hint', 'open', 'historical', 'structure')
REPOSITORY = 'bguenther557/eu-law-graph'
# Canonical SHA-256 (sorted compact JSON followed by LF) of the immutable
# pre-rename manifests. Historical provenance never selects a network target.
_PRE_RENAME = {
    490155068: 'f91892645e6001d47b07a8a92805682b751ed6208bb00a52be1a08840cb21a58',
    490279413: 'a51b736212ac7f588cc25beedb79e111ea1adefd5ba65f63ea170b7b7c66b114',
    490345629: '71c9079e91d7be31a7952f1218eb56a732070b3c07a627771b4648fe6b10dc55',
}

# Final unversioned edition, with the original logical graph and the new asset name.
_HISTORICAL = {**_PRE_RENAME,
               490827620: '1fe5acb7addc2ea5210953ab1232c4d0f77bf770b77204b3e2217ee84376b4b6'}


def valid_source(m):
    rid = m.get('release_id')
    if type(rid) is not int:
        return False
    if rid not in _HISTORICAL:
        name = 'eu-law-graph.rl'
        inv = m.get('assets')
        return (m.get('repo') == REPOSITORY and m.get('name') == name
                and isinstance(inv, dict) and set(inv) == {name, 'qa.json', 'changes.md'}
                and inv[name] == {'size': m.get('size'), 'sha256': m.get('sha256')}
                and isinstance(inv['qa.json'], dict)
                and inv['qa.json'].get('sha256') == m.get('qa_sha256'))
    raw = json.dumps(m, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256((raw + '\n').encode()).hexdigest() == _HISTORICAL[rid]


_FIXED = dict(schema='akn4eu/relate@1', engine='1.7.0')


def _strict_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f'Duplicate JSON key: {key}')
        obj[key] = value
    return obj


def _invalid_number(value):
    raise ValueError(f'Invalid JSON number: {value}')


def _json(text):
    return json.loads(text, object_pairs_hook=_strict_object, parse_constant=_invalid_number)


_BATCH_KEYS = {'version', 'date', 'run_id', 'documents', 'parent_manifest_sha256'}
_CHANGE_KEYS = _BATCH_KEYS | {'source_sha256', 'document_key', 'request_sha256'}
_MANIFEST_KEYS = _CHANGE_KEYS | set('schema repo engine tag operation_id logical_sha256 predecessor '
                                    'commit name size sha256 qa_sha256 assets reviews release_id asset_id'.split())


def _hash(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)


def _batch_manifest(m):
    if set(m) != _MANIFEST_KEYS:
        raise ValueError('Incomplete or unexpected batch manifest fields')
    version, day = m['version'], m['date']
    if not (isinstance(version, str) and re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}', version)
            and m['tag'] == 'v' + version and isinstance(day, str) and date.fromisoformat(day).isoformat() == day
            and all(_hash(m[k]) for k in ('run_id', 'operation_id', 'parent_manifest_sha256',
                                          'request_sha256', 'predecessor', 'source_sha256'))
            and m['document_key'] == 'batch:' + m['run_id']):
        raise ValueError('Invalid batch release identity')
    docs = m['documents']
    if not (isinstance(docs, list) and all(isinstance(d, dict) and set(d) == {'document_key', 'source_sha256'}
            and isinstance(d['document_key'], str) and d['document_key'].strip() and _hash(d['source_sha256'])
            for d in docs) and len({d['document_key'] for d in docs}) == len(docs)):
        raise ValueError('Invalid batch document inventory')
    if docs:
        if __package__:
            from . import delta
        else:
            import delta
        for doc in docs:
            delta.bind_pdf_digest(doc['document_key'], doc['source_sha256'])
    hashes = json.dumps([d['source_sha256'] for d in docs], separators=(',', ':')).encode()
    if hashlib.sha256(hashes).hexdigest() != m['source_sha256']:
        raise ValueError('Batch source digest mismatch')
    review = m['reviews']
    binding = {'operation_id', 'logical_sha256', 'request_sha256'}
    if not (isinstance(review, dict) and set(review) == binding | {'qa1', 'qa2', 'status'}
            and review['status'] == 'pass' and _hash(review['qa1']) and _hash(review['qa2'])
            and review['qa1'] != review['qa2'] and all(review[k] == m[k] for k in binding)):
        raise ValueError('Invalid batch review binding')
    for asset in m['assets'].values():
        if not (isinstance(asset, dict) and set(asset) == {'sha256', 'size'} and _hash(asset['sha256'])
                and type(asset['size']) is int and 0 < asset['size'] <= 1_073_741_824):
            raise ValueError('Invalid batch asset inventory')


def _batch_change(m, rows):
    if len(rows) != 1 or not isinstance(rows[0]['details'], str):
        raise ValueError('Expected exactly one batch change')
    data = _json(rows[0]['details'])
    if not (isinstance(data, dict) and isinstance(data.get('delta'), dict)
            and data['delta'].get('version') == m['version'] and isinstance(data.get('notes'), str)
            and all(data.get(k) == m[k] for k in _CHANGE_KEYS)):
        raise ValueError('Manifest and graph batch details do not match')
    notes = data['notes'].encode()
    if m['assets']['changes.md'] != dict(size=len(notes), sha256=hashlib.sha256(notes).hexdigest()):
        raise ValueError('Manifest and graph notes do not match')


def _manifest(value):
    # The caller authenticates the manifest and verifies remote release metadata.
    if isinstance(value, (str, Path)):
        value = _json(Path(value).read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('Expected a manifest object or file')
    m = value.copy()
    if not valid_source(m):
        raise ValueError('Unexpected manifest repo or pre-rename binding')
    for key, expected in _FIXED.items():
        if m.get(key) != expected:
            raise ValueError(f'Unexpected manifest {key}')
    if version('relate-db') != m['engine']:
        raise ValueError('Install relate-db==' + m['engine'])
    for key in ('asset_id', 'release_id', 'size'):
        if type(m.get(key)) is not int or not 0 < m[key] < 2**63:
            raise ValueError(f'Invalid manifest {key}')
    for key in ('tag', 'operation_id'):
        if not isinstance(m.get(key), str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/+-]*', m[key]):
            raise ValueError(f'Invalid manifest {key}')
    if 'predecessor' not in m or m['predecessor'] == m.get('logical_sha256'):
        raise ValueError('Invalid manifest predecessor')
    for key in ('sha256', 'logical_sha256', 'predecessor', 'qa_sha256', 'commit'):
        if key == 'predecessor' and m[key] is None:
            continue
        pattern = r'[0-9a-f]{40}' if key == 'commit' else r'[0-9a-f]{64}'
        if not isinstance(m.get(key), str) or not re.fullmatch(pattern, m[key]):
            raise ValueError(f'Invalid manifest {key}')
    if (_BATCH_KEYS.intersection(m) or m['tag'].startswith('v')
            or str(m.get('document_key', '')).startswith('batch:')
            or (m['predecessor'] is not None and 'request_sha256' in m)):
        _batch_manifest(m)
    return m


def _details(data):
    # Supporting records may carry plain notes rather than structured fields.
    value = data.get('details')
    if isinstance(value, str) and value.lstrip().startswith(('{', '[')):
        try:
            data['details'] = _json(value)
        except json.JSONDecodeError:
            pass  # Keep the original note verbatim.
    return data


def _fingerprint(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _verify_file(path, m):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError('Expected a regular .rl file, not a link or directory')
    if before.st_size != m['size']:
        raise ValueError('Asset size mismatch')
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != m['sha256']:
            raise ValueError('Asset SHA-256 mismatch')
    if _fingerprint(before) != _fingerprint(path.lstat()):
        raise ValueError('Asset changed during verification')
    return _fingerprint(before)


_REPLAY_LOCK = RLock()


@contextmanager
def _replay_modules(*, explanation=False):
    """The standalone helpers also use bare sibling imports during replay."""
    if not __package__:
        import provenance, revisions
        yield provenance, revisions
        return
    # Keep package imports local to the same distribution. Never edit sys.path,
    # replace a different module or leave aliases installed on an exception.
    with _REPLAY_LOCK, ExitStack() as scope:
        names = ('graph', 'delta', 'revisions') + (('public_view',) if explanation else ())
        for name in names:
            sibling = import_module('.' + name, __package__)
            if name not in sys.modules:
                sys.modules[name] = sibling
                scope.callback(sys.modules.pop, name, None)
            elif getattr(sys.modules[name], '__file__', None) != sibling.__file__:
                raise ImportError('Conflicting Reader helper: ' + name)
        from . import provenance, revisions
        yield provenance, revisions


class Reader:
    """One read-only snapshot per research session; use as a context manager."""

    def __init__(self, path, manifest):
        m = _manifest(manifest)
        path = Path(path)
        if path.suffix != '.rl':
            raise ValueError('Expected an .rl file')
        verified = _verify_file(path, m)
        self._logical = m['logical_sha256']
        self._operation = m['operation_id']
        self._predecessor = m['predecessor']
        self._provenance = None
        self._db = relate.connect(str(path), read_only=True, create='must_exist')
        try:
            self._db.statement_timeout = 30
            if verified != _fingerprint(path.lstat()):
                raise ValueError('Asset changed during open')
            release = self._rows('MATCH (r:Release) RETURN r.logical_sha256 AS digest, '
                                 'r.operation_id AS op LIMIT 2')
            if release != [dict(digest=self._logical, op=self._operation)]:
                raise ValueError('Manifest and graph release do not match')
            changes = self._rows('MATCH (c:Change {operation_id:$op}) '
                                 'RETURN DISTINCT c.predecessor AS prev LIMIT 2', op=self._operation)
            if changes or self._predecessor is not None:
                if changes != [dict(prev=self._predecessor or '')]:
                    raise ValueError('Manifest and graph predecessor do not match')
            if 'version' in m:
                _batch_change(m, self._rows('MATCH (c:Change {operation_id:$op}) '
                                            'RETURN c.details AS details LIMIT 2', op=self._operation))
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._provenance = None
        self._mapping_index = {}
        self._archive_replay = None
        if self._db is not None:
            self._db.close()
            self._db = None

    def _rows(self, query, **params):
        if self._db is None:
            raise RuntimeError('Reader is closed')
        return self._db.execute(query, params, read_only=True).data()

    def _one(self, label, uid):
        # Only private, fixed schema names are interpolated. IDs are always data.
        rows = self._rows(f'MATCH (n:{label} {{uid:$uid}}) RETURN properties(n) AS p LIMIT 2', uid=uid)
        if not rows:
            raise KeyError(f'No {label} for {uid!r}')
        if len(rows) != 1:
            raise ValueError(f'Ambiguous {label} identity')
        return rows[0]['p']

    def _mapping_incidents(self, event, proposal):
        """Audit the frozen archive once per event, never today's neighborhood."""
        if __package__:
            from . import graph as g
        else:
            import graph as g
        key = event['uid'], event['request_sha256']
        if not hasattr(self, '_mapping_index'):
            self._mapping_index = {}
        if key in self._mapping_index:
            return self._mapping_index[key]

        # mapping_check permits only archive_hint revisions to touch an alternate
        # unit. Neither later registered revisions nor alias targets are members.
        units = {x['prior']['uid']: x for x in proposal['units'] if x['decision'] != 'retain'}
        hints = {x['prior']['uid']: x for x in proposal['assertions'] if x['decision'] == 'archive_hint'}
        for group in ('units', 'assertions'):
            ids = [x['prior']['uid'] for x in proposal[group]]
            g.require(ids == sorted(set(ids)), 'Ambiguous mapping ledger')
        expected = {proposal['alternate']['uid']: ('HistoricalExpression', proposal['alternate'])}
        expected.update({u: ('HistoricalUnit', x['prior']) for u, x in units.items()})
        expected.update({r: ('HistoricalAssertion', x['prior']) for r, x in hints.items()})
        records = {}
        for row in self._rows('MATCH (n:Item)-[r:MAPPING_EVENT]->(a:AnalysisRun {uid:$event}) '
                              'RETURN labels(n) AS kinds, properties(n) AS p, properties(r) AS edge',
                              event=event['uid']):
            p = row['p']
            uid = p['uid']
            g.require(uid in expected and uid not in records and not row['edge'] and
                      set(row['kinds']) == {'Item', expected[uid][0]} and
                      g.digest(p) == expected[uid][1]['row_sha256'], 'Historical mapping member mismatch')
            records[uid] = p
        g.require(records.keys() == expected.keys(), 'Incomplete historical mapping census')

        support = defaultdict(list)
        for label in ('EvidenceAnchor', 'Rationale', 'ReviewDecision'):
            for row in self._rows(f'MATCH (s:{label}) WHERE s.revision IN $ids RETURN properties(s) AS p',
                                  ids=list(hints)):
                p = row['p']
                support[p['revision']].append([label, p])
        links, anchors, external = [], {}, {}
        for rev, entry in hints.items():
            p = records[rev]
            g.require(p['status'] == entry['status'] == 'hint' and
                      all(p[k] == entry[k] and p[k] in units for k in ('src', 'dst')) and
                      g.digest(sorted(support[rev], key=g.enc)) == entry['support_sha256'],
                      'Historical mapping assertion or support mismatch')
            links.extend(((rev, 'SOURCE', p['src']), (rev, 'TARGET', p['dst'])))
            for label, anchor in support[rev]:
                if label != 'EvidenceAnchor':
                    continue
                aid = anchor['uid']
                anchors[aid] = rev
                links.append((rev, 'ANCHOR', aid))
                # Reconstruct only bindings into this archive, using the original
                # unit text. An unbound quotation is not evidence of incidence.
                detail = _json(anchor['details'])
                ref = p.get(g.side(detail, p['src']))
                if 'anchor_role' in detail and detail.get('canonical_ref'):
                    ref = detail['canonical_ref']
                if ref and ref not in units:
                    # A registered unit may since have changed. Do not infer a
                    # historical binding from its current text or follow aliases.
                    external[aid] = ref
                elif ref in units and anchor['quote'] and anchor['quote'] in records[ref]['text']:
                    links.append((aid, 'ANCHORS_IN', ref))

        rows = self._rows('MATCH (s:HistoricalAssertion)-[r:SOURCE|TARGET|ANCHOR]->(t) '
                          'WHERE s.uid IN $ids RETURN s.uid AS src, type(r) AS kind, t.uid AS dst, '
                          'properties(r) AS edge', ids=list(hints))
        for row in self._rows('MATCH (s:EvidenceAnchor)-[r:ANCHORS_IN]->(t) WHERE s.uid IN $ids '
                              'RETURN s.uid AS src, type(r) AS kind, t.uid AS dst, properties(r) AS edge',
                              ids=list(anchors)):
            if row['dst'] in units:
                rows.append(row)
            else:
                g.require(not row['edge'] and row['src'] in external and
                          external.pop(row['src']) == row['dst'], 'Historical mapping anchor mismatch')
        actual = [(x['src'], x['kind'], x['dst']) for x in rows]
        g.require(not any(x['edge'] for x in rows) and Counter(actual) == Counter(links),
                  'Historical mapping link census mismatch')
        incidence = defaultdict(set)
        for src, kind, dst in actual:
            if kind != 'ANCHOR':
                incidence[dst].add(anchors[src] if kind == 'ANCHORS_IN' else src)
        self._mapping_index[key] = {ref: tuple(sorted(incidence[ref])) for ref in units}
        return self._mapping_index[key]

    def mapping_history(self, uid):
        """Original mapping row and explicit disposition by old expression, unit or assertion ID."""
        rows = self._rows('MATCH (n:Item {uid:$uid})-[:MAPPING_EVENT]->(a:AnalysisRun) '
                          'RETURN labels(n) AS kinds, properties(n) AS p, properties(a) AS a LIMIT 2', uid=uid)
        if not rows:
            raise KeyError(f'No archived mapping record for {uid!r}')
        if len(rows) != 1:
            raise ValueError('Ambiguous historical mapping')
        original, event = rows[0]['p'], rows[0]['a']
        kind = set(rows[0]['kinds']) - {'Item'}
        data = _json(event['details'])
        request = data['request']
        proposal = request['proposal']
        def digest(obj):
            return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        if not (event['schema'] == 'akn4eu/revision@1' and event['operation_id'] == data['operation_id']
                and event['uid'] == f"revision:{data['operation_id']}:{data['index']}"
                and event['request_sha256'] == digest(request) and request['action'] == 'canonicalize_mapping'
                and request['issue_key'] == 'revision:' + digest([request['action'], request['prior'], proposal])
                and request['prior'] == proposal['alternate'] and request['prior']['row_sha256'] == digest(data['previous'])
                and proposal['canonical']['row_sha256'] == digest(data['result'])
                and data['previous']['doc'] == data['result']['doc'] + '~alternative'
                and self._one('LegalExpression', proposal['canonical']['uid']) == data['result']):
            raise ValueError('Invalid historical mapping event')
        if kind == {'HistoricalExpression'} and original == data['previous']:
            entry = dict(prior=request['prior'], decision='historical_mapping', reason=request['reason'])
        else:
            if kind == {'HistoricalUnit'}:
                group, allowed = 'units', ('archive','split','alias')
            elif kind == {'HistoricalAssertion'} and original['status'] == 'hint':
                group, allowed = 'assertions', ('archive_hint',)
            else:
                raise ValueError('Unexpected historical mapping type')
            hits = [x for x in proposal[group] if x['prior']['uid'] == uid]
            if len(hits) != 1 or hits[0]['decision'] not in allowed or hits[0]['prior']['row_sha256'] != digest(original):
                raise ValueError('Historical mapping row mismatch')
            entry = hits[0]
        if 'targets' in entry:
            targets = entry['targets']
            if not (len(set(targets)) == len(targets) and
                    {'alias': len(targets) == 1, 'archive': not targets, 'split': len(targets) > 1}[entry['decision']]
                    and all(self._one('LegalUnit', t)['doc'] == data['result']['doc'] for t in targets)):
                raise ValueError('Invalid historical reference')
        incident = []
        if kind in ({'HistoricalUnit'}, {'HistoricalAssertion'}):
            incident = list(self._mapping_incidents(event, proposal).get(uid, ()))
        return dict(logical_sha256=self._logical, original=original, disposition=entry, incident=incident,
                    mapping_event=event['uid'], issue_key=request['issue_key'], canonical=data['result']['doc'],
                    request_sha256=event['request_sha256'], sources=request['sources'], reviews=request['reviews'])

    @contextmanager
    def _replay(self, *, explanation=False, archived=None):
        with _replay_modules(explanation=explanation) as (provenance, revisions):
            if archived is None:
                if self._provenance is None:
                    self._provenance = provenance.Replay(provenance.ReaderAccess(self), revisions.history(self))
                yield self._provenance
                return
            key = archived['mapping_event'], archived['request_sha256']
            cached = getattr(self, '_archive_replay', None)
            if not cached or cached[0] != key:
                # The source parser resolves explicit secondary anchors against
                # LegalUnit labels as they were *before this mapping only*.
                units = self._mapping_index[key]

                class OriginalAccess(provenance.ReaderAccess):
                    def get(self, uid):
                        item = super().get(uid)
                        if item and item[0] == 'HistoricalUnit' and uid in units:
                            return 'LegalUnit', item[1]
                        return item

                self._archive_replay = key, provenance.Replay(OriginalAccess(self), revisions.history(self))
            yield self._archive_replay[1]

    def _active_unit(self, ref):
        try:
            return self._one('LegalUnit', ref), {}
        except KeyError:
            below = self._below_unit(ref)
            if below:
                return below
            old = self.mapping_history(ref)
        entry = old['disposition']
        if 'targets' not in entry:
            raise KeyError(f'No LegalUnit for {ref!r}')
        info = dict(requested_ref=ref, mapping_event=old['mapping_event'], mapping_decision=entry['decision'],
                    mapping_targets=entry['targets'], mapping_reason=entry['reason'])
        if entry['decision'] != 'alias':
            return None, info
        return self._one('LegalUnit', entry['targets'][0]), info

    @staticmethod
    def _delta():
        if __package__:
            from . import delta
        else:
            import delta
        return delta

    def _place(self, unit, name):
        """Citation with sentence or number. The title stays where two sections share a number."""
        title = re.search(r' \[[^\[\]]+\]$', unit['locator'])
        return self._delta().cite(unit['doc'], unit['local'] + ('-' + name if name else '')) + (title[0] if title else '')

    def _limits(self, refs):
        """Never show a suspended wording without its limit, neither alone nor as the end of a relation."""
        refs = sorted({x for x in refs if x and self._delta().federal(x.split('/')[0])})
        rows = self._rows('MATCH (u:LegalUnit) WHERE u.uid IN $refs RETURN u.uid AS ref, u.details AS details', refs=refs) if refs else []
        return {r['ref']: note for r in rows if (note := _json(r['details'])['applicability'])}

    def _below_unit(self, ref):
        """Sentence, number or letter of a German statute: the stored unit and the address inside it."""
        doc, _, local = ref.partition('/') if isinstance(ref, str) else ('', '', '')
        d = self._delta()
        if not d.federal(doc):
            return None
        head = local
        while '-' in head:
            head = head.rsplit('-', 1)[0]
            rows = self._rows('MATCH (n:LegalUnit {uid:$uid}) RETURN properties(n) AS p LIMIT 2', uid=doc + '/' + head)
            if rows:
                unit = rows[0]['p']
                span = d.segments(unit['text'], _json(unit['details'])['segments']).get(local[len(head) + 1:])
                if span:
                    return unit, dict(requested_ref=ref, unit_ref=unit['uid'], char_start=span[0], char_end=span[1],
                                      passage=unit['text'][slice(*span)], passage_locator=self._place(unit, local[len(head) + 1:]))
        near = [r['ref'] for r in self._rows('MATCH (n:LegalUnit) WHERE n.doc=$doc AND n.type<>$head RETURN n.ref AS ref',
                                             doc=doc, head='heading')
                if re.match(re.escape(local) + r'(?![0-9a-z])', r['ref'].partition('/')[2])]
        raise KeyError(f'No LegalUnit for {ref!r}' + ('; units below this address: ' + ', '.join(sorted(near)) if near else ''))

    def resolve_unit(self, ref):
        """Resolve an active unit or report an explicit split/archival disposition."""
        unit, info = self._active_unit(ref)
        if unit is None:
            return dict(logical_sha256=self._logical, resolved=False, **info)
        result = dict(unit, logical_sha256=self._logical, **info)
        if self._delta().federal(unit['doc']):
            result['applicability'] = self._limits([unit['uid']]).get(unit['uid'])
        if unit['uid'] == 'celex:32022L2555@oj:eng/article-Art19-Para1':
            with self._replay() as replay:
                result['first_admission'] = replay.first_reading()
        return result

    def _active_ref(self, ref):
        unit, info = self._active_unit(ref)
        if unit is None:
            raise ValueError('No single current unit; use resolve_unit or mapping_history for ' + ref)
        return unit['uid'], info

    def _page(self, match, params, offset, limit):
        if type(offset) is not int or not 0 <= offset < 2**63 - 200:
            raise ValueError('Expected a nonnegative offset')
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError('Expected a page size from 1 to 200')
        total = self._rows(match + ' RETURN count(n) AS total', **params)[0]['total']
        rows = self._rows(match + ' RETURN properties(n) AS p, n.uid AS uid '
                          'ORDER BY uid SKIP $offset LIMIT $limit', **params, offset=offset, limit=limit)
        if len(rows) != min(limit, max(0, total - offset)):
            raise ValueError('Incomplete page')
        more = offset + len(rows) < total
        return dict(logical_sha256=self._logical, offset=offset, limit=limit, total=total,
                    has_more=more, next_offset=offset + limit if more else None,
                    items=[row['p'] for row in rows])

    def _check_projections(self, items, *, include_unconfirmed=False):
        expected = sorted((x['uid'], x['kind'], x['src'], x['dst'])
                          for x in items if x['status'] == 'confirmed')
        ids = [x['uid'] for x in items] if include_unconfirmed else [x[0] for x in expected]
        if not ids:
            return
        edges = self._rows('MATCH (s:LegalUnit)-[p:CANONICAL_RELATION]->(t:LegalUnit) '
                           'WHERE p.revision IN $ids RETURN p.revision AS uid, p.kind AS kind, '
                           's.uid AS src, t.uid AS dst LIMIT $guard',
                           ids=ids, guard=len(expected) + 1)
        if sorted((x['uid'], x['kind'], x['src'], x['dst']) for x in edges) != expected:
            raise ValueError('Confirmed assertions do not match canonical projections')

    def neighbors(self, ref, status='confirmed', offset=0, limit=50):
        """Both directions, one status per call, ordered by assertion revision."""
        if status not in _STATUSES:
            raise ValueError('Unknown assertion status')
        ref, info = self._active_ref(ref)
        return dict(self._neighbors(ref, status, offset, limit, judicial=False), **info)

    def case_law(self, ref, *, offset=0, limit=50):
        """Judicial source assertions. Page each status independently, never merge hits."""
        ref, info = self._active_ref(ref)
        pages = {status: self._neighbors(ref, status, offset, limit, judicial=True)
                 for status in _STATUSES}
        return dict(logical_sha256=self._logical, ref=ref, by_status=pages, **info)

    def _neighbors(self, ref, status, offset, limit, judicial):
        match = 'MATCH (n:RelationAssertion)'
        if judicial:
            match += '-[:SOURCE]->(j:LegalUnit)'
        match += ' WHERE n.status=$status AND (n.src=$ref OR n.dst=$ref)'
        if judicial:
            match += (" AND j.uid=n.src AND (j.type IN ['case_law','judicial_decision','JudicialDecision']"
                      " OR (j.ecli IS NOT NULL AND j.ecli <> ''))")
        page = self._page(match, dict(ref=ref, status=status), offset, limit)
        page.update(ref=ref, status=status)
        self._check_projections(page['items'])
        refs = {a[k] for a in page['items'] for k in ('src', 'dst') if a[k]}
        units = {row['ref']: row for row in self._rows(
            'MATCH (u:LegalUnit) WHERE u.uid IN $refs RETURN u.uid AS ref, '
            'u.locator AS locator, u.celex AS celex, u.ecli AS ecli',
            refs=sorted(refs))} if refs else {}
        limits = self._limits(refs)
        for a in page['items']:
            if limits:
                a['applicability'] = {k: limits[a[k]] for k in ('src', 'dst') if a[k] in limits}
            inbound = a['dst'] == ref
            peer = a['src'] if inbound else a['dst']
            if judicial:
                a['judgment'] = units[a['src']]
            a.update(peer_ref=peer, peer_locator=units.get(peer, {}).get('locator'),
                     perspective='self' if peer == ref else 'inbound' if inbound else 'outbound')
            a.pop('details', None)
            if status == 'confirmed':
                a.pop('reasoning', None)
        return page

    def _support(self, label, revision):
        rows = self._rows(f'MATCH (n:{label} {{revision:$revision}}) '
                          'RETURN properties(n) AS p, n.uid AS uid ORDER BY uid LIMIT 10001',
                          revision=revision)
        if len(rows) > 10000:
            raise ValueError(f'Excessive {label} count; refusing a partial explanation')
        return [_details(row['p']) for row in rows]

    def explain(self, uid):
        """Use a revision UID, not an unqualified legacy edge ID."""
        archived = None
        try:
            assertion = self._one('RelationAssertion', uid)
        except KeyError:
            assertion = self._one('HistoricalAssertion', uid)
            archived = self.mapping_history(uid)
        assertion['details'] = _json(assertion['details'])
        self._check_projections([assertion], include_unconfirmed=True)
        occurrence = self._one('Occurrence', assertion['origin'])
        occurrence['links'] = _json(occurrence['links'])
        result = dict(logical_sha256=self._logical, assertion=assertion, occurrence=occurrence)
        if archived is not None:
            result.update(historical_mapping=True, mapping_event=archived['mapping_event'],
                          mapping_disposition=archived['disposition'])
        event = assertion.get('revision_event', '')
        judicial = event.startswith('judgment-event:') or occurrence.get('ptr', '').startswith('/@judgment/')
        if not judicial and (assertion['origin'].startswith('o:') or event.startswith('revision:')):
            try:
                with self._replay(explanation=True, archived=archived) as replay:
                    source = replay.node('Occurrence', assertion['origin'])
                    row = replay.node('RelationAssertion', uid)
                    support = replay.overlay(row, source) if event else replay.original(row, source)
                result.update({k: [_details(p.copy()) for p in records] for k, records in support.items()})
            except (KeyError, TypeError, IndexError, AttributeError) as exc:
                raise ValueError('Missing or inconsistent assertion provenance') from exc
        else:
            result.update(anchors=self._support('EvidenceAnchor', uid),
                          rationales=self._support('Rationale', uid),
                          reviews=self._support('ReviewDecision', uid))
        if judicial:
            self._judgment_support(result, event)
        d = self._delta()
        limits = self._limits([assertion['src'], assertion['dst']])
        if limits:
            result['applicability'] = {k: limits[assertion[k]] for k in ('src', 'dst') if assertion[k] in limits}
        for anchor in result['anchors']:
            where = anchor.get('details')
            doc = where.get('canonical_ref', '').split('/')[0] if isinstance(where, dict) else ''
            if d.federal(doc):  # name the sentence, number or letter that carries the quotation
                unit = self._one('LegalUnit', where['canonical_ref'])
                name = d.pinpoint(unit['text'], _json(unit['details'])['segments'], where['char_start'], where['char_end'])
                anchor['pinpoint'] = self._place(unit, name)
        return result

    def _judgment_support(self, result, event):
        # The overlay is attached to a contextual act artifact, not to the
        # judgment file. Return the two actual witnesses in anchor order.
        try:
            assertion = result['assertion']
            record = self._one('AnalysisRun', event)
            data = _json(record['details'])
            request = data['request']
            raw = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
            index = data['revisions'].index(assertion['uid'])
            link = request['proposal']['links'][index]
            sources = [request['sources'][0], request['sources'][index + 1]]
            mids = [f'manifest:{event}:{n}' for n in (0, index + 1)]
            rows = self._rows('MATCH (a:EvidenceAnchor)-[:MANIFESTATION]->(m:SourceManifestation) '
                              'WHERE a.revision=$rev RETURN a.uid AS anchor, properties(m) AS p '
                              'ORDER BY anchor LIMIT 3', rev=assertion['uid'])
            files = [_details(x['p']) for x in rows]
            if not (record['schema'] == 'akn4eu/judgment@1' and record['operation_id'] == data['operation_id']
                    and event == f"judgment-event:{data['operation_id']}:{data['index']}"
                    and record['request_sha256'] == hashlib.sha256(raw.encode()).hexdigest()
                    and request['action'] == 'judgment' and data['unit'] == assertion['src']
                    and link['target']['canonical_ref'] == assertion['dst'] and link['relation'] == assertion['kind']
                    and [a['details'] for a in result['anchors']] == link['evidence']
                    and [r['details'] for r in result['reviews']] == request['reviews']
                    and [x['anchor'] for x in rows] == [a['uid'] for a in result['anchors']]
                    and [p['uid'] for p in files] == mids and [p['details'] for p in files] == sources
                    and all(p['url'] == s['official_url'] and p['sha256'] == s['source_sha256']
                            for p, s in zip(files, sources))):
                raise ValueError('Inconsistent judgment records')
            result.update(judgment_event=dict(data, uid=event), manifestations=files)
        except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
            raise ValueError('Missing or inconsistent judgment evidence') from exc

    def _counts(self, label):
        rows = self._rows(f'MATCH (n:{label}) RETURN n.status AS status, count(n) AS total')
        return {r['status']: r['total'] for r in rows}

    def coverage(self, *, offset=0, limit=50):
        """Counts of stored records, not evidence that legal research is exhaustive."""
        expressions = self._page('MATCH (n:LegalExpression)', {}, offset, limit)
        totals = {}
        for name, label in [('units', 'LegalUnit'), ('pair_reviews', 'PairReview'),
                            ('anchors', 'EvidenceAnchor'), ('rationales', 'Rationale'),
                            ('reviews', 'ReviewDecision'), ('judicial_decisions', 'JudicialDecision')]:
            totals[name] = self._rows(f'MATCH (n:{label}) RETURN count(n) AS total')[0]['total']
        archived = self._rows('MATCH (n:HistoricalExpression) RETURN count(n) AS total')[0]['total']
        if archived:
            totals.update(historical_mappings=archived,
                          historical_units=self._rows('MATCH (n:HistoricalUnit) RETURN count(n) AS total')[0]['total'],
                          historical_assertions=self._counts('HistoricalAssertion'))
        direct = self._rows('MATCH (:LegalUnit)-[p:CANONICAL_RELATION]->(:LegalUnit) '
                            'RETURN count(p) AS total')[0]['total']
        return dict(logical_sha256=self._logical, operation_id=self._operation,
                    predecessor=self._predecessor, expressions=expressions,
                    assertions=dict.fromkeys(_STATUSES, 0) | self._counts('RelationAssertion'),
                    occurrences=self._counts('Occurrence'), canonical_relations=direct, **totals)

    def changes_since(self, predecessor, *, offset=0, limit=50):
        """Current release delta only. A missing chain is not a zero-result delta."""
        if predecessor == '':
            predecessor = None
        if predecessor not in (self._logical, self._predecessor):
            raise ValueError('Not the direct predecessor of this snapshot')
        page = self._page('MATCH (n:Change {operation_id:$op, predecessor:$prev})',
                          dict(op=self._operation, prev=predecessor or ''), offset, limit)
        page.update(predecessor=predecessor, operation_id=self._operation)
        page['items'] = [_details(item) for item in page['items']]
        return page


def _release_target(location):
    if not location or not re.fullmatch(r'[!-~]+', location) or '#' in location or '\\' in location:
        raise ValueError('Invalid release redirect')
    url = urlsplit(location)
    if (url.scheme != 'https' or url.netloc not in
            ('release-assets.githubusercontent.com', 'objects.githubusercontent.com') or
            not re.fullmatch(r'/github-production-release-asset/[0-9]+/[a-zA-Z0-9_-]+', url.path)):
        raise ValueError('Refused redirect outside GitHub release assets')
    return url.netloc, url.path + ('?' + url.query if url.query else '')


def _receive(response, partial, m):
    size = m['size']
    length = response.getheader('Content-Length')
    if length is not None and (length != str(size) or response.getheader('Transfer-Encoding')):
        raise ValueError('Invalid asset length header')
    if response.getheader('Content-Encoding', 'identity').lower() != 'identity':
        raise ValueError('Refused encoded response')
    count = 0
    with partial.open('xb') as stream:
        while chunk := response.read(min(1024 * 1024, size - count + 1)):
            count += len(chunk)
            if count > size:
                raise ValueError('Oversized asset')
            stream.write(chunk)
    if count != size:
        raise ValueError('Incomplete asset')
    _verify_file(partial, m)


def download(manifest, directory) -> Path:
    """Fetch only the pinned public asset into a fresh private subdirectory.

    Use a temporary parent directory and remove it after closing the Reader.
    No proxy, cookie jar, credentials, manifest-supplied URL or cache fallback.
    """
    m = _manifest(manifest)
    host = 'api.github.com'
    target = f"/repos/{REPOSITORY}/releases/assets/{m['asset_id']}"
    headers = {'Accept': 'application/octet-stream', 'User-Agent': 'eu-law-graph-reader/1'}
    Path(directory).mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=directory, prefix='akn4eu-'))
    partial = root / 'download.part'
    try:
        for hop in range(2):
            with closing(http.client.HTTPSConnection(host, timeout=30)) as https:
                https.request('GET', target, headers=headers)
                with https.getresponse() as response:
                    if response.status == 302 and hop == 0:
                        host, target = _release_target(response.getheader('Location'))
                        continue
                    if response.status != 200:
                        raise ValueError(f'Asset request failed: HTTP {response.status}')
                    _receive(response, partial, m)
                    break
        return partial.rename(root / m['name'])
    except BaseException:
        partial.unlink(missing_ok=True)
        root.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('path', type=Path)
    commands = parser.add_subparsers(required=True, dest='operation')
    for method, argument in ((Reader.resolve_unit, 'ref'), (Reader.neighbors, 'ref'),
                             (Reader.explain, 'uid'), (Reader.mapping_history, 'uid'), (Reader.case_law, 'ref'),
                             (Reader.coverage, None), (Reader.changes_since, 'predecessor')):
        command = commands.add_parser(method.__name__, help=method.__doc__)
        command.set_defaults(method=method)
        if argument:
            command.add_argument(argument)
        if method is Reader.neighbors:
            command.add_argument('--status', choices=_STATUSES, default='confirmed')
        if method not in (Reader.resolve_unit, Reader.explain, Reader.mapping_history):
            command.add_argument('--offset', type=int, default=0)
            command.add_argument('--limit', type=int, default=50)
    args = vars(parser.parse_args())
    method = args.pop('method')
    args.pop('operation')
    if args.get('predecessor') == 'null':
        args['predecessor'] = None
    try:
        with Reader(args.pop('path'), args.pop('manifest')) as client:
            result = method(client, **args)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')))
    except (OSError, KeyError, ValueError, relate.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()

