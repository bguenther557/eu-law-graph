"""Exercise the build-only tool provisioner without opening network sockets."""

import hashlib
import importlib
import io
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch


class Response(io.BytesIO):
    def __init__(self, body=b'', status=200, headers=()):
        super().__init__(body)
        self.status = status
        self.headers = headers

    def getheaders(self):
        return self.headers


class InterruptedResponse(Response):
    def read(self, size):
        if self.tell():
            raise TimeoutError('simulated timeout after receiving bytes')
        return super().read(1)


class Delivery:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.requests = []

    def connect(self, host, *, timeout):
        return Connection(self, host, timeout)


class Connection:
    def __init__(self, delivery, host, timeout):
        self.delivery = delivery
        self.host = host
        self.timeout = timeout

    def request(self, method, target, *, headers):
        self.delivery.requests.append((self.host, method, target, self.timeout, headers))

    def getresponse(self):
        reply = next(self.delivery.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def close(self):
        pass


class ProvisionTests(unittest.TestCase):
    names = ('SHA256SUMS', 'SHA256SUMS.sig', 'relate-linux-amd64')
    prefix = '/relatedb/relate/releases/download/v1.7.0/'

    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('build_tool'), 'missing build provisioner')
        self.tool = importlib.import_module('build_tool')
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.scratch = root / 'scratch'
        self.scratch.mkdir()
        self.fixture = root / 'fixtures'
        self.fixture.mkdir()
        key = self.fixture / 'test_signing_key'
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', key],
                       check=True, timeout=10)
        self.signers = b'relate-release ' + key.with_suffix('.pub').read_bytes()
        self.binary = b'harmless offline test bytes (not executed)\n'

    def signed_fixture(self, version='v1.7.0', checksum=None):
        checksum = checksum or hashlib.sha256(self.binary).hexdigest()
        manifest = self.fixture / 'SHA256SUMS'
        manifest.write_text(f'# relate-release-version: {version}\n{checksum}  {self.names[2]}\n',
                            encoding='ascii')
        subprocess.run(['ssh-keygen', '-Y', 'sign', '-f', self.fixture / 'test_signing_key',
                        '-n', 'relate-release', manifest], check=True, timeout=10,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return (manifest.read_bytes(), manifest.with_suffix('.sig').read_bytes(), self.binary)

    def provision(self, pins, replies, scratch=None):
        assets = {name: (len(data), hashlib.sha256(data).hexdigest())
                  for name, data in zip(self.names, pins, strict=True)}
        delivery = Delivery(replies)
        self.delivery = delivery
        with patch.object(self.tool, 'ASSETS', assets), \
             patch.object(self.tool, 'ALLOWED_SIGNERS', self.signers), \
             patch.object(self.tool.http.client, 'HTTPSConnection', delivery.connect):
            return self.tool.provision(scratch or self.scratch)

    def test_verified_cli_is_executable_only_in_private_scratch(self):
        fixture = self.signed_fixture()
        executable = self.provision(fixture, [Response(data) for data in fixture])
        self.assertEqual(self.scratch, executable.parent.parent)
        self.assertTrue(executable.is_absolute())
        self.assertEqual(self.names[2], executable.name)
        self.assertEqual(self.binary, executable.read_bytes())
        self.assertEqual(0o500, stat.S_IMODE(executable.stat().st_mode))
        self.assertEqual(0o700, stat.S_IMODE(executable.parent.stat().st_mode))
        self.assertEqual([('github.com', 'GET', self.prefix + name) for name in self.names],
                         [request[:3] for request in self.delivery.requests])

    def test_wrong_version_in_validly_signed_manifest_is_rejected(self):
        fixture = self.signed_fixture(version='v1.7.1')
        with self.assertRaisesRegex(self.tool.ProvisionError, 'signed version'):
            self.provision(fixture, [Response(data) for data in fixture])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_wrong_binary_hash_in_validly_signed_manifest_is_rejected(self):
        fixture = self.signed_fixture(checksum='1' * 64)
        with self.assertRaisesRegex(self.tool.ProvisionError, 'signed binary checksum'):
            self.provision(fixture, [Response(data) for data in fixture])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_signature_failure_with_matching_pins_removes_all_staged_files(self):
        fixture = self.signed_fixture()
        tampered = (fixture[0].replace(b'v1.7.0', b'v1.7.1'), *fixture[1:])
        with patch.object(Path, 'chmod', side_effect=AssertionError('chmod before verification')), \
             self.assertRaisesRegex(self.tool.ProvisionError, 'signature verification failed'):
            self.provision(tampered, [Response(data) for data in tampered])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_https_redirect_reaches_only_official_asset_hosts(self):
        fixture = self.signed_fixture()
        hops = [Response(status=302, headers=[('Location', f'https://{host}/asset?foo=bar')])
                for host in ('release-assets.githubusercontent.com', 'objects.githubusercontent.com')]
        self.provision(fixture, [*hops, *(Response(data) for data in fixture)])
        self.assertEqual(self.delivery.requests[1][:3],
                         ('release-assets.githubusercontent.com', 'GET', '/asset?foo=bar'))
        self.assertEqual(self.delivery.requests[2][:3],
                         ('objects.githubusercontent.com', 'GET', '/asset?foo=bar'))
        for _, _, _, timeout, headers in self.delivery.requests:
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, 30)
            self.assertEqual(headers, {'Accept-Encoding': 'identity'})

    def test_prohibited_redirects_are_not_requested(self):
        fixture = self.signed_fixture()
        prohibited = (
            'https://release-assets.githubusercontent.com.example.org/asset',
            'http://release-assets.githubusercontent.com/asset',
            'https://release-assets.githubusercontent.com@evil.example/asset',
            'https://release-assets.githubusercontent.com:8443/asset',
            'https://release-assets.githubusercontent.com\\@evil.example/asset',
            'https://release-assets.githubusercontent.com/asset#fragment',
            'https://github.com/other/releases/download/v1/asset',
            '/unbound',
        )
        for location in prohibited:
            with self.subTest(location=location), tempfile.TemporaryDirectory(dir=self.scratch) as root:
                with self.assertRaisesRegex(self.tool.ProvisionError, 'prohibited redirect'):
                    self.provision(fixture, [Response(status=302, headers=[('Location', location)])], root)
                self.assertEqual(1, len(self.delivery.requests))
                self.assertFalse(list(Path(root).iterdir()))

    def test_ambiguous_redirect_is_rejected(self):
        fixture = self.signed_fixture()
        target = ('Location', 'https://release-assets.githubusercontent.com/asset')
        with self.assertRaisesRegex(self.tool.ProvisionError, 'prohibited redirect'):
            self.provision(fixture, [Response(status=302, headers=[target, target])])
        self.assertEqual(1, len(self.delivery.requests))
        self.assertFalse(list(self.scratch.iterdir()))

    def test_redirect_loop_hits_hop_limit(self):
        fixture = self.signed_fixture()
        target = ('Location', 'https://release-assets.githubusercontent.com/asset')
        with self.assertRaisesRegex(self.tool.ProvisionError, 'redirect limit'):
            self.provision(fixture, [Response(status=302, headers=[target]) for _ in range(10)])
        self.assertEqual(4, len(self.delivery.requests))
        self.assertFalse(list(self.scratch.iterdir()))

    def test_http_failure_aborts_without_trying_more_assets(self):
        fixture = self.signed_fixture()
        with self.assertRaisesRegex(self.tool.ProvisionError, 'HTTP status 503'):
            self.provision(fixture, [Response(status=503)])
        self.assertEqual(1, len(self.delivery.requests))
        self.assertFalse(list(self.scratch.iterdir()))

    def test_interrupted_download_cleans_up_previously_verified_assets(self):
        fixture = self.signed_fixture()
        with self.assertRaisesRegex(self.tool.ProvisionError, 'relate-linux-amd64: download failed'):
            self.provision(fixture, [Response(fixture[0]), Response(fixture[1]),
                                     InterruptedResponse(fixture[2])])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_short_body_is_rejected_without_a_content_length(self):
        fixture = self.signed_fixture()
        with self.assertRaisesRegex(self.tool.ProvisionError, 'pinned size'):
            self.provision(fixture, [Response(fixture[0][:-1])])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_overlong_body_is_rejected_without_a_content_length(self):
        fixture = self.signed_fixture()
        with self.assertRaisesRegex(self.tool.ProvisionError, 'exceeds pinned size'):
            self.provision(fixture, [Response(fixture[0] + b'x')])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_unexpected_content_length_is_rejected_before_body_read(self):
        fixture = self.signed_fixture()
        response = Response(fixture[0], headers=[('Content-Length', str(len(fixture[0]) + 1))])
        with patch.object(response, 'read', side_effect=AssertionError('body was read')), \
             self.assertRaisesRegex(self.tool.ProvisionError, 'Content-Length'):
            self.provision(fixture, [response])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_encoded_response_is_rejected(self):
        fixture = self.signed_fixture()
        response = Response(fixture[0], headers=[('Content-Encoding', 'gzip')])
        with self.assertRaisesRegex(self.tool.ProvisionError, 'Content-Encoding'):
            self.provision(fixture, [response])
        self.assertFalse(list(self.scratch.iterdir()))

    def test_same_size_corruption_of_each_asset_fails_its_pin(self):
        fixture = self.signed_fixture()
        for index, name in enumerate(self.names):
            with self.subTest(name=name), tempfile.TemporaryDirectory(dir=self.scratch) as root:
                data = fixture[index]
                corrupted = bytes([data[0] ^ 1]) + data[1:]
                replies = [*(Response(blob) for blob in fixture[:index]), Response(corrupted)]
                with self.assertRaisesRegex(self.tool.ProvisionError, 'SHA-256 mismatch'):
                    self.provision(fixture, replies, root)
                self.assertFalse(list(Path(root).iterdir()))

    def test_non_linux_x86_64_does_not_download(self):
        fixture = self.signed_fixture()
        for os_name, machine in (('darwin', 'x86_64'), ('linux', 'aarch64')):
            with self.subTest(os=os_name, machine=machine), \
                 tempfile.TemporaryDirectory(dir=self.scratch) as root, \
                 patch('sys.platform', os_name), patch('platform.machine', return_value=machine):
                with self.assertRaisesRegex(self.tool.ProvisionError, 'Linux x86-64'):
                    self.provision(fixture, [], root)
                self.assertEqual([], self.delivery.requests)
                self.assertFalse(list(Path(root).iterdir()))


if __name__ == '__main__':
    unittest.main()
