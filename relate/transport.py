"""Pure, stdlib-only release wire contract shared by the client and Actions."""
import datetime as dt
import hashlib
import json
import re


REPO = 'bguenther557/eu-law-graph'
BRANCH = 'main'
FLOW = '.github/workflows/akn4eu-release.yml'
COMMON = frozenset('operation expected phase head expires pointer request'.split())
CHECK = frozenset('check_run check_ticket artifact archive candidate'.split())
ACTIVATION = frozenset('publish_run publish_ticket release manifest'.split())
SEND_POLICY = 'outbound@1'
SEND_MARKER = 'Mutation sent: '
PROMOTION_COMPLETED = dt.datetime.fromisoformat('2026-12-25T16:56:45+00:00')
PROMOTION_AGE = dt.timedelta(hours=6)
MUTATIONS = {'stage': ('stage',), 'activate': ('activate',),
             'publish': ('draft', 'asset:changes.md', 'asset:eu-law-graph.rl', 'asset:qa.json',
                         'asset:manifest.json', 'publish')}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def enc(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode('utf-8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def hexed(value, count=64):
    return isinstance(value, str) and re.fullmatch(fr'[0-9a-f]{{{count}}}', value) is not None


def positive(value):
    return isinstance(value, str) and re.fullmatch(r'[1-9][0-9]{0,19}', value) is not None


def instant(value):
    need(isinstance(value, str), 'invalid deadline')
    result = dt.datetime.fromisoformat(value)
    need(result.tzinfo == dt.timezone.utc and result.isoformat() == value, 'canonical UTC deadline required')
    return result


def live(expires, now=None):
    deadline = instant(expires)
    need((now if now is not None else dt.datetime.now(dt.timezone.utc)) < deadline,
         'release authorization expired; reconcile read-only')
    return deadline


def send_fields(data):
    if 'send_policy' not in data:
        return {}
    need(data['send_policy'] == SEND_POLICY, 'unknown send policy')
    return {'send_policy': SEND_POLICY}


def build_head(fields):
    return fields.get('build_head', fields['head'])


def promotion_live(fields, now):
    if 'build_head' in fields:
        need(PROMOTION_COMPLETED <= now < PROMOTION_COMPLETED + PROMOTION_AGE,
             'original check promotion window closed; reconcile read-only')


def send_stamp(fields, ticket, action, now=None):
    """Use the sender's UTC clock at the prepared outbound call, not dispatch time."""
    need(send_fields(fields) and hexed(ticket) and action in MUTATIONS[fields['phase']],
         'current mutation authorization required')
    now = dt.datetime.now(dt.timezone.utc) if now is None else now
    stamp = now.isoformat()
    live(fields['expires'], instant(stamp))
    promotion_live(fields, now)
    return dict(ticket=ticket, action=action, sent_at=stamp)


def verify_sends(fields, ticket, sends, *, lower=None, upper=None):
    need(send_fields(fields) and type(sends) is list and sends, 'missing mutation send evidence')
    order = MUTATIONS[fields['phase']]
    previous = lower
    actions = []
    for row in sends:
        need(type(row) is dict and set(row) == {'ticket', 'action', 'sent_at'} and
             row['ticket'] == ticket and row['action'] in order, 'mutation send evidence differs from ticket')
        sent = instant(row['sent_at'])
        live(fields['expires'], sent)
        promotion_live(fields, sent)
        # GitHub run metadata is ordinarily only second-resolution.
        need((previous is None or previous <= sent) and
             (upper is None or sent.replace(microsecond=0) <= upper), 'mutation send outside run or intent')
        actions.append(order.index(row['action']))
        previous = sent
    need(actions == sorted(set(actions)) and actions[-1] == len(order)-1,
         'missing, repeated or out-of-order final mutation')
    return previous


def bind(fields):
    """The title and every verified job log commit to the actual dispatch inputs."""
    phase = fields.get('phase')
    need(phase in ('check', 'publish', 'activate'), 'invalid phase')
    expected = COMMON | (CHECK if phase != 'check' else set()) | (ACTIVATION if phase == 'activate' else set())
    if phase != 'check':
        expected = expected | send_fields(fields).keys()
        if 'build_head' in fields:
            need(send_fields(fields) and fields['build_head'] != fields['head'], 'invalid promotion heads or send policy')
            expected = expected | {'build_head'}
    need(set(fields) == expected, 'dispatch fields')
    for key in expected - {'phase', 'expires', 'send_policy'}:
        value = fields[key]
        if key in {'check_run', 'publish_run', 'release', 'artifact'}:
            ok = positive(value)
        else:
            ok = hexed(value, 40 if key in ('head', 'pointer', 'build_head') else 64)
        need(ok, 'dispatch field: ' + key)
    instant(fields['expires'])
    return sha(b'eu-law-graph/workflow-ticket@1\n' + enc(fields))


def title(op, phase, ticket=None):
    return 'EU Law Graph ' + op + ' · ' + phase + (' · ' + ticket if ticket else '')


def check_fields(fields):
    return dict({k: fields[k] for k in COMMON}, phase='check', head=build_head(fields))


def publish_fields(fields):
    target = COMMON | CHECK | ({'build_head'} if 'build_head' in fields else set())
    return dict({k: fields[k] for k in target}, phase='publish', **send_fields(fields))


def checked_file(p):
    size, physical, logical, op = (p[k] for k in ('size', 'sha256', 'logical_sha256', 'operation_id'))
    need(type(size) is int and 0 < size <= 1_073_741_824 and all(hexed(x) for x in (physical, logical, op)),
         'invalid physical receipt')
    return dict(size=size, sha256=physical, logical_sha256=logical, operation_id=op)


def inventory(files):
    return {path: dict(size=len(data), sha256=sha(data), blob=blob(data)) for path, data in files.items()}


def equal_delivery(*rows):
    need(rows and all(checked_file(r) == checked_file(rows[0]) for r in rows), 'conflicting delivery receipts')
    return checked_file(rows[0])


def activation_message(operation, ticket):
    return 'release: activate verified EU Law Graph ' + operation, 'Activation ticket: ' + ticket


def stage_message(version, operation, filename, expires=None):
    base = ('data: stage reviewed batch v' + version + ' (' + filename + ')\n\nOperation ' +
            operation + '; an immutable request is not an active graph.')
    if filename == 'complete.json':
        instant(expires)
        base += '\n\nRelease deadline: ' + expires
    return base
