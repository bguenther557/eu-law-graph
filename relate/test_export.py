import graph as g, tempfile,unittest,shutil
from pathlib import Path as P
class Export(unittest.TestCase):
 def test_export(self):
  self.assertTrue(hasattr(g,'export'),'missing usable export')
  with tempfile.TemporaryDirectory() as td:
   root=P(td);obj={'metadata':{'config_path':'non-sensitive-fixture'},'canonical_edges':[{'a':None,'reasoning':'Original\nBegründung'}]};a=g.source('test.md',obj);G=g.Graph();g.decompose(G,a,obj,{},0);g.seal(G,'a'*64,None,{});g.save(G,root/'x.rl');g.export(root/'x.rl',root/'out');self.assertEqual(g.parse((root/'out/test.json').read_bytes()),obj)
   x=g.open_graph(root/'x.rl');self.assertEqual(x.fingerprint(),G.fingerprint());self.assertEqual(g.metrics(G),g.metrics(x))
   with self.assertRaises(ValueError):g.export(root/'x.rl',root/'out')
   y=g.relate.connect(str(root/'x.rl'));y.execute('MATCH (n:Occurrence) SET n.reasoning=$reason',{'reason':'tamper'});y.commit();y.close()
   with self.assertRaises(ValueError):g.export(root/'x.rl',root/'out2')
 def test_bad_projection(self):
  self.assertTrue(hasattr(g,'audit'),'no projection audit')
  G=g.Graph();G.put('RelationAssertion','r',status='hint',src='s',dst='t',kind='k',origin='o',reasoning='why');G.link('s','CANONICAL_RELATION','t',revision='r',kind='k')
  with self.assertRaises(ValueError):g.audit(G)
if __name__=='__main__':unittest.main()
