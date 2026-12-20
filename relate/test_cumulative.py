import unittest, graph as g, release as r, successor, test_delta as f
from pathlib import Path
class Cumulative(unittest.TestCase):
 def test_export_current_population(self):
  self.assertTrue(hasattr(g,'current_view'),'a baseline-only export must not be used for current assessments')
  root=Path(__file__).resolve().parent.parent
  if not (root/'cross-relations-mappings.md').exists():root=root/'base/original'
  m,d=g.baseline(root);G,fp=r.first(root);c=g.current_view(G,m,d)
  self.assertEqual(len(c['edges']),960);self.assertEqual(len(c['unresolved']),21);self.assertEqual(len(c['pairs']),45);self.assertEqual(len(c['documents']),10)
  self.assertEqual(c['edges'][616]['status'],'hint');self.assertEqual(c['edges'][616]['reasoning'],d[11]['edges'][616]['reasoning']);self.assertEqual(c['edges'][616]['source_edge_id'],d[11]['edges'][616]['edge_id']);self.assertEqual(len(set(x['revision'] for x in c['edges'])),960)
  self.assertEqual(c['logical_sha256'],fp);self.assertFalse(any(x.get('status')=='confirmed' for x in c['unresolved']))
  key=c['edges'][0]['revision'];G.nodes[key][1]['reasoning']='invented'
  with self.assertRaises(ValueError):g.current_view(G,m,d)
if __name__=='__main__':unittest.main()
