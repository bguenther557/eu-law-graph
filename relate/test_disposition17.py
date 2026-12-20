import unittest,json,re,collections,hashlib
from pathlib import Path as P
class Correction(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  import graph as g,release
  base=P(__file__).resolve().parent.parent
  if not (base/'cross-relations-mappings.md').exists():base=base/'base'/'original'
  cls.m,cls.d=g.baseline(base);cls.G,cls.fp=release.first(base)
 def test_limit_to_bound_rows(self):
  import graph as g
  wanted={(8,'/canonical_edges/'+str(j))for j in [123,128,133,141,157,166,169,171,172,174,178,181]}|{(9,'/canonical_edges/'+str(j))for j in [89,137,147,357]}|{(11,'/edges/765')};G=self.G
  for i,p in sorted(wanted):
   x=G.nodes[g.occ(self.m[i],p)][1];v=G.nodes[x['revision']][1];e=g.at(self.d[i],p);self.assertEqual(x['status'],'hint',p);self.assertEqual(v['status'],'hint');self.assertEqual(v['reasoning'],e['reasoning']);self.assertEqual(v['content_sha256'],g.digest(e));self.assertTrue(v['gap']);self.assertEqual(g.parse(v['assessment'])['status'],'hint')
   self.assertNotIn(v['uid'],{r['revision'] for s,k,t,r in G.edges if k=='CANONICAL_RELATION'})
  self.assertEqual(len([s for s,k,t,r in G.edges if k=='CANONICAL_RELATION']),2561)
  self.assertEqual(G.nodes[g.occ(self.m[8],'/canonical_edges/170')][1]['status'],'confirmed')
  self.assertEqual(G.nodes[g.occ(self.m[11],'/unresolved/1')][1]['status'],'open');self.assertIn((g.occ(self.m[11],'/edges/765'),'REFERS_TO',g.occ(self.m[11],'/unresolved/1'),{}),G.edges)
if __name__=='__main__':unittest.main()
