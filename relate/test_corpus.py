import graph as g,release,unittest,collections,re
from pathlib import Path
class Corpus(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  base=Path(__file__).resolve().parent.parent
  if not (base/'cross-relations-mappings.md').exists():base=base/'base'/'original'
  cls.m,cls.d=g.baseline(base);cls.G,cls.fp=release.first(base)
 def test_no_source_loss(self):
  G=self.G; m=self.m;d=self.d;seen=collections.Counter();tot=collections.Counter()
  for i,doc in enumerate(d):
   for name in ('canonical_edges','edges','cross_document_relations'):
    for j,e in enumerate(doc.get(name,[])):
     p='/'+name+'/'+str(j);o=G.nodes[g.occ(m[i],p)][1];self.assertEqual(o['reasoning'],e['reasoning']);self.assertEqual(o['edge_id'],e['edge_id']);seen[e['edge_id']]+=1;tot[name]+=1
     if o['status']=='structure':self.assertEqual(e['relation'],'part_of');continue
     z=G.nodes[o['revision']][1];self.assertEqual(z['origin'],o['uid']);self.assertEqual(z['content_sha256'],g.digest(e));self.assertEqual(z['reasoning'],e['reasoning'])
     if name=='edges':
      self.assertEqual((z['src'],z['dst']),(e['source']['canonical_ref'],e['target']['canonical_ref']))
      self.assertEqual(z['status'],g.parse(z['assessment'])['status'],p)
  self.assertEqual(tot,dict(canonical_edges=4398,edges=960,cross_document_relations=83));self.assertEqual(len(seen),5370);self.assertEqual(sum(seen.values()),5441)
 def test_quarantine(self):
  G=self.G;m=self.m;self.assertEqual(G.nodes[g.occ(m[11],'/edges/616')][1]['status'],'hint')
  self.assertEqual([G.nodes[g.occ(m[11],'/unresolved/'+str(j))][1]['status']for j in range(21)],['open']*21)
  self.assertEqual(sum(l=='Comparison' for l,p in G.nodes.values()),303)
  for i,n in [(6,17),(7,51)]:
   for j in range(n):self.assertIn(G.nodes[g.occ(m[i],'/canonical_edges/'+str(j))][1]['status'],['hint'] if i==7 else ['hint','confirmed'])
  for uid,(label,p) in G.nodes.items():
   if label=='RelationAssertion' and p['status']=='confirmed':
    self.assertNotIn(p['kind'],('part_of','applied_by','interpreted_by','validity_reviewed_by','referenced_by'))
    if p['family']=='analytical':self.assertEqual(p['effect'],'none_asserted')
 def test_no_unanchored_alias(self):
  e=self.d[-1]['edges'][746];s,t=(e[k]['canonical_ref'] for k in ('source','target'));u={p['uid']:p for l,p in self.G.nodes.values() if l=='LegalUnit'}
  self.assertIsNotNone(g.qualification(e,s,t,{**u,t+'-title':dict(u[t+'-title'],text='Not the same act')}))
  self.assertEqual(g.qualification(e,s,t,u),'')
if __name__=='__main__':unittest.main()
