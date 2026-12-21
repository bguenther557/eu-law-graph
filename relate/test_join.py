import unittest,importlib.util
import batch,delta,graph as g

class Join(unittest.TestCase):
 def test_issue_ownership(self):
    self.assertTrue(hasattr(batch,'revision_scopes'),'no correction ownership')
    root=dict(action='corrigendum',issue_key='root',prior={'uid':'same-document/article'},sources=[{},dict(celex='32024R1774R(02)')],proposal={'incident':[{'uid':'edge'}],'before':'Article 15','after':'Article 8(2)'})
    other=dict(root,issue_key='copy',prior={'uid':'same-document/subunit'})
    linked=dict(action='replace',issue_key='link',prior={'uid':'edge'})
    distinct=dict(action='densify',issue_key='new',prior=None)
    self.assertEqual(batch.revision_scopes([root,other,linked,distinct]),{'root':'root','copy':'root','link':'root','new':'new'})
    with self.assertRaises(ValueError):batch.revision_scopes([root,root])
 def test_counts_cases_and_corrections(self):
    self.assertTrue(hasattr(batch,'admissions'),'no combined quota')
    c={'instrument':{'case_law':[{'decision':{'ecli':'ECLI:DE:X'}}]}}
    rev={'action':'corrigendum','sources':[{},dict(celex='32024R1774R(02)')]}
    self.assertEqual(batch.admissions([c],[rev,rev]),3)
    self.assertEqual(batch.admissions([c],[{'action':'source_correction'}]),2)
    self.assertEqual(batch.admissions([],[{'action':'judgment','issue_key':'ECLI:DE:X'}]),1)
 def test_reporting_source(self):
    self.assertEqual(delta.XHTML.get('32025R0301'),('36795cde-ef2b-11ef-981b-01aa75ed71a1.0006.03/DOC_1','052c6f97988fc7e0753c2fc64d7b9aa985b3aab309e4e6d7bfc54f11c4b83554'))
 def test_amended_densification(self):
    root=dict(action='corrigendum',issue_key='root',prior={'uid':'same-document/article'},sources=[{},dict(celex='32024R1774R(02)')],proposal={'incident':[],'before':'paragraphs 3 to 9','after':'paragraphs 2 to 9'})
    edge=dict(action='densify',issue_key='link',prior=None,proposal=dict(evidence=[dict(canonical_ref='same-document/article',quote='paragraphs 2 to 9')]))
    self.assertEqual(batch.revision_scopes([root,edge])['link'],'root')
    edge['proposal']['evidence'][0]['quote']='paragraphs'
    self.assertEqual(batch.revision_scopes([root,edge])['link'],'link')
 def test_citation(self):
    doc='celex:32024R2690@oj:eng';ref=doc+'/preamble-citation-2'
    with self.assertRaises(ValueError):delta.endpoint(dict(document_key=doc,canonical_ref=ref),[doc],{ref:'Unknown citation'})
    text='Having regard to Directive (EU) 2022/2555 of the European Parliament and of the Council of 14 December 2022 on measures for a high common level of cybersecurity across the Union, amending Regulation (EU) No 910/2014 and Directive (EU) 2018/1972, and repealing Directive (EU) 2016/1148 (NIS 2 Directive) (1), and in particular Articles 21(5), first subparagraph and 23(11), second subparagraph thereof,'
    self.assertEqual(delta.endpoint(dict(document_key=doc,canonical_ref=ref),[doc],{ref:text}),'preamble-legal-basis')
 def test_explicit_non_celex(self):
    self.assertTrue(hasattr(batch,'initial_scope'),'missing non-CELEX guidance')
    self.assertTrue(batch.initial_scope(delta.ENISA));self.assertFalse(batch.initial_scope('guidance:invented@final:eng'))
