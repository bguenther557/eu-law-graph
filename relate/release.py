"""Pure release transactions. No credentials; the active manifest is outside the graph."""
from pathlib import Path
import base64, os, re, sys, tempfile
import publish
from publish import join_request
from graph import enc,sha,parse,require,digest,SCHEMA,ENGINE,BASE,LOCK
REPO='bguenther557/eu-law-graph'
INITIAL=digest(['baseline',BASE,LOCK,SCHEMA]);NAMES=['eu-law-graph.rl','qa.json','changes.md']

def valid(h):return type(h)==str and bool(re.fullmatch('[a-f0-9]{64}',h))
def split_request(req,chunk=320000):
    op=req['operation_id'];require(valid(op) and type(chunk)==int and chunk>0,'unsafe operation')
    b=enc(req).encode();require(0<len(b)<=64000000,'size limit');folder='requests/'+op+'/'
    parts={folder+('%05d.txt'%(i//chunk)):base64.b64encode(b[i:i+chunk])+b'\n' for i in range(0,len(b),chunk)}
    meta={'operation_id':op,'size':len(b),'sha256':sha(b),'parts':[sha(x) for x in parts.values()]}
    parts[folder+'complete.json']=(enc(meta)+'\n').encode();return parts

def transition(current, candidate):
    require(all(valid(candidate.get(k)) for k in ('operation_id','request_sha256','logical_sha256')),
            'missing identity')
    if current is None:
        require(candidate['predecessor'] is None and 'version' not in candidate, 'no predecessor')
        return 'advance'
    if current.get('operation_id') == candidate['operation_id']:
        keys = {'request_sha256', 'logical_sha256', 'predecessor'}
        if 'version' in current or 'version' in candidate:
            keys.update(('version','tag','parent_manifest_sha256','date','run_id','documents',
                         'document_key','source_sha256'))
        require(all(k in current and current[k] == candidate.get(k) for k in keys), 'operation conflict')
        return 'replay'
    require(valid(current['logical_sha256']) and current['logical_sha256'] == candidate['predecessor']
            and current['logical_sha256'] != candidate['logical_sha256'], 'stale predecessor')
    if 'version' in current or 'version' in candidate:
        require(candidate.get('parent_manifest_sha256') == sha(enc(current) + '\n')
                and isinstance(candidate.get('version'), str) and candidate.get('tag') == 'v' + candidate['version'],
                'stale release identity')
        publish.check_version(current, candidate)
    return 'advance'

def inventory(path,names):
    inv={}
    for n in names:
        require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',n) and n not in inv,'bad asset name');f=Path(path)/n;require(f.is_file() and not f.is_symlink(),'bad asset');b=f.read_bytes();require(b,'empty asset');inv[n]=dict(size=len(b),sha256=sha(b))
    return inv

def verify_files(path,inv):require(inv and inventory(path,inv)==inv,'asset integrity failure')

def check_storage(path):
    # Definitions for the pinned engine; ignore row IDs and access statistics.
    from contextlib import closing
    import graph as g
    with closing(g.connect(path)) as c:
        for query, signature in (
            ('SHOW INDEXES', '3d67352156a21eeaaec92877456c138498d3bc1878e40a58c7a9d15640415d8e'),
            ('SHOW CONSTRAINTS', 'fa5beb9efd96ec4972ecf9927db33c846659da281ddadca6d414947febecef71'),
        ):
            entries = sorted(enc({k: v for k, v in row.items()
                                  if k not in ('id', 'readCount', 'lastRead')})
                             for row in c.execute(query).fetchall())
            require(digest(entries) == signature, 'catalog drift: ' + query)


def check_overhead(actual, reference):
    require(reference > 0 and 0 < actual * 100 <= reference * 105, 'excess storage overhead')


def verify_closed(path, expected):
    import graph as g
    check_storage(path)
    require(g.open_graph(path).fingerprint() == expected, 'stored graph drift')
    with tempfile.TemporaryDirectory() as td:
        check = Path(td) / 'reference.rl'
        g.relate.Database.clone_from_bytes(path.read_bytes(), str(check))
        check_overhead(path.stat().st_size, check.stat().st_size)


def _delivery_screen(protected):
    """Look for transport locators and supplied literals, not arbitrary URLs in citations."""
    import graph as g
    import html, unicodedata
    from urllib.parse import unquote
    require(isinstance(protected, (tuple, list, set, frozenset))
            and all(type(s) is str and s for s in protected), 'invalid protected inventory')
    tokens = tuple(unicodedata.normalize('NFKC', s) for s in protected)
    local = re.compile(r'~[/\\]\.[a-z][\w-]{2}|\.config[/\\]|\$(?:home|userprofile|appdata)\b[/\\]'
                       r'|file://|[/\\](?:home|users|root)[/\\]'
                       r'|gh[ousr]_[a-z0-9]{20}|-----begin [a-z ]*private key|\bbearer\s+[a-z0-9._~-]{16}')
    escape = re.compile(r'\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|[/\\])')

    def screen(value):
        if isinstance(value, dict):
            for k, v in value.items():
                screen(k)
                screen(v)
        elif isinstance(value, (tuple, list)):
            for v in value:
                screen(v)
        elif isinstance(value, (bytes, str)):
            binary = isinstance(value, bytes)
            if binary:
                require(not any(t.encode() in value for t in protected), 'unsafe delivery content')
                value = value.decode('utf-8', 'replace').replace('\0', '')
            for _ in range(6):
                text = unicodedata.normalize('NFKC', value)
                require(not g.PRIVATE.search(text) and not local.search(text.lower())
                        and (binary or ('~/' not in text and '~\\' not in text))
                        and not any(t in text for t in tokens), 'unsafe delivery content')
                if binary:
                    break
                decoded = unquote(text) if '%' in text else text
                if '&' in decoded:
                    decoded = html.unescape(decoded)
                if '\\' in decoded:
                    decoded = escape.sub(lambda m: m[1] if len(m[1]) == 1 else chr(int(m[1][1:], 16)), decoded)
                if decoded == text:
                    break
                value = decoded
            else:
                raise ValueError('excessive delivery encoding')
    return screen


def check_delivery(path, expected, binding, *, protected=()):
    """Check a closed file against its own inventory and a separate reviewed digest.

    Callers can add exact protected literals without serializing them in the receipt.
    """
    import graph as g
    import reader
    path = Path(path)
    op, previous = binding['operation_id'], binding['predecessor']
    require(valid(expected) and binding['logical_sha256'] == expected and valid(op)
            and (previous is None or valid(previous)) and valid(binding['sha256'])
            and type(binding['size']) is int and binding['size'] > 0, 'delivery identity')
    stamp = reader._verify_file(path, binding)
    screen = _delivery_screen(protected)
    raw = path.read_bytes()
    require(len(raw) == binding['size'] and sha(raw) == binding['sha256'], 'delivery bytes changed')
    screen(raw)
    del raw
    graph = g.open_graph(path)  # recomputes the fingerprint; Release itself is excluded
    require(graph.nodes['release'] == ('Release', dict(uid='release', schema=SCHEMA, engine=ENGINE,
            logical_sha256=expected, operation_id=op, predecessor=previous or '')), 'delivery graph drift')
    screen(graph.nodes)
    screen(graph.edges)
    wrappers = {Path(p['json']).name: p for label, p in graph.nodes.values() if label == 'SourceArtifact'}
    nodes, edges = len(graph.nodes), len(graph.edges)
    del graph
    files = {}
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / 'export'
        g.export(path, out)  # public reconstruction only
        for f in out.iterdir():
            screen(f.name)
            require(f.is_file() and not f.is_symlink() and f.suffix in ('.json', '.jsonl'), 'unexpected export')
            data = f.read_bytes()
            files[f.name] = sha(data)
            if f.name in wrappers:
                desc = wrappers[f.name]
                screen(desc['prefix'] + data.decode() + desc['suffix'])
            if f.suffix == '.jsonl':
                for line in data.splitlines():
                    screen(parse(line))
            else:
                screen(parse(data))
    require(wrappers and wrappers.keys() <= files.keys() and
            {'assertions.jsonl', 'dispositions.jsonl', 'inventory.json'} <= files.keys(), 'missing export')
    require(reader._verify_file(path, binding) == stamp, 'delivery changed during inspection')
    return dict(size=binding['size'], sha256=binding['sha256'], logical_sha256=expected, operation_id=op,
                nodes=nodes, relationships=edges, wrappers=len(wrappers), exports=len(files),
                exports_sha256=digest(files))


def assemble(G,out,op,previous,request_sha,commit,expected,*,edition=None,source_file=None,batch_fields=None,notes=None):
    import graph as g
    fp=G.fingerprint();require(valid(expected) and expected==fp==G.nodes['release'][1]['logical_sha256'] and G.nodes['release'][1]['operation_id']==op,'not the reviewed graph')
    change = G.nodes['change:' + op][1]
    details = parse(change['details'])
    if previous is not None:
        require(batch_fields and edition is None and source_file is None and isinstance(notes, str)
                and change['predecessor'] == G.nodes['release'][1]['predecessor'] == previous
                and details.get('notes') == notes and isinstance(details.get('delta'), dict)
                and details['delta'].get('version') == batch_fields['version']
                and all(details.get(k) == v for k,v in batch_fields.items())
                and request_sha == batch_fields['request_sha256'], 'batch graph binding drift')
    else:
        require(batch_fields is None and notes is None, 'batch requires a predecessor')
    require(valid(op) and valid(request_sha) and re.fullmatch('[a-f0-9]{40}',commit),'operation binding');require(not out.exists(),'existing delivery');out.mkdir()
    db=out/'eu-law-graph.rl'
    if edition is None:
        require(source_file is None, 'unexpected source file')
        g.save(G,db)
    else:
        require(source_file is not None and not source_file.is_symlink(), 'missing edition asset')
        data = source_file.read_bytes()
        require(len(data)==edition['size'] and sha(data)==edition['sha256'], 'prior bytes changed')
        db.write_bytes(data)
    verify_closed(db,fp);stats=g.metrics(G);summary=details.get('summary','')
    qa={'schema':SCHEMA,'logical_sha256':fp,'operation_id':op,'baseline':BASE,'verification':'closed fresh single-file reopen; named properties and all directed relationships; graph fields reconstructed; read-only write rejected','inventory':stats}
    (out/'qa.json').write_text(g.payload(qa),encoding='utf-8');counts=stats['assertion_records']
    if previous is None:
        lines=['# EU Law Graph – Corpus migration','',summary,'','Operation: `'+op+'`','', 'Predecessor: `'+(previous or BASE)+'`','', 'Logical SHA-256: `'+fp+'`','', '## Current graph (not a statement of current law)','']
        lines += ['- '+k+': '+str(counts.get(k,0)) for k in ('confirmed','hint','open','historical')]
        lines+=['','## Baseline by source collection','']+['- '+k+': '+str(v) for k,v in sorted(stats['baseline_main_lists'].items())]
        lines+=['','No historical target is substituted with a newer version. Explicit superseded-address references are searchable as historical. The two 2025/2392 mappings preserve distinct analyses, including two differing predicates. Derived targets are not official consolidations. The pre-existing pair review for the CRA guidance and 2025/2392 omitted explicit mentions in points 139, 141, 151 and 152; no new mapping is inferred from those mentions. Some older pair records lack the underlying bounded search report. The historical judicial links lack complete two-sided anchors. Check official texts before reliance.']
        lines+=['','## Source ledger','', 'The original assessment and each later disposition remain separate. Only confirmed records project to CANONICAL_RELATION. Source mirrors and structural statements are not counted as confirmed legal relations. Official sources prevail.','']
        for key,v in sorted(stats['files'].items()):lines.append('- `'+v['path']+'`: '+', '.join(k+' '+str(n) for k,n in sorted(v['dispositions'].items())))
        lines+=['','## Change in scope','', 'No historical legal rationale is rewritten. Historical transport locators are sealed by digest; their exact values are recoverable against the pinned source only.']
        lines+=['','### Additional pinpoint review: leads only','', 'No original entry was deleted or redirected. These 17 original assessments are not projected as confirmed.','']
        for uid,(label,p) in sorted(G.nodes.items()):
            if label=='RelationAssertion' and 'prior_assessment' in parse(p['assessment']):
                lines.append('- `'+uid+'` · '+p['gap'])
        if edition is not None:
            lines = [
                '# EU Law Graph – eu-law-graph.rl', '',
                'Technical reissue: akn4eu.rl is now eu-law-graph.rl. The database bytes are identical.',
                'Update the reader before opening this edition. No change to legal content, assessments, evidence or review history.',
                'The existing legal operation and its predecessor are unchanged. Use the exact tag in current.json.',
                'Prior release: `' + edition['tag'] + '` (asset `' + str(edition['asset_id']) + '`).',
                'Prior file SHA-256: `' + edition['sha256'] + '`.',
                'Native file: ' + str(edition['size']) + ' → ' + str(db.stat().st_size) + ' bytes.',
                '', 'Original mapping change record follows.', '', '---', '',
            ] + lines
        notes = '\n'.join(lines) + '\n'
    (out/'changes.md').write_bytes(notes.encode())
    inv=inventory(out,NAMES);verify_files(out,inv)
    p=dict(schema=SCHEMA,repo=REPO,engine=ENGINE,tag='akn-'+op,operation_id=op,logical_sha256=fp,predecessor=previous,request_sha256=request_sha,commit=commit,name='eu-law-graph.rl',**inv['eu-law-graph.rl'],qa_sha256=inv['qa.json']['sha256'],assets=inv,document_key=details.get('document_key',''),source_sha256=details.get('source_sha256',''))
    if previous is not None:
        p.update(batch_fields, tag='v' + batch_fields['version'])
    if edition is not None:
        p['tag'] = 'akn-' + op + publish.EDITION_SUFFIX
        publish.check_edition(edition, p, edition['reviews'])
    receipt = check_delivery(db, expected, p)
    require(all(receipt[k] == p[k] for k in ('size', 'sha256', 'logical_sha256', 'operation_id')),
            'delivery receipt mismatch')
    screen = _delivery_screen(())
    screen((p, parse((out/'qa.json').read_bytes()), (out/'changes.md').read_bytes().decode()))
    candidate = (enc(p) + '\n').encode()
    (out/'candidate.json').write_bytes(candidate)
    publish.verify_delivery(out, sha(candidate))
    print('Delivery checked:', enc(receipt))
    return p

def first(root):
    import graph as g
    G=g.migration(root);fp=g.seal(G,INITIAL,None,{'summary':'Import all eleven instrument mappings and the corpus mapping, retaining variant, evidence, judicial, structural and review records. Separate unsupported leads, unresolved targets and confirmed assessments. No new legal findings.','source_sha256':LOCK,'document_key':'baseline'})
    return G,fp

def inactive():
    return (enc(dict(schema='akn4eu/baseline@1',commit=BASE,logical_sha256=None,active=False,source_manifest_sha256=LOCK))+'\n').encode()

def bootstrap_guard(path):
    require(path.is_file() and not path.is_symlink() and path.read_bytes()==inactive(),'expected exact inactive baseline, never replace an active graph')

def build(root, out, op, expected, commit):
    """Only a reviewed batch can advance the active immutable release."""
    import reader
    require(op not in (INITIAL, publish.COMPACT_JOB), 'historical build disabled')
    manifest, req, review, fields = publish.reviewed(root, op, expected)
    reader._manifest(manifest)
    import batch
    with tempfile.TemporaryDirectory() as td:
        path = reader.download(manifest, Path(td))
        # Verify the parent operation, Change metadata and notes as well as file bytes.
        with reader.Reader(path, manifest):
            pass
        graph = batch.extend(path, req, manifest)
    require(digest(req) == review['request_sha256'], 'batch mutated in build')
    return assemble(graph, out, op, req['predecessor'], review['request_sha256'], commit, expected,
                    batch_fields=fields, notes=req['notes'])

if __name__ == '__main__':
    require(len(sys.argv) == 4 and sys.argv[1] == 'build', 'usage: release.py build ROOT OUTPUT')
    publish.check_env(os.environ)
    print(enc(build(Path(sys.argv[2]), Path(sys.argv[3]), os.environ['OP'],
                    os.environ['EXPECTED'], os.environ['GITHUB_SHA'])))
