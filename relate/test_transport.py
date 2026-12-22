"""Offline regression tests for the release transport."""
import datetime as dt
import base64
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import action_guard
import publish
import transport


class Transport(unittest.TestCase):
    def test_existing_publisher_must_not_rebuild(self):
        data = (Path(__file__).resolve().parents[1] / '.github/workflows/akn4eu-release.yml').read_text()
        self.assertIn("if: inputs.phase == 'check'", data.split('  build:\n', 1)[1].split('    steps:', 1)[0])
        self.assertIn('artifact-ids:', data)
        self.assertIn('run-id:', data)

    def test_pointer_write_requires_atomic_branch_precondition(self):
        for mode, ok in (('success',True),('same-pointer-race',False),('lost-response',True),('lost-later',True),('extra-path',False)):
            with self.subTest(mode=mode):
                api = FakeActions(mode)
                with patch.object(publish,'api',api.rest),patch.object(publish,'policy',lambda:{'require_ticket':lambda _:api.fields}), \
                        patch.object(publish.urllib.request,'build_opener',return_value=api), \
                        patch.dict(os.environ,RELEASE_TOKEN='fixture'):
                    if ok:
                        self.assertEqual(publish.activate_pointer(api.fields,api.new,api.ticket),api.accepted)
                    else:
                        with self.assertRaisesRegex(ValueError,'activation parent, paths or bytes differ'):
                            publish.activate_pointer(api.fields,api.new,api.ticket)
                self.assertEqual(api.calls,1)
                self.assertEqual(api.effect,mode!='same-pointer-race')
                if mode=='same-pointer-race':
                    self.assertEqual(api.pointer[api.head],api.old)

    def test_queued_expiry_is_exclusive(self):
        now=dt.datetime.now(dt.timezone.utc)
        for seconds in (30,240):
            with self.assertRaisesRegex(ValueError,'insufficient'):
                publish.send_budget({'expires':(now+dt.timedelta(seconds=seconds+15)).isoformat()},seconds,now)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); raw=b'{"predecessor":"fixture"}\n'; (root/'current.json').write_bytes(raw)
            end=dt.datetime(2027,1,1,12,tzinfo=dt.timezone.utc)
            fields=dict(operation='a'*64,expected='b'*64,head='c'*40,phase='check',expires=end.isoformat(),
                        pointer=transport.blob(raw),request='d'*64)
            env=dict(DISPATCH=transport.enc(fields).decode(), TICKET=transport.bind(fields), OP=fields['operation'],
                     EXPECTED=fields['expected'], PHASE=fields['phase'], GITHUB_SHA=fields['head'],
                     GITHUB_ACTIONS='true', GITHUB_REPOSITORY=transport.REPO, GITHUB_REPOSITORY_ID='1312709195',
                     GITHUB_REF='refs/heads/main',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_RUN_ATTEMPT='1',
                     GITHUB_ACTOR='bguenther557',GITHUB_TRIGGERING_ACTOR='bguenther557')
            self.assertEqual(action_guard.require_ticket(env,root,end-dt.timedelta(microseconds=1)),fields)
            with self.assertRaisesRegex(ValueError,'expired'):
                action_guard.require_ticket(env,root,end)
            with self.assertRaisesRegex(ValueError,'dispatch'):
                action_guard.require_ticket(dict(env,TICKET='e'*64),root,end-dt.timedelta(microseconds=1))
            (root/'current.json').write_bytes(raw+b' ')
            with self.assertRaisesRegex(ValueError,'pointer'):
                action_guard.require_ticket(env,root,end-dt.timedelta(microseconds=1))

    def test_equal_logical_content_does_not_authorize_another_file(self):
        row=dict(size=10,sha256='a'*64,logical_sha256='b'*64,operation_id='c'*64)
        self.assertEqual(transport.equal_delivery(row,row),row)
        with self.assertRaisesRegex(ValueError,'conflicting delivery'):
            transport.equal_delivery(row,dict(row,sha256='d'*64))


class FakeActions:
    def __init__(self, mode):
        self.mode=mode; self.calls=0; self.effect=False
        self.base='a'*40; self.accepted='b'*40; self.unrelated='c'*40; self.head=self.base
        self.old=b'{"operation":"old"}\n'; self.new=b'{"operation":"next"}\n'
        self.pointer={self.base:self.old,self.unrelated:self.old}
        self.fields=dict(operation='d'*64,head=self.base,pointer=transport.blob(self.old),
                         expires=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=1)).isoformat())
        self.ticket='e'*64

    def rest(self, path):
        if path=='/commits/main':
            return dict(sha=self.head)
        if path=='/commits?sha='+self.head+'&path=current.json&per_page=1':
            return [dict(sha=self.accepted)]
        if path.startswith('/contents/current.json?ref='):
            change=self.pointer[path.split('=')[1]]
            return dict(name='current.json',path='current.json',type='file',encoding='base64',
                        content=base64.b64encode(change).decode(),size=len(change),sha=transport.blob(change))
        head=path.split('?')[0].rsplit('/',1)[1]
        self.scope(head)
        message='\n\n'.join(transport.activation_message(self.fields['operation'],self.ticket))
        files=[dict(filename='current.json',status='modified',sha=transport.blob(self.new))]
        if head==self.unrelated:
            files=[dict(filename='unrelated.txt',status='added',sha=transport.blob(b'unrelated'))]
        if self.mode=='extra-path':
            files.append(dict(filename='unrelated.txt',status='modified',sha=transport.blob(b'unrelated')))
        return dict(sha=head,parents=[dict(sha=self.base)],files=files,
                    commit=dict(message=message,committer=dict(date=dt.datetime.now(dt.timezone.utc).isoformat())))

    def scope(self, head):
        if head not in (self.accepted,self.unrelated):raise AssertionError(head)

    def open(self, request, timeout):
        self.calls+=1
        data=publish.strict_json(request.data)
        if request.full_url!='https://api.github.com/graphql' or request.method!='POST' or not 0<timeout<=30:
            raise AssertionError('not the bounded GraphQL operation')
        expected=dict(branch=dict(repositoryNameWithOwner=transport.REPO,branchName='main'),
                      expectedHeadOid=self.base,message=dict(zip(('headline','body'),
                      transport.activation_message(self.fields['operation'],self.ticket))),
                      fileChanges=dict(additions=[dict(path='current.json',contents=base64.b64encode(self.new).decode())]))
        if 'createCommitOnBranch' not in data['query'] or data['variables']!={'input':expected}:
            raise AssertionError('no exact conditional request or unexpected files')
        if self.mode=='same-pointer-race':self.head=self.unrelated
        if self.head!=expected['expectedHeadOid']:
            return io.BytesIO(b'{"errors":[{"type":"STALE_DATA"}]}')
        self.effect=True; self.pointer[self.accepted]=self.new; self.head=self.accepted
        if self.mode=='lost-later':
            self.head=self.unrelated;self.pointer[self.head]=self.new
            raise TimeoutError('effect response lost before unrelated commit')
        if self.mode=='lost-response':raise TimeoutError('effect response lost')
        return io.BytesIO(transport.enc(dict(data=dict(createCommitOnBranch=dict(commit=dict(oid=self.head))))))
