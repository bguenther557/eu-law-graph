from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import graph as g
import publish
import release


class Edition(unittest.TestCase):
    def test_explicit_edition_requires_exact_source_pointer(self):
        self.assertTrue(hasattr(publish, 'compact_source'), 'no physical reissue guard')
        pointer = Path(__file__).resolve().parents[1] / 'current.json'
        data = pointer.read_bytes()
        if g.sha(data) == 'a51b736212ac7f588cc25beedb79e111ea1adefd5ba65f63ea170b7b7c66b114':
            original = publish.compact_source(pointer)
            self.assertEqual(original['operation_id'], release.INITIAL)
            self.assertEqual(original['release_id'], 490279413)
        else:
            with self.assertRaises(ValueError):
                publish.compact_source(pointer)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'current.json'
            path.write_bytes(data + b' ')
            with self.assertRaises(ValueError):
                publish.compact_source(path)
            with self.assertRaises(ValueError):
                release.build(Path(d), Path(d) / 'out', publish.COMPACT_JOB, 'a' * 64, 'b' * 40)
            self.assertFalse((Path(d) / 'out').exists())

    def test_exact_physical_scope(self):
        self.assertTrue(hasattr(publish, 'check_edition'), 'no identity gate')
        old = dict(operation_id='a' * 64, predecessor=None, document_key='baseline',
                   logical_sha256='c' * 64, request_sha256='d' * 64, tag='akn-'+'a'*64+'-compact1',
                   source_sha256='d' * 64, size=26001408, commit='e' * 40, sha256='8' * 64,
                   release_id=10, asset_id=11, reviews={'status':'pass'},
                   assets={'qa.json': {'sha256':'f'*64, 'size':12}})
        new = {k:v for k,v in old.items() if k not in ('release_id','asset_id','reviews')}
        new.update(tag='akn-'+'a'*64+'-compact2', size=26001408, sha256='1'*64, commit='b'*40)
        publish.check_edition(old, new, old['reviews'])
        for k, v in [('predecessor',old['logical_sha256']), ('operation_id','f'*64),
                     ('logical_sha256','e'*64), ('source_sha256','2'*64), ('tag',old['tag']),
                     ('assets',{'qa.json':{}}), ('size',27000001), ('arbitrary','x')]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                publish.check_edition(old, dict(new, **{k:v}), old['reviews'])
        with self.assertRaises(ValueError):
            publish.check_edition(old,new,{'status':'hold'})

    def test_missing_index_and_oversize_block(self):
        self.assertTrue(hasattr(release, 'check_storage'), 'no storage gate')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'test.rl'
            with g.relate.connect(str(p)) as c:
                c.execute('CREATE (:Item {uid:"1"})')
            with self.assertRaisesRegex(ValueError,'catalog'):
                release.check_storage(p)
        with self.assertRaisesRegex(ValueError, 'overhead'):
            release.check_overhead(106000,100000)
        release.check_overhead(105000,100000)

    def test_no_implicit_repack(self):
        root = Path(__file__).resolve().parents[1]
        if (root/'current.json').read_bytes() != release.inactive():
            with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError):
                release.build(root, Path(d)/'out', release.INITIAL, 'a'*64, 'b'*40)

    def test_reject_altered_current_after_upload(self):
        self.assertTrue(hasattr(publish, 'fresh_head'), 'missing isolated freshness test')
        with patch.object(publish,'api',return_value={'sha':'1'*40}):
            with self.assertRaisesRegex(ValueError, 'head drift'):
                publish.fresh_head('2'*40)

    def test_partial_upload_requires_same_file_bytes(self):
        expected = {'akn4eu.rl':{'sha256':'a'*64,'size':9911},'qa.json':{'sha256':'b'*64,'size':13}}
        row = dict(name='akn4eu.rl',size=9911,digest='sha256:'+'a'*64,state='uploaded')
        self.assertEqual(publish.remaining(expected,[row]), ['qa.json'])
        with self.assertRaises(ValueError):
            publish.remaining(expected,[dict(row,digest='sha256:'+'c'*64)])
