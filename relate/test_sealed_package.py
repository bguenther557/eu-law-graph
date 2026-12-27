"""Synthetic native batches only. Nothing here confers permission to release."""
from copy import deepcopy
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

import batch
import graph as g
import publish
import reader
import release
import test_batch
import test_batch_release as fixtures
import test_delta
import test_judgments
import test_revisions as revisions
import test_successor
import sealed_package
import versioning

COMMIT = '2' * 40
DB = 'eu-law-graph.rl'


def raw(obj):
    return g.enc(obj).encode()


def prior(root, graph=None):
    # The predecessor is a small synthetic reader fixture, not a corpus replay.
    if graph is None:
        seed = root / 'seed.rl'
        test_successor.Successor().base(seed)
        graph = g.open_graph(seed)
    graph.nodes.pop('release')
    req = fixtures.request(parent={'logical_sha256': '6' * 64}, version='2.0.0',
                           notes='Synthetic predecessor.\n')
    op = req['operation_id']
    fields = publish.batch_fields(req)
    details = dict(fixtures.details(req), ontology=versioning.baseline_policy())
    graph.put('Change', 'change:' + op, operation_id=op,
              predecessor=req['predecessor'], details=g.enc(details))
    details['ontology'] = versioning.policy(graph, dict(operation_id=op, version=req['version'],
                                                        tag='v' + req['version']))[2]
    del graph.nodes['change:' + op]
    fp = g.seal(graph, op, req['predecessor'], details)
    db = root / 'prior.rl'
    g.save(graph, db)
    assets = {DB: db.read_bytes(), 'qa.json': b'{}', 'changes.md': req['notes'].encode()}
    inv = {k: dict(size=len(v), sha256=g.sha(v)) for k, v in assets.items()}
    manifest = dict(fields, schema=g.SCHEMA, repo=publish.REPO, engine=g.ENGINE, name=DB,
                    tag='v' + req['version'], operation_id=op, predecessor=req['predecessor'],
                    logical_sha256=fp, commit='1' * 40, release_id=11, asset_id=12,
                    assets=inv, qa_sha256=inv['qa.json']['sha256'], reviews=fixtures.review(req, fp),
                    **inv[DB])
    return db, manifest


def package(out, graph, req):
    fp = graph.fingerprint()
    candidate = release.assemble(graph, out, req['operation_id'], req['predecessor'],
                                 g.digest(req), COMMIT, fp, batch_fields=publish.batch_fields(req),
                                 notes=req['notes'])
    files = {f.name: f.read_bytes() for f in out.iterdir()}
    proof = {k: candidate[k] for k in ('commit', 'logical_sha256', 'parent_manifest_sha256',
                                       'request_sha256', 'operation_id')}
    proof.update(order_id=req['run_id'], candidate_sha256=g.sha(files['candidate.json']))
    return {**files, 'request.json': raw(req), 'review.json': raw(fixtures.review(req, fp)),
            'provenance.json': raw(proof)}


def repin(files, key, content):
    files = dict(files, **{key: content})
    p = g.parse(files['candidate.json'])
    p['assets'][key] = dict(size=len(content), sha256=g.sha(content))
    if key == 'qa.json':
        p['qa_sha256'] = g.sha(content)
    if key == DB:
        p.update(p['assets'][key])
    files['candidate.json'] = raw(p) + b'\n'
    files['provenance.json'] = raw(dict(g.parse(files['provenance.json']),
                                        candidate_sha256=g.sha(files['candidate.json'])))
    return files


class Verification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.db, cls.manifest = prior(cls.root)
        cls.parent = raw(cls.manifest) + b'\n'
        cls.req = test_batch.example(cls.manifest['logical_sha256'], cls.manifest)
        cls.order = cls.req['run_id']
        cls.graph = batch.extend(cls.db, cls.req, cls.manifest)
        cls.files = package(cls.root / 'initial', cls.graph, cls.req)

    def check(self, files):
        return sealed_package.verify(files, self.parent, COMMIT, self.order)

    def test_rehashed_qa_must_describe_the_closed_file(self):
        self.assertEqual(self.check(self.files), g.parse(self.files['candidate.json']))
        qa = g.parse(self.files['qa.json'])
        qa['inventory']['labels']['LegalUnit'] += 1
        altered = repin(self.files, 'qa.json', g.payload(qa).encode())
        with self.assertRaisesRegex(ValueError, 'QA inventory'):
            self.check(altered)

    def altered_graph(self, mutate):
        graph = deepcopy(self.graph)
        details = graph.nodes['change:' + self.req['operation_id']][1]
        fields = g.parse(details['details'])
        mutate(graph, fields)
        details['details'] = g.enc(fields)
        graph.nodes['release'][1]['logical_sha256'] = graph.fingerprint()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        return package(folder / 'replacement', graph, self.req)

    def test_no_extra_fields_or_drift_in_change_receipts(self):
        for mutate in (lambda _, f: f.update(unreviewed='field'),
                       lambda _, f: f['members'][0].update(pairs=0)):
            changed = self.altered_graph(mutate)
            with self.assertRaisesRegex(ValueError, 'change fields|member binding'):
                self.check(changed)

    def test_manifestation_and_legal_effect_are_bound(self):
        def manifestation(graph, fields):
            origin = 'o:' + fields['members'][0]['artifact'] + ':/instrument/metadata/source_attributions/records/0'
            graph.nodes['meta:' + origin][1]['sha256'] = '7' * 64

        def projection(graph, fields):
            origin = 'o:' + fields['members'][0]['artifact'] + ':/instrument/canonical_edges/0'
            uid = graph.nodes[origin][1]['revision']
            graph.nodes[uid][1]['effect'] = 'binding'
            for _, kind, _, edge in graph.edges:
                if kind == 'CANONICAL_RELATION' and edge['revision'] == uid:
                    edge['effect'] = 'binding'

        for mutate in (manifestation, projection):
            changed = self.altered_graph(mutate)
            with self.subTest(case=mutate.__name__), self.assertRaisesRegex(ValueError, 'member source|member edge'):
                self.check(changed)

    def test_new_cross_edges_in_both_directions(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        item = test_delta.review(dict(test_delta.mixed(), predecessor=self.req['predecessor']))
        req = test_batch.seal(dict(self.req, changes=[item], issues={item['document_key']: 1},
                                   version='2.1.0', source_sha256=g.digest([item['source_sha256']]),
                                   notes='# v2.1.0\n\n## TL;DR\n\nTwo links #1.\n\n' + batch.DISCLAIMER + '\n'))
        files = sealed_package.produce(self.db, self.parent, req, COMMIT, self.order, root / 'out')
        self.assertEqual(self.check(files)['documents'], batch.documents(req))

    def test_graph_order_not_just_release_metadata(self):
        changed = self.altered_graph(lambda _, fields: fields['issues'].update(extra=101))
        with self.assertRaisesRegex(ValueError, 'order readback'):
            self.check(changed)

    def test_new_unit_must_match_recovered_source(self):
        ref = self.req['changes'][0]['instrument']['nodes'][0]['canonical_ref']
        changed = self.altered_graph(lambda graph, _: graph.nodes[ref][1].update(locator='Page 333'))
        with self.assertRaisesRegex(ValueError, 'member unit'):
            self.check(changed)

    def test_inherited_text_binding_is_not_a_claimed_digest(self):
        changed = self.altered_graph(lambda graph, _: graph.nodes[test_delta.OLD_REF][1].update(locator='Page 111'))
        with self.assertRaisesRegex(ValueError, 'predecessor fingerprint'):
            self.check(changed)

    def test_version_delta_recomputed(self):
        changed = self.altered_graph(lambda _, fields: fields['delta'].update(nodes_before=0))
        with self.assertRaisesRegex(ValueError, 'version delta'):
            self.check(changed)

    def test_transfer_does_not_build_or_download(self):
        with patch.dict(os.environ, {'AKN_RELATE_CLI': ''}), \
                patch.object(g, 'save', side_effect=AssertionError), \
                patch.object(batch, 'extend', side_effect=AssertionError), \
                patch.object(batch, 'fold', side_effect=AssertionError), \
                patch.object(reader, 'download', side_effect=AssertionError), \
                patch.object(release, 'assemble', side_effect=AssertionError), \
                patch.object(release, 'check_delivery', wraps=release.check_delivery) as inspect:
            self.assertEqual(self.check(self.files), g.parse(self.files['candidate.json']))
            inspect.assert_called_once()

    def test_build_once_from_local_parent_then_verify_same_bytes(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        out = root / 'out'
        snapshot = raw(self.req)
        with patch.object(reader, 'download', side_effect=AssertionError('unexpected download')), \
                patch.object(g, 'save', wraps=g.save) as save, \
                patch.object(batch, 'extend', wraps=batch.extend) as extend, \
                patch.object(release, 'assemble', wraps=release.assemble) as assemble:
            files = sealed_package.produce(self.db, self.parent, self.req, COMMIT, self.order, out)
            with self.assertRaises((ValueError, FileExistsError)):
                sealed_package.produce(self.db, self.parent, self.req, COMMIT, self.order, out)
            p = self.check(files)
            self.assertEqual(p['logical_sha256'], self.graph.fingerprint())
            self.assertEqual(p['sha256'], g.sha(files[DB]))
            self.assertEqual(files['request.json'], snapshot)
            self.assertEqual(raw(self.req), snapshot)
            self.assertEqual(g.sha(self.db.read_bytes()), self.manifest['sha256'])
            self.assertEqual({f.name: f.read_bytes() for f in out.iterdir()},
                             {name: files[name] for name in (*publish.ASSETS, 'candidate.json')})
            self.assertEqual(out.stat().st_mode & 0o777, 0o700)
            self.assertTrue(all(f.stat().st_mode & 0o777 == 0o600 for f in out.iterdir()))
            save.assert_called_once()
            extend.assert_called_once()
            assemble.assert_called_once()

    def test_exact_package_and_legacy_bytes(self):
        files = self.files
        for key in files:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check(dict(files, **{key: files[key] + b'\n'}))
        for changed in (dict(files, extra=b'x'), dict(files, **{DB: bytearray(files[DB])}),
                        {k: v for k, v in files.items() if k != 'review.json'},
                        repin(files, 'changes.md', b'Other notes.\n'),
                        dict(files, **{'review.json': raw(dict(g.parse(files['review.json']), qa2='0' * 64))}),
                        dict(files, **{'request.json': b'{"qa":null,' + files['request.json'][1:]}),
                        dict(files, **{'provenance.json': raw(dict(g.parse(files['provenance.json']), extra=1))})):
            with self.assertRaises(ValueError):
                self.check(changed)
        for parent, commit, order in ((self.parent[:-1], COMMIT, self.order),
                                      (self.parent, COMMIT, '5' * 64),
                                      (self.parent, '3' * 40, self.order),
                                      (self.parent, 'a' * 39, self.order),
                                      (raw(dict(self.manifest, asset_id=99)) + b'\n', COMMIT, self.order)):
            with self.assertRaises(ValueError):
                sealed_package.verify(files, parent, commit, order)

    def test_protected_literal_outside_graph_and_in_graph(self):
        for value in (COMMIT, 'naïve readers'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'unsafe delivery'):
                sealed_package.verify(self.files, self.parent, COMMIT, self.order, protected=(value,))

    def test_empty_metadata_rejected_as_invalid_package(self):
        for k, data in (('review.json', b'{}'), ('request.json', b'{}'), ('candidate.json', b'{}\n')):
            with self.subTest(name=k), self.assertRaises(ValueError):
                self.check(dict(self.files, **{k: data}))

    def test_complete_replacement_database_with_fresh_asset_hash(self):
        replacement = repin(self.files, DB, self.db.read_bytes())
        with self.assertRaisesRegex(ValueError, 'delivery graph drift'):
            self.check(replacement)

    def test_wrong_shape_cannot_escape_validation(self):
        candidate = g.parse(self.files['candidate.json'])
        candidate.pop('commit')
        incomplete = raw(candidate) + b'\n'
        with self.assertRaises(ValueError):
            self.check(dict(self.files, **{'candidate.json': incomplete}))

    def test_storage_and_readback_are_required(self):
        with patch.object(release, 'check_storage', side_effect=ValueError('bad catalog')):
            with self.assertRaisesRegex(ValueError, 'bad catalog'):
                self.check(self.files)
        with patch.object(release, 'check_delivery', return_value=dict(g.parse(self.files['candidate.json']),
                                                                      size=0)):
            with self.assertRaisesRegex(ValueError, 'delivery receipt'):
                self.check(self.files)

    def test_bad_request_or_wrong_parent_never_assembles(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        out = root / 'result'
        changed = deepcopy(self.req)
        changed['qa']['aggregate'][1]['reviewer'] = changed['qa']['aggregate'][0]['reviewer']
        changed['operation_id'] = test_delta.digest(changed, 'operation_id')
        duplicate = test_batch.seal(dict(self.req, issues=dict.fromkeys(self.req['issues'], 1)))
        wrong_version = test_batch.seal(dict(self.req, version='2.0.1',
                                              notes=self.req['notes'].replace('3.0.0', '2.0.1')))
        denied = deepcopy(self.req)
        denied['changes'][0]['publication']['public'] = False
        test_delta.review(denied['changes'][0])
        test_batch.seal(denied)
        wrong_db = root / 'other.rl'
        wrong_db.write_bytes(self.files[DB])
        link = root / 'alias.rl'
        link.symlink_to(self.db)
        with patch.object(release, 'assemble', side_effect=AssertionError):
            for path, req in ((self.db, duplicate), (self.db, wrong_version), (self.db, changed),
                              (self.db, denied), (wrong_db, self.req), (link, self.req)):
                with self.assertRaises(ValueError):
                    sealed_package.produce(path, self.parent, req, COMMIT, self.order, out)
                self.assertFalse(out.exists())


class RevisionOrder(unittest.TestCase):
    def test_patch_then_next_order_preserves_prior_material(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db, manifest = prior(root, revisions.fixture())
        for i, make in enumerate((revisions.repair, test_judgments.proposal)):
            order = g.digest(['order', i])
            parent = raw(manifest) + b'\n'
            member = make(g.open_graph(db))
            version = ('2.0.1', '2.1.0')[i]
            req = test_batch.example(manifest['logical_sha256'], manifest)
            req = test_batch.seal(dict(req, changes=[], revisions=[member], source_sha256=g.digest([]),
                                       run_id=order, document_key='batch:' + order, version=version,
                                       issues={member['issue_key']: 1},
                                       notes='# v' + version + '\n\n## TL;DR\n\nReview #1.\n\n' + batch.DISCLAIMER + '\n'))
            out = root / str(i)
            files = sealed_package.produce(db, parent, req, COMMIT, order, out)
            result = sealed_package.verify(files, parent, COMMIT, order)
            self.assertEqual(result['version'], version)
            self.assertEqual(result['parent_manifest_sha256'], g.sha(parent))
            db = out / DB
            manifest = dict(result, release_id=22 + i, asset_id=32 + i, reviews=g.parse(files['review.json']))

    def test_revision_and_judgment_without_new_members(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db, manifest = prior(root, revisions.fixture())
        graph = g.open_graph(db)
        rows = [test_judgments.proposal(graph), revisions.repair(graph)]
        req = test_batch.example(manifest['logical_sha256'], manifest)
        req = test_batch.seal(dict(req, changes=[], revisions=rows, source_sha256=g.digest([]),
                                   version='2.1.0', issues={r['issue_key']: i for i, r in enumerate(rows, 1)},
                                   notes='# v2.1.0\n\n## TL;DR\n\nCorrection #2; decision #1.\n\n'
                                         + batch.DISCLAIMER + '\n'))
        parent = raw(manifest) + b'\n'
        files = sealed_package.produce(db, parent, req, COMMIT, req['run_id'], root / 'out')
        result = sealed_package.verify(files, parent, COMMIT, req['run_id'])
        self.assertEqual(result['version'], req['version'])
        self.assertEqual(result['documents'], [])
        self.assertEqual(g.reviewed_rows(g.open_graph(root / 'out' / DB))[req['operation_id']], rows)



