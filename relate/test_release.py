import importlib.util, unittest, tempfile, pathlib, os, copy, graph as g
P=pathlib.Path
class TestRelease(unittest.TestCase):
 def test_binding(self):
  self.assertIsNotNone(importlib.util.find_spec('release'),'release builder missing')
  import release as r
  with tempfile.TemporaryDirectory() as td:
   root=P(td);op='b'*64;body={'operation_id':op,'predecessor':'a'*64,'field':'foo'}; data=g.enc(body).encode(); m=r.split_request(body,4);self.assertGreater(len(m),2)
   for name,b in m.items():(root/name).parent.mkdir(parents=True,exist_ok=True);(root/name).write_bytes(b)
   self.assertEqual(r.join_request(root,op),body)
   (root/'requests'/op/'review.json').write_text('{}');self.assertEqual(r.join_request(root,op),body)
   f=root/next(iter(m));f.write_bytes(f.read_bytes()+b'x')
   with self.assertRaises(ValueError):r.join_request(root,op)
 def test_conflict_retry(self):
  self.assertIsNotNone(importlib.util.find_spec('release'),'release conflict guards missing')
  import release as r
  a,b='a'*64,'b'*64; candidate={'predecessor':a,'operation_id':b,'request_sha256':a,'logical_sha256':'c'*64}
  self.assertEqual(r.transition({'logical_sha256':a},candidate),'advance')
  self.assertEqual(r.transition(candidate,candidate),'replay')
  for wrong in [dict(candidate,request_sha256=b),{'logical_sha256':'d'*64},None]:
   with self.assertRaises(ValueError):r.transition(wrong,candidate)
  self.assertEqual(r.transition(None,dict(candidate,predecessor=None)),'advance')
 def test_transport(self):
  self.assertIsNotNone(importlib.util.find_spec('release'),'upload safety missing')
  import release as r
  with tempfile.TemporaryDirectory() as td:
   p=P(td); (p/'text').write_bytes(b'abc'); h=r.inventory(p,['text']);r.verify_files(p,h);(p/'text').write_bytes(b'')
   with self.assertRaises(ValueError):r.verify_files(p,h)
   with self.assertRaises(ValueError):r.verify_files(p,{'../text':h['text']})
if __name__=='__main__':unittest.main()
