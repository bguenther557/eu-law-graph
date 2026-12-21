"""Read an immutable EU Law Graph release. Official sources remain authoritative."""

import argparse
from contextlib import closing
import hashlib
import http.client
from importlib.metadata import version
import json
from pathlib import Path
import re
import stat
import tempfile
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


def valid_source(m):
    rid = m.get('release_id')
    if type(rid) is not int:
        return False
    if rid not in _PRE_RENAME:
        name = 'eu-law-graph.rl'
        inv = m.get('assets')
        return (m.get('repo') == REPOSITORY and m.get('name') == name
                and isinstance(inv, dict) and set(inv) == {name, 'qa.json', 'changes.md'}
                and inv[name] == {'size': m.get('size'), 'sha256': m.get('sha256')}
                and isinstance(inv['qa.json'], dict)
                and inv['qa.json'].get('sha256') == m.get('qa_sha256'))
    raw = json.dumps(m, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256((raw + '\n').encode()).hexdigest() == _PRE_RENAME[rid]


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
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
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

    def resolve_unit(self, ref):
        """Resolve one exact expression-qualified reference, including its text."""
        return dict(self._one('LegalUnit', ref), logical_sha256=self._logical)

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

    def _check_projections(self, items):
        expected = sorted((x['uid'], x['kind'], x['src'], x['dst'])
                          for x in items if x['status'] == 'confirmed')
        if not expected:
            return
        edges = self._rows('MATCH (s:LegalUnit)-[p:CANONICAL_RELATION]->(t:LegalUnit) '
                           'WHERE p.revision IN $ids RETURN p.revision AS uid, p.kind AS kind, '
                           's.uid AS src, t.uid AS dst LIMIT $guard',
                           ids=[x[0] for x in expected], guard=len(expected) + 1)
        if sorted((x['uid'], x['kind'], x['src'], x['dst']) for x in edges) != expected:
            raise ValueError('Confirmed assertions do not match canonical projections')

    def neighbors(self, ref, status='confirmed', offset=0, limit=50):
        """Both directions, one status per call, ordered by assertion revision."""
        if status not in _STATUSES:
            raise ValueError('Unknown assertion status')
        self._one('LegalUnit', ref)
        return self._neighbors(ref, status, offset, limit, judicial=False)

    def case_law(self, ref, *, offset=0, limit=50):
        """Judicial source assertions. Page each status independently, never merge hits."""
        self._one('LegalUnit', ref)
        pages = {status: self._neighbors(ref, status, offset, limit, judicial=True)
                 for status in _STATUSES}
        return dict(logical_sha256=self._logical, ref=ref, by_status=pages)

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
        for a in page['items']:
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
        assertion = self._one('RelationAssertion', uid)
        assertion['details'] = _json(assertion['details'])
        self._check_projections([assertion])
        occurrence = self._one('Occurrence', assertion['origin'])
        occurrence['links'] = _json(occurrence['links'])
        return dict(logical_sha256=self._logical, assertion=assertion, occurrence=occurrence,
                    anchors=self._support('EvidenceAnchor', uid),
                    rationales=self._support('Rationale', uid),
                    reviews=self._support('ReviewDecision', uid))

    def _counts(self, label):
        rows = self._rows(f'MATCH (n:{label}) RETURN n.status AS status, count(n) AS total')
        return {r['status']: r['total'] for r in rows}

    def coverage(self, *, offset=0, limit=50):
        """Counts of stored records, not evidence that legal research is exhaustive."""
        expressions = self._page('MATCH (n:LegalExpression)', {}, offset, limit)
        totals = {}
        for name, label in [('units', 'LegalUnit'), ('pair_reviews', 'PairReview'),
                            ('anchors', 'EvidenceAnchor'), ('rationales', 'Rationale'),
                            ('reviews', 'ReviewDecision')]:
            totals[name] = self._rows(f'MATCH (n:{label}) RETURN count(n) AS total')[0]['total']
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
                             (Reader.explain, 'uid'), (Reader.case_law, 'ref'),
                             (Reader.coverage, None), (Reader.changes_since, 'predecessor')):
        command = commands.add_parser(method.__name__, help=method.__doc__)
        command.set_defaults(method=method)
        if argument:
            command.add_argument(argument)
        if method is Reader.neighbors:
            command.add_argument('--status', choices=_STATUSES, default='confirmed')
        if method not in (Reader.resolve_unit, Reader.explain):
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

