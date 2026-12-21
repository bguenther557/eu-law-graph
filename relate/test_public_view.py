import unittest,importlib.util
from pathlib import Path
import graph as g, release
class Public(unittest.TestCase):
 def test_locked_projection(self):
    self.assertIsNotNone(importlib.util.find_spec('public_view'),'no evidence-bound editorial projection')
    import public_view as v,versioning as sem
    root=Path(__file__).resolve().parents[1]/'base/original'
    G,fp=release.first(root);original=sem.inventory(G);quotes={k:p['quote'] for k,(l,p) in G.nodes.items() if l=='EvidenceAnchor'}
    m,d=g.baseline(root);v.apply(G);g.audit(G)
    self.assertEqual(original,sem.inventory(G));self.assertEqual(quotes,{k:p['quote'] for k,(l,p) in G.nodes.items() if l=='EvidenceAnchor'})
    self.assertTrue(any(l=='Rationale' and p['reasoning'].startswith('In VI ZR 10/24') for l,p in G.nodes.values()))
    self.assertTrue(all(not v.changed(g.enc(p)) for l,p in G.nodes.values()))
    for i,desc in enumerate(m):
        x=G.nodes['file:'+desc['blob']][1]
        if 'edition_sha256' in x:
            y=v.project(g.public_copy(d[i])[0]);self.assertEqual(x['edition_sha256'],g.sha(g.raw(x,y)))
            v.verify(y,x,desc,d[i]);self.assertRaises(ValueError,v.verify,dict(y,extra=True),x,desc,d[i])
    a=G.fingerprint();v.apply(G);self.assertEqual(a,G.fingerprint())
