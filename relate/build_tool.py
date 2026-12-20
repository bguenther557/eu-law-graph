"""Provision the pinned Relate CLI only for the unprivileged release build."""

import argparse
import hashlib
import http.client
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit


VERSION = 'v1.7.0'
RELEASE_PATH = f'/relatedb/relate/releases/download/{VERSION}/'
BINARY = 'relate-linux-amd64'
# Upstream release asset byte counts are also hard download limits.
ASSETS = {
    'SHA256SUMS': (544, '0f43db532cb610760f7d2296fdbf625610dc83182df6e505bbb76e35d8a5ff59'),
    'SHA256SUMS.sig': (310, 'be0dc6b1be7cd510dce7e93f2ce9b1989ef5a282478c862e2b3c9344ee4a7ff5'),
    BINARY: (51845208, '9568b11f59f7755b77d0d4cb631d221cddedec65c47a3e3d287fa5d2dd5ca1e1'),
}
# Pinned independently of the downloads (upstream release-signing-key.pub).
ALLOWED_SIGNERS = (
    b'relate-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIHgv/GHY5mtv/HopH/J/T7KrTT7eOVFEG2ueT4iRKwbK relate-release\n'
)
HTTP_TIMEOUT = 15
MAX_REDIRECTS = 3
ASSET_HOSTS = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


class ProvisionError(RuntimeError):
    pass


def header_values(response, name):
    return [value for key, value in response.getheaders() if key.lower() == name.lower()]


def redirect_target(response, name):
    locations = header_values(response, 'Location')
    try:
        if len(locations) == 1:
            location = locations[0]
            if (len(location) <= 8192 and '\\' not in location and '#' not in location
                    and all('!' <= character <= '~' for character in location)):
                url = urlsplit(location)
                if (url.scheme == 'https' and url.netloc in ASSET_HOSTS
                        and url.path.startswith('/') and not url.path.startswith('//')):
                    return url.netloc, url.path + ('?' + url.query if url.query else '')
    except ValueError:
        pass
    raise ProvisionError(f'{name}: prohibited redirect')


def save_response(response, root, name, size, expected):
    lengths = header_values(response, 'Content-Length')
    if lengths and lengths != [str(size)]:
        raise ProvisionError(f'{name}: unexpected Content-Length')
    encodings = header_values(response, 'Content-Encoding')
    if encodings and [v.lower() for v in encodings] != ['identity']:
        raise ProvisionError(f'{name}: unexpected Content-Encoding')
    transfers = header_values(response, 'Transfer-Encoding')
    if transfers and (lengths or [v.lower() for v in transfers] != ['chunked']):
        raise ProvisionError(f'{name}: unexpected Transfer-Encoding')
    if header_values(response, 'Content-Range'):
        raise ProvisionError(f'{name}: unexpected Content-Range')

    digest = hashlib.sha256()
    remaining = size
    with (root / name).open('xb') as output:
        while chunk := response.read(min(1024 * 1024, remaining + 1)):
            remaining -= len(chunk)
            if remaining < 0:
                raise ProvisionError(f'{name}: exceeds pinned size')
            digest.update(chunk)
            output.write(chunk)
    if remaining or digest.hexdigest() != expected:
        raise ProvisionError(f'{name}: pinned size or SHA-256 mismatch')


def download(root, name, size, expected):
    host, target = 'github.com', RELEASE_PATH + name
    for hop in range(MAX_REDIRECTS + 1):
        connection = http.client.HTTPSConnection(host, timeout=HTTP_TIMEOUT)
        try:
            connection.request('GET', target, headers={'Accept-Encoding': 'identity'})
            with connection.getresponse() as response:
                if response.status == 200:
                    save_response(response, root, name, size, expected)
                    return
                if response.status not in (301, 302, 303, 307, 308):
                    raise ProvisionError(f'{name}: unexpected HTTP status {response.status}')
                if hop >= MAX_REDIRECTS:
                    raise ProvisionError(f'{name}: redirect limit reached')
                host, target = redirect_target(response, name)
        except (OSError, http.client.HTTPException):
            raise ProvisionError(f'{name}: download failed') from None
        finally:
            connection.close()


def verify_manifest(root):
    with (root / 'allowed_signers').open('xb') as signers:
        signers.write(ALLOWED_SIGNERS)
    try:
        with (root / 'SHA256SUMS').open('rb') as manifest:
            subprocess.run(
                ['ssh-keygen', '-Y', 'verify', '-f', 'allowed_signers', '-I', 'relate-release',
                 '-n', 'relate-release', '-s', 'SHA256SUMS.sig'],
                stdin=manifest, cwd=root, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=15,
            )
    except (OSError, subprocess.SubprocessError):
        raise ProvisionError('Relate release signature verification failed') from None
    lines = (root / 'SHA256SUMS').read_bytes().split(b'\n')
    if lines[0] != f'# relate-release-version: {VERSION}'.encode('ascii'):
        raise ProvisionError('unexpected signed version')
    suffix = f'  {BINARY}'.encode('ascii')
    if [line for line in lines if line.endswith(suffix)] != [ASSETS[BINARY][1].encode('ascii') + suffix]:
        raise ProvisionError('unexpected signed binary checksum')


def provision(scratch):
    if sys.platform != 'linux' or platform.machine() != 'x86_64':
        raise ProvisionError('Relate CLI provisioning requires Linux x86-64')
    root = Path(tempfile.mkdtemp(prefix='relate-cli-', dir=Path(scratch).resolve(strict=True)))
    try:
        for name, (size, sha256) in ASSETS.items():
            download(root, name, size, sha256)
        verify_manifest(root)
        executable = root / BINARY
        executable.chmod(0o500)
        return executable
    except BaseException:
        shutil.rmtree(root)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scratch', type=Path)
    args = parser.parse_args()
    try:
        print(provision(args.scratch))
    except (ProvisionError, OSError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
