"""Synthetic transaction tests. Test evidence is not admissible for publication."""
from pathlib import Path
import unittest,tempfile,importlib.util
import graph as g, test_delta as f, test_successor as s
from unittest.mock import patch
from copy import deepcopy

def example(h,m):
    changes=[]
    for guide in (False,True):
        c=f.example(guide);c['predecessor']=h
        for prior in changes:
            pair=deepcopy(c['cross']['pairs'][0]);pair['document_pair']=sorted([prior['document_key'],c['document_key']]);c['cross']['pairs'].append(pair)
        changes.append(f.review(c))
    r=dict(schema='akn4eu/batch@1',run_id='a'*64,document_key='batch:'+'a'*64,source_sha256=g.digest([x['source_sha256'] for x in changes]),parent_manifest_sha256=g.sha(g.enc(m)+'\n'),predecessor=h,lane='weekly',changes=changes,revisions=[],date='2027-01-03',version='3.0.0',issues={x['document_key']:n+1 for n,x in enumerate(changes)},notes='# v3.0.0\n\n## TL;DR\n\nTwo test instruments, #1 and #2.\n\nThe .rl file and all other repository content are AI-generated.\n')
    return seal(r)

def seal(r):
    import batch as b
    prev=None;reports=[]
    for n in (1,2):
        obj=dict(round=n,reviewer='independent-'+str(n),subject_sha256=b.subject(r),previous_sha256=prev,outcome='pass',checks=dict.fromkeys(b.CHECKS,'pass'),report='Checked test evidence and omissions '+str(n))
        reports.append(obj);prev=g.digest(obj)
    r['qa']={'aggregate':reports};r['operation_id']=f.digest(r,'operation_id');return r

class Transaction(unittest.TestCase):
 def test_two_in_one(self):
    self.assertIsNotNone(importlib.util.find_spec('batch'),'no aggregate operation')
    import batch as b,versioning as v
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/'before.rl';h=s.Successor().base(db)
        m=dict(logical_sha256=h,operation_id='f'*64,sha256=g.sha(db.read_bytes()),version='2.0.0',tag='v2.0.0')
        r=example(h,m)
        with patch.object(v,'policy',return_value=('2.0.0','same',{})):
            G=b.extend(db,r,m)
            self.assertEqual(G.nodes['release'][1]['predecessor'],h)
            self.assertEqual(g.metrics(G)['labels']['Change'],2)
            self.assertEqual(g.metrics(G)['labels']['PairReview'],5)
            self.assertEqual(len(b.documents(r)),2)
            import controller,release
            parts=Path(d)/'transport';meta=controller.prepare(db,r,parts,m)
            self.assertEqual(release.join_request(parts,r['operation_id']),r)
            self.assertEqual(meta['logical_sha256'],G.fingerprint())
            self.assertEqual((parts/b.notes_path(r)).read_text(),r['notes'])
            out=Path(d)/'result.rl';g.save(G,out);self.assertEqual(g.open_graph(out).fingerprint(),G.fingerprint())
            for field,value in [('version','2.0.1'),('changes',[]),('changes',r['changes']*3),('lane','special'),('issues',{}),('parent_manifest_sha256','2'*64),('notes','TL;DR'),('date','2027-02-31')]:
                bad=seal(dict(r,**{field:value}))
                with self.subTest(field=field),self.assertRaises(ValueError):b.extend(db,bad,m)
            for mod in (lambda x:x['qa']['aggregate'][1].update(reviewer='independent-1'),lambda x:x['changes'].reverse(),lambda x:x['changes'][0]['instrument']['nodes'][0].update(text='invented'),lambda x:x['changes'][0]['publication'].update(public=False)):
                x=deepcopy(r);mod(x);x['operation_id']=f.digest(x,'operation_id')
                with self.assertRaises(ValueError):b.extend(db,x,m)
            with self.assertRaises(ValueError):b.extend(out,r,m)
