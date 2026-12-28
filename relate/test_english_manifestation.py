"""Pin the English Official Journal manifestation, not a language-slot pattern."""
import unittest
import delta

class Manifestation(unittest.TestCase):
    def test_exact_english(self):
        key='celex:32026R1755@oj:eng'
        url=delta.CELLAR+'b8c9e6d4-849c-11f1-bf5e-01aa75ed71a1.0006.03/DOC_1'
        delta.official(key,url)
        self.assertEqual(delta.XHTML['32026R1755'][1], '93f8564657516539ac692fb02d3de91b4dfb42958906c4f5909db39fc384f45f')
        for k,u in ((key,url+'?x=1'),(key,url.replace('.0006.','.0001.')),(key.replace('eng','deu'),url),(key.replace('1755','1756'),url)):
            with self.subTest(key=k,url=u),self.assertRaises(ValueError):delta.official(k,u)
        with self.assertRaisesRegex(ValueError,'source_sha256'):
            delta.release(dict(document_key=key,official_url=url,source_sha256='0'*64),[],{})
    def test_only_exact_passive_citations_in_verbatim_columns(self):
        from unittest.mock import patch
        key='commission-guidance:C2025-5052-FINAL@final:eng'
        url,h,_=delta.FINAL_GUIDANCE[key]
        ref='https://example.invalid/printed-\nreference'
        row=dict(document_key=key,official_url=url,source_sha256=h,text='See '+ref+'.')
        before=delta.digest(row)
        with patch.dict(delta._PDF_CITATIONS,{key:frozenset([delta.sha(' '.join(ref.split()))])}):
            delta.public_json(row,change_evidence=True)
            self.assertEqual(delta.digest(row),before)
            for change in (dict(text=ref+'?other'),dict(text=ref+'/x'),dict(text=ref+' https://other.invalid'),
                           dict(reasoning=ref),dict(source_sha256='0'*64),dict(official_url=url+'#'),
                           dict(document_key='commission-guidance:C2025-5053-FINAL@final:eng')):
                with self.subTest(field=next(iter(change))),self.assertRaisesRegex(ValueError,'unsafe text'):
                    delta.public_json(dict(row,**change),change_evidence=True)
            with self.assertRaises(ValueError):delta.public_json(row)
