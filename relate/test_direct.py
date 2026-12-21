import errno, unittest, os, tempfile, subprocess
from pathlib import Path
from unittest.mock import patch
import graph as g
from reader import Reader

def sample():
    obj = {'x': [{'reasoning': 'Original\nδ', 'edge_id': 'same', 'data': i} for i in range(50)]}
    G = g.Graph()
    g.decompose(G, g.source('scratch.md', obj), obj, {}, 0)
    return G

class Guard(unittest.TestCase):

    def test_no_intermediate_rl(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'final.rl'
            G = sample()
            with patch.object(g, 'store', wraps=g.store) as save:
                g.save(G, target)
            self.assertEqual(save.call_args.args[1].name, 'work-store')
            self.assertEqual(list(Path(td).iterdir()), [target])
            g.check_file(target, G)

    def test_no_inherited_settings_and_no_adoption(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'NOT_FOR_RELATE': 'marker'}):
            with patch.object(g.relate, 'connect', wraps=g.relate.connect) as connections, patch('subprocess.run', wraps=subprocess.run) as proc:
                g.save(sample(), Path(td) / 'final.rl')
            self.assertEqual(connections.call_args_list[0].kwargs.get('create'), 'must_not_exist')
            self.assertEqual(proc.call_args.kwargs['env'].get('DO_NOT_TRACK'), '1')
            self.assertNotIn('NOT_FOR_RELATE', proc.call_args.kwargs['env'])

    def test_no_extra_files(self):

        def fake(cmd, **kwargs):
            target = Path(cmd[-1])
            target.touch()
            target.with_suffix('.other').touch()
        with tempfile.TemporaryDirectory() as td, patch('subprocess.run', side_effect=fake):
            with self.assertRaisesRegex(ValueError, 'clone output'):
                g.save(sample(), Path(td) / 'final.rl')
            self.assertFalse(list(Path(td).iterdir()))

    def test_missing_tool_fails_closed(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'AKN_RELATE_CLI': ''}):
            with self.assertRaisesRegex(ValueError, 'CLI missing'):
                g.save(sample(), Path(td) / 'final.rl')
            self.assertFalse(list(Path(td).iterdir()))

    def test_changed_tool_fails_closed(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'AKN_RELATE_CLI': str(Path(__file__).resolve())}):
            with self.assertRaisesRegex(ValueError, 'CLI integrity'):
                g.save(sample(), Path(td) / 'final.rl')
            self.assertFalse(list(Path(td).iterdir()))

    def test_failed_clone_never_published(self):
        with tempfile.TemporaryDirectory() as td, patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, 'clone')):
            with self.assertRaises(subprocess.CalledProcessError):
                g.save(sample(), Path(td) / 'final.rl')
            self.assertFalse(list(Path(td).iterdir()))

    def test_invalid_product(self):
        with tempfile.TemporaryDirectory() as td, patch('subprocess.run', return_value=None):
            with self.assertRaisesRegex(ValueError, 'clone output'):
                g.save(sample(), Path(td) / 'final.rl')
            self.assertFalse(list(Path(td).iterdir()))

    def test_timed_out_clone_never_published(self):
        def timeout(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b'partial')
            raise subprocess.TimeoutExpired(cmd, kwargs['timeout'])

        with tempfile.TemporaryDirectory() as td, patch('subprocess.run', side_effect=timeout):
            with self.assertRaises(subprocess.TimeoutExpired):
                g.save(sample(), Path(td) / 'final.rl')
            self.assertFalse(list(Path(td).iterdir()))

    def test_clone_out_of_space_never_published(self):
        def no_space(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b'partial')
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

        with tempfile.TemporaryDirectory() as td, patch('subprocess.run', side_effect=no_space):
            with self.assertRaises(OSError) as exc:
                g.save(sample(), Path(td) / 'final.rl')
            self.assertEqual(exc.exception.errno, errno.ENOSPC)
            self.assertFalse(list(Path(td).iterdir()))

    def test_reader_rejects_same_length_corruption_before_open(self):
        G = sample()
        logical = G.fingerprint()
        operation = 'test-direct'
        G.put('Release', 'release:test-direct', logical_sha256=logical, operation_id=operation)
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'final.rl'
            g.save(G, target)
            data = target.read_bytes()
            manifest = dict(schema=g.SCHEMA, engine=g.ENGINE, repo='bguenther557/eu-law-graph',
                            tag='test-direct', release_id=1, asset_id=2, name='eu-law-graph.rl',
                            size=len(data), sha256=g.sha(data), logical_sha256=logical,
                            predecessor=None, operation_id=operation, qa_sha256='a' * 64,
                            assets={'eu-law-graph.rl':dict(size=len(data),sha256=g.sha(data)),
                                    'qa.json':dict(sha256='a'*64,size=1),'changes.md':dict(sha256='c'*64,size=1)},
                            commit='b' * 40)
            with patch.dict(os.environ, {'AKN_RELATE_CLI': ''}), patch('subprocess.run', side_effect=AssertionError('unexpected CLI')):
                with Reader(target, manifest):
                    pass
                corrupt = Path(td) / 'corrupt.rl'
                corrupt.write_bytes(bytes([data[0] ^ 1]) + data[1:])
                self.assertEqual(corrupt.stat().st_size, manifest['size'])
                with patch.object(g.relate, 'connect', side_effect=AssertionError('unexpected database open')):
                    with self.assertRaisesRegex(ValueError, 'Asset SHA-256 mismatch'):
                        Reader(corrupt, manifest)
