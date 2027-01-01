"""Build a reviewed native batch once, or verify its exact delivery offline.

The caller authenticates the parent, order, build commit and, on transfer, the
independently pinned package index. A self-consistent package is not authority.
"""
from functools import wraps
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import batch
import controller
import delta
import graph as g
import judgments
import provenance
import publish
import reader
import release
import revisions
import successor
import versioning


_DB = publish.ASSETS[0]
_DELIVERY = ('candidate.json', *publish.ASSETS)
_FILES = (*_DELIVERY, 'request.json', 'review.json', 'provenance.json')


def _validate_shape(function):
    # Native validators also index nested data directly. Keep malformed input
    # separate from I/O, engine and process failures, which must propagate.
    @wraps(function)
    def checked(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (KeyError, IndexError, AttributeError, TypeError, RecursionError, OverflowError) as exc:
            raise ValueError('malformed package data') from exc
    return checked


def _enc(value):
    return g.enc(value).encode()


def _object(raw, end=b''):
    g.require(type(raw) is bytes, 'expected bytes')
    value = g.parse(raw)
    g.require(type(value) is dict and _enc(value) + end == raw, 'noncanonical object')
    return value


def _inputs(parent, request, commit, order):
    manifest = reader._manifest(_object(parent, b'\n'))
    g.require(type(commit) is str and re.fullmatch('[0-9a-f]{40}', commit)
              and release.valid(order) and request.get('run_id') == order
              and request.get('operation_id') not in (order, manifest['operation_id'],
                                                       release.INITIAL, publish.COMPACT_JOB),
              'build or order identity')
    batch.validate(request, manifest)
    publish.check_version(manifest, request)
    return manifest


def _proof(raw, candidate):
    proof = {k: candidate[k] for k in ('commit', 'operation_id', 'logical_sha256',
                                       'request_sha256', 'parent_manifest_sha256')}
    return _enc(dict(proof, order_id=candidate['run_id'], candidate_sha256=g.sha(raw)))


def _checkout(root, parent, request, review):
    # Only validated dates, versions and operation digests enter these paths.
    (root / 'current.json').write_bytes(parent)
    parts = release.split_request(request)
    parts['requests/' + request['operation_id'] + '/review.json'] = review
    parts[batch.notes_path(request)] = request['notes'].encode()
    for key, data in parts.items():
        path = root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def _inventory(qa, graph, candidate):
    expected = dict(schema=g.SCHEMA, logical_sha256=candidate['logical_sha256'],
                    operation_id=candidate['operation_id'], baseline=g.BASE,
                    verification='closed fresh single-file reopen; named properties and all directed '
                                 'relationships; graph fields reconstructed; read-only write rejected',
                    inventory=g.metrics(graph))
    # The engine need not return rows in the producer's insertion order.
    g.require(_enc(qa) == _enc(expected), 'QA inventory drift')


def _member(replay, member, artifact, record):
    instrument, cross = member['instrument'], member['cross']
    key = member['document_key']
    expected = dict(document_key=key, source_sha256=member['source_sha256'], artifact=artifact,
                    request_sha256=g.digest(member), operation_id=member['operation_id'],
                    summary='Added ' + key + ' including instrument, case-law audit, two-way pair assessments and review decisions.',
                    instrument=len(instrument['canonical_edges']), pairs=len(cross['pairs']),
                    cross=len(cross['edges']), open=len(cross['unresolved']), rejected=len(cross['rejected']))
    g.require(_enc(record) == _enc(expected), 'member binding drift')
    for i, attribution in enumerate(instrument['metadata']['source_attributions']['records']):
        origin = f'o:{artifact}:/instrument/metadata/source_attributions/records/{i}'
        uid = 'meta:' + origin
        source = replay.node('SourceManifestation', uid)
        g.require(source == dict(uid=uid, origin=origin, details=g.enc(attribution),
                                 sha256=attribution['source_sha256'], url=attribution['official_url']),
                  'member source drift')
        replay.links(uid, 'ORIGIN', [origin], 'member source link drift')
    for group in ('nodes', 'headings', 'case_law'):
        for i, unit in enumerate(instrument[group]):
            record = replay.node('LegalUnit', unit['canonical_ref'])
            origin = f'o:{artifact}:/instrument/{group}/{i}'
            g.require(record['origin'] == origin and record['doc'] == member['document_key']
                      and record['local'] == unit['id'] and record['type'] == unit['type']
                      and record['text'] == unit['text'] and record['locator'] == unit['locator']
                      and all(g.parse(record['details']).get(k) == unit[k] for k in successor.STATUTE if k in unit),
                      'member unit drift')
    for group, rows in (('instrument/canonical_edges', instrument['canonical_edges']),
                        ('cross/edges', member['cross']['edges'])):
        for i, edge in enumerate(rows):
            occ = replay.occurrence(artifact, f'/{group}/{i}')
            row = replay.node('RelationAssertion', occ['revision'])
            ends = [edge[k + '_canonical_ref'] if group.startswith('instrument/')
                    else edge[k]['canonical_ref'] for k in ('source', 'target')]
            g.require(row['status'] == 'confirmed' and row['content_sha256'] == g.digest(edge)
                      and [row['src'], row['dst']] == ends and row['kind'] == edge['relation']
                      and row['reasoning'] == edge['reasoning'] and row['edge_id'] == edge['edge_id']
                      and row['effect'] == edge['legal_effect'] and row['direction'] == edge['directionality']
                      and row['mode'] == edge['assertion_mode'] and row['scope'] == edge['scope']
                      and row['family'] == edge.get('relation_family', edge.get('family'))
                      and row['details'] == g.enc({k: v for k, v in edge.items()
                                                  if k not in ('reasoning', 'evidence', 'evidence_anchors', 'verification_quotes')}),
                      'member edge drift')
            replay.original(row, occ)


def _recover(db, graph, manifest, req, candidate):
    # Recover the member files and both event streams *from this file*, never
    # substitute members supplied by the request. New sources are append-only.
    op = req['operation_id']
    label, change = graph.nodes['change:' + op]
    g.require(label == 'Change' and change['operation_id'] == op
              and change['predecessor'] == req['predecessor'], 'change identity')
    reader._batch_change(candidate, [change])
    details = g.parse(change['details'])
    keys = set('document_key source_sha256 parent_manifest_sha256 version date run_id issues notes '
               'qa lane ontology documents members delta request_sha256 revision_order revision_scopes '
               'revisions_sha256 artifact summary'.split())
    g.require(details.keys() - {'editorial_translations'} == keys and change['details'] == g.enc(details),
              'unexpected change fields')
    desc, data = g.recover(db)
    start = len(data) - len(req['changes'])
    g.require(start >= 0 and _enc(data[start:]) == _enc(req['changes']), 'member inventory')
    actual = {item['operation_id']: item for item in data[start:]}
    del data
    recovered = controller.recover_order(graph, op, actual, g.reviewed_rows(graph))
    g.require(_enc(recovered) == _enc(req) and details['artifact'] == op
              and details['revision_order'] == [x['issue_key'] for x in req['revisions']]
              and details['summary'] == req['notes'].split('## TL;DR\n', 1)[1].strip().split('\n\n', 1)[0],
              'order readback mismatch')
    edits = revisions.history(graph)
    replay = provenance.Replay(provenance.GraphAccess(graph), edits)
    removed = {'change:' + op}
    for item, source, record in reversed(list(zip(req['changes'], desc[start:], details['members'], strict=True))):
        key, blob = item['document_key'], source['blob']
        g.require(source == g.source('change-' + item['operation_id'] + '.json', item), 'member artifact drift')
        _member(replay, item, blob, record)
        removed.update(('file:' + blob, 'expr:' + key, 'act:' + key.split('@')[0]))
        # Undo later admissions to check this member in its actual registry.
        prior = revisions._mapping_rewind(graph, removed, [])
        registry = successor.registered(prior)
        g.require(delta.work(key) not in {delta.work(k) for k in registry}, 'duplicate work')
        judgments.validate_member(prior, item, req['predecessor'], registry)
        del prior
    del replay
    # Use the same undo operation as mapping-history validation. No forward
    # replay, generation, save, clone or second seal is needed for verification.
    edits = [e for e in edits if e['operation_id'] == op]
    removed.update(e['uid'] for e in edits)
    removed.update(e['uid'] for e in judgments.history(graph) if e['operation_id'] == op)
    previous = revisions._mapping_rewind(graph, removed, edits)
    g.require(previous.fingerprint() == req['predecessor'], 'predecessor fingerprint drift')
    prior = previous.nodes['change:' + manifest['operation_id']][1]
    g.require(prior['operation_id'] == manifest['operation_id'] and prior['predecessor'] == (manifest['predecessor'] or ''),
              'predecessor change drift')
    if 'version' in manifest:
        reader._batch_change(manifest, [prior])
    g.require(not any(label == 'Change' and g.parse(row['details']).get('run_id') == req['run_id']
                      for label, row in previous.nodes.values()), 'run already released')
    for event in edits:
        revisions._validate(previous, event['request'], req['predecessor'])
    version, level, contract = versioning.policy(previous, manifest, [x['document_key'] for x in details['documents']])
    measured = versioning.measure(versioning.inventory(previous), versioning.inventory(graph),
                                  version, level, consolidated=versioning.consolidated(graph, req['revisions']))
    g.require(_enc(details['ontology']) == _enc(contract) and _enc(details['delta']) == _enc(measured)
              and measured['version'] == req['version'], 'version delta mismatch')


@_validate_shape
def verify(files: dict[str, bytes], parent: bytes, commit: str, order: str, *, protected=()) -> dict:
    """Check a closed candidate without a network call, generator or release IDs."""
    g.require(type(files) is dict, 'package type')
    files = files.copy()
    g.require(files.keys() == set(_FILES) and all(type(k) is str and type(v) is bytes and v
                                                for k, v in files.items())
              and len(files['request.json']) <= 64_000_000
              and sum(map(len, files.values())) <= 256 * 1024**2, 'package inventory')
    req = _object(files['request.json'])
    manifest = _inputs(parent, req, commit, order)
    review = _object(files['review.json'])
    raw = files['candidate.json']
    p = _object(raw, b'\n')
    g.require(release.transition(manifest, p) == 'advance', 'not a successor')
    publish.admit(p, review)
    proof = _object(files['provenance.json'])
    g.require(_proof(raw, p) == files['provenance.json'], 'provenance mismatch')
    qa = g.parse(files['qa.json'])
    g.require(type(qa) is dict and g.payload(qa).encode() == files['qa.json'], 'QA encoding')
    screen = release._delivery_screen(protected)
    screen((req, review, p, proof, qa, files['changes.md']))
    with TemporaryDirectory() as folder:
        root = Path(folder)
        _checkout(root, parent, req, files['review.json'])
        out = root / 'delivery'
        out.mkdir()
        for name in _DELIVERY:
            (out / name).write_bytes(files[name])
        publish.verify_delivery(out, g.sha(raw))
        publish.verify_batch_delivery(root, out, p, commit, req['operation_id'], review['logical_sha256'])
        db = out / _DB
        release.check_storage(db)
        receipt = release.check_delivery(db, review['logical_sha256'], p, protected=protected)
        g.require(all(receipt[k] == p[k] for k in ('size', 'sha256', 'logical_sha256', 'operation_id')),
                  'delivery receipt mismatch')
        graph = g.open_graph(db)
        _inventory(qa, graph, p)
        _recover(db, graph, manifest, req, p)
        publish.verify_delivery(out, g.sha(raw))
    return p


@_validate_shape
def produce(parent_db: Path, parent: bytes, request: dict, commit: str, order: str,
            out: Path, *, protected=()) -> dict[str, bytes]:
    """Use a local pinned parent. Reserve one new destination; never retry a build.

    Callers must reserve the order durably before entry. A failed destination
    is not reusable. Only a successful return yields a verified seven-file set.
    """
    g.require(not out.exists() and not out.is_symlink(), 'existing delivery')
    g.require(type(request) is dict, 'expected batch')
    raw = _enc(request)
    g.require(len(raw) <= 64_000_000, 'request size')
    req = _object(raw)
    g.require(req == request, 'non-JSON batch')
    manifest = _inputs(parent, req, commit, order)
    release._delivery_screen(protected)(req)
    controller.check(parent_db, manifest)
    graph = batch.extend(parent_db, req, manifest)
    g.require(_enc(req) == raw, 'batch mutated in build')
    op = req['operation_id']
    expected = graph.fingerprint()
    first, second = map(g.digest, req['qa']['aggregate'])
    review = _enc(dict(operation_id=op, logical_sha256=expected, request_sha256=g.sha(raw),
                       status='pass', qa1=first, qa2=second))
    out.mkdir(mode=0o700)
    with TemporaryDirectory(dir=out.parent) as folder:
        root = Path(folder)
        _checkout(root, parent, req, review)
        _, _, _, fields = publish.reviewed(root, op, expected)
        stage = root / 'delivery'
        candidate = release.assemble(graph, stage, op, req['predecessor'], g.sha(raw), commit,
                                     expected, batch_fields=fields, notes=req['notes'])
        del graph
        g.require(publish.verify_delivery(stage, g.sha(_enc(candidate) + b'\n')) == candidate,
                  'assembly mismatch')
        for name in _DELIVERY:
            path = stage / name
            path.chmod(0o600)
            os.link(path, out / name)
    files = {name: (out / name).read_bytes() for name in _DELIVERY}
    files.update({'request.json': raw, 'review.json': review,
                  'provenance.json': _proof(files['candidate.json'], candidate)})
    verify(files, parent, commit, order, protected=protected)
    return files

