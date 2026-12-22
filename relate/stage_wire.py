"""Pure dispatch and receipt contract for one prepared, public staging file."""
import datetime as dt
from pathlib import Path
import re
import runpy

WIRE = runpy.run_path(str(Path(__file__).resolve().with_name('transport.py')))
need, enc, hexed, sha, blob = (WIRE[k] for k in ('need', 'enc', 'hexed', 'sha', 'blob'))
FIELDS = WIRE['COMMON'] | {'version', 'date', 'part', 'source', 'source_parent', 'size', 'sha256', 'blob'}
VERSION = re.compile(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}')
CHUNK = 320_000
MAX_REQUEST = 64_000_000
MAX_PARTS = MAX_REQUEST // CHUNK
MAX_FILE = 500_000
WRITE_TIMEOUT = 15
SCRATCH_MESSAGE = 'transport: prepare EU Law Graph staging file'


def branch(op):
    need(hexed(op), 'invalid staging operation')
    return 'akn-stage/' + op


def paths(op, version, date, part):
    branch(op)
    need(type(version) is str and len(version) <= 64 and VERSION.fullmatch(version), 'invalid staging version')
    need(type(date) is str and dt.date.fromisoformat(date).isoformat() == date, 'invalid staging date')
    if part == 'notes':
        return f'docs/releases/{date}-v{version}.md'
    need(part in ('review.json', 'complete.json') or (type(part) is str and
         re.fullmatch(r'[0-9]{5}\.txt', part) and int(part[:5]) < MAX_PARTS), 'invalid staging part')
    return 'requests/' + op + '/' + part


def path(fields):
    return paths(*(fields[key] for key in ('operation', 'version', 'date', 'part')))


def bind(fields):
    need(type(fields) is dict and fields.keys() == FIELDS | WIRE['send_fields'](fields).keys()
         and fields['phase'] == 'stage', 'invalid stage dispatch')
    for key in ('operation', 'expected', 'request', 'sha256'):
        need(hexed(fields[key]), 'invalid stage digest')
    for key in ('head', 'pointer', 'source', 'source_parent', 'blob'):
        need(hexed(fields[key], 40), 'invalid stage object ID')
    need(fields['source'] not in (fields['source_parent'], fields['head']) and
         type(fields['size']) is int and 0 < fields['size'] <= MAX_FILE, 'invalid stage source or size')
    WIRE['instant'](fields['expires'])
    path(fields)
    return sha(b'eu-law-graph/stage-ticket@1\n' + enc(fields))


def message(fields):
    return WIRE['stage_message'](fields['version'], fields['operation'], path(fields).rsplit('/', 1)[-1], fields['expires'])


def metadata(data):
    return dict(size=len(data), sha256=sha(data), blob=blob(data))


def validate_bytes(fields, raw):
    need(type(raw) is bytes and metadata(raw) == {key: fields[key] for key in ('size', 'sha256', 'blob')},
         'staging bytes differ from ticket')


def may_send(expires, now=None):
    return WIRE['live'](expires, now)


def effect_time(fields, value):
    when = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    need(when.tzinfo == dt.timezone.utc and (WIRE['send_fields'](fields) or when < WIRE['instant'](fields['expires'])),
         'staging effect outside authorization')
    return when


def receipt(fields, commit, when, send=None):
    need(hexed(commit, 40) and commit not in (fields['head'], fields['source']), 'invalid stage commit')
    effect_time(fields, when)
    result = dict(commit=commit, parent=fields['head'], path=path(fields), blob=fields['blob'],
                  sha256=fields['sha256'], source=fields['source'], pointer=fields['pointer'], effected_at=when)
    if WIRE['send_fields'](fields):
        WIRE['verify_sends'](fields, bind(fields), [send], upper=effect_time(fields, when))
        result['send'] = send
    else:
        need(send is None, 'unexpected historical stage send evidence')
    return result
