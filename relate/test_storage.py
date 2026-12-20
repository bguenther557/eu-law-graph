import unittest, tempfile, shutil, importlib.util, json
from pathlib import Path
class Storage(unittest.TestCase):
 def test_archive_roundtrip(self):
  self.assertIsNotNone(importlib.util.find_spec('graph'), 'Relate storage adapter missing')
  import graph as g, relate
  with tempfile.TemporaryDirectory() as td:
   db=Path(td)/'test.rl'
   tree={'/esc~':[{'id':'same','reasoning':'δ\nß','k':None},{'id':'same','k':[]},'text',32,False,None], 'empty':{}, 'a':0.2, 'b':True}
   desc=g.source('x.md',tree,'before\n','after\n')
   G=g.Graph(); g.decompose(G,desc,tree,{},0);g.save(G,db)
   self.assertEqual(list(Path(td).iterdir()),[db]);g.check_file(db,G)
   a,b=g.recover(db);self.assertEqual(a,[desc]);self.assertEqual(json.dumps(b),json.dumps([tree]));self.assertEqual(g.raw(a[0],b[0]),g.raw(desc,tree))
   c=relate.connect(str(db));c.execute('MATCH (n:Occurrence) WHERE n.ptr=$p SET n.reasoning=$v',{'p':'/~1esc~0/0','v':'altered'});c.commit();c.close()
   with self.assertRaises(ValueError):g.check_file(db,G)
 def test_strict(self):
  self.assertIsNotNone(importlib.util.find_spec('graph'),'No strict input parser')
  import graph as g
  for value in ('{"a":1,"a":2}','[NaN]','[Infinity]','[1e500]'):
   with self.assertRaises(ValueError):g.parse(value)
 def test_manifest(self):
  self.assertTrue(Path(__file__).with_name('baseline.json').exists(),'No exact migration allowlist')
  import graph as g
  base=Path(__file__).resolve().parent.parent
  if not (base/'cross-relations-mappings.md').exists():base=base/'base'/'original'
  m,d=g.baseline(base);self.assertEqual(len(m),12);self.assertEqual(len(d[-1]['edges']),960)
  with tempfile.TemporaryDirectory() as td:
   for r in m:shutil.copy(base/r['source'][9:],td)
   first=Path(td)/m[0]['source'][9:];first.write_bytes(first.read_bytes()+b'\n')
   with self.assertRaises(ValueError):g.baseline(Path(td))
if __name__=='__main__':unittest.main()
