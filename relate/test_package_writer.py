"""Synthetic in-memory release service. No transport, credentials or real graph."""
import base64
from copy import deepcopy
import hashlib
import json
import unittest
from unittest.mock import patch

from package_writer import run

REPO = 'bguenther557/eu-law-graph'
DB = 'eu-law-graph.rl'
MANIFEST = 'manifest.json'
PAGE = '/releases?per_page=100&page='
B, P, C = ('a' * 40, 'b' * 40, 'c' * 40)
OLD = dict(tag='v12.3.4', version='12.3.4', repo=REPO, commit='f' * 40, name=DB,
           logical_sha256='0' * 64, release_id=201, asset_id=501)


def enc(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pointer(raw):
    return dict(name='current.json', path='current.json', type='file', encoding='base64',
                content=base64.encodebytes(raw).decode(), size=len(raw),
                sha=hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest())


def package(parent, version, build, head, *, predecessor=None):
    """Only the public transport bindings matter here, not graph semantics."""
    order = sha(('order ' + version).encode())
    old = json.loads(parent)
    notes = 'Example release · v' + version + '\n'
    request = dict(run_id=order, version=version, predecessor=predecessor or old['logical_sha256'],
                   parent_manifest_sha256=sha(parent), notes=notes)
    reports = [dict(reviewer=name, outcome='pass') for name in ('qa-alice', 'qa-bob')]
    request['qa'] = dict(aggregate=reports)
    op = request['operation_id'] = sha(enc(request))
    logical = sha(('content ' + version).encode())
    binding = dict(operation_id=op, logical_sha256=logical, request_sha256=sha(enc(request)))
    review = dict(binding, status='pass', qa1=sha(enc(reports[0])), qa2=sha(enc(reports[1])))
    files = {DB: b'synthetic graph\x00' + version.encode(), 'changes.md': notes.encode(),
             'qa.json': enc(binding) + b'\n'}
    assets = {k: dict(size=len(v), sha256=sha(v)) for k, v in files.items()}
    candidate = dict(binding, schema='akn4eu/relate@1', repo=REPO, run_id=order, version=version,
                     tag='v' + version, commit=build, name=DB, predecessor=predecessor or old['logical_sha256'],
                     parent_manifest_sha256=sha(parent), assets=assets, **assets[DB],
                     qa_sha256=assets['qa.json']['sha256'])
    raw = enc(candidate) + b'\n'
    proof = dict(binding, order_id=order, commit=build, candidate_sha256=sha(raw),
                 parent_manifest_sha256=sha(parent))
    files.update({'candidate.json': raw, 'request.json': enc(request), 'review.json': enc(review),
                  'provenance.json': enc(proof)})
    ticket = dict(schema='elg/package-dispatch@2', repo=REPO, repo_id=1312709195, order=order,
                  operation=op, version=version, phase='draft', number=73, build=build, publisher=head,
                  head=head, stage='d' * 40, index='4' * 64, parent=sha(parent), candidate=sha(raw),
                  graph=sha(files[DB]), qa='5' * 64, release_id=0, asset_id=0)
    return ticket, files


class Service:
    def __init__(self):
        self.history = [dict(id=i, tag_name='akn-legacy-' + str(i), draft=False, immutable=True)
                        for i in range(1, 201)]
        self.history.append(dict(id=OLD['release_id'], tag_name=OLD['tag'], draft=False, immutable=True))
        self.stage_base = P
        self.head = dict(sha=P)
        self.old = enc(OLD) + b'\n'
        self.pointers = {P: pointer(self.old)}
        self.release = None
        self.refs, self.blobs = {}, {}
        self.events, self.writes, self.downloads = [], [], []
        self.ticket, self.files = package(self.old, '12.4.0', B, P)

    def run(self, **updates):
        t = self.ticket | updates
        return run(self, t, self.files)

    def stage_commits(self):
        return [dict(sha=self.ticket['stage'], parents=[dict(sha=self.stage_base)],
                     author=dict(login='bguenther557', id=225951116),
                     commit=dict(message='Stage '+self.ticket['order']+' part 1'))]

    def get(self, path):
        self.events.append(path)
        if path == '/commits?sha='+self.ticket['stage']+'&per_page=100':
            return self.stage_commits()
        if path.startswith(PAGE):
            start = (int(path[len(PAGE):]) - 1) * 100
            rows = self.history + ([self.release] if self.release else [])
            return deepcopy(rows[start:start + 100])
        if path.startswith('/git/ref/tags/') or path.startswith('/git/tags/'):
            return deepcopy(self.refs.get(path))
        if path == '/commits/main':
            return deepcopy(self.head)
        if path.startswith('/contents/current.json?ref='):
            oid = path.split('=')[1]
            if oid == B and oid not in self.pointers:
                return pointer(self.old)
            return deepcopy(self.pointers.get(oid))
        if self.release and path == '/releases/' + str(self.release['id']):
            return deepcopy(self.release)
        raise AssertionError('unexpected path: ' + path)

    def check(self):
        self.events.append('check')

    def record(self, action, path, value):
        if not self.events or self.events[-1] != 'check':
            raise AssertionError('unguarded mutation')
        self.events.append(action)
        self.writes.append((action, path, value))

    def change(self, action, path, value):
        self.record(action, path, value)
        if action == 'draft':
            self.release = dict(value, id=max(r['id'] for r in self.history) + 1, immutable=False, assets=[])
            return deepcopy(self.release)
        if action.startswith('asset:'):
            aid = 502 + len(self.blobs)
            self.blobs[aid] = value
            row = dict(id=aid, name=action[6:], size=len(value), digest='sha256:' + sha(value), state='uploaded')
            self.release['assets'].insert(0, row)
            return deepcopy(row)
        if action == 'publish':
            self.release.update(value, immutable=True)
            tag = self.release['tag_name']
            self.refs['/git/ref/tags/' + tag] = dict(ref='refs/tags/' + tag, object=dict(
                type='commit', sha=self.release['target_commitish']))
            return deepcopy(self.release)
        raise AssertionError(action)

    def draft(self):
        result = self.run()
        self.ticket.update(phase='finish', number=self.ticket['number'] + 1,
                           release_id=result['release_id'], asset_id=result['graph_id'])
        self.writes.clear()
        self.events.clear()
        self.downloads.clear()

    def manifest(self):
        return enc(dict(json.loads(self.files['candidate.json']), asset_id=self.ticket['asset_id'],
                        release_id=self.ticket['release_id'], reviews=json.loads(self.files['review.json']))) + b'\n'

    def publish(self):
        self.draft()
        self.run()
        self.ticket.update(phase='audit', number=self.ticket['number'] + 1)
        self.writes.clear()
        self.events.clear()
        self.downloads.clear()

    def activate(self, expected, raw):
        self.record('activate', expected, raw)
        if expected != self.head['sha']:
            raise ValueError('head mismatch')
        commit = C if expected == P else 'e' * 40
        self.pointers[commit] = pointer(raw)
        self.head = dict(sha=commit, parents=[dict(sha=expected)], files=[dict(
            filename='current.json', status='modified', sha=self.pointers[commit]['sha'])])
        return commit

    def download(self, aid):
        self.events.append(aid)
        self.downloads.append(aid)
        return self.blobs[aid]


class Transitions(unittest.TestCase):
    def test_historical_pointer_tag_is_not_derived_but_visible_graph_id_must_match(self):
        asset = dict(id=OLD['asset_id'], state='uploaded', name=DB, size=5, digest='sha256:' + sha(b'prior'))
        for rows in ([asset], [dict(asset, id=900)], [asset, asset], [], [dict(asset, state='starter')],
                     [dict(asset, size=5.0)], [dict(asset, digest='sha256:' + sha(b'wrong'))]):
            with self.subTest(rows=rows):
                api = Service()
                prior = dict(OLD, tag='akn-original-edition', size=5, sha256=sha(b'prior'))
                del prior['version']
                raw = enc(prior) + b'\n'
                api.history[-1].update(tag_name=prior['tag'], assets=rows)
                api.old = raw
                api.pointers[P] = pointer(raw)
                api.ticket, api.files = package(raw, '12.4.0', B, P)
                if len(rows) == 1 and rows[0] is asset:
                    self.assertEqual(api.run()['release_id'], 202)
                else:
                    self.reject(api)

    def test_veto_and_response_loss_at_every_send_never_repeat_a_write(self):
        class Interrupted(Service):
            mode = None

            def check(self):
                super().check()
                if len(self.writes) == index:
                    if self.mode == 'veto':
                        raise RuntimeError('veto')
                    if self.mode == 'denied':
                        return False

            def reply(self, result):
                if self.mode == 'lost' and len(self.writes) == index + 1:
                    raise RuntimeError('lost response')
                return result

            def change(self, action, path, value):
                return self.reply(super().change(action, path, value))

            def activate(self, expected, raw):
                return self.reply(super().activate(expected, raw))

        for phase, actions in [('draft', ['draft', 'asset:' + DB]),
                               ('finish', ['asset:qa.json', 'asset:changes.md', 'asset:manifest.json', 'publish']),
                               ('activate', ['activate'])]:
            for index in range(len(actions)):
                for mode in ('denied', 'veto', 'lost'):
                    with self.subTest(phase=phase, index=index, mode=mode):
                        api = Interrupted()
                        if phase == 'finish': api.draft()
                        if phase == 'activate': api.publish()
                        api.mode = mode
                        with self.assertRaises(ValueError if mode == 'denied' else RuntimeError):
                            api.run(phase=phase)
                        self.assertEqual([w[0] for w in api.writes], actions[:index + int(mode == 'lost')])
                        if phase != 'activate' or mode != 'lost':
                            self.assertEqual(api.head, dict(sha=P))

    def test_activation_and_reader_require_an_exact_direct_child(self):
        class Broken(Service):
            def activate(self, expected, raw):
                commit = super().activate(expected, raw)
                delta = self.head['files']
                if fault == 'parent': self.head['parents'][0]['sha'] = B
                if fault == 'merge': self.head['parents'].append(dict(sha=B))
                if fault == 'extra': delta.append(dict(filename='other'))
                if fault == 'status': delta[0]['status'] = 'added'
                if fault == 'rename': delta[0]['previous_filename'] = 'other'
                if fault == 'blob': delta[0]['sha'] = P
                if fault == 'bytes':
                    self.pointers[commit] = pointer(self.old)
                    delta[0]['sha'] = self.pointers[commit]['sha']
                if fault == 'head': self.head['sha'] = B
                return commit

        for fault in ('parent', 'merge', 'extra', 'status', 'rename', 'blob', 'bytes', 'head'):
            with self.subTest(fault=fault):
                api = Broken()
                api.publish()
                with self.assertRaises(ValueError):
                    api.run(phase='activate')
                self.assertEqual(api.writes, [('activate', P, api.manifest())])
                api.writes.clear()
                self.reject(api, phase='reader', publisher=C, head=C)

    def test_bad_reply_or_bad_readback_cannot_authorize_another_send(self):
        class Drift(Service):
            armed = False

            def change(self, action, path, value):
                reply = super().change(action, path, value)
                if self.armed and action == interrupted:
                    row = reply if side == 'reply' else self.release
                    if action == 'draft':
                        row['target_commitish'] = P
                    elif action == 'publish':
                        row['immutable'] = False
                    else:
                        (row if side == 'reply' else row['assets'][0])['id'] = 999
                return reply

        for interrupted in ('draft', 'asset:' + DB, 'asset:qa.json', 'asset:changes.md', 'asset:manifest.json', 'publish'):
            for side in ('reply', 'readback'):
                with self.subTest(interrupted=interrupted, side=side):
                    api = Drift()
                    if interrupted not in ('draft', 'asset:' + DB):
                        api.draft()
                    api.armed = True
                    with self.assertRaises(ValueError):
                        api.run()
                    self.assertEqual(api.writes[-1][0], interrupted)

    def test_asset_metadata_and_bytes_are_mandatory_even_for_identical_content(self):
        for fault in ('duplicate-name', 'duplicate-id', 'missing', 'size', 'digest', 'state', 'extra',
                      'reused-old-id', 'graph-id', 'boolean-id'):
            with self.subTest(fault=fault):
                api = Service()
                api.publish()
                assets = api.release['assets']
                row = assets[0]
                if fault == 'duplicate-name': row['name'] = DB
                if fault == 'duplicate-id': row['id'] = assets[-1]['id']
                if fault == 'missing': assets.pop(0)
                if fault == 'size': row['size'] = float(row['size'])
                if fault == 'digest': row['digest'] = 'sha256:' + '0' * 64
                if fault == 'state': row['state'] = 'starter'
                if fault == 'extra': assets.append(dict(row, name='candidate.json', id=999))
                if fault == 'reused-old-id':
                    row['id'] = OLD['asset_id']
                    api.blobs[OLD['asset_id']] = api.manifest()
                if fault == 'graph-id': assets[-1]['id'] = 999
                if fault == 'boolean-id': row['id'] = True
                self.reject(api, phase='activate')
        for aid in range(502, 506):
            with self.subTest(aid=aid):
                api = Service()
                api.publish()
                api.blobs[aid] += b'x'
                self.reject(api, phase='activate')

    def test_download_and_list_races_reject_same_bytes_under_a_new_id(self):
        class Swap(Service):
            enabled = False

            def swap(self):
                row = self.release['assets'][0]
                self.blobs[999] = self.blobs[row['id']]
                row['id'] = 999

            def download(self, aid):
                data = super().download(aid)
                if self.enabled and moment == 'download':
                    self.swap()
                return data

            def get(self, path):
                row = super().get(path)
                if self.enabled and self.downloads and moment == path:
                    self.swap()
                return row

        for moment in ('download', PAGE + '3'):
            for phase in ('draft', 'finish', 'activate'):
                with self.subTest(moment=moment, phase=phase):
                    api = Swap()
                    if phase == 'finish': api.draft()
                    if phase == 'activate': api.publish()
                    api.enabled = True
                    with self.assertRaises(ValueError):
                        api.run(phase=phase)
                    self.assertEqual([w[0] for w in api.writes], ['draft', 'asset:' + DB] if phase == 'draft' else [])

    def test_incomplete_or_extended_draft_is_not_a_new_finish_permit(self):
        for fault in ('starter', 'extended', 'wrong-id', 'empty', 'tag', 'foreign'):
            with self.subTest(fault=fault):
                api = Service()
                api.draft()
                if fault == 'starter': api.release['assets'][0]['state'] = 'starter'
                if fault == 'wrong-id': api.release['assets'][0]['id'] = 600
                if fault == 'empty': api.release['assets'].clear()
                if fault == 'tag': api.refs['/git/ref/tags/v12.4.0'] = {}
                if fault == 'foreign': api.history.append(dict(id=800, draft=True, tag_name='other'))
                if fault == 'extended':
                    raw = api.files['qa.json']
                    api.release['assets'].append(dict(id=503, name='qa.json', state='uploaded',
                                                      size=len(raw), digest='sha256:' + sha(raw)))
                    api.blobs[503] = raw
                self.reject(api)

    @patch('time.sleep')
    def test_publish_list_can_lag_but_must_converge_without_another_publish(self, sleep):
        class Lag(Service):
            once = True

            def get(self, path):
                rows = super().get(path)
                if path == PAGE + '3' and self.release and not self.release['draft'] and self.once:
                    rows[-1].update(draft=True, immutable=False)
                    self.once = False
                return rows

        api = Lag()
        api.draft()
        api.run()
        self.assertEqual([w[0] for w in api.writes].count('publish'), 1)
        self.assertFalse(api.once)
        self.assertEqual(sleep.call_count, 1)

    def test_list_and_detail_must_not_disagree_on_asset_ids_or_target(self):
        class Conflict(Service):
            def get(self, path):
                rows = super().get(path)
                if path == PAGE + '3' and self.ticket['phase'] == 'finish':
                    if field == 'asset':
                        rows[-1]['assets'][0]['id'] += 500
                    else:
                        rows[-1][field] = value
                return rows

        for field, value in [('asset', None), ('target_commitish', P), ('body', 'different'), ('immutable', True)]:
            with self.subTest(field=field):
                api = Conflict()
                api.draft()
                self.reject(api)

    def test_exact_annotated_tag_and_commit_required_before_activation(self):
        tag, oid = 'v12.4.0', '8' * 40
        ref, path = '/git/ref/tags/' + tag, '/git/tags/' + oid
        for change in (None, dict(tag='wrong'), dict(sha=B), dict(object=dict(type='tree', sha=B)),
                       dict(object=dict(type='commit', sha=P)), dict(object=dict(type='tag', sha=oid))):
            with self.subTest(change=change):
                api = Service()
                api.publish()
                api.refs[ref]['object'] = dict(type='tag', sha=oid)
                api.refs[path] = dict(tag=tag, sha=oid, object=dict(type='commit', sha=B))
                if change:
                    api.refs[path].update(change)
                    self.reject(api, phase='activate')
                else:
                    self.assertEqual(api.run(phase='activate')['commit'], C)
                    self.assertGreaterEqual(api.events.count(path), 2)

    def test_tag_changes_during_public_download_block_activation(self):
        class Drift(Service):
            def download(self, aid):
                if not self.release['draft']:
                    self.refs['/git/ref/tags/v12.4.0']['object']['sha'] = P
                return super().download(aid)

        api = Drift()
        api.publish()
        self.reject(api, phase='activate')

    @patch('time.sleep')
    def test_list_lag_repeats_only_reads_and_only_for_a_known_release(self, sleep):
        class Lag(Service):
            lag = 2

            def get(self, path):
                rows = super().get(path)
                if path == PAGE + '3' and self.release and self.lag:
                    self.lag -= 1
                    rows.pop()
                return rows

        api = Lag()
        api.run()
        self.assertEqual(api.lag, 0)
        self.assertEqual([w[0] for w in api.writes], ['draft', 'asset:' + DB])
        self.assertEqual(sleep.call_count, 2)
        api = Lag()
        api.lag = 100
        with self.assertRaises(TimeoutError):
            api.run()
        self.assertEqual([w[0] for w in api.writes], ['draft'])
        self.assertGreater(api.lag, 90)

    def test_conflicting_last_page_or_tag_stops_before_a_send(self):
        rows = [dict(id=203, tag_name='elsewhere', draft=True), dict(id=204, tag_name='v12.4.0', draft=False),
                dict(id=205, tag_name='akn-legacy-1', draft=False), dict(id=1, tag_name='other', draft=False),
                dict(id=206, tag_name='other', draft=0), dict(id=True, tag_name='other', draft=False), None]
        for row in rows:
            with self.subTest(row=row):
                api = Service()
                api.history.append(row)
                self.reject(api)
        api = Service()
        api.refs['/git/ref/tags/v12.4.0'] = {}
        self.reject(api)
        api = Service()
        api.draft()
        self.reject(api, phase='draft', release_id=0, asset_id=0)

    def test_full_page_requires_a_successful_next_page(self):
        class Incomplete(Service):
            def get(self, path):
                return None if path == PAGE + '2' else super().get(path)

        self.reject(Incomplete())
        api = Service()
        del api.history[0]
        api.run()
        self.assertIn(PAGE + '3', api.events[:api.events.index('draft')])

    def test_predecessor_bytes_and_prior_release_identity_are_both_required(self):
        for fault in [dict(repo='other/graph'), dict(logical_sha256='1' * 64), dict(asset_id=True),
                      dict(release_id=201.0), dict(tag='different'), dict(commit='main')]:
            with self.subTest(fault=fault):
                api = Service()
                raw = enc(OLD | fault) + b'\n'
                api.old = raw
                api.pointers[P] = pointer(raw)
                api.ticket, api.files = package(raw, '12.4.0', B, P, predecessor=OLD['logical_sha256'])
                self.reject(api)
                self.assertIn('/contents/current.json?ref='+P, api.events)
        for change in [dict(id=303), dict(immutable=False), dict(draft=True)]:
            api = Service()
            api.history[-1].update(change)
            self.reject(api)

    def test_old_graph_id_cannot_be_used_for_the_new_release(self):
        api = Service()
        api.draft()
        api.release['assets'][0]['id'] = OLD['asset_id']
        api.blobs[OLD['asset_id']] = api.files[DB]
        self.reject(api, asset_id=OLD['asset_id'])

    def test_pointer_and_tip_must_match_before_each_phase(self):
        for phase in ('draft', 'finish', 'audit', 'activate', 'reader'):
            for fault in ('missing', 'size', 'path', 'blob', 'bytes', 'encoding', 'symlink', 'tip'):
                with self.subTest(phase=phase, fault=fault):
                    api = Service()
                    if phase == 'finish':
                        api.draft()
                    elif phase != 'draft':
                        api.publish()
                    if phase == 'reader':
                        api.run(phase='activate')
                        api.ticket.update(publisher=C, head=C)
                        api.writes.clear()
                    row = api.pointers[P]
                    if fault == 'missing': api.pointers[P] = None
                    if fault == 'size': row['size'] = float(row['size'])
                    if fault == 'path': row['path'] = 'other.json'
                    if fault == 'blob': row['sha'] = P
                    if fault == 'bytes': api.pointers[P] = pointer(api.old.rstrip())
                    if fault == 'encoding': row['encoding'] = 'raw'
                    if fault == 'symlink': row['type'] = 'symlink'
                    if fault == 'tip': api.head['sha'] = B
                    self.reject(api, phase=phase)

    def reject(self, api, **updates):
        with self.assertRaises(ValueError):
            api.run(**updates)
        self.assertFalse(api.writes)

    def test_seal_and_dispatch_must_describe_the_same_order_before_reads(self):
        for field, value in [('order', '7' * 64), ('operation', '7' * 64), ('version', '12.5.0'),
                             ('repo', 'other/graph'), ('repo_id', 1312709195.0), ('schema', 'old'),
                             ('schema', 'elg/package-dispatch@1'), ('qa', None), ('index', 'short'),
                             ('stage', B), ('number', True), ('signature', 'not an input'),
                             ('parent', '7' * 64), ('graph', '7' * 64), ('candidate', '7' * 64),
                             ('build', P), ('head', B), ('publisher', B), ('phase', 'replay'),
                             ('release_id', False), ('asset_id', 0.0), ('release_id', 202), ('asset_id', 502)]:
            with self.subTest(field=field, value=value):
                api = Service()
                self.reject(api, **{field: value})
                self.assertFalse(api.events)
        for name in (DB, 'qa.json', 'changes.md', 'candidate.json', 'request.json', 'review.json',
                     'provenance.json', 'other'):
            with self.subTest(name=name):
                api = Service()
                api.files[name] = api.files.get(name, b'') + b' '
                self.reject(api)
                self.assertFalse(api.events)

    def test_rebound_metadata_cannot_move_a_review_to_another_candidate(self):
        for name, changes in [('provenance.json', dict(order_id='e' * 64)),
                              ('review.json', dict(operation_id='e' * 64)),
                              ('review.json', dict(status='fail')), ('review.json', dict(qa1='2' * 64)),
                              ('candidate.json', dict(release_id=444)), ('candidate.json', dict(name='other.rl')),
                              ('candidate.json', dict(size=1)), ('candidate.json', dict(run_id='e' * 64)),
                              ('candidate.json', dict(qa_sha256='e' * 64))]:
            with self.subTest(name=name, changes=changes):
                api = Service()
                api.files[name] = enc(json.loads(api.files[name]) | changes)
                if name == 'candidate.json':
                    api.files[name] += b'\n'
                    api.ticket['candidate'] = sha(api.files[name])
                    api.files['provenance.json'] = enc(dict(json.loads(api.files['provenance.json']),
                                                           candidate_sha256=api.ticket['candidate']))
                self.reject(api)
                self.assertFalse(api.events)

    def test_ordered_stage_chain_must_start_at_activation_base(self):
        class Multiple(Service):
            def stage_commits(self):
                first, = super().stage_commits()
                first['sha'] = '8'*40
                second = dict(first, sha=self.ticket['stage'], parents=[dict(sha=first['sha'])],
                              commit=dict(message='Stage '+self.ticket['order']+' part 2'))
                if fault == 'foreign': first['author']['id'] = 1
                if fault == 'wrong base': first['parents'][0]['sha'] = B
                if fault == 'skipped': second['commit']['message'] = 'Stage '+self.ticket['order']+' part 3'
                if fault == 'merge': second['parents'].append(dict(sha=B))
                if fault == 'link': second['parents'][0]['sha'] = B
                if fault == 'foreign order': first['commit']['message'] = 'Stage '+'7'*64+' part 1'
                return [second] if fault == 'short' else [second, first]
        for fault in ('foreign', 'wrong base', 'skipped', 'merge', 'link', 'foreign order', 'short', None):
            with self.subTest(fault=fault):
                api = Multiple()
                if fault:
                    self.reject(api)
                else:
                    self.assertEqual(api.run()['release_id'], 202)

    def test_build_and_activation_must_share_predecessor_bytes(self):
        api = Service()
        api.pointers[B] = pointer(api.old+b' ')
        self.reject(api)
        self.assertIn('/contents/current.json?ref='+B, api.events)

    def test_distinct_hashes_not_linked_to_the_aggregate_are_not_reviews(self):
        api = Service()
        r = json.loads(api.files['review.json'])
        api.files['review.json'] = enc(dict(r, qa1=r['qa2'], qa2=r['qa1']))
        self.reject(api)
        self.assertFalse(api.events)

    def test_only_activation_moves_pointer_reader_is_bound_to_child_then_next_order(self):
        api = Service()
        for version, parent, commit in [('12.4.0', P, C), ('12.4.1', C, 'e' * 40)]:
            with self.subTest(version=version):
                api.publish()
                expected = api.run()
                manifest = api.manifest()
                self.assertEqual(api.head['sha'], parent)
                api.downloads.clear()
                start = api.ticket['asset_id']
                api.ticket.update(phase='activate', number=api.ticket['number'] + 1)
                self.assertEqual(api.run(), dict(expected, commit=commit))
                self.assertEqual(api.writes, [('activate', parent, manifest)])
                self.assertEqual(api.downloads, list(range(start, start + 4)))
                self.assertEqual(api.pointers[commit], pointer(manifest))
                api.writes.clear()
                api.downloads.clear()
                with self.assertRaises(ValueError):
                    api.run()
                api.ticket.update(head=commit, publisher=commit, phase='reader', number=api.ticket['number'] + 1)
                self.assertEqual(api.run(), dict(expected, commit=commit))
                self.assertEqual(api.downloads, list(range(start, start + 4)))
                self.assertFalse(api.writes)
                if commit == C:
                    api.history.append(api.release)
                    api.release = None
                    api.stage_base = C
                    api.ticket, api.files = package(manifest, '12.4.1', C, C)
                    api.ticket['number'] = 78

    def test_finish_uses_exact_reviewed_bytes_and_audit_redownloads(self):
        api = Service()
        api.draft()
        manifest = api.manifest()
        expected = dict(release_id=202, graph_id=502, commit=None, manifest_sha256=sha(manifest))
        self.assertEqual(api.run(), expected)
        data = api.files | {MANIFEST: manifest}
        self.assertEqual(api.writes, [
            ('asset:' + name, '/releases/202/assets?name=' + name, data[name])
            for name in ('qa.json', 'changes.md', MANIFEST)] + [
                ('publish', '/releases/202', dict(draft=False, prerelease=False, make_latest='false'))])
        self.assertEqual(api.downloads, [502, 503, 504, 505])
        self.assertLess(api.events.index(502), api.events.index('asset:qa.json'))
        self.assertLess(api.events.index(505), api.events.index('publish'))
        self.assertEqual(api.refs['/git/ref/tags/v12.4.0']['object']['sha'], B)
        api.downloads.clear()
        api.writes.clear()
        self.assertEqual(api.run(phase='audit', number=75), expected)
        self.assertEqual(api.downloads, [502, 503, 504, 505])
        self.assertFalse(api.writes)
        self.assertEqual(api.pointers, {P: pointer(api.old)})

    def test_draft_across_history_uses_build_not_publisher(self):
        api = Service()
        self.assertEqual(api.run(), dict(release_id=202, graph_id=502, commit=None, manifest_sha256=None))
        self.assertIn(PAGE + '3', api.events[:api.events.index('draft')])
        self.assertEqual(api.writes, [
            ('draft', '/releases', dict(tag_name='v12.4.0', target_commitish=B,
                                        name='EU Law Graph · v12.4.0', body=api.files['changes.md'].decode(),
                                        draft=True, prerelease=False, make_latest='false', generate_release_notes=False)),
            ('asset:' + DB, '/releases/202/assets?name=' + DB, api.files[DB])])
        self.assertEqual(api.downloads, [502])
        self.assertEqual(api.pointers, {P: pointer(api.old)})
