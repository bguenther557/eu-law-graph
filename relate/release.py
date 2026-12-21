"""Pure release transactions. No credentials; the active manifest is outside the graph."""
from pathlib import Path
import base64, json, os, re, sys, tempfile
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

def join_request(root,op):
    require(valid(op),'unsafe operation');root=Path(root);p=root/'requests'/op
    require(not (root/'requests').is_symlink() and not p.is_symlink() and not (p/'complete.json').is_symlink(),'unsafe path')
    m=parse((p/'complete.json').read_bytes());require(set(m)=={'operation_id','size','sha256','parts'} and m['operation_id']==op and type(m['size'])==int and 0<m['size']<=64000000 and 0<len(m['parts'])<=500,'bad request manifest')
    want={'%05d.txt'%i for i in range(len(m['parts']))}|{'complete.json'};require({f.name for f in p.iterdir()} in (want,want|{'review.json'}) and not (p/'review.json').is_symlink(),'request inventory')
    data=bytearray()
    for i,h in enumerate(m['parts']):
        part=p/('%05d.txt'%i);require(not part.is_symlink() and part.is_file() and part.stat().st_size<=500000,'part path');b=part.read_bytes();require(sha(b)==h,'part hash');data.extend(base64.b64decode(b.rstrip(b'\n'),validate=True))
    b=bytes(data);require(len(b)==m['size'] and sha(b)==m['sha256'],'request hash');req=parse(b);require(req['operation_id']==op and enc(req).encode()==b,'request identity');return req

def transition(current,candidate):
    require(valid(candidate['operation_id']) and valid(candidate['request_sha256']) and valid(candidate['logical_sha256']),'missing identity')
    if current is None:require(candidate['predecessor'] is None,'no predecessor');return 'advance'
    if current.get('operation_id')==candidate['operation_id']:
        require(all(current[k]==candidate[k] for k in ('request_sha256','logical_sha256','predecessor')),'operation conflict');return 'replay'
    require(valid(current['logical_sha256']) and current['logical_sha256']==candidate['predecessor'] and current['logical_sha256']!=candidate['logical_sha256'],'stale predecessor');return 'advance'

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


def assemble(G,out,op,previous,request_sha,commit,expected,*,edition=None,source_file=None):
    import graph as g
    fp=G.fingerprint();require(valid(expected) and expected==fp==G.nodes['release'][1]['logical_sha256'] and G.nodes['release'][1]['operation_id']==op,'not the reviewed graph')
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
    verify_closed(db,fp);stats=g.metrics(G);details=parse(G.nodes['change:'+op][1]['details']);summary=details.get('summary','')
    qa={'schema':SCHEMA,'logical_sha256':fp,'operation_id':op,'baseline':BASE,'verification':'closed fresh single-file reopen; named properties and all directed relationships; graph fields reconstructed; read-only write rejected','inventory':stats}
    (out/'qa.json').write_text(g.payload(qa),encoding='utf-8');counts=stats['assertion_records']
    lines=['# EU Law Graph – '+('Corpus migration' if not previous else 'New expression'),'',summary,'','Operation: `'+op+'`','', 'Predecessor: `'+(previous or BASE)+'`','', 'Logical SHA-256: `'+fp+'`','', '## Current graph (not a statement of current law)','']
    lines += ['- '+k+': '+str(counts.get(k,0)) for k in ('confirmed','hint','open','historical')]
    lines+=['','## Baseline by source collection','']+['- '+k+': '+str(v) for k,v in sorted(stats['baseline_main_lists'].items())]
    lines+=['','No historical target is substituted with a newer version. Explicit superseded-address references are searchable as historical. The two 2025/2392 mappings preserve distinct analyses, including two differing predicates. Derived targets are not official consolidations. The pre-existing pair review for the CRA guidance and 2025/2392 omitted explicit mentions in points 139, 141, 151 and 152; no new mapping is inferred from those mentions. Some older pair records lack the underlying bounded search report. The historical judicial links lack complete two-sided anchors. Check official texts before reliance.']
    lines+=['','## Source ledger','', 'The original assessment and each later disposition remain separate. Only confirmed records project to CANONICAL_RELATION. Source mirrors and structural statements are not counted as confirmed legal relations. Official sources prevail.','']
    for key,v in sorted(stats['files'].items()):lines.append('- `'+v['path']+'`: '+', '.join(k+' '+str(n) for k,n in sorted(v['dispositions'].items())))
    lines+=['','## Change in scope','', 'No historical legal rationale is rewritten. Historical transport locators are sealed by digest; their exact values are recoverable against the pinned source only.']
    if not previous:
        lines+=['','### Additional pinpoint review: leads only','', 'No original entry was deleted or redirected. These 17 original assessments are not projected as confirmed.','']
        for uid,(label,p) in sorted(G.nodes.items()):
            if label=='RelationAssertion' and 'prior_assessment' in parse(p['assessment']):
                lines.append('- `'+uid+'` · '+p['gap'])
    if previous:
        lines+=['','### New mapping decisions','']
        for uid,(label,p) in sorted(G.nodes.items()):
            if label=='RelationAssertion' and p['origin'].startswith('o:'+details['artifact']+':'):
                lines+=['- `'+uid+'` '+p['status']+' · `'+p['kind']+'` from `'+p['src']+'` to `'+p['dst']+'`.','', '    '+p['reasoning'].replace('\n','\n    '),'']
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
    (out/'changes.md').write_text('\n'.join(lines)+'\n',encoding='utf-8');inv=inventory(out,NAMES);verify_files(out,inv)
    p=dict(schema=SCHEMA,repo=REPO,engine=ENGINE,tag='akn-'+op,operation_id=op,logical_sha256=fp,predecessor=previous,request_sha256=request_sha,commit=commit,name='eu-law-graph.rl',**inv['eu-law-graph.rl'],qa_sha256=inv['qa.json']['sha256'],assets=inv,document_key=details.get('document_key',''),source_sha256=details.get('source_sha256',''))
    if edition is not None:
        import publish
        p['tag'] = 'akn-' + op + publish.EDITION_SUFFIX
        publish.check_edition(edition, p, edition['reviews'])
    (out/'candidate.json').write_text(enc(p)+'\n',encoding='utf-8');return p

def first(root):
    import graph as g
    G=g.migration(root);fp=g.seal(G,INITIAL,None,{'summary':'Import all eleven instrument mappings and the corpus mapping, retaining variant, evidence, judicial, structural and review records. Separate unsupported leads, unresolved targets and confirmed assessments. No new legal findings.','source_sha256':LOCK,'document_key':'baseline'})
    return G,fp

def inactive():
    return (enc(dict(schema='akn4eu/baseline@1',commit=BASE,logical_sha256=None,active=False,source_manifest_sha256=LOCK))+'\n').encode()

def bootstrap_guard(path):
    require(path.is_file() and not path.is_symlink() and path.read_bytes()==inactive(),'expected exact inactive baseline, never replace an active graph')

def build(root,out,op,expected,commit):
    import publish
    require(valid(op) and valid(expected), 'bad operation')
    current = root / 'current.json'
    if op == publish.COMPACT_JOB:
        import reader, graph as g
        old = publish.compact_source(current)
        review = parse((root/'requests'/INITIAL/'review.json').read_bytes())
        require(old['operation_id'] == INITIAL and expected == old['logical_sha256']
                and old['reviews'] == review, 'wrong compact request')
        publish.admit(old, review)
        # The active immutable asset, not the historical sources alone, is authoritative.
        G, fp = first(root)
        require(fp == expected, 'reconstruction drift')
        with tempfile.TemporaryDirectory() as td:
            prior = reader.download(old, Path(td))
            check_storage(prior)
            g.check_file(prior, G)
            g.recover(prior)
            return assemble(G, out, INITIAL, None, LOCK, commit, expected, edition=old, source_file=prior)
    review = parse((root/'requests'/op/'review.json').read_bytes())
    prev = None
    if op==INITIAL:
        bootstrap_guard(current);request_sha=LOCK
        publish.admit(dict(operation_id=op,logical_sha256=expected,request_sha256=request_sha),review)
        G,_=first(root)
    else:
        import reader,graph as g,successor
        req=join_request(root,op);request_sha=digest(req);manifest=parse(current.read_bytes());prev=manifest['logical_sha256']
        require(req['predecessor']==prev and op!=manifest['operation_id'],'stale or replayed request')
        publish.admit(dict(operation_id=op,logical_sha256=expected,request_sha256=request_sha),review)
        require([digest(item) for item in req['qa']['aggregate']]==[review['qa1'],review['qa2']],'review report drift')
        with tempfile.TemporaryDirectory() as td:
            path=reader.download(manifest,Path(td));require(sha(Path(path).read_bytes())==manifest['sha256'],'predecessor bytes')
            G=successor.extend(path,req)
    return assemble(G,out,op,prev,request_sha,commit,expected)

if __name__=='__main__':
    require(len(sys.argv)==4 and sys.argv[1]=='build','usage: release.py build ROOT OUTPUT');print(enc(build(Path(sys.argv[2]),Path(sys.argv[3]),os.environ['OP'],os.environ['EXPECTED'],os.environ['GITHUB_SHA'])))
