"""Offline dispatch boundaries; never offer an actual release signature."""
import base64, json, os, subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import importlib.util
ROOT=Path(__file__).resolve().parents[1]
class Binding(unittest.TestCase):
 def test_no_legacy_dispatch(self):
    old=(ROOT/'.github/workflows/akn4eu-release.yml').read_text()
    self.assertEqual(old.count('false &&'),3,'legacy dispatch remains active')
 def test_private_package_only(self):
    # Keep the original contract assertions on the exact historical fixture.
    # The current workflow has no permissions and cannot dispatch a release.
    current=(ROOT/'relate/retired-graph-package.yml.txt').read_text()
    active=(ROOT/'.github/workflows/graph-package.yml').read_text()
    self.assertNotIn('workflow_dispatch',active);self.assertNotIn('write',active)
    self.assertNotIn('actions/upload-artifact@',current,'would expose a build artifact')
    self.assertNotIn('release.py build',current);self.assertEqual(current.count('contents: write'),1)
    self.assertIn('ubuntu-24.04',current);self.assertIn('group: akn4eu-publisher',current)
 def test_strict_authentication(self):
    self.assertIsNotNone(importlib.util.find_spec('package_contract'),'no durable machine order contract')
    import package_contract as c
    x=dict(schema='elg/package-dispatch@1',repo=c.REPO,repo_id=c.RID,order='a'*64,operation='b'*64,version='2.1.0',phase='finish',number=6,build='a'*40,publisher='b'*40,head='b'*40,stage='c'*40,index='d'*64,parent='e'*64,candidate='f'*64,graph='4'*64,qa='8'*64,release_id=3,asset_id=5)
    for key,v in dict(schema='legacy',repo=c.REPO+'-test',repo_id=True,phase='upload',operation='D'*64,number=True,build='B'*40,publisher='1'*40,stage='short',release_id=0,asset_id=False,foo=True,version='01.0.0').items():
        with self.subTest(key=key),self.assertRaises(ValueError):c.validate(dict(x,**{key:v}))
    for raw in [b'{"a":2,"a":3}',b'{"x":NaN}',b'{"x":1.0}']:
        with self.assertRaises(ValueError):c.strict(raw)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);key=d/'key';pub=d/'pub';sig=d/'sig';body=d/'body';body.write_bytes(c.enc(x))
        def cli(*a):subprocess.run(['/usr/bin/openssl',*map(str,a)],check=True,capture_output=True)
        cli('genpkey','-algorithm','ED25519','-out',key);cli('pkey','-in',key,'-pubout','-out',pub);cli('pkeyutl','-sign','-inkey',key,'-rawin','-in',body,'-out',sig)
        environment=dict(GITHUB_SHA=x['head'],GITHUB_RUN_ATTEMPT='1',GITHUB_RUN_NUMBER='6',GITHUB_REPOSITORY=c.REPO,GITHUB_REPOSITORY_ID=str(c.RID),GITHUB_REPOSITORY_OWNER_ID='225951116',GITHUB_ACTOR=c.OWNER,GITHUB_TRIGGERING_ACTOR=c.OWNER,GITHUB_REF='refs/heads/main',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_WORKFLOW_REF=c.REPO+'/'+c.FLOW+'@refs/heads/main',GITHUB_WORKFLOW_SHA=x['publisher'],PHASE=x['phase'],STAGE=x['stage'],TICKET=base64.b64encode(body.read_bytes()).decode(),SIGNATURE=base64.b64encode(sig.read_bytes()).decode())
        with self.assertRaises(ValueError):c.admit(environment)
        with patch.object(c,'KEY',pub),patch.object(c,'PIN',c.sha(pub.read_bytes())):
            self.assertEqual(c.admit(environment),x)
            for k,v in dict(GITHUB_REPOSITORY=c.REPO+'-test',GITHUB_RUN_NUMBER='7',GITHUB_RUN_ATTEMPT='2',GITHUB_ACTOR='other',GITHUB_REF='refs/heads/other',GITHUB_WORKFLOW_SHA='9'*40,PHASE='draft',STAGE='9'*40,TICKET=base64.b64encode(c.enc(dict(x,graph='2'*64))).decode()).items():
                with self.subTest(key=k),self.assertRaises(ValueError):c.admit(dict(environment,**{k:v}))
