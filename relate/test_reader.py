"""Independent, offline tests. No production data, secrets or GitHub calls."""

import hashlib
import http.client
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import relate


LOGICAL = 'a' * 64
OP = 'b' * 64
ACT = 'test:one@oj:eng/article-1'
UNIT = dict(uid=ACT, ref=ACT, doc='test:one@oj:eng', local='article-1',
            type='article', locator='Article 1', text='  Test α\nβ  ',
            origin='source:unit', celex='TEST1', ecli='')


def insert(db, label, **data):
    fields = ', '.join(f'`{key}`: ${key}' for key in data)
    db.execute(f'CREATE (:Item:{label} {{{fields}}})', data)


def asset_manifest(path):
    return dict(schema='akn4eu/relate@1', engine='1.7.0', repo='bguenther557/eu-law-graph',
                tag='release-1', release_id=11, asset_id=12, name='eu-law-graph.rl',
                size=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                logical_sha256=LOGICAL, predecessor=None, operation_id=OP,
                assets={'eu-law-graph.rl':dict(size=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest()),
                        'qa.json':dict(sha256='c'*64,size=1),'changes.md':dict(sha256='f'*64,size=1)},
                qa_sha256='c' * 64, commit='d' * 40, extra='ignored')


class Fixture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'sample.rl'
        db = relate.connect(str(self.path))
        try:
            insert(db, 'Release', uid='release:1', logical_sha256=LOGICAL, operation_id=OP)
            insert(db, 'LegalUnit', **UNIT)
            self.seed(db)
        finally:
            db.close()
        self.m = asset_manifest(self.path)

    def seed(self, db):
        pass


class ReadTests(Fixture):
    def test_exact_unit_on_read_only_store(self):
        import reader
        before = self.path.stat()
        with patch.object(relate, 'connect', wraps=relate.connect) as opening:
            with reader.Reader(self.path, self.m) as client:
                self.assertEqual(opening.call_args.kwargs['read_only'], True)
                self.assertEqual(opening.call_args.kwargs['create'], 'must_exist')
                with self.assertRaises(relate.OperationalError) as denied:
                    client._db.execute('CREATE (:Item {uid: $uid})', {'uid': 'forbidden'})
                self.assertEqual(denied.exception.kind, 'WriteOnReadOnlyAccessDatabase')
                result = client.resolve_unit(ACT)
                self.assertEqual({k: result[k] for k in UNIT}, UNIT)
                self.assertEqual(result['logical_sha256'], LOGICAL)
                self.assertEqual(json.loads(json.dumps(result)), result)
                with self.assertRaises(KeyError):
                    client.resolve_unit("' OR true RETURN n //")
        client.close()
        with self.assertRaises(RuntimeError):
            client.resolve_unit(ACT)
        self.assertEqual(self.path.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(asset_manifest(self.path), self.m)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_bad_manifest_or_local_file_never_reaches_engine(self):
        import reader
        missing = self.root / 'absent.rl'
        link = self.root / 'link.rl'
        link.symlink_to(self.path)
        corrupt = self.root / 'broken.rl'
        data = self.path.read_bytes()
        corrupt.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        invalid = dict(schema='old', engine='99', repo='other/repo', tag='bad tag',
                       name='../eu-law-graph.rl', asset_id=True, release_id=0,
                       sha256='f' * 64, logical_sha256='wrong', predecessor=LOGICAL,
                       operation_id='', qa_sha256='sha256:' + 'c' * 64, commit='main',
                       size=self.m['size'] + 1)
        with patch.object(relate, 'connect', side_effect=AssertionError('unexpected open')):
            for k, v in invalid.items():
                for m in ({**self.m, k: v}, {a:b for a,b in self.m.items() if a != k}):
                    with self.subTest(field=k, present=k in m), self.assertRaises(ValueError):
                        reader.Reader(self.path, m)
            for path in (link, corrupt, missing, self.root):
                with self.subTest(path=path), self.assertRaises((ValueError, FileNotFoundError)):
                    reader.Reader(path, self.m)
            self.assertFalse(missing.exists())

    def test_graph_is_bound_to_logical_digest_and_operation(self):
        import reader
        for key in ('operation_id', 'logical_sha256', 'predecessor'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                with reader.Reader(self.path, {**self.m, key: 'f' * 64}):
                    self.fail('accepted another release')

    def test_strict_manifest_file(self):
        import reader
        path = self.root / 'manifest.json'
        path.write_text(json.dumps(self.m), encoding='utf-8')
        with reader.Reader(self.path, path) as client:
            self.assertEqual(client.resolve_unit(ACT)['text'], UNIT['text'])
        for extra in ('"size":1,', '"ignored":NaN,'):
            path.write_text('{' + extra + json.dumps(self.m)[1:], encoding='utf-8')
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                reader.Reader(self.path, path)


OTHER = 'test:two@oj:eng/article-2'
CASE = 'test:one@oj:eng/decision'
REASON = '  Historical reason.  α\nLine 2  '


def claim(db, i, src, dst, status, kind='references', *, project=True):
    revision = f'{i:064x}'
    origin = f'source:{i}'
    insert(db, 'Occurrence', uid=origin, artifact='9' * 40, ptr=f'/edges/{i}', status=status,
           why='status reason', links='[]', reasoning=REASON)
    insert(db, 'RelationAssertion', uid=revision, identity=f'id-{i}', status=status, kind=kind,
           src=src, dst=dst, family='formal', effect='none_asserted',
           mode='judicial' if src == CASE else 'analytical', direction='directed',
           confidence='high', scope='inter_document', reasoning=REASON,
           gap='' if status == 'confirmed' else 'missing evidence', origin=origin,
           edge_id='legacy-collision', details='{"qualifier":null}')
    for role, ref in [('SOURCE', src), ('TARGET', dst)]:
        if ref:
            db.execute('MATCH (a:RelationAssertion {uid:$uid}), (u:LegalUnit {uid:$ref}) '
                       f'CREATE (a)-[:{role}]->(u)', dict(uid=revision, ref=ref))
    if status == 'confirmed' and project:
        db.execute('MATCH (s:LegalUnit {uid:$src}), (t:LegalUnit {uid:$dst}) '
                   'CREATE (s)-[:CANONICAL_RELATION {revision:$revision,kind:$kind}]->(t)',
                   dict(src=src, dst=dst, revision=revision, kind=kind))
    return revision


class Navigation(Fixture):
    def seed(self, db):
        insert(db, 'LegalUnit', **{**UNIT, 'doc': 'test:two@oj:eng', 'locator': 'Article 2',
                                    'ref': OTHER, 'uid': OTHER, 'local': 'article-2'})
        self.outbound = claim(db, 3, ACT, OTHER, 'confirmed')
        self.inbound = claim(db, 1, OTHER, ACT, 'confirmed')
        self.loop = claim(db, 2, ACT, ACT, 'confirmed')
        self.hint = claim(db, 4, ACT, OTHER, 'hint')
        self.unresolved = claim(db, 5, ACT, '', 'open')
        claim(db, 6, ACT, OTHER, 'historical')
        claim(db, 7, ACT, OTHER, 'structure', 'part_of')

    def test_paged_both_ways_keeping_revisions_and_self_loop_once(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            first = client.neighbors(ACT, limit=2)
            self.assertEqual((first['total'], first['next_offset'], first['has_more']), (3, 2, True))
            second = client.neighbors(ACT, offset=first['next_offset'], limit=2)
            self.assertEqual((second['total'], second['next_offset'], second['has_more']), (3, None, False))
            together = first['items'] + second['items']
            self.assertEqual(together, client.neighbors(ACT)['items'])
            self.assertEqual([x['uid'] for x in together], [self.inbound, self.loop, self.outbound])
            self.assertEqual([x['perspective'] for x in together], ['inbound', 'self', 'outbound'])
            for row in together:
                self.assertEqual(row['status'], 'confirmed')
                self.assertEqual(row['effect'], 'none_asserted')
                self.assertNotIn('text', row)
            self.assertEqual(together[0]['peer_ref'], OTHER)
            self.assertEqual(together[-1]['peer_locator'], 'Article 2')
            self.assertEqual(client.neighbors(ACT, offset=99)['items'], [])

    def test_provisional_and_unresolved_are_separate(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            for status in ('hint', 'open', 'structure', 'historical'):
                only, = client.neighbors(ACT, status)['items']
                self.assertEqual(only['status'], status)
                self.assertEqual(only['reasoning'], REASON)
                self.assertEqual(only['gap'], 'missing evidence')
            self.assertIsNone(client.neighbors(ACT, 'open')['items'][0]['peer_locator'])
            self.assertEqual(client.neighbors(OTHER, 'open')['total'], 0)
            with self.assertRaises(KeyError):
                client.neighbors('unknown')
            for bad in [dict(status='all'), dict(offset=-1), dict(limit=0), dict(limit=201),
                        dict(limit=True), dict(limit=0.1), dict(offset=2**63), dict(offset=False)]:
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    client.neighbors(ACT, **bad)


class MissingProjection(Fixture):
    def seed(self, db):
        claim(db, 1, ACT, ACT, 'confirmed', project=False)

    def test_unprojected_confirmed_revision_cannot_be_reported(self):
        import reader
        with reader.Reader(self.path, self.m) as client, self.assertRaises(ValueError):
            client.neighbors(ACT)


class Cases(Fixture):
    def seed(self, db):
        insert(db, 'LegalUnit', **{**UNIT, 'uid': CASE, 'ref': CASE, 'type': 'case_law',
                                    'local': 'decision', 'ecli': 'ECLI:EX:TEST:1900:1'})
        self.first = claim(db, 2, CASE, ACT, 'hint', 'interprets')
        self.second = claim(db, 3, CASE, ACT, 'hint', 'references')
        claim(db, 1, CASE, ACT, 'confirmed', 'applies')
        claim(db, 4, ACT, ACT, 'confirmed', 'references')

    def test_judgments_keep_active_predicate_and_filter_by_source(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            for ref in (ACT, CASE):
                results = client.case_law(ref, limit=1)['by_status']
                self.assertEqual(results['hint']['total'], 2)
                self.assertEqual(results['confirmed']['total'], 1)
                self.assertEqual(results['hint']['items'][0]['kind'], 'interprets')
                self.assertEqual(results['hint']['items'][0]['judgment']['ecli'], 'ECLI:EX:TEST:1900:1')
                self.assertEqual(results['confirmed']['items'][0]['kind'], 'applies')
                self.assertEqual(results['open']['total'], 0)
                rest = client.case_law(ref, offset=results['hint']['next_offset'])['by_status']
                self.assertEqual(rest['hint']['items'][0]['uid'], self.second)


class Explanations(Fixture):
    def seed(self, db):
        self.uid = claim(db, 1, ACT, ACT, 'hint')
        other = claim(db, 2, ACT, ACT, 'historical')
        for uid, count in [(self.uid, 53), (other, 2)]:
            for i in reversed(range(count)):
                insert(db, 'EvidenceAnchor', uid=f'anchor:{uid}:{i:03d}', revision=uid,
                       quote=f'  Quote {i}  ', role='source' if i == 0 else 'target', details='{}')
            for i in range(2):
                insert(db, 'Rationale', uid=f'reason:{uid}:{i}', revision=uid,
                       reasoning=REASON + str(i), origin='source:1')
            insert(db, 'ReviewDecision', uid=f'review:{uid}', revision=uid,
                   origin='source:1', details='{"approval":false}')

    def test_exact_revision_and_all_support_including_reviews(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            evidence = client.explain(self.uid)
            self.assertEqual(evidence['assertion']['reasoning'], REASON)
            self.assertEqual(evidence['assertion']['details'], {'qualifier':None})
            self.assertEqual(evidence['occurrence']['ptr'], '/edges/1')
            self.assertEqual(evidence['occurrence']['links'], [])
            self.assertEqual(evidence['occurrence']['why'], 'status reason')
            self.assertEqual([x['quote'] for x in evidence['anchors']], [f'  Quote {i}  ' for i in range(53)])
            self.assertEqual([x['reasoning'] for x in evidence['rationales']], [REASON+'0', REASON+'1'])
            self.assertEqual([x['details'] for x in evidence['reviews']], [{'approval':False}])
            self.assertEqual(json.loads(json.dumps(evidence)), evidence)
            with self.assertRaises(KeyError):
                client.explain('legacy-collision')


class Coverage(Fixture):
    previous = 'e' * 64

    def seed(self, db):
        for i in [3, 1, 2]:
            insert(db, 'LegalExpression', uid=f'exp:{i}', doc=f'test:{i}', celex=f'TEST{i}')
            insert(db, 'Change', uid=f'change:{i}', operation_id=OP, predecessor=self.previous,
                   details=json.dumps({'index': i}))
        insert(db, 'Change', uid='archived', operation_id='f' * 64, predecessor='', details='{}')
        insert(db, 'PairReview', uid='pair:1', origin='source:3', details='{}')
        insert(db, 'Occurrence', uid='source:3', status='review')
        claim(db, 1, ACT, ACT, 'confirmed')
        claim(db, 2, ACT, ACT, 'open')

    def setUp(self):
        super().setUp()
        self.m['predecessor'] = self.previous

    def test_counts_by_occurrence_and_assertion_not_edge_id(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            audit = client.coverage(limit=2)
            self.assertEqual(audit['assertions']['confirmed'], 1)
            self.assertEqual(audit['assertions']['hint'], 0)
            self.assertEqual(audit['assertions']['open'], 1)
            self.assertEqual(audit['occurrences']['review'], 1)
            self.assertEqual(audit['canonical_relations'], 1)
            self.assertEqual(audit['pair_reviews'], 1)
            self.assertEqual(audit['units'], 1)
            self.assertEqual(audit['expressions']['total'], 3)
            last = client.coverage(offset=audit['expressions']['next_offset'])
            self.assertEqual(last['expressions']['items'][0]['doc'], 'test:3')

    def test_only_direct_predecessor_is_claimed_as_known(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            page = client.changes_since(self.previous, limit=2)
            self.assertEqual(page['total'], 3)
            self.assertEqual([x['details']['index'] for x in page['items']], [1, 2])
            last = client.changes_since(self.previous, offset=page['next_offset'])
            self.assertEqual([x['details']['index'] for x in last['items']], [3])
            self.assertEqual(client.changes_since(LOGICAL)['total'], 0)
            for pred in (None, '', 'f' * 64, 'unknown'):
                with self.subTest(pred=pred), self.assertRaises(ValueError):
                    client.changes_since(pred)


def http_response(status=200, data=b'', **headers):
    """Feed offline wire fixtures to the actual HTTP/1.1 response parser."""
    head = f'HTTP/1.1 {status} test\r\n'
    head += ''.join(f'{key}: {value}\r\n' for key, value in headers.items())
    wire = head.encode('ascii') + b'\r\n' + data

    class Socket:
        def makefile(self, mode):
            return io.BytesIO(wire)

    reply = http.client.HTTPResponse(Socket())
    reply.begin()
    return reply


CDN = 'release-assets.githubusercontent.com'
DOWNLOAD_PATH = '/github-production-release-asset/123/abc-123?sig=example%2Fvalue'
LOCATION = 'https://' + CDN + DOWNLOAD_PATH


class Downloads(Fixture):
    def setUp(self):
        super().setUp()
        self.out = self.root / 'downloads'
        self.out.mkdir()
        self.data = self.path.read_bytes()
        self.transport = patch('http.client.HTTPSConnection')
        self.https = self.transport.start()
        self.addCleanup(self.transport.stop)

    def replies(self, *replies):
        self.https.return_value.getresponse.side_effect = replies

    def test_exact_public_asset_one_hop_no_credentials_and_fresh_file(self):
        import reader
        old = self.out / 'eu-law-graph.rl'
        old.write_bytes(b'old partial download')
        self.replies(http_response(302, Location=LOCATION, **{'Set-Cookie':'session=test'}),
                     http_response(data=self.data, **{'Content-Length':len(self.data)}))
        downloaded = reader.download({**self.m, 'url':'https://example.org/'}, self.out)
        self.assertEqual(downloaded.name, self.m['name'])
        self.assertTrue(downloaded.is_relative_to(self.out))
        self.assertEqual(downloaded.read_bytes(), self.data)
        self.assertEqual(old.read_bytes(), b'old partial download')
        self.assertEqual([x.args[0] for x in self.https.call_args_list], ['api.github.com', CDN])
        first, follow = self.https.return_value.request.call_args_list
        self.assertEqual(first.args[:2], ('GET', '/repos/bguenther557/eu-law-graph/releases/assets/12'))
        self.assertEqual(follow.args[:2], ('GET', DOWNLOAD_PATH))
        for call in (first, follow):
            headers = {k.lower():v for k,v in call.kwargs['headers'].items()}
            self.assertEqual(headers['accept'], 'application/octet-stream')
            self.assertFalse(set(headers) & {'cookie','authorization','proxy-authorization','referer'})
        with reader.Reader(downloaded, self.m) as client:
            self.assertEqual(client.resolve_unit(ACT)['uid'], ACT)

    def test_verify_staged_bytes_and_retry_after_failed_rename(self):
        import reader
        real_open = Path.open

        class BadWrite:
            def __init__(self, path):
                self.raw = real_open(path, 'xb')

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.raw.close()

            def write(self, data):
                return self.raw.write(bytes([data[0] ^ 1]) + data[1:])

        def faulty_open(path, mode='r', **kwargs):
            if mode == 'xb':
                return BadWrite(path)
            return real_open(path, mode, **kwargs)

        self.replies(*(http_response(data=self.data) for _ in range(3)))
        with patch.object(Path, 'open', faulty_open), self.assertRaises(ValueError):
            reader.download(self.m, self.out)
        self.assertEqual(list(self.out.iterdir()), [])
        with patch.object(Path, 'rename', side_effect=OSError('offline failure')), self.assertRaises(OSError):
            reader.download(self.m, self.out)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(reader.download(self.m, self.out).read_bytes(), self.data)

    def test_bad_release_metadata_fails_before_network(self):
        import reader
        for key, value in [('name','other.rl'), ('repo','unbound'), ('asset_id',-1),
                           ('size',True), ('engine','new'), ('sha256','incomplete')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                reader.download({**self.m, key:value}, self.out)
        self.https.assert_not_called()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_redirect_must_be_https_one_hop_to_exact_release_cdn(self):
        import reader
        for target in ('http://' + CDN + DOWNLOAD_PATH, '//' + CDN + DOWNLOAD_PATH,
                       'https://other.invalid/', 'https://user@' + CDN + DOWNLOAD_PATH,
                       'https://' + CDN + '.invalid' + DOWNLOAD_PATH,
                       'https://' + CDN + ':8443' + DOWNLOAD_PATH,
                       'https://' + CDN + '/unrelated', LOCATION + '#frag',
                       LOCATION + ' x', LOCATION + '\\x', ''):
            self.https.reset_mock()
            self.replies(http_response(302, Location=target))
            with self.subTest(target=target), self.assertRaises(ValueError):
                reader.download(self.m, self.out)
            self.assertEqual(self.https.call_count, 1)
            self.assertEqual(list(self.out.iterdir()), [])
        self.replies(http_response(302, Location=LOCATION), http_response(302, Location=LOCATION))
        with self.assertRaises(ValueError):
            reader.download(self.m, self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_transport_and_integrity_failures_leave_nothing_publishable(self):
        import reader
        for factory in (
            lambda: http_response(404), lambda: http_response(206, self.data),
            lambda: http_response(data=self.data[:-1]), lambda: http_response(data=self.data + b'x'),
            lambda: http_response(data=b'!' + self.data[1:]),
            lambda: http_response(data=self.data, **{'Content-Length':len(self.data) + 1}),
            lambda: http_response(data=self.data, **{'Content-Encoding':'gzip'}),
            lambda: TimeoutError('offline')):
            self.replies(factory())
            with self.subTest(factory=factory), self.assertRaises((ValueError, TimeoutError)):
                reader.download(self.m, self.out)
            self.assertEqual(list(self.out.iterdir()), [])
        self.replies(http_response(data=self.data))
        self.assertEqual(reader.download(self.m, self.out).read_bytes(), self.data)


class CLI(Fixture):
    def seed(self, db):
        self.uid = claim(db, 3, ACT, '', 'open')
        insert(db, 'Change', uid='change:1', operation_id=OP, predecessor='', details='{}')

    def cli(self, *args, ok=True):
        import reader
        m = self.root / 'manifest.json'
        m.write_text(json.dumps(self.m), encoding='utf-8')
        result = subprocess.run([sys.executable, '-B', reader.__file__, m, self.path, *args],
                                capture_output=True, text=True, timeout=30)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, '')
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_six_cli_operations_and_failed_lookups(self):
        self.assertEqual(self.cli('resolve_unit', ACT)['text'], UNIT['text'])
        page = self.cli('neighbors', ACT, '--status', 'open', '--offset', '0', '--limit', '1')
        self.assertEqual(page['items'][0]['reasoning'], REASON)
        self.assertEqual(self.cli('explain', self.uid)['assertion']['status'], 'open')
        self.assertEqual(self.cli('case_law', ACT)['by_status']['confirmed']['total'], 0)
        self.assertEqual(self.cli('coverage')['units'], 1)
        self.assertEqual(self.cli('changes_since', 'null')['total'], 1)
        self.cli('resolve_unit', 'unknown', ok=False)
        self.cli('neighbors', ACT, '--limit', '0', ok=False)
        self.cli('execute', 'RETURN 1', ok=False)


class PlainChange(Fixture):
    def seed(self, db):
        insert(db, 'Change', uid='change:text', operation_id=OP, predecessor='', details=REASON)

    def test_change_notes_are_not_required_to_be_embedded_json(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            self.assertEqual(client.changes_since(None)['items'][0]['details'], REASON)


class HighDegree(Fixture):
    def seed(self, db):
        db.begin()
        for i in reversed(range(51)):
            claim(db, i, ACT, ACT, 'hint')
        db.commit()

    def test_default_page_has_explicit_continuation(self):
        import reader
        with reader.Reader(self.path, self.m) as client:
            first = client.neighbors(ACT, 'hint')
            self.assertEqual((len(first['items']), first['total'], first['next_offset']), (50, 51, 50))
            last = client.neighbors(ACT, 'hint', offset=first['next_offset'])
            self.assertIsNone(last['next_offset'])
            joined = first['items'] + last['items']
            self.assertEqual([x['uid'] for x in joined], [f'{i:064x}' for i in range(51)])
            self.assertEqual(joined, client.neighbors(ACT, 'hint', limit=200)['items'])

