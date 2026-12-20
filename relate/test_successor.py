import unittest,importlib.util,tempfile
from pathlib import Path
import graph as g, test_delta as f
class Successor(unittest.TestCase):
 def base(self,p):
  G=g.Graph();objs=[dict(id=r.split('/')[-1],text=t) for r,t in f.TEXT.items()];obj={'nodes':objs};m=g.source('test.md',obj);g.decompose(G,m,obj,{},0)
  for n,(r,t) in enumerate(f.TEXT.items()):
   doc,local=r.split('/');G.put('LegalExpression','expr:'+doc,doc=doc,derived=False,celex='');o=g.occ(m,'/nodes/'+str(n));G.put('LegalUnit',r,doc=doc,ref=r,text=t,type='article_paragraph',local=local,locator='Article 1',origin=o,text_sha256=g.sha(t));G.link(r,'ORIGIN',o)
  fp=g.seal(G,'f'*64,None,{});g.save(G,p);return fp
 def test_append_cases(self):
  self.assertIsNotNone(importlib.util.find_spec('successor'),'no incremental writer')
  import successor
  for make in [f.linked,lambda:f.linked(True),f.mixed,f.withheld,f.judicial]:
   with self.subTest(case=make),tempfile.TemporaryDirectory() as td:
    p=Path(td)/'prev.rl';h=self.base(p);pre=g.sha(p.read_bytes());req=make();req['predecessor']=h;req=f.review(req);G=successor.extend(p,req);dest=p.with_name('new.rl');g.save(G,dest);q=g.open_graph(dest);m,d=g.recover(dest);self.assertEqual(d[-1],req);self.assertEqual(q.fingerprint(),G.fingerprint());self.assertEqual(g.sha(p.read_bytes()),pre);self.assertEqual(g.metrics(G)['labels']['PairReview'],len(f.REG));self.assertEqual(g.metrics(G)['relations']['CANONICAL_RELATION'],len(req['instrument']['canonical_edges'])+len(req['cross']['edges']));self.assertEqual(g.metrics(G)['labels']['Change'],2)
    self.assertTrue(successor.contains(q,req['operation_id']));self.assertTrue(successor.contains(q,'f'*64))
    with self.assertRaises(ValueError):successor.extend(dest,req)
    req['publication']['public']=False
    with self.assertRaises(ValueError):successor.extend(p,f.review(req))
if __name__=='__main__':unittest.main()
