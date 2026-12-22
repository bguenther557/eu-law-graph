"""Offline staging admission and server-side single-path commit tests."""
import datetime as dt
import base64
from http.client import IncompleteRead
import tempfile
import unittest
from pathlib import Path

import action_guard as guard
import stage_action as action


class Stage(unittest.TestCase):
    def test_existing_actions_guard_accepts_canonical_stage_without_a_complete_request(self):
        wire = guard.WIRE
        now = dt.datetime(2026, 12, 22, 12, tzinfo=dt.timezone.utc)
        pointer = b'{"fixture":true}\n'
        fields = dict(operation='a'*64, expected='b'*64, phase='stage', head='c'*40,
                      expires='2026-12-22T13:00:00+00:00', pointer=wire['blob'](pointer), request='d'*64,
                      version='1.2.3', date='2026-12-22', part='00000.txt', source='e'*40,
                      source_parent='f'*40, size=5, sha256='1'*64, blob='2'*40)
        ticket = wire['sha'](b'eu-law-graph/stage-ticket@1\n' + wire['enc'](fields))
        env = dict(DISPATCH=wire['enc'](fields).decode(), TICKET=ticket, OP=fields['operation'],
                   EXPECTED=fields['expected'], PHASE='stage', GITHUB_SHA=fields['head'],
                   GITHUB_ACTIONS='true', GITHUB_REPOSITORY=wire['REPO'], GITHUB_REPOSITORY_ID='1312709195',
                   GITHUB_REF='refs/heads/main', GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1',
                   GITHUB_ACTOR='bguenther557', GITHUB_TRIGGERING_ACTOR='bguenther557')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'current.json').write_bytes(pointer)
            self.assertEqual(guard.require_ticket(env, root, now), fields)
            for change in (dict(TICKET='0'*64), dict(GITHUB_RUN_ATTEMPT='2'), dict(GITHUB_SHA='0'*40)):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    guard.require_ticket(dict(env, **change), root, now)
            with self.assertRaisesRegex(ValueError, 'expired'):
                guard.require_ticket(env, root, wire['instant'](fields['expires']))
            event = root/'event.json'
            event.write_bytes(wire['enc']({'inputs':{'dispatch':env['DISPATCH']}}))
            self.assertEqual(guard.require_ticket(dict(env, DISPATCH='', GITHUB_EVENT_PATH=str(event)), root, now), fields)


class GitHubModel:
    def __init__(self, case='valid'):
        self.case, self.cas_calls = case, []
        self.old = b'{"fixture":true}\n'
        self.raw = b'e30=\n'
        self.now = dt.datetime(2026, 12, 22, 12, tzinfo=dt.timezone.utc)
        self.f = dict(operation='a'*64, expected='b'*64, phase='stage', head='c'*40, source='e'*40,
                      send_policy=action.WIRE['SEND_POLICY'],
                      source_parent='f'*40, expires='2026-12-22T13:00:00+00:00', request='d'*64,
                      pointer=action.blob(self.old), date='2026-12-22', version='1.2.3', part='00000.txt',
                      **action.S['metadata'](self.raw))
        self.main, self.scratch, self.result = self.f['head'], self.f['source'], '2'*40
        self.unrelated = '3'*40
        self.applied = False
        self.path = action.S['path'](self.f)
        if case == 'scratch moved':
            self.scratch = '4'*40
        elif case == 'pointer mismatch':
            self.f['pointer'] = '8'*40
        elif case == 'unsafe destination':
            self.f['part'] = '../../current.json'
        elif case == 'expired':
            self.f['expires'] = '2026-12-22T12:00:00+00:00'
        elif case in ('late effect','truncated late'):
            self.f['expires'] = '2026-12-22T12:00:00.000001+00:00'

    def file(self, path, raw):
        return dict(path=path, name=path.rsplit('/',1)[-1], type='file', encoding='base64',
                    size=len(raw), content=base64.b64encode(raw).decode(), sha=action.blob(raw))

    def read(self, endpoint, *, missing=False):
        if endpoint.startswith('/git/ref/heads/'):
            ref = endpoint.removeprefix('/git/ref/heads/')
            assert ref in ('main', action.S['branch'](self.f['operation']))
            return dict(ref='refs/heads/'+ref, object=dict(type='commit', sha=self.main if ref=='main' else self.scratch))
        if endpoint == '/commits?sha=' + self.main + '&path=' + self.path + '&per_page=1':
            assert self.applied
            return [dict(sha=self.unrelated if self.case == 'wrong history' else self.result)]
        if endpoint.startswith('/contents/'):
            path, oid = endpoint.removeprefix('/contents/').split('?ref=')
            assert oid in (self.f['head'], self.f['source'], self.main) or (self.applied and oid == self.result)
            if path == 'current.json':
                return self.file(path, self.old)
            assert path == self.path
            if oid == self.f['head']:
                assert missing
                return self.file(path, self.raw) if self.case == 'occupied' else None
            if oid == self.unrelated and not self.applied:
                assert missing
                return None
            raw = b'e10=\n' if self.case == 'source bytes' and oid == self.scratch else self.raw
            return self.file(path, raw)
        if endpoint.startswith('/commits/'):
            oid, query = endpoint.removeprefix('/commits/').split('?')
            assert query == 'per_page=100'
            if oid == self.f['source']:
                parent, message, stamp = self.f['source_parent'], action.S['SCRATCH_MESSAGE'], '2026-12-22T11:00:00Z'
            elif oid == self.result and self.applied:
                parent, message = self.f['head'], action.S['message'](self.f)
                stamp = '2026-12-22T12:00:01Z'
            elif oid == self.unrelated and self.applied:
                return dict(sha=oid, parents=[dict(sha=self.result)], files=[dict(filename='unrelated.txt')],
                            commit=dict(message='Unrelated change', committer=dict(date='2026-12-22T12:00:02Z')))
            else:
                return dict(sha=oid, parents=[])
            parents = [dict(sha=parent)]
            if self.case == 'merge' and oid == self.result:
                parents.append(dict(sha='9'*40))
            files = [dict(filename=self.path, status='added', sha=self.f['blob'])]
            if self.case == 'extra file' and oid == self.result:
                files.append(dict(filename='current.json', status='modified', sha='9'*40))
            return dict(sha=oid, parents=parents, files=files, commit=dict(message=message, committer=dict(date=stamp)))
        if endpoint.startswith('/git/commits/'):
            oid = endpoint.split('/')[-1]
            assert oid in (self.f['source'], self.result)
            return dict(sha=oid, tree=dict(sha='5'*40))
        if endpoint.startswith('/git/trees/'):
            oid = endpoint.split('/')[-1]
            i = '567'.index(oid[0]); name = self.path.split('/')[i]
            if i < 2:
                item = dict(path=name, type='tree', mode='040000', sha='567'[i+1]*40)
            else:
                item = dict(path=name, type='blob', mode='120000' if self.case=='symlink' else '100644', sha=self.f['blob'])
            return dict(sha=oid, truncated=False, tree=[item])
        raise AssertionError(endpoint)

    def cas(self, payload, authorize):
        data = payload['variables']['input']
        assert data == dict(branch=dict(repositoryNameWithOwner=action.REPO, branchName='main'),
             expectedHeadOid=self.f['head'], message=dict(zip(('headline','body'), action.S['message'](self.f).split('\n\n',1))),
             fileChanges=dict(additions=[dict(path=self.path, contents=base64.b64encode(self.raw).decode())]))
        authorize()
        self.cas_calls.append(data)
        if self.case == 'race':
            self.main = '3'*40  # Simulate another writer after every preflight GET.
        if self.main != data['expectedHeadOid']:
            return {'errors':[{'message':'fixture head mismatch'}]}
        self.main = self.result
        self.applied = True
        if self.case in ('truncated later', 'truncated late', 'wrong history'):
            self.main = self.unrelated
            raise IncompleteRead(b'{"data":', 20)
        if self.case == 'lost reply':
            raise TimeoutError('effect happened but response was lost')
        if self.case == 'malformed reply':
            return None
        return dict(data=dict(createCommitOnBranch=dict(commit=dict(oid=self.result))))


class StageEffects(unittest.TestCase):
    def run_case(self, case):
        api = GitHubModel(case)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'current.json').write_bytes(api.old)
            result = lambda: action.stage(api, root, api.f, lambda:api.f, now=lambda:api.now)
            if case in ('valid','lost reply','malformed reply','truncated later','truncated late','late effect'):
                sent = action.WIRE['send_stamp'](api.f,action.S['bind'](api.f),'stage',api.now)
                self.assertEqual(result(), action.S['receipt'](api.f, api.result, '2026-12-22T12:00:01Z', sent))
                with self.assertRaises(ValueError):
                    result()
            else:
                error = {'wrong history':'parent, scope or message'}.get(case, '')
                with self.assertRaisesRegex(ValueError, error):
                    result()
        return api

    def test_exact_cas_and_readonly_reconciliation(self):
        for case in ('valid','lost reply','malformed reply','late effect'):
            with self.subTest(case=case):
                api = self.run_case(case)
                self.assertEqual((len(api.cas_calls),api.main),(1,api.result))

    def test_truncated_reply_with_unrelated_tip_reconciles_exact_stage_without_resend(self):
        for case in ('truncated later', 'truncated late', 'wrong history'):
            with self.subTest(case=case):
                api = self.run_case(case)
                self.assertEqual((len(api.cas_calls),api.main,api.applied),(1,api.unrelated,True))

    def test_preconditions_do_not_send(self):
        for case in ('scratch moved','source bytes','pointer mismatch','unsafe destination','occupied','expired','symlink'):
            with self.subTest(case=case):
                api = self.run_case(case)
                self.assertEqual((len(api.cas_calls),api.main),(0,api.f['head']))

    def test_race_merge_wrong_scope_are_not_accepted(self):
        for case in ('race','merge','extra file'):
            with self.subTest(case=case):
                self.assertEqual(len(self.run_case(case).cas_calls),1)

    def test_completion_requires_already_staged_public_bytes_and_matching_reviews(self):
        api = GitHubModel()
        S = action.S
        enc, sha = S['enc'], S['sha']
        parent = dict(version='1.2.2',tag='v1.2.2',date='2026-12-21',run_id='9'*64,logical_sha256='6'*64)
        pointer = enc(parent) + b'\n'
        req = dict(schema='akn4eu/batch@1',version='1.2.3',date='2026-12-22',run_id='0'*64,
                   document_key='batch:'+'0'*64,source_sha256=sha(enc([])),issues={},lane='weekly',
                   parent_manifest_sha256=sha(pointer),predecessor='6'*64,changes=[],revisions=[{}],
                   notes='# v1.2.3\n\n## TL;DR\nThe repository .rl is AI-generated.\n',
                   qa=dict(aggregate=[{'first':1},{'second':2}]))
        op = req['operation_id'] = sha(enc(req))
        body = enc(req)
        part = base64.b64encode(body) + b'\n'
        complete = enc(dict(operation_id=op,size=len(body),sha256=sha(body),parts=[sha(part)])) + b'\n'
        fields = dict(api.f,operation=op,part='complete.json',request=sha(body),pointer=S['blob'](pointer),**S['metadata'](complete))
        review = dict(operation_id=op,logical_sha256=fields['expected'],request_sha256=sha(body),status='pass',
                      **{f'qa{i}':sha(enc(report)) for i,report in enumerate(req['qa']['aggregate'],1)})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'current.json').write_bytes(pointer)
            for name, raw in (('00000.txt',part),('review.json',enc(review)+b'\n'),('notes',req['notes'].encode())):
                path = root/S['path'](dict(fields,part=name))
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(raw)
            marker = root/S['path'](fields)
            action.prepared_file(root, fields, complete)
            self.assertFalse(marker.exists())
            (marker.parent/'00000.txt').write_bytes(b'e30=\n')
            with self.assertRaisesRegex(ValueError,'part hash'):
                action.prepared_file(root, fields, complete)
            self.assertFalse(marker.exists())
