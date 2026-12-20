import unittest,importlib.util,tempfile
from pathlib import Path
import graph as g,test_delta as f,test_successor as helper,successor
class TestController(unittest.TestCase):
 def test_validated_input_only(self):
  self.assertIsNotNone(importlib.util.find_spec('controller'),'missing readback and prepared order integration')
  import controller
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'prev.rl';h=helper.Successor().base(p);r=f.linked();r['predecessor']=h;r=f.review(r);out=Path(td)/'parts';review=controller.prepare(p,r,out)
   self.assertEqual(review['qa1'],g.digest(r['qa']['aggregate'][0]));self.assertEqual(review['qa2'],g.digest(r['qa']['aggregate'][1]));self.assertEqual(review['logical_sha256'],successor.extend(p,r).fingerprint());self.assertEqual(controller.release.join_request(out,r['operation_id']),r)
   r['qa']['aggregate'][0]['outcome']='hold'
   with self.assertRaises(ValueError):controller.prepare(p,f.seal(r),Path(td)/'blocked')
   self.assertFalse((Path(td)/'blocked').exists())
if __name__=='__main__':unittest.main()
