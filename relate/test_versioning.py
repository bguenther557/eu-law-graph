import unittest,importlib.util
import graph as g

class Semantics(unittest.TestCase):
    def test_rules(self):
        self.assertIsNotNone(importlib.util.find_spec('versioning'), 'no enforced version')
        import versioning as v
        for new,added,removed,ontology,level in [(0,1,1,'same','3.4.6'),(0,5,0,'same','3.4.6'),(0,6,6,'same','3.5.0'),(0,0,9,'same','3.4.6'),(1,0,0,'same','3.5.0'),(10,9,0,'same','3.5.0'),(11,0,0,'additive','4.0.0'),(1,0,0,'breaking','4.0.0'),(0,0,0,'new_act_class','4.0.0'),(0,0,0,'additive','3.5.0')]:
            with self.subTest(new=new,added=added,ontology=ontology):
                self.assertEqual(v.next_version('3.4.5',10,10,new,added,removed,ontology),level)
        self.assertEqual(v.next_version('1.0.0',10,0,0,1,0,'same'),'1.1.0')
        for bad in ('1.02.3','1.2','-1.0.0','1.2.3-b'):
            with self.assertRaises(ValueError):v.next_version(bad,5,5,1,0,1,'same')
        for bad in (True,0.5,-1):
            with self.assertRaises(ValueError):v.next_version('1.0.0',5,5,bad,0,1,'same')
    def test_baseline_inventory(self):
        import versioning as v,delta
        from unittest.mock import patch
        from pathlib import Path
        m=g.parse((Path(__file__).parent.parent/'current.json').read_bytes())
        if g.sha(g.enc(m)+'\n')!=v.BASE_MANIFEST:
            self.assertTrue(hasattr(v,'baseline_policy'));return
        self.assertEqual(v.policy(None,m)[:2],('1.0.0','same'))
        with patch.dict(delta.FAMILIES,formal='amends'):
            self.assertEqual(v.policy(None,m)[1],'breaking')
        with patch.dict(delta.FAMILIES,formal=delta.FAMILIES['formal']+' new_relation'):
            self.assertEqual(v.policy(None,m)[1],'additive')

    def test_population(self):
        self.assertIsNotNone(importlib.util.find_spec('versioning'), 'no substantive inventory')
        import versioning as v
        G=g.Graph()
        for i,k in enumerate(['article_paragraph','recital','heading','chapter','annex_point','judicial_decision']):G.put('LegalUnit',str(i),type=k,text='real',ref=str(i),doc='A',local=str(i),ecli='X' if i==5 else '')
        G.put('JudicialDecision','judgment:5',ecli='X');G.put('Occurrence','o',status='confirmed');G.link('0','PART_OF','2')
        for k in ('confirmed','hint','open','historical'):G.put('RelationAssertion',k,status=k,identity=k,kind='references',src='0',dst='1',direction='directed')
        self.assertEqual(tuple(map(len,v.inventory(G))),(4,1))
        G.put('LegalUnit','extra',ref='extra',type='unregistered',text='x')
        with self.assertRaises(ValueError):v.inventory(G)
