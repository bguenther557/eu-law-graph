import unittest, tempfile
from pathlib import Path
import graph as g

def sample():
    obj = {'records': [{'id': k, 't': 'Artikel ' + str(k) + '\nß', 'review': ['a', None, False, [], {'~a/b': k}]} for k in range(1500)]}
    G = g.Graph()
    source = g.source('sample.md', obj)
    g.decompose(G, source, obj, {}, 0)
    return (G, source, obj)

class Compact(unittest.TestCase):

    def test_no_large_construction_container_in_output(self):
        G, source, obj = sample()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p = d / 'final.rl'
            g.save(G, p)
            only = p.stat().st_size
            self.assertEqual(list(d.iterdir()), [p])
            g.check_file(p, G)
            self.assertEqual(g.recover(p), ([source], [obj]))
            clone = d / 'check.rl'
            g.relate.Database.clone_from_bytes(p.read_bytes(), str(clone))
            self.assertLessEqual(only, clone.stat().st_size + 8192, 'published construction capacity')
            before = g.sha(p.read_bytes())
            with self.assertRaises(ValueError):
                g.save(G, p)
            self.assertEqual(g.sha(p.read_bytes()), before)
