import unittest,importlib.util,contextlib,tempfile,os
from pathlib import Path
class PublicBoundary(unittest.TestCase):
 def test_no_blind_release(self):
  self.assertIsNotNone(importlib.util.find_spec('publish'),'protected publisher missing')
  import publish
  with self.assertRaises(ValueError):publish.check_env({})
  with self.assertRaises(ValueError):publish.check_env(dict(GITHUB_REPOSITORY='bguenther557/eu-law-graph',GITHUB_ACTOR='outsider',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REF='refs/heads/main'))
 def test_upload_recovery(self):
  self.assertIsNotNone(importlib.util.find_spec('publish'),'upload recovery missing')
  import publish
  expected={'a':{'size':5,'sha256':'a'*64}};ok={'name':'a','size':5,'state':'uploaded','digest':'sha256:'+'a'*64}
  self.assertEqual(publish.remaining(expected,[]),['a']);self.assertEqual(publish.remaining(expected,[ok]),[])
  for wrong in [[dict(ok,size=3)],[dict(ok,digest='sha256:'+'0'*64)],[ok,ok],[dict(ok,name='extra')]]:
   with self.assertRaises(ValueError):publish.remaining(expected,wrong)
 def test_admission(self):
  self.assertIsNotNone(importlib.util.find_spec('publish'),'missing acceptance gate')
  import publish
  h='a'*64;k='b'*64;p={'operation_id':h,'logical_sha256':k,'request_sha256':h,'predecessor':None};review={'operation_id':h,'logical_sha256':k,'request_sha256':h,'qa1':'c'*64,'qa2':'d'*64,'status':'pass'};publish.admit(p,review)
  for r in [dict(review,qa2=review['qa1']),dict(review,status='hold'),dict(review,logical_sha256=h),{}]:
   with self.assertRaises(ValueError):publish.admit(p,r)
if __name__=='__main__':unittest.main()
