"""Offline boundary tests; no API credential or live workflow is used."""
import contextlib
import copy
import datetime as dt
import io
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import graph as g
import publish
import reader
import release

# The immutable parent of the first batch, independent of future pointer changes.
BASELINE = {'asset_id': 914524761,
 'assets': {'changes.md': {'sha256': '79b63ca24e3267f9cb854436917ea43a63794a78469b300974c58a133472ea54',
                           'size': 7533},
            'eu-law-graph.rl': {'sha256': '12b2db1cec4dfa1d531270ed8bbd2d534228bb3df3fd32ba961eff7e03ac04cc',
                                'size': 26001408},
            'qa.json': {'sha256': '708f527d7fe88106d7a87bbeeb9e3b7a4d102733ffea366ea0ad140044a04438',
                        'size': 6938}},
 'commit': 'b338c308844ea5b7bc3a99331eb5d7915a01336a',
 'document_key': 'baseline',
 'engine': '1.7.0',
 'logical_sha256': 'a4f5d03d67f5812587ba154970b0996b9a8ce0f0b058195bff51b8bcebb42804',
 'name': 'eu-law-graph.rl',
 'operation_id': '2a3d5dbf930d8d6c6e461adcef851ac6c5f7e29adae84a439b0097d412ac4838',
 'predecessor': None,
 'qa_sha256': '708f527d7fe88106d7a87bbeeb9e3b7a4d102733ffea366ea0ad140044a04438',
 'release_id': 490827620,
 'repo': 'bguenther557/eu-law-graph',
 'request_sha256': 'd1fca0307821aabbb96f5c0d84e194c631350adf5cfd45918bb2f337b9ba845c',
 'reviews': {'logical_sha256': 'a4f5d03d67f5812587ba154970b0996b9a8ce0f0b058195bff51b8bcebb42804',
             'operation_id': '2a3d5dbf930d8d6c6e461adcef851ac6c5f7e29adae84a439b0097d412ac4838',
             'qa1': '8d8bfb1ec125b79cf09a62d41c1aeaf909f9dca23f168371a042f3af1a59e423',
             'qa2': 'd90272fc06cef90b2423e245162deea1479d34d576e1aa904db8b1fde4708a37',
             'request_sha256': 'd1fca0307821aabbb96f5c0d84e194c631350adf5cfd45918bb2f337b9ba845c',
             'status': 'pass'},
 'schema': 'akn4eu/relate@1',
 'sha256': '12b2db1cec4dfa1d531270ed8bbd2d534228bb3df3fd32ba961eff7e03ac04cc',
 'size': 26001408,
 'source_sha256': 'd1fca0307821aabbb96f5c0d84e194c631350adf5cfd45918bb2f337b9ba845c',
 'tag': 'akn-2a3d5dbf930d8d6c6e461adcef851ac6c5f7e29adae84a439b0097d412ac4838-eu-law-graph'}


COMMIT = '4' * 40
DAY = '2026-12-21'
VERSION = '1.1.0'
NOTES = ('# EU Law Graph v1.1.0\n\n## TL;DR\n\nTwo test documents.\n\n'
         'The .rl file and all other repository content are AI-generated.\n')


def encoded(data):
    return (g.enc(data) + '\n').encode()


def request(parent=BASELINE, **overrides):
    # Only the transport projection is used here. Production batch.extend is
    # responsible for validating the complete documents, reviews and delta.
    docs = [dict(document_key='test:' + n, source_sha256=n * 64) for n in ('a', 'b')]
    rid = '8' * 64
    req = dict(schema='akn4eu/batch@1', predecessor=parent['logical_sha256'],
               parent_manifest_sha256=g.sha(encoded(parent)), lane='weekly', run_id=rid,
               changes=[dict(schema='akn4eu/change@1', predecessor=parent['logical_sha256'], **doc)
                        for doc in docs], revisions=[], qa={'aggregate': [{'test': 1}, {'test': 2}]},
               document_key='batch:' + rid, source_sha256=g.digest([d['source_sha256'] for d in docs]),
               date=DAY, version=VERSION, notes=NOTES,
               issues={d['document_key']: i for i,d in enumerate(docs,1)})
    req.update(overrides)
    req['operation_id'] = g.digest(req)
    return req


def details(req):
    docs = [{k: d[k] for k in ('document_key', 'source_sha256')} for d in req['changes']]
    return dict(documents=docs, delta={'version': req['version']}, request_sha256=g.digest(req),
                **{k: req[k] for k in ('version', 'date', 'run_id', 'parent_manifest_sha256',
                                       'document_key', 'source_sha256', 'notes')})


def graph(req, **drift):
    result = g.Graph()
    source = {'metadata': {}, 'canonical_edges': []}
    g.decompose(result, g.source('test.md', source), source, {}, 0)
    g.seal(result, req['operation_id'], req['predecessor'], dict(details(req), **drift))
    return result


def review(req, fp):
    first, second = map(g.digest, req['qa']['aggregate'])
    return dict(operation_id=req['operation_id'], request_sha256=g.digest(req),
                logical_sha256=fp, status='pass', qa1=first, qa2=second)


def stage(root, req, fp, parent=BASELINE):
    (root / 'current.json').write_bytes(encoded(parent))
    for key, value in release.split_request(req).items():
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
    (path.parent / 'review.json').write_bytes(encoded(review(req, fp)))
    notes = root / 'docs/releases' / f"{req['date']}-v{req['version']}.md"
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_bytes(req['notes'].encode())
    return notes


class BatchBuild(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.req = request()
        self.g = graph(self.req)
        self.fp = self.g.fingerprint()
        self.out = self.root / 'delivery'
        self.notes = stage(self.root, self.req, self.fp)

    def build(self, req, fp=None):
        return release.build(self.root, self.out, req['operation_id'], fp or self.fp, COMMIT)

    def test_batch_is_the_only_successor_and_notes_are_verbatim(self):
        def extend(path, req, parent):
            self.assertEqual(req, self.req)
            self.assertEqual(parent, BASELINE)
            self.assertEqual(path, Path('fixture.rl'))
            return self.g
        with patch.dict(sys.modules, batch=SimpleNamespace(extend=extend)), \
             patch.object(reader, 'download', return_value=Path('fixture.rl')), \
             patch.object(reader, 'Reader'):
            candidate = self.build(self.req)
        self.assertEqual(candidate['tag'], 'v' + VERSION)
        self.assertEqual(candidate['operation_id'], self.req['operation_id'])
        for k in ('version', 'date', 'run_id', 'documents', 'parent_manifest_sha256',
                  'document_key', 'source_sha256', 'request_sha256'):
            self.assertEqual(candidate[k], details(self.req)[k])
        self.assertEqual((self.out/'changes.md').read_bytes(), self.notes.read_bytes())
        self.assertEqual(g.open_graph(self.out/'eu-law-graph.rl').fingerprint(), self.fp)
        self.assertEqual(release.transition(BASELINE, candidate), 'advance')


    def test_build_entrypoint_requires_admitted_actions_dispatch(self):
        import subprocess
        result = subprocess.run([sys.executable, '-B', release.__file__, 'build', str(self.root/'unstaged'), str(self.out)],
                                env=dict(OP=self.req['operation_id'], EXPECTED=self.fp, GITHUB_SHA=COMMIT),
                                capture_output=True,text=True,timeout=30)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('not admitted',result.stderr)
        self.assertFalse(self.out.exists())

    def test_fail_before_download_or_delivery(self):
        for change in (dict(schema='akn4eu/change@1'), dict(parent_manifest_sha256='0'*64),
                       dict(predecessor='d'*64), dict(operation_id='f'*64),
                       dict(run_id='x'*64), dict(source_sha256='f'*64),
                       dict(version='01.1.0'), dict(date='2026-02-29')):
            req = dict(request(), **change) if 'operation_id' in change else request(**change)
            stage(self.root, req, self.fp)
            with self.subTest(field=change), patch.object(reader, 'download', side_effect=AssertionError('unexpected download')) as get:
                with self.assertRaises(ValueError):
                    self.build(req)
                get.assert_not_called()
                self.assertFalse(self.out.exists())
        for op in (release.INITIAL, publish.COMPACT_JOB):
            with self.assertRaises(ValueError):
                release.build(self.root, self.out, op, self.fp, COMMIT)

    def test_missing_renamed_changed_or_linked_notes(self):
        other = self.notes.with_name('latest.md')
        self.notes.rename(other)
        for kind in ('wrong path', 'different bytes', 'symlink'):
            if kind == 'different bytes':
                self.notes.write_bytes(other.read_bytes() + b'\n')
            if kind == 'symlink':
                self.notes.unlink()
                self.notes.symlink_to(other)
            with self.subTest(case=kind), patch.object(reader, 'download', side_effect=AssertionError('unexpected download')) as get:
                with self.assertRaisesRegex(ValueError, 'notes'):
                    self.build(self.req)
                get.assert_not_called()

    def test_graph_version_and_notes_must_match_even_with_resealed_graph(self):
        for drift in (dict(version='2.0.0'), dict(notes='replaced'), dict(documents=[]), dict(delta={'version':'2.0.0'})):
            result = graph(self.req, **drift)
            fp = result.fingerprint()
            stage(self.root, self.req, fp)
            with self.subTest(field=drift), patch.object(reader, 'download', return_value=Path('fixture.rl')), \
                 patch.object(reader, 'Reader'), \
                 patch.dict(sys.modules, batch=SimpleNamespace(extend=lambda *args: result)):
                with self.assertRaisesRegex(ValueError, 'batch'):
                    self.build(self.req, fp)
                self.assertFalse(self.out.exists())



    def test_summary_and_disclaimer_are_required_even_if_restaged(self):
        for bad in (NOTES.replace('TL;DR','Summary'), NOTES.replace('AI-generated','official'),
                    NOTES.replace(' and all other repository content','')):
            req = request(notes=bad)
            stage(self.root, req, self.fp)
            with self.subTest(case=bad), self.assertRaisesRegex(ValueError,'notes'):
                publish.reviewed(self.root, req['operation_id'], self.fp)

    def test_aggregate_drift_and_unchanged_logical_parent_do_not_pass(self):
        op = self.req['operation_id']
        receipt = self.root/'requests'/op/'review.json'
        receipt.write_bytes(encoded(dict(review(self.req,self.fp),qa2='b'*64)))
        with self.assertRaisesRegex(ValueError,'review report'):
            publish.reviewed(self.root, op, self.fp)
        receipt.write_bytes(encoded(review(self.req,self.fp)))
        (self.root/'current.json').write_bytes(encoded(BASELINE)+b' ')
        with self.assertRaisesRegex(ValueError,'stale'):
            publish.reviewed(self.root, op, self.fp)


class BatchManifest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        req = request()
        result = graph(req)
        fp = result.fingerprint()
        out = root / 'delivery'
        cls.path = out / 'eu-law-graph.rl'
        fields = details(req)
        del fields['notes'], fields['delta']
        candidate = release.assemble(result, out, req['operation_id'], req['predecessor'],
                                     g.digest(req), COMMIT, fp, batch_fields=fields, notes=NOTES)
        cls.manifest = dict(candidate, release_id=42, asset_id=43, reviews=review(req, fp))

    def test_strict_successor_manifest(self):
        m = self.manifest
        self.assertEqual(reader._manifest(m), m)
        self.assertEqual(reader._manifest(BASELINE), BASELINE)
        for k,v in (('version', '01.1.0'), ('tag', 'v2.0.0'), ('date', '2026-02-29'),
                    ('parent_manifest_sha256', 'not-hash'), ('operation_id','x'),
                    ('run_id', 'a'*64), ('documents', list(reversed(m['documents']))),
                    ('documents', m['documents'] * 2), ('predecessor', None),
                    ('source_sha256','f'*64), ('request_sha256','f'*64),
                    ('reviews',dict(m['reviews'],status='hold')),
                    ('assets',dict(m['assets'], **{'changes.md': {'size': 0, 'sha256':'f'*64}}))):
            for bad in (dict(m, **{k:v}), {key:val for key,val in m.items() if key != k}):
                with self.subTest(field=k, present=k in bad), self.assertRaises(ValueError):
                    reader._manifest(bad)
        with self.assertRaises(ValueError):
            reader._manifest(dict(BASELINE, tag='moved'))

    def test_successor_metadata_bound_to_change_and_changes_asset(self):
        m = self.manifest
        with reader.Reader(self.path, m) as client:
            self.assertEqual(client.changes_since(m['predecessor'])['items'][0]['details']['notes'], NOTES)
        for drift in (dict(version='2.0.0',tag='v2.0.0'), dict(date='2026-12-22'),
                      dict(parent_manifest_sha256='e'*64),
                      dict(assets=dict(m['assets'], **{'changes.md': {'size': 1, 'sha256':g.sha('x')}}))):
            with self.subTest(change=drift), self.assertRaises(ValueError):
                with reader.Reader(self.path, dict(m, **drift)):
                    pass

    def test_stale_after_physical_or_semantic_change(self):
        m = self.manifest
        for stale in (dict(BASELINE, asset_id=1), dict(BASELINE, tag='other-edition')):
            with self.assertRaises(ValueError):
                release.transition(stale, m)
        self.assertEqual(release.transition(m, m), 'replay')
        with self.assertRaises(ValueError):
            release.transition(m, dict(m, version='2.0.0', tag='v2.0.0'))
        for version in ('1.1.0', '1.1.2', '1.0.0', '2.1.0', '3.0.0'):
            with self.subTest(version=version), self.assertRaises(ValueError):
                publish.check_version(m, request(m, version=version, run_id='7'*64))
        for version in ('1.1.1', '1.2.0', '2.0.0'):
            publish.check_version(m, request(m, version=version, run_id='7'*64))



    def test_graph_metadata_rechecked_on_download_before_extending(self):
        parent = dict(self.manifest,version='1.0.9',tag='v1.0.9')
        rid = '9'*64
        req = request(parent,run_id=rid,document_key='batch:'+rid)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stage(root, req, 'e'*64, parent)
            def unexpected(*args):
                self.fail('accepted parent version unrelated to its graph')
            with patch.dict(sys.modules, batch=SimpleNamespace(extend=unexpected)), \
                 patch.object(reader,'download',return_value=self.path), self.assertRaises(ValueError):
                release.build(root,root/'out',req['operation_id'],'e'*64,COMMIT)


class BatchPublication(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(contextlib.chdir(root))
        self.req = request()
        result = graph(self.req)
        fp = result.fingerprint()
        self.notes = stage(root, self.req, fp)
        self.out = root / 'delivery'
        self.candidate = release.assemble(result, self.out, self.req['operation_id'], self.req['predecessor'],
                                          g.digest(self.req), COMMIT, fp,
                                          batch_fields=publish.batch_fields(self.req), notes=NOTES)
        self.env = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=publish.REPO,
                        GITHUB_REPOSITORY_ID='1312709195', GITHUB_ACTOR='bguenther557',
                        GITHUB_TRIGGERING_ACTOR='bguenther557', GITHUB_RUN_ATTEMPT='1',
                        GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_REF='refs/heads/main',
                        GITHUB_SHA=COMMIT, OP=self.req['operation_id'], EXPECTED=fp,
                        PHASE='publish', CHECK_RUN='123', GITHUB_RUN_ID='124',
                        CANDIDATE_SHA256=g.sha((self.out/'candidate.json').read_bytes()))
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.writes = []
        self.state = None
        self.ref = None
        self.check_calls = 0
        self.stale_after_upload = False
        self.body_drift = False
        self.check = dict(id=123, head_sha=COMMIT, head_branch='main', event='workflow_dispatch',
                          actor={'login':'bguenther557'}, triggering_actor={'login':'bguenther557'},
                          path='.github/workflows/akn4eu-release.yml',
                          display_title='EU Law Graph ' + self.env['OP'] + ' · check',
                          status='completed', conclusion='success', run_attempt=1,
                          updated_at=dt.datetime.now(dt.timezone.utc).isoformat())
        self.expiry = dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5)
        self.clock = self.expiry-dt.timedelta(microseconds=1)
        self.pause_after = None
        self.fields = dict(phase='publish',check_run='123', request=g.digest(self.req),
                           candidate=self.env['CANDIDATE_SHA256'],expires=self.expiry.isoformat(),
                           send_policy=publish.WIRE['SEND_POLICY'])
        stamp = publish.WIRE['send_stamp']
        self.enterContext(patch.dict(publish.WIRE,send_stamp=lambda fields,ticket,action: stamp(fields,ticket,action,self.clock)))
        def verify_artifact(env, fields, now, read):
            run = read('/actions/runs/123')
            self.guard['verify_check'](run,env,now)
        self.guard = dict(publish.policy(),require_ticket=lambda _:self.fields,verify_artifact=verify_artifact)
        self.enterContext(patch.object(publish,'policy',return_value=self.guard))
        self.enterContext(patch.object(publish.urllib.request,'build_opener',return_value=self))

    def open(self, request, timeout):
        from urllib.parse import urlparse, parse_qs
        url = urlparse(request.full_url)
        path = url.path.removeprefix('/repos/'+publish.REPO)
        if url.netloc == 'uploads.github.com':
            name, = parse_qs(url.query)['name']
            obj, asset = None, self.out/name
            self.assertEqual(request.data,asset.read_bytes())
        else:
            path += ('?'+url.query) if url.query else ''
            obj, asset = publish.strict_json(request.data) if request.data else None, None
        return io.BytesIO(publish.WIRE['enc'](self.api(path,request.method,obj,asset)))

    def api(self, path, method='GET', obj=None, asset=None):
        if method != 'GET':
            self.writes.append((path, method))
            if len(self.writes)==self.pause_after:
                self.clock=self.expiry
        if path == '/actions/runs/123':
            self.check_calls += 1
            return self.check
        if path == '/commits/main':
            return {'sha':'d'*40 if self.stale_after_upload and self.writes else COMMIT}
        if path == '/releases?per_page=100&page=1':
            return [copy.deepcopy(self.state)] if self.state else []
        if path == '/git/ref/tags/v' + VERSION:
            if self.ref is None:
                raise publish.urllib.error.HTTPError(path,404,'Not Found',{},None)
            return self.ref
        if path == '/releases' and method == 'POST':
            self.assertIsNone(self.state)
            self.state = dict(obj, id=22, assets=[], immutable=False)
        elif path == '/releases/22/assets' and method == 'POST':
            self.assertTrue(self.state['draft'])
            self.state['assets'].append(dict(name=asset.name, id=101+len(self.state['assets']),
                                        state='uploaded', size=asset.stat().st_size,
                                        digest='sha256:'+g.sha(asset.read_bytes())))
        elif path == '/releases/22' and method == 'PATCH':
            self.assertTrue(self.state['draft'])
            self.state.update(obj,immutable=True,published_at=(self.expiry+dt.timedelta(seconds=1)).isoformat())
            self.ref = dict(ref='refs/tags/v'+VERSION, object=dict(type='commit',sha=COMMIT))
            if self.body_drift:
                self.state['body'] = 'mismatched notes'
        elif path != '/releases/22' or method != 'GET':
            self.fail(f'unexpected request: {method} {path}')
        return copy.deepcopy(self.state)

    def publish(self):
        self.output = io.StringIO()
        self.fields['candidate']=os.environ['CANDIDATE_SHA256']
        with patch.dict(os.environ, RELEASE_TOKEN='fixture',TICKET='d'*64), contextlib.redirect_stdout(self.output):
            publish.main()

    def test_isolated_transfer_and_publication(self):
        import subprocess
        result = subprocess.run([sys.executable,'-I','-B',publish.__file__,'--verify-only'],
                                capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertFalse(self.writes)
        self.publish()
        self.assertEqual(self.state['tag_name'],'v'+VERSION)
        self.assertEqual(self.state['body'],NOTES)
        self.assertEqual(self.state['target_commitish'],COMMIT)
        self.assertFalse(self.state['draft'])
        self.assertTrue(self.state['immutable'])
        self.assertEqual([x['name'] for x in self.state['assets']],sorted(publish.ASSETS)+['manifest.json'])
        m = reader._manifest(self.out/'manifest.json')
        self.assertEqual(m['run_id'],self.req['run_id'])
        self.assertEqual(m['asset_id'],next(a['id'] for a in self.state['assets'] if a['name']==m['name']))
        self.assertGreaterEqual(self.check_calls,2)
        self.assertEqual(self.writes.count(('/releases','POST')),1)
        self.assertEqual(self.writes.count(('/releases/22','PATCH')),1)
        self.assertEqual(self.output.getvalue().count(publish.WIRE['SEND_MARKER']),6)
        self.assertIn(self.state['published_at'],self.output.getvalue())
        # A fresh runner cannot claim a mutation performed by another run.
        self.writes.clear()
        (self.out/'manifest.json').unlink()
        with self.assertRaisesRegex(ValueError,'missing mutation send evidence'):
            self.publish()
        self.assertFalse(self.writes)

    def test_expired_queue_has_no_outbound_mutation(self):
        self.clock = self.expiry
        with self.assertRaisesRegex(ValueError,'expired'):
            self.publish()
        self.assertEqual(self.writes,[])

    def test_expiry_between_calls_blocks_next_upload(self):
        self.pause_after = 2
        with self.assertRaisesRegex(ValueError,'expired'):
            self.publish()
        self.assertEqual(self.writes,[('/releases','POST'),('/releases/22/assets','POST')])
        self.assertTrue(self.state['draft'])

    def test_expiry_after_manifest_upload_blocks_final_patch(self):
        self.pause_after = 5
        with self.assertRaisesRegex(ValueError,'expired'):
            self.publish()
        self.assertTrue(self.state['draft'])
        self.assertEqual([x['name'] for x in self.state['assets']],sorted(publish.ASSETS)+['manifest.json'])
        self.assertEqual(self.writes.count(('/releases/22','PATCH')),0)

    def test_wrong_or_stale_check_cannot_create_release(self):
        original = self.check.copy()
        for change in (dict(id=125),dict(head_sha='f'*40),dict(display_title='other operation'),
                       dict(updated_at='2020-01-01T00:00:00Z'),dict(conclusion='failure')):
            self.check = dict(original, **change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError,'check|Check'):
                self.publish()
            self.assertFalse(self.writes)
        self.assertGreaterEqual(self.check_calls,5)

    def test_rehashed_delivery_and_changed_note_rejected_before_publication(self):
        for change in (dict(version='2.0.0',tag='v2.0.0'),dict(parent_manifest_sha256='e'*64),
                       dict(documents=[]),dict(run_id='f'*64)):
            b = encoded(dict(self.candidate,**change))
            (self.out/'candidate.json').write_bytes(b)
            with self.subTest(change=change), patch.dict(os.environ,CANDIDATE_SHA256=g.sha(b)), \
                 self.assertRaises(ValueError):
                self.publish()
        (self.out/'candidate.json').write_bytes(encoded(self.candidate))
        self.notes.write_text('replacement')
        with self.assertRaisesRegex(ValueError,'notes'):
            self.publish()
        self.assertFalse(self.writes)

    def test_existing_unowned_tag_is_never_adopted(self):
        self.ref = dict(ref='refs/tags/v'+VERSION, object=dict(type='commit',sha=COMMIT))
        with self.assertRaisesRegex(ValueError,'tag'):
            self.publish()
        self.assertFalse(self.writes)

    def test_post_upload_drift_stops_before_publish(self):
        self.stale_after_upload = True
        with self.assertRaisesRegex(ValueError,'head drift'):
            self.publish()
        self.assertTrue(self.state['draft'])
        self.assertNotIn(('/releases/22','PATCH'),self.writes)

    def test_wrong_body_is_not_adopted(self):
        self.state = dict(id=22,tag_name='v'+VERSION,target_commitish=COMMIT,
                          name='EU Law Graph · v'+VERSION,body='other notes',
                          draft=True,prerelease=False,assets=[])
        with self.assertRaisesRegex(ValueError,'body|notes'):
            self.publish()
        self.assertFalse(self.writes)

    def test_wrong_body_at_final_readback_fails_closed(self):
        self.body_drift = True
        with self.assertRaisesRegex(ValueError,'body|notes'):
            self.publish()
        self.assertEqual(self.writes.count(('/releases/22','PATCH')),1)

    def test_both_sparse_checkouts_include_notes(self):
        workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/akn4eu-release.yml').read_text()
        self.assertEqual(workflow.count('            docs/releases\n'),2)
        self.assertEqual(workflow.count('      actions: read\n'),2)



    def test_changed_changes_asset_blocked_even_when_candidate_and_hash_are_resealed(self):
        data = NOTES.encode() + b'new text'
        (self.out/'changes.md').write_bytes(data)
        self.candidate['assets']['changes.md'] = dict(size=len(data),sha256=g.sha(data))
        b = encoded(self.candidate)
        (self.out/'candidate.json').write_bytes(b)
        with patch.dict(os.environ,CANDIDATE_SHA256=g.sha(b)), self.assertRaisesRegex(ValueError,'notes'):
            self.publish()
        self.assertFalse(self.writes)

    def test_check_changed_during_upload_blocks_patch(self):
        original = self.api
        def expire(path, *args, **kwargs):
            if path == '/actions/runs/123' and self.writes:
                self.check['run_attempt'] = 2
            return original(path,*args,**kwargs)
        with patch.object(self,'api',side_effect=expire), self.assertRaisesRegex(ValueError,'check'):
            self.publish()
        self.assertTrue(self.state['draft'])
        self.assertNotIn(('/releases/22','PATCH'),self.writes)


class HistoricalReplay(unittest.TestCase):
    def test_isolated_checkout_and_cleanup_are_pinned(self):
        import action_guard
        workflow = (Path(__file__).resolve().parents[1] / action_guard.FLOW).read_text()
        build, rest = workflow.split('  transfer:\n')
        pin = 'actions/checkout@' + action_guard.PINS['checkout'][0]
        self.assertEqual(build.count(pin), 2)
        self.assertEqual(build.count('persist-credentials: false'), 2)
        self.assertIn('ref: ' + g.BASE + '\n', build)
        self.assertIn('path: base/original\n', build)
        self.assertIn('sparse-checkout-cone-mode: false', build)
        self.assertIn('/*.md', build)
        self.assertNotIn('base/original', rest)
        test_step = build.index('python -m unittest discover')
        self.assertIn('2>&1', build[test_step:].splitlines()[0])
        cleanup = build.index('rm -rf -- base/original', test_step)
        self.assertLess(cleanup, build.index('python relate/release.py build'))
        self.assertIn('trap ',build[:test_step])
        with self.assertRaises(ValueError):
            action_guard.verify_workflow(workflow.replace(g.BASE, '0'*40, 1).encode(), dt.date(2026,12,21))
