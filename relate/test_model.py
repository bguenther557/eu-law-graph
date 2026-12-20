import unittest, graph as g
class ModelTests(unittest.TestCase):
 def test_no_conflation(self):
  self.assertTrue(hasattr(g,'materialize'),'No occurrence to projection linker')
  docs=[{'metadata':{},'canonical_edges':[dict(edge_id='same',source='x',target='y',reasoning='distinct '+str(i),relation='references',confidence='high',status='accepted',legal_effect='none_asserted',assertion_mode='analytical',evidence_anchors=[{'role':k,'quote_verbatim':'verbatim','quote_sha256':g.sha('verbatim')} for k in ('source','target')])], 'nodes':[{'id':'x','text':'verbatim'},{'id':'y','text':'verbatim'}]} for i in range(2)]
  m=[g.source(str(i)+'.md',x) for i,x in enumerate(docs)];units={};aliases={};decisions={}
  for i,d in enumerate(docs):
   for j,l in enumerate(('x','y')):
    ref=str(i)+'/'+l;aliases[i,l]=ref;units[ref]=dict(i=i,ptr='/nodes/'+str(j),local=l,type='paragraph',text='verbatim',locator=l,doc=str(i))
   decisions[i,'/canonical_edges/0']=dict(src='x',dst='y',status='confirmed',why='test')
  G=g.materialize(docs,m,units,aliases,[],[],decisions)
  self.assertEqual(len([e for e in G.edges if e[1]=='CANONICAL_RELATION']),2)
  self.assertEqual({p['reasoning'] for l,p in G.nodes.values() if l=='Rationale'},{'distinct 0','distinct 1'})
  units['0/y']['text']='changed'
  G=g.materialize(docs,m,units,aliases,[],[],decisions)
  self.assertEqual([p['status'] for l,p in G.nodes.values() if l=='RelationAssertion'],['hint','confirmed'])
  del aliases[1,'y'];G=g.materialize(docs,m,units,aliases,[],[],decisions)
  self.assertEqual([p['status'] for l,p in G.nodes.values() if l=='RelationAssertion'],['hint','open'])
  self.assertFalse(any(k=='CANONICAL_RELATION' for s,k,t,p in G.edges))
 def test_no_private_transport_metadata(self):
  self.assertTrue(hasattr(g,'public_copy'),'No release privacy preflight')
  x={'metadata':{'config_path':'/tmp/hidden','field':None},'list':[{'reasoning':'原本'}]};y,b=g.public_copy(x);self.assertEqual(y['list'],x['list']);self.assertNotIn('hidden',str(y));self.assertEqual(len(b),1);self.assertEqual(g.restore_fields(y,b,x),x)
  with self.assertRaises(ValueError):g.public_copy({'reasoning':'/tmp/hidden'})
if __name__=='__main__':unittest.main()
