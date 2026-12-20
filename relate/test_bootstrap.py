from pathlib import Path as P
import json,hashlib,unittest,os,tempfile
from unittest.mock import patch
import graph as g,release,publish
class Bootstrap(unittest.TestCase):
 def test_no_wrong_precondition(self):
  self.assertTrue(hasattr(release,'bootstrap_guard'),'no pinned baseline CAS')
  with tempfile.TemporaryDirectory() as w:
   p=P(w)/'current.json'
   with self.assertRaises(ValueError):release.bootstrap_guard(p)
   p.write_text('{}')
   with self.assertRaises(ValueError):release.bootstrap_guard(p)
   p.write_bytes(release.inactive());release.bootstrap_guard(p)
   p.write_bytes(release.inactive()+b'\n')
   with self.assertRaises(ValueError):release.bootstrap_guard(p)
if __name__=='__main__':unittest.main()
