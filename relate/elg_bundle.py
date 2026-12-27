"""Pure, byte-preserving ELG package transport, not release authorization.

The caller pins the order and index independently, rejects duplicate names before
constructing dictionaries and validates the six payloads for public use. Only the
small public projection of the proof belongs here, never the custody record.

Wire v1: concatenate in FILES order, gzip once, then standard Base64 in lines
of 800000 characters (short last line allowed), each with one LF. The canonical
UTF-8 index binds positions, exact byte lengths and SHA-256 at both boundaries.
"""
import base64
import hashlib
import io
import json
import re
import struct
import zlib


FILES = ('candidate.json', 'eu-law-graph.rl', 'qa.json', 'changes.md',
         'request.json', 'review.json', 'provenance.json')
_PROOF = {'order_id', 'operation_id', 'commit', 'logical_sha256',
          'request_sha256', 'candidate_sha256', 'parent_manifest_sha256'}
_SCHEMA = 'elg-bundle@1'
_ENCODING = 'gzip+base64'
_MAX_TOTAL = 256 * 1024**2
_MAX_REQUEST = 64_000_000
_MAX_INDEX = 65_536
_CHUNK = 600_000  # whole Base64 triplets
_HEADER = b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff'


def _gzip_limit(size):
    # Allow more than zlib's worst-case overhead, not arbitrary empty blocks.
    return size + size // 100 + 1024


_MAX_PARTS = (_gzip_limit(_MAX_TOTAL) + _CHUNK - 1) // _CHUNK


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _hex(value, length=64):
    return (type(value) is str and len(value) == length and
            re.fullmatch('[a-f0-9]+', value) is not None)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def _object(raw):
    # Byte comparison also rejects duplicate keys, alternate escapes and spacing.
    try:
        obj = json.loads(raw.decode('utf-8'))
        if type(obj) is dict and _canonical(obj) == raw:
            return obj
    except (ValueError, RecursionError):
        pass
    raise ValueError('noncanonical JSON object')


def _snapshot(order_id, items, limit):
    _require(_hex(order_id), 'invalid order')
    _require(type(items) is dict and 0 < len(items) <= limit, 'inventory')
    items = items.copy()
    _require(all(type(k) is str and type(v) is bytes and v for k, v in items.items()),
             'invalid inventory entry')
    return items


def _sizes(sizes):
    _require(sizes['request.json'] <= _MAX_REQUEST, 'request size')
    _require(sizes['provenance.json'] <= 1024, 'public proof size')
    total = sum(sizes.values())
    _require(total <= _MAX_TOTAL, 'bundle size')
    return total


def _proof(order_id, files):
    proof = _object(files['provenance.json'])
    _require(proof.keys() == _PROOF and proof['order_id'] == order_id and
             all(_hex(v, 40 if k == 'commit' else 64) for k, v in proof.items()) and
             proof['candidate_sha256'] == _sha(files['candidate.json']) and
             proof['request_sha256'] == _sha(files['request.json']), 'public proof')


def _row(name, data):
    return {'name': name, 'size': len(data), 'sha256': _sha(data)}


def _gzip(files, total, digest):
    # Explicit envelope: no runtime-dependent timestamp, OS byte or filename.
    yield _HEADER
    encoder = zlib.compressobj(6, zlib.DEFLATED, -15)
    crc = 0
    for name in FILES:
        data = memoryview(files[name])
        digest.update(data)
        crc = zlib.crc32(data, crc)
        for start in range(0, len(data), _CHUNK):
            yield encoder.compress(data[start:start + _CHUNK])
    yield encoder.flush() + struct.pack('<II', crc, total)


def pack(order_id: str, files: dict[str, bytes]) -> dict[str, bytes]:
    """Encode a validated public delivery; index.json is the last dict entry."""
    files = _snapshot(order_id, files, len(FILES))
    _require(files.keys() == set(FILES), 'file inventory')
    total = _sizes({name: len(data) for name, data in files.items()})
    _proof(order_id, files)
    digest = hashlib.sha256()
    parts = {}
    pending = bytearray()
    size = 0
    for block in _gzip(files, total, digest):
        size += len(block)
        _require(size <= _gzip_limit(total), 'gzip size')
        pending.extend(block)
        while len(pending) >= _CHUNK:
            parts[f'{len(parts):05d}.txt'] = base64.b64encode(pending[:_CHUNK]) + b'\n'
            del pending[:_CHUNK]
    if pending:
        parts[f'{len(parts):05d}.txt'] = base64.b64encode(pending) + b'\n'
    index = _canonical(dict(schema=_SCHEMA, encoding=_ENCODING, order_id=order_id,
                            size=total, sha256=digest.hexdigest(),
                            files=[_row(n, files[n]) for n in FILES],
                            parts=[_row(n, data) for n, data in parts.items()]))
    _require(len(index) <= _MAX_INDEX, 'index size')
    parts['index.json'] = index
    return parts


def _check_row(row, name):
    _require(type(row) is dict and row.keys() == {'name', 'size', 'sha256'} and
             row['name'] == name and type(row['size']) is int and row['size'] > 0 and
             _hex(row['sha256']), 'inventory row')


def _index(order_id, parts, pin):
    raw = parts.get('index.json')
    _require(raw is not None and len(raw) <= _MAX_INDEX, 'index size')
    _require(_hex(pin) and _sha(raw) == pin, 'index digest')
    index = _object(raw)
    _require(index.keys() == {'schema', 'encoding', 'order_id', 'size', 'sha256',
                              'files', 'parts'} and index['schema'] == _SCHEMA and
             index['encoding'] == _ENCODING, 'index format')
    _require(index['order_id'] == order_id, 'order mismatch')
    rows = index['files']
    _require(type(rows) is list and len(rows) == len(FILES), 'file inventory')
    for row, name in zip(rows, FILES):
        _check_row(row, name)
    size = _sizes({row['name']: row['size'] for row in rows})
    _require(type(index['size']) is int and index['size'] == size and
             _hex(index['sha256']), 'bundle metadata')
    pieces = index['parts']
    _require(type(pieces) is list and 0 < len(pieces) == len(parts) - 1, 'part inventory')
    for i, row in enumerate(pieces):
        name = f'{i:05d}.txt'
        _check_row(row, name)
        piece = parts.get(name)
        _require(piece is not None, 'part inventory')
        _require(1 < len(piece) == row['size'] <= 800_001 and
                 (i == len(pieces) - 1 or len(piece) == 800_001), 'piece size')
        _require(_sha(piece) == row['sha256'], 'part digest')
    return index


def _blocks(index, parts):
    decoder = zlib.decompressobj(31)  # verifies gzip CRC and ISIZE
    remaining = index['size']
    budget = _gzip_limit(remaining)
    for i, row in enumerate(index['parts']):
        piece = parts[row['name']]
        data = base64.b64decode(piece[:-1], validate=True)
        _require(base64.b64encode(data) + b'\n' == piece and
                 (i == len(index['parts']) - 1 or len(data) == _CHUNK), 'base64')
        budget -= len(data)
        _require(budget >= 0, 'gzip size')
        _require(i != 0 or data.startswith(_HEADER), 'gzip header')
        while data:
            _require(not decoder.eof, 'trailing gzip data')
            # Never pass max_length=0 (unbounded); allow one overrun sentinel.
            try:
                block = decoder.decompress(data, min(_CHUNK, remaining + 1))
            except zlib.error as exc:
                raise ValueError('invalid gzip stream') from exc
            _require(not decoder.unused_data, 'trailing gzip data')
            remaining -= len(block)
            _require(remaining >= 0, 'gzip overrun')
            data = decoder.unconsumed_tail
            yield block
    _require(decoder.eof and remaining == 0, 'truncated gzip stream or payload')


def unpack(order_id: str, parts: dict[str, bytes], index_sha256: str) -> dict[str, bytes]:
    """Check every binding before returning any payload. Invalid wire raises ValueError."""
    parts = _snapshot(order_id, parts, _MAX_PARTS + 1)
    index = _index(order_id, parts, index_sha256)
    files = {}
    digest = hashlib.sha256()
    target = io.BytesIO()
    for block in _blocks(index, parts):
        digest.update(block)
        view = memoryview(block)
        while view:
            row = index['files'][len(files)]
            left = row['size'] - target.tell()
            target.write(view[:left])
            view = view[left:]
            if target.tell() == row['size']:
                data = target.getvalue()
                _require(_sha(data) == row['sha256'], 'file digest')
                files[row['name']] = data
                target = io.BytesIO()
    _require(len(files) == len(FILES) and digest.hexdigest() == index['sha256'],
             'bundle digest')
    _proof(order_id, files)
    return files
