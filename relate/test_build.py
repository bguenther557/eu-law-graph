import unittest,release as r,graph as g,os,tempfile
from pathlib import Path as P
class BuildTest(unittest.TestCase):
 def test_closed_assembly(self):
  self.assertTrue(hasattr(r,'assemble'),'missing controlled build')
  with tempfile.TemporaryDirectory() as td:
   root=P(td);D={'metadata':{},'canonical_edges':[]};m=g.source('test.md',D);G=g.Graph();g.decompose(G,m,D,{},0);op='a'*64;fp=g.seal(G,op,None,{});args=[G,root/'out',op,None,'a'*64,'d'*40,fp]
   with self.assertRaises(ValueError):r.assemble(*args[:-1],'b'*64)
   self.assertFalse((root/'out').exists());p=r.assemble(*args);self.assertEqual(p['logical_sha256'],fp);self.assertEqual(g.open_graph(root/'out/eu-law-graph.rl').fingerprint(),fp);r.verify_files(root/'out',p['assets']);self.assertEqual(set(x.name for x in (root/'out').iterdir()),{'candidate.json',*r.NAMES})
if __name__=='__main__':unittest.main()
