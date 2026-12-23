"""EU Law Graph Relate ledger. All input identifiers are data, never Cypher syntax."""
from __future__ import annotations
import collections, hashlib, json, math, os, re, sys, tempfile
from pathlib import Path
from importlib.metadata import version
import relate

SCHEMA='akn4eu/relate@1'
BASE='8088ea1a49ba457d2cd384ad3d7b93f1623d9e6a'
LOCK='d1fca0307821aabbb96f5c0d84e194c631350adf5cfd45918bb2f337b9ba845c'
ENGINE='1.7.0'

def require(v, msg):
    if not v: raise ValueError(msg)

def enc(obj): return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def sha(b): return hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def digest(o): return sha(enc(o))
def blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def parse(b):
    def strict(pairs):
        x=dict(pairs); require(len(x)==len(pairs),'duplicate JSON key');return x
    def number(x):
        f=float(x);require(math.isfinite(f),'non-finite');return f
    if isinstance(b,bytes): b=b.decode('utf-8')
    return json.loads(b,object_pairs_hook=strict,parse_constant=number,parse_float=number)

def payload(d): return json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
def raw(m,d): return (m['prefix']+payload(d)+m['suffix']).encode()
def source(name,d,prefix='',suffix=''):
    p=payload(d).encode(); b=prefix.encode()+p+suffix.encode(); start=len(prefix.encode())
    return dict(source='original/'+name,blob=blob(b),source_size=len(b),source_sha256=sha(b),json='json/'+Path(name).stem+'.json',json_size=len(p),json_sha256=sha(p),start=start,end=start+len(p),prefix=prefix,suffix=suffix)

def locked():
    b=Path(__file__).with_name('baseline.json').read_bytes();require(sha(b)==LOCK,'baseline lock drift'); a=parse(b)
    # This is the original source identity in the sealed migration record, not a remote endpoint.
    require(a['commit']==BASE and a['repository']=='bguenther557/AKN4EU' and len(a['mappings'])==12,'invalid baseline');return a['mappings']

def baseline(root):
    m=locked(); ds=[];root=Path(root)
    expected={r['source'][9:] for r in m}
    require({p.name for p in root.glob('*.md') if p.name!='README.md'}==expected,'unexpected mapping inventory')
    for r in m:
        f=root/r['source'][9:]; require(f.is_file() and not f.is_symlink(),'invalid mapping input'); b=f.read_bytes()
        require(len(b)==r['source_size'] and sha(b)==r['source_sha256'] and blob(b)==r['blob'],'input drift '+f.name)
        a,z=r['start'],r['end']; d=parse(b[a:z]); s=source(f.name,d,b[:a].decode(),b[z:].decode());require(all(s[k]==v for k,v in r.items()) and raw(s,d)==b,'source roundtrip '+f.name);r.update(s);ds.append(d)
    return m,ds

class Graph:
    def __init__(self): self.nodes={};self.edges=[]
    def put(self,label,uid,**p):
        require(uid and uid not in self.nodes,'duplicate uid '+str(uid));self.nodes[uid]=(label,dict(uid=uid,**p));return uid
    def link(self,s,rel,t,**p):self.edges.append((s,rel,t,p))
    def fingerprint(self):
        # A logical release is independent of page layout and internal row numbers.
        h=hashlib.sha256()
        for k in sorted(self.nodes):
            if self.nodes[k][0]!='Release':h.update((enc(self.nodes[k])+'\n').encode())
        for e in sorted(self.edges,key=enc):h.update((enc(e)+'\n').encode())
        return h.hexdigest()

def esc(s): return str(s).replace('~','~0').replace('/','~1')
def at(d,p):
    if not p:return d
    require(p.startswith('/'),'invalid pointer')
    for x in p[1:].split('/'):
        require(not re.search('~(?![01])',x),'bad escape')
        if isinstance(d,list):
            require(re.fullmatch('0|[1-9][0-9]*',x),'bad array index');d=d[int(x)]
        else:d=d[x.replace('~1','/').replace('~0','~')]
    return d

def occ(m,p):return 'o:'+m['blob']+':'+p

def decompose(g,m,d,decisions,i):
    # One row per container, scalar cells keyed by ordered field / list position.
    # No mapping-JSON blobs: typed cells, empty containers and explicit parent edges.
    aid=g.put('SourceArtifact','file:'+m['blob'],ordinal=i,path=m['source'][9:],commit=BASE if i<12 else '',profile=d.get('contract_profile',''),schema=d.get('schema',''),**m)
    def visit(x,p,parent,idx):
        uid=occ(m,p); obj=isinstance(x,dict); vals=[]; fields=[]; children=[]
        it=x.items() if obj else enumerate(x)
        for n,(k,v) in enumerate(it):
            if obj:fields.append(k)
            if type(v) in (dict,list):children.append((n,v,p+'/'+esc(k)));vals.append('')
            else:vals.append(enc(v))
        src=x if obj else {}; decision=decisions.get((i,p),{})
        reason=src.get('reasoning',src.get('reason',''))
        if not reason and '/excluded_or_pending_candidates/' in p:
            reason=src.get('rationale') or src.get('exclusion_reason') or src.get('note') or ''
        reason=reason if type(reason)==str else enc(reason)
        g.put('Occurrence',uid,artifact=m['blob'],ptr=p,status=decision.get('status','preserved'),why=decision.get('why','ordered source fields'),links=enc(decision.get('links',[])),reasoning=reason,shape='object' if obj else 'array',names=fields,cells=vals,edge_id=str(src.get('edge_id','')))
        g.link(parent,'HAS_FIELD',uid,position=idx)
        for pos,child,q in children:visit(child,q,uid,pos)
    visit(d,'',aid,0)

LABELS='SourceArtifact Occurrence LegalAct LegalExpression LegalUnit HistoricalExpression HistoricalUnit HistoricalAssertion JudicialDecision SourceManifestation RelationAssertion EvidenceAnchor Rationale ReviewDecision AnalysisRun Change Release PairReview Comparison Attribution'.split()
TYPES='HAS_FIELD SOURCE TARGET CANONICAL_RELATION PART_OF EXPRESSION HISTORICAL_EXPRESSION MAPPING_EVENT UNIT ORIGIN ANCHOR REASON REVIEW MANIFESTATION PARTNER DECISION ATTRIBUTION PROJECTS REFERS_TO DERIVED_FROM ANALYSIS ANCHORS_IN'.split()

def store(g,path):
    require(version('relate-db') == ENGINE and not path.exists()
            and not path.is_symlink()
            and (path.suffix == '.rl' or path.name == 'work-store'),
            'engine or target')
    by=collections.defaultdict(list);rels=collections.defaultdict(list)
    for label,row in g.nodes.values():
        require(label in LABELS,'label');by[label].append(row)
    for s,k,t,p in g.edges:
        require(k in TYPES and s in g.nodes and t in g.nodes,'dangling '+str((s,k,t))[:300]);rels[k].append(dict(s=s,t=t,p=p))
    c = relate.connect(str(path), create='must_not_exist')
    def send(q,rows):
        for start in range(0,len(rows),500):c.execute('UNWIND $rows AS row '+q,{'rows':rows[start:start+500]})
    try:
        c.execute('CREATE CONSTRAINT unique_item FOR (n:Item) REQUIRE n.uid IS UNIQUE')
        for label,rows in by.items():send('CREATE (n:Item:'+label+') SET n = row',rows)
        for kind,rows in rels.items():send('MATCH (a:Item {uid:row.s}) MATCH (b:Item {uid:row.t}) CREATE (a)-[r:'+kind+']->(b) SET r = row.p',rows)
        for label,col in [('LegalUnit','celex'),('LegalUnit','locator'),('LegalUnit','ecli'),('LegalUnit','doc'),('RelationAssertion','identity'),('RelationAssertion','origin'),('Occurrence','artifact')]:
            c.execute('CREATE INDEX idx_'+label+'_'+col+' FOR (n:'+label+') ON (n.'+col+')')
        c.commit()
    finally:c.close()

def connect(path):
    path=Path(path);require(path.is_file() and not path.is_symlink() and path.stat().st_size>0 and version('relate-db')==ENGINE,'missing/invalid graph or engine');return relate.connect(str(path), read_only=True)

def rows(c,sql):
    cursor=c.execute(sql)
    while True:
        chunk=cursor.fetchmany(1000)
        if not chunk:break
        yield from chunk

def check_file(path,g):
    c=connect(path); seen=set();expected=collections.Counter((s,k,t,enc(props)) for s,k,t,props in g.edges)
    try:
        for x in rows(c,'MATCH (n) RETURN labels(n) AS l,properties(n) AS p'):
            y=x['p'];uid=y['uid'];require(uid not in seen and uid in g.nodes,'node inventory');seen.add(uid);l,p=g.nodes[uid]
            require(sorted(x['l'])==sorted(['Item',l]) and enc(y)==enc(p),'node drift '+uid)
        require(seen==g.nodes.keys(),'missing graph records')
        for x in rows(c,'MATCH (a)-[r]->(b) RETURN a.uid AS s,b.uid AS t,type(r) AS k,properties(r) AS p'):
            key=x['s'],x['k'],x['t'],enc(x['p']);require(expected[key]>0,'unexpected relationship '+str(key)[:300]);expected[key]-=1
        require(not any(expected.values()),'missing relationship')
        try:c.execute('CREATE (:WriteProbe)')
        except Exception as ex:require('WriteOnReadOnlyAccessDatabase' in str(ex),'unexpected read-only error')
        else:raise ValueError('write was allowed')
    finally:c.close()

def recover(path):
    c=connect(path); m=[];docs=[];data={}
    try:
        for x in rows(c,'MATCH (n:SourceArtifact) RETURN properties(n) AS p ORDER BY n.ordinal'):
            p=x['p'];require(p['ordinal']==len(m),'artifact order');m.append({k:v for k,v in p.items() if k not in ('ordinal','path','uid','commit','profile','schema')})
        for r in rows(c,"MATCH (n:Occurrence) WHERE n.shape <> 'scalar' RETURN n.uid AS id,n.artifact AS file,n.ptr AS ptr,n.shape AS shape,n.names AS names,n.cells AS cells"):
            key=(r['file'],r['ptr']);require(key not in data and r['id']=='o:'+key[0]+':'+key[1],'occurrence conflict');data[key]=(r['shape'],r['names'],r['cells'])
    finally:c.close()
    def rebuild(b,p):
        shape,names,cells=data.pop((b,p));obj=shape=='object';require((obj and len(names)==len(cells) and len(set(names))==len(names)) or (shape=='array' and not names),'field order')
        vals=[parse(v) if v else rebuild(b,p+'/'+esc(names[n] if obj else n)) for n,v in enumerate(cells)]
        return dict(zip(names,vals)) if obj else vals
    for a in m:
        d=rebuild(a['blob'],''); orig=source(a['source'][9:],d,a['prefix'],a['suffix'])
        if 'edition' in a:
            from public_view import DIGEST
            require(len(docs)<12 and a['edition']==DIGEST and a['edition_sha256']==orig['source_sha256'] and all(a[k]==v for k,v in locked()[len(docs)].items()),'edited view drift')
            require(all(at(d,p)=='withheld:sha256:'+h for p,h in parse(a.get('sealed','{}')).items()),'commitment drift')
        elif 'sealed' in a:
            require(a.get('public_view_sha256')==orig['source_sha256'] and all(at(d,p)=='withheld:sha256:'+h for p,h in parse(a['sealed']).items()),'public view drift')
            require(all(a[k]==v for k,v in locked()[len(docs)].items()),'original lock drift')
        else: require(orig==a,'source hash or byte offset drift')
        docs.append(d)
    require(m and not data,'unclaimed occurrences');return m,docs

CLI_SHA256 = '9568b11f59f7755b77d0d4cb631d221cddedec65c47a3e3d287fa5d2dd5ca1e1'

def save(g, path):
    import subprocess
    path = Path(path)
    require(path.suffix == '.rl' and not path.exists()
            and not path.is_symlink(), 'refuse overwrite')
    cli = os.environ.get('AKN_RELATE_CLI', '')
    require(cli, 'CLI missing')
    exe = Path(cli)
    require(exe.is_absolute() and exe.is_file() and not exe.is_symlink()
            and sha(exe.read_bytes()) == CLI_SHA256, 'CLI integrity')
    with tempfile.TemporaryDirectory(dir=path.parent) as wd:
        stage = Path(wd).resolve()
        src = stage / 'work-store'
        store(g, src)
        single = stage / 'check'
        single.mkdir()
        p = single / 'graph.rl'
        subprocess.run([str(exe), 'clone', str(src), str(p)],
                       check=True, timeout=300, cwd=stage,
                       env={'HOME': str(stage), 'PATH': '/usr/bin:/bin',
                            'TMPDIR': str(stage), 'DO_NOT_TRACK': '1'})
        require(list(single.iterdir()) == [p] and p.is_file()
                and not p.is_symlink(), 'clone output')
        check_file(p, g)
        recover(p)
        os.link(p, path)

# Protect only private transport locators. The baseline's pointers and original
# digests remain the recovery contract; no free-text substitution in legal data.
PRIVATE=re.compile(r'(?:docs|drive)\.google\.com|/opt/data/|/tmp/|@gmail\.com|github_pat_|ghp_|^manifestation-drive-markdown-1[\w-]{25,}$',re.I)
LOCATOR={'config_path','internal_qa_report','case_law_qa_report','active_config_path','authoritative_pdf','authoritative_text_extraction','secondary_ingest','source_file_ref','source_file_url','id','official_url','source_url','file_id','drive_pdf_id','drive_layer2_id','user_supplied_url','pdf_path','raw_markdown_path'}
def public_copy(x):
    sealed={}
    def visit(a,p,k):
        if type(a)==dict:return {n:visit(v,p+'/'+esc(n),n) for n,v in a.items()}
        if type(a)==list:return [visit(v,p+'/'+str(j),str(j)) for j,v in enumerate(a)]
        if type(a)==str and (PRIVATE.search(a) or k in {'drive_pdf_id','drive_layer2_id','source_file_ref','file_id'} and re.fullmatch(r'1[\w-]{30,34}',a)):
            require(k in LOCATOR and p.startswith(('/metadata/','/source_manifestations/','/source_attribution_ledger/')),'private or unapproved data in '+p)
            sealed[p]=sha(a);return 'withheld:sha256:'+sealed[p]
        return a
    return visit(x,'',''),sealed

def restore_fields(pub,sealed,base):
    def visit(a,p):
        if p in sealed:
            v=at(base,p);require(sha(v)==sealed[p] and a=='withheld:sha256:'+sealed[p],'locator commitment mismatch');return v
        if type(a)==dict:return {k:visit(v,p+'/'+esc(k)) for k,v in a.items()}
        if type(a)==list:return [visit(v,p+'/'+str(j)) for j,v in enumerate(a)]
        return a
    return visit(pub,'')

def seal_wrapper(desc,ident):
    require(re.fullmatch(r'1[\w-]{30,34}',ident),'unexpected locator format')
    lines=desc['prefix'].splitlines(keepends=True);seals=[]
    for pos,line in enumerate(lines):
        if ident not in line:continue
        require(line.startswith(('source_file_ref:', '- User-supplied Drive source:')) and line.count(ident)==1,'unapproved wrapper substitution')
        seals.append({'line':pos,'offset':line.index(ident),'length':len(ident),'digest':sha(ident),'original_line':sha(line)})
        lines[pos]=line.replace(ident,'withheld:sha256:'+sha(ident))
    require(len(seals)==2 and ident not in desc['suffix'],'unexpected locator inventory')
    return dict(desc,prefix=''.join(lines),wrapper_seals=enc(seals))

def restore_wrapper(pub,original):
    if 'wrapper_seals' not in pub:return pub
    require(original['blob']==pub['blob'] and pub['suffix']==original['suffix'],'wrapper source drift')
    lines=original['prefix'].splitlines(keepends=True);seals=parse(pub['wrapper_seals']);require(len(seals)==2,'seal count')
    for v in seals:
        i=v['line'];start=v['offset'];require(0<=i<len(lines) and sha(lines[i])==v['original_line'],'line drift')
        ident=lines[i][start:start+v['length']];require(sha(ident)==v['digest'],'locator drift')
    proof=seal_wrapper(original,ident);require(proof['prefix']==pub['prefix'] and proof['wrapper_seals']==pub['wrapper_seals'],'wrapper drift')
    return dict(pub,prefix=original['prefix'])

def text(x): return x if type(x)==str else enc(x) if x is not None else ''
def anchors(e):
    return e.get('evidence_anchors') or e.get('evidence') or e.get('verification_quotes') or []
def quotation(a):return a.get('quote_verbatim') or a.get('quote') or ''
def role(a):return a.get('role') or a.get('anchor_role') or ''
def side(a,source_ref=None):
    r=role(a)
    if r=='interpretive_identity_support' and source_ref and a.get('canonical_ref')==source_ref:return 'src'
    if r in ('source','guidance_source','operative_source','analytical_source','explicit_source','source_anchor','judicial_source','formal_source'):return 'src'
    if r in ('target','referenced_target','analytical_target','target_anchor'):return 'dst'
    return ''

def qualification(e,s,t,units):
    if e.get('confidence')!='high':return 'confidence below high'
    if not e.get('reasoning','').strip():return 'no original rationale'
    if e.get('review',{}).get('status',e.get('status'))!='accepted':return 'review not accepted'
    if e.get('assertion_mode')=='analytical' and e.get('legal_effect')!='none_asserted':return 'analytical legal effect conflict'
    if e.get('relation') in ('part_of','interpreted_by','applied_by','validity_reviewed_by','referenced_by'):return 'not an active predicate'
    if e.get('relation')=='reviews_validity_of' and e.get('validity_outcome') in ('not_applicable',None,''):return 'validity outcome absent'
    found=set()
    for a in anchors(e):
        which=side(a,s)
        if not which:continue
        ref=s if which=='src' else t;value=units[ref]['text']; q=quotation(a)
        if not q or not value or q not in value:return 'quote not found in exact '+which+' unit'
        if a.get('quote_sha256','').removeprefix('sha256:')!=sha(q):return 'missing or incorrect '+which+' quote hash'
        if 'char_start' in a and value[a['char_start']:a.get('char_end')]!=q:return 'offset mismatch on '+which
        if 'anchor_role' in a and a.get('canonical_ref') and a['canonical_ref']!=ref:
            title=a['canonical_ref']
            if not (which=='dst' and role(a)=='referenced_target' and ref.endswith('/act') and title==ref+'-title' and title in units and units[title]['text']==value and e['target'].get('node_content_sha256')==a.get('node_content_sha256')=='sha256:'+sha(value)):return 'anchor reference mismatch on '+which
        if a.get('node_text_sha256') and a['node_text_sha256'].removeprefix('sha256:')!=sha(value):return 'text digest mismatch on '+which
        found.add(which)
    if found!={'src','dst'}:return 'two anchored passages not verified'
    return ''

def _nis_first_reading(G, req, desc):
    """Project both member-owned witnesses onto one unit before creating any anchors."""
    import delta
    require(req['schema'] == 'akn4eu/change@1' and delta.first_admission_sources(req), 'NIS2: admission')
    ref = delta.NIS_UNIT
    records = req['instrument']['metadata']['source_attributions']['records']
    unit = G.nodes[ref][1]
    require(unit['origin'].startswith('o:' + desc['blob'] + ':/instrument/nodes/'), 'NIS2: unit origin')
    for i, record in enumerate(records):
        src = occ(desc, '/instrument/metadata/source_attributions/records/' + str(i))
        mid = G.put('SourceManifestation', 'meta:' + src, origin=src, sha256=record['source_sha256'],
                    url=record['official_url'], details=enc(record))
        G.link(mid, 'ORIGIN', src)
        G.link('expr:' + delta.NIS_KEY, 'MANIFESTATION', mid)
        G.link(ref, 'MANIFESTATION', mid)
    # The notice occurrence IS the derivation witness, never a fake prior revision.
    notice = occ(desc, '/instrument/metadata/source_attributions/records/1')
    unit.update(delta.nis_reading(records, dict(unit, canonical_ref=ref)), text_revision=notice)
    G.link(ref, 'DERIVED_FROM', notice)


def materialize(d,m,units,aliases,hierarchy,comparison,decisions,*,previous=None):
    require(len(d)==len(m)>0,'incomplete inputs');g=Graph() if previous is None else previous;decisions={k:dict(v) for k,v in decisions.items()}
    offset=sum(l=='SourceArtifact' for l,p in g.nodes.values())
    for i,desc in enumerate(m):
        decompose(g,desc,d[i],decisions,i)
        if previous is not None:g.nodes['file:'+desc['blob']][1].update(ordinal=i+offset,commit='')
        aid='file:'+desc['blob'];run='run:'+desc['blob'];meta=d[i].get('metadata',{})
        g.put('AnalysisRun',run,artifact=desc['blob'],origin=occ(desc,''),producer=enc(d[i].get('producer',meta.get('producer'))),details=enc({k:d[i][k] for k in ('qa_lineage','migration','validation','ontology','target_schema_contract') if k in d[i]}));g.link(aid,'ANALYSIS',run)
        for p in ('/source_manifestations','/metadata/source_manifest','/metadata/source_manifestation','/metadata/official_source','/metadata/source_attributions/records','/source_attribution_ledger'):
            try:a=at(d[i],p)
            except (KeyError,TypeError):continue
            for j,obj in enumerate(a if isinstance(a,list) else [a]):
                if not isinstance(obj,dict):continue
                q=p+('/'+str(j) if isinstance(a,list) else ''); origin=occ(desc,q);isattr='attribution' in p
                v=g.put('Attribution' if isattr else 'SourceManifestation','meta:'+origin,origin=origin,details=enc(obj),identifier=text(obj.get('id')),url=text(obj.get('official_url') or obj.get('provider_source_url') or obj.get('source_url') or obj.get('pdf_path')),sha256=text(obj.get('manifestation_sha256') or obj.get('source_pdf_sha256') or obj.get('pdf_sha256')));g.link(aid,'ATTRIBUTION' if isattr else 'MANIFESTATION',v);g.link(v,'ORIGIN',origin)
    for ref,u in sorted(units.items()):
        key=u['doc'];work=key.split('@')[0];expr='expr:'+key;act='act:'+work;celex=work[6:] if work.startswith('celex:') else ''
        if act not in g.nodes:g.put('LegalAct',act,work=work,celex=celex)
        if expr not in g.nodes:
            g.put('LegalExpression',expr,doc=key,celex=celex,derived='derived-' in key,language=key.rsplit(':',1)[-1].removesuffix('~alternative'));g.link(act,'EXPRESSION',expr)
        i=u['i'];q=u['ptr'];origin=occ(m[i],q);val=at(d[i],q)
        if origin not in g.nodes:
            parent=occ(m[i],q.rsplit('/',1)[0]);require(parent in g.nodes and type(val) in (str,int),'unresolved unit origin '+ref+' '+q)
            g.put('Occurrence',origin,artifact=m[i]['blob'],ptr=q,status='preserved',why='scalar origin of unit or structural grouping',links='[]',reasoning='',shape='scalar',names=[],cells=[enc(val)],edge_id='');g.link(parent,'REFERS_TO',origin)
        obj=val if type(val)==dict else {};ecli=text(obj.get('ecli') or u.get('ecli'));typ=u['type']
        if typ in ('case_law','judicial_decision'):
            celex=u.get('celex',obj.get('decision',{}).get('celex',''))
            require(not celex or re.fullmatch(r'6\d{4}(CJ|TJ)\d{4}',celex),'invalid judicial CELEX')
        require(isinstance(u['text'],str),'non-text unit')
        g.put('LegalUnit',ref,ref=ref,origin=origin,doc=key,local=u['local'],type=typ,locator=text(u['locator']),celex=celex,text=u['text'],text_sha256=sha(u['text']),ecli=ecli,details=enc({k:v for k,v in u.items() if k not in ('text','i','ptr')}));g.link(expr,'UNIT',ref);g.link(ref,'ORIGIN',origin)
        if typ=='judicial_decision' and 'decision' in obj:obj=obj['decision']
        if ecli or typ in ('case_law','judicial_decision'):
            case=g.put('JudicialDecision','judgment:'+ref,origin=origin,ecli=ecli,celex=celex,court=text(obj.get('court')),holding=text(obj.get('holding')),details=enc({k:v for k,v in obj.items() if k not in ('outbound_relations','inbound_relations')}));g.link(case,'UNIT',ref)
    if previous is not None:
        import delta
        for req,desc in zip(d,m,strict=True):
            if req.get('document_key') == delta.NIS_KEY:
                _nis_first_reading(g,req,desc)
        units={k:p for k,(l,p) in g.nodes.items() if l=='LegalUnit'}
    tree=set()
    for h in hierarchy:
        s,t=h['src'],h['dst'];require(s!=t and (s,t) not in tree and units[s]['doc']==units[t]['doc'],'bad hierarchy '+str((s,t)));tree.add((s,t));origin=occ(m[h['i']],h['ptr']);require(origin in g.nodes,'unknown hierarchy provenance');g.link(s,'PART_OF',t,origin=origin)
    for j,c in enumerate(comparison):
        cid=g.put('Comparison','2392:'+str(j),details=enc(c));
        for i in (6,7):g.link(cid,'ORIGIN','file:'+m[i]['blob'])
    idmap={};accepted=collections.defaultdict(list)
    for (i,p),z in sorted(decisions.items()):
        status=z['status'];why=z['why'];require(status in ('confirmed','open','hint','historical','mirror','review','structure') and why,'unaccounted '+p)
        uid=occ(m[i],p);datum=at(d[i],p);e=datum if isinstance(datum,dict) else {};run='run:'+m[i]['blob'];
        if uid not in g.nodes:
            parent=p.rsplit('/',1)[0];g.put('Occurrence',uid,artifact=m[i]['blob'],ptr=p,status=status,why=why,links=enc(z.get('links',[])),reasoning=text(datum),shape='scalar',names=[],cells=[enc(datum)],edge_id='');g.link(occ(m[i],parent),'REFERS_TO',uid)
        op=g.nodes[uid][1]; op['assessment']=enc(z);op['status']=status;op['why']=why
        links=z.get('links',[])
        for fi,fp in links:g.link(uid,'REFERS_TO',occ(m[fi],fp))
        if p.startswith(('/research_audit/bounded_pair_records/','/cross/pairs/')) and p.count('/')==3:
            pair=g.put('PairReview','pair:'+uid,origin=uid,details=enc(datum));g.link(pair,'ORIGIN',uid)
            for k in e.get('document_pair',[]):g.link(pair,'PARTNER','expr:'+k)
        if status in ('review','historical','mirror','structure') and not (status=='historical' and re.fullmatch(r'/edges/[0-9]+',p)):
            if status in ('review','historical'):
                rid=g.put('ReviewDecision','review:'+uid,origin=uid,revision='',details=enc(datum));g.link(run,'DECISION',rid);g.link(rid,'ORIGIN',uid)
            if op['reasoning']:
                rid=g.put('Rationale','reason:'+uid,origin=uid,revision='',reasoning=op['reasoning']);g.link(uid,'REASON',rid)
            continue
        def resolve(v):
            return v if isinstance(v,str) and v in units else aliases.get((i,v),'') if isinstance(v,str) else ''
        s,t=[resolve(z.get(k,'')) for k in ('src','dst')];kind=text(e.get('relation') or e.get('predicate') or e.get('kind'))
        if status in ('confirmed','hint') and (not s or not t):status='open';why+='; missing exact endpoint'
        if status=='confirmed':
            gap=qualification(e,s,t,units)
            if gap:status='hint';why+='; '+gap
        if i==0 and kind=='reviews_validity_of' and ('2020-559' in str(e.get('source')) or '2020:559' in str(e.get('source'))):
            status='hint';why+='; actual validity subjects were the transfer instruments, not these GDPR provisions'
        if i==0 and 'BGH-VIZR10-24' in str(e.get('source')):
            status='hint';why+='; conflicting judgment identifier: provider number is not a CELEX'
        if status!=z['status']:
            z=dict(z,adapter_status=z['status'],adapter_why=z['why'],status=status,why=why)
            op['assessment']=enc(z)
        op['status']=status;op['why']=why
        family=text(e.get('relation_family') or e.get('family'));mode=text(e.get('assertion_mode'));effect=text(e.get('legal_effect'));direction=text(e.get('directionality'));scope=text(e.get('scope'));reason=op['reasoning']
        ends=[s or text(z.get('src')),t or text(z.get('dst'))];ident=digest([sorted(ends) if direction=='symmetric' else ends,direction,scope,family,kind,e.get('reference_role'),e.get('qualifiers'),mode,effect]);rev=digest([ident,uid,e]);idmap[i,p]=rev
        if status=='confirmed':accepted[ident].append(rev)
        rest={k:v for k,v in e.items() if k not in ('reasoning','evidence','evidence_anchors','verification_quotes')}
        g.put('RelationAssertion',rev,identity=ident,status=status,kind=kind,src=s,dst=t,family=family,effect=effect,mode=mode,direction=direction,scope=scope,confidence=text(e.get('confidence')),reasoning=reason,gap='' if status=='confirmed' else why,origin=uid,edge_id=text(e.get('edge_id')),details=enc(rest),assessment=enc(z),content_sha256=digest(e))
        g.link(rev,'ORIGIN',uid);g.link(rev,'ANALYSIS',run);op['revision']=rev
        if s:g.link(rev,'SOURCE',s)
        if t:g.link(rev,'TARGET',t)
        if reason:
            rid=g.put('Rationale','reason:'+uid,origin=uid,revision=rev,reasoning=reason);g.link(rev,'REASON',rid)
        for j,a in enumerate(anchors(e)):
            if not isinstance(a,dict):a={'unparsed':a}
            q=quotation(a);which=side(a,s);ref=s if which=='src' else t if which=='dst' else ''
            if 'anchor_role' in a and a.get('canonical_ref') in units:ref=a['canonical_ref']
            aid=g.put('EvidenceAnchor','anchor:'+rev+':'+str(j),revision=rev,origin=uid,position=j,quote=text(q),role=role(a),locator=text(a.get('locator') or a.get('source_pinpoint') or a.get('target_pinpoint') or a.get('pinpoint')),details=enc(a));g.link(rev,'ANCHOR',aid)
            if ref and q and q in units[ref]['text']:g.link(aid,'ANCHORS_IN',ref)
        rd=g.put('ReviewDecision','review:'+uid,origin=uid,revision=rev,details=enc({k:e[k] for k in ('review','qa_provenance','status','verification_status','mapping_partition','producer') if k in e}),disposition=status,why=why);g.link(rev,'REVIEW',rd);g.link(run,'DECISION',rd)
    for key,rs in accepted.items():
        for r in rs:
            a=g.nodes[r][1]
            if len(rs)>1:
                for n in (a,g.nodes[a['origin']][1],g.nodes['review:'+a['origin']][1]):
                    n['disposition' if 'disposition' in n else 'status']='hint';n['gap' if 'gap' in n else 'why']='multiple current candidates share identity; review qualifiers and revision'
            else:g.link(a['src'],'CANONICAL_RELATION',a['dst'],revision=r,kind=a['kind'],family=a['family'],effect=a['effect'])
    return g

def metrics(g):
    n=collections.Counter();k=collections.Counter();dec=collections.Counter();by={};ids=collections.Counter();sealed=0;cells=0
    for label,row in g.nodes.values():
        n[label]+=1
        if label=='SourceArtifact':
            sealed+=len(parse(row.get('sealed','{}')));by[row['blob']]={'path':row['path'],'occurrences':0,'lists':{},'dispositions':{}}
    for label,row in g.nodes.values():
        if label=='Occurrence':
            part=by[row['artifact']];part['occurrences']+=1
            if row['shape']!='scalar':cells+=sum(bool(v) for v in row['cells'])
            if row['status']!='preserved':
                k0=row['status'];part['dispositions'][k0]=part['dispositions'].get(k0,0)+1
            x=re.fullmatch(r'/(canonical_edges|edges|cross_document_relations)/(\d+)',row['ptr'])
            if x:
                group=x[1];part['lists'][group]=part['lists'].get(group,0)+1;ids[row['edge_id']]+=1;dec[group+':'+row['status']]+=1
        if label=='RelationAssertion':k[row['status']]+=1
    return {'labels':dict(n),'relations':dict(collections.Counter(e[1] for e in g.edges)),'assertion_records':dict(k),'baseline_main_lists':dict(dec),'source_occurrences_main_lists':sum(ids.values()),'distinct_producer_ids':len(ids),'repeated_producer_ids':sum(1 for v in ids.values() if v>1),'sealed_transport_locators':sealed,'scalar_fields':cells,'files':by}

def audit(g):
    index=collections.defaultdict(list);wanted=collections.Counter(); projected=collections.Counter(); ident=set();tree=collections.defaultdict(set)
    for s,k,t,p in g.edges:
        require(s in g.nodes and t in g.nodes,'dangling '+k);index[s,k].append(t)
        if k=='CANONICAL_RELATION':projected[s,t,p['revision'],p['kind'],p['family'],p['effect']]+=1
        if k=='PART_OF':
            require(s!=t and t not in tree[s] and g.nodes[s][1]['doc']==g.nodes[t][1]['doc'],'bad PART_OF');tree[s].add(t)
    done=set()
    def acyclic(k,stack):
        require(k not in stack,'cyclic PART_OF')
        if k in done:return
        for v in tree.get(k,[]):acyclic(v,stack|{k})
        done.add(k)
    for k in tree:acyclic(k,set())
    for uid,(label,p) in g.nodes.items():
        if label in ('LegalUnit','HistoricalUnit'):require(p['text_sha256']==sha(p['text']) and index[uid,'ORIGIN']==[p['origin']],'unit drift')
        if label not in ('RelationAssertion','HistoricalAssertion'):continue
        if label=='HistoricalAssertion':require(p['status']=='hint','only historical hints')
        for ref in (p['src'],p['dst']):
            if ref:require((g.nodes[ref][0]=='HistoricalUnit')==(label=='HistoricalAssertion'),'mixed mapping endpoints')
        require(index[uid,'ORIGIN']==[p['origin']] and p['status']==g.nodes[p['origin']][1]['status'],'origin drift')
        for key,kind in [('src','SOURCE'),('dst','TARGET')]:
            require(index[uid,kind]==([p[key]] if p[key] else []),'endpoint drift')
        if p['reasoning']:
            require([g.nodes[u][1]['reasoning'] for u in index[uid,'REASON']]==[p['reasoning']]==[g.nodes[p['origin']][1]['reasoning']],'rationale drift')
        if p['status']=='confirmed':
            require(p['identity'] not in ident and p['src'] and p['dst'] and p['reasoning'] and p['confidence']=='high' and index[uid,'REVIEW'],'ineligible projection')
            ident.add(p['identity']); sides=set()
            for x in index[uid,'ANCHOR']:
                z=g.nodes[x][1];a=parse(z['details']);which=side(a,p['src'])
                if which:
                    ref=p[which];actual=a.get('canonical_ref',ref) if 'anchor_role' in a else ref
                    if actual!=ref:
                        require(which=='dst' and role(a)=='referenced_target' and ref.endswith('/act') and actual==ref+'-title' and g.nodes[actual][1]['text']==g.nodes[ref][1]['text'] and a.get('node_content_sha256')=='sha256:'+sha(g.nodes[actual][1]['text']),'invalid act-title anchor')
                    require(z['revision']==uid and z['quote']==quotation(a) and sha(z['quote'])==a['quote_sha256'].removeprefix('sha256:') and index[x,'ANCHORS_IN']==[actual] and z['quote'] in g.nodes[actual][1]['text'],'unbound evidence');sides.add(which)
            require(sides=={'src','dst'},'two anchors required');wanted[p['src'],p['dst'],uid,p['kind'],p['family'],p['effect']]+=1
    require(wanted==projected,'projection multiset mismatch')
    if (any(l in ('HistoricalExpression','HistoricalUnit','HistoricalAssertion') or
            (l=='AnalysisRun' and p.get('schema')=='akn4eu/revision@1') for l,p in g.nodes.values())
            or any(k in ('MAPPING_EVENT','HISTORICAL_EXPRESSION') for _,k,_,_ in g.edges)):
        from revisions import audit_history
        audit_history(g)
    if 'expr:celex:32022L2555@oj:eng' in g.nodes or 'celex:32022L2555@oj:eng/article-Art19-Para1' in g.nodes:
        from provenance import Replay, GraphAccess
        from revisions import history
        Replay(GraphAccess(g), history(g)).first_reading()
    # Detect a changed or removed event schema as well as a readable ledger.
    if any(uid.startswith(('judgment-event:', 'ECLI:')) or p.get('schema')=='akn4eu/judgment@1'
           or (l=='Occurrence' and p.get('ptr','').startswith('/@judgment/'))
           for uid,(l,p) in g.nodes.items()):
        from judgments import audit_history as audit_judgments
        audit_judgments(g)

def reviewed_rows(g, pending=None):
    """Rejoin the two event partitions in request order at the transaction boundary.

    Staged graphs have no Change for the new operation yet. Do not rely on
    insertion order of a JSON object or on physical database row order.
    """
    from judgments import history as cases
    from revisions import history as edits
    records = {p['operation_id']: (p['predecessor'], parse(p['details']))
               for label, p in g.nodes.values() if label == 'Change'}
    if pending is not None:
        op, prev, details = pending
        require(op not in records, 'ledger operation replay')
        records[op] = prev, details
    groups = collections.defaultdict(lambda: [[], []])
    for side, events in enumerate((edits(g), cases(g))):
        for event in events:
            op, item = event['operation_id'], event['request']
            part = groups[op][side]
            require(op in records and item['predecessor'] == records[op][0]
                    and type(event['index']) is int and event['index'] == len(part)
                    and (item['action'] == 'judgment') == bool(side), 'ledger event drift')
            part.append(item)
    result = {}
    for op, (_, details) in records.items():
        ordinary, judicial = groups[op]
        items = ordinary + judicial
        if not details.get('document_key', '').startswith('batch:'):
            continue
        if not items and not {'revisions_sha256', 'revision_order', 'revision_scopes'}.intersection(details):
            continue
        lookup = {item['issue_key']: item for item in items}
        # A single partition already has a unique order; interleaving needs an
        # explicit sequence because revision_scopes is a sorted JSON object.
        order = details.get('revision_order', [] if ordinary and judicial else list(lookup))
        require(type(order) is list and all(type(k) is str for k in order)
                and len(order) == len(items) == len(lookup) and set(order) == lookup.keys(), 'ledger inventory drift')
        rows = [lookup[k] for k in order]
        require([x for x in rows if x['action'] != 'judgment'] == ordinary
                and [x for x in rows if x['action'] == 'judgment'] == judicial
                and details.get('revisions_sha256') == digest(rows)
                and all(x['as_of'] <= details['date'] for x in rows), 'ledger order, date or digest drift')
        result[op] = rows
    return result

def seal(g,op,previous,details):
    audit(g);reviewed_rows(g,(op,previous,details));g.put('Change','change:'+op,operation_id=op,predecessor=previous or '',details=enc(details));fp=g.fingerprint()
    g.put('Release','release',logical_sha256=fp,operation_id=op,schema=SCHEMA,engine=ENGINE,predecessor=previous or '');return fp

def open_graph(path):
    g=Graph();c=connect(path)
    try:
        for x in rows(c,'MATCH (n) RETURN labels(n) AS l,properties(n) AS p'):
            l=set(x['l']);require(len(l)==2 and 'Item' in l,'unknown labels');l.remove('Item');tag=l.pop();require(tag in LABELS,'unknown entity');g.put(tag,**x['p'])
        for x in rows(c,'MATCH (a)-[r]->(b) RETURN a.uid AS s,b.uid AS t,type(r) AS k,properties(r) AS p'):
            require(x['k'] in TYPES,'unknown predicate');g.link(x['s'],x['k'],x['t'],**x['p'])
    finally:c.close()
    r=g.nodes['release'][1];require(r['schema']==SCHEMA and r['engine']==ENGINE and r['logical_sha256']==g.fingerprint() and 'change:'+r['operation_id'] in g.nodes and sum(1 for l,_ in g.nodes.values() if l=='Release')==1,'release drift');audit(g);reviewed_rows(g)
    from provenance import audit_sources
    audit_sources(g)
    return g

def current_view(g,m,d):
    """Derived corpus ledger. Historical claims retain their original IDs separately."""
    from itertools import combinations
    require(len(d)==len(m)>=12 and d[11]['schema']=='akn4eu/cross-relations-selected@1.0','no baseline')
    c=d[11];docs=list(c['documents']);pairs=list(c['research_audit']['bounded_pair_records']);edges=[];pending=[];rejected=list(c['rejected_summary']['decisions'])
    uid_set=set();initial=0
    def collect(i,prefix,part):
        for n,e in enumerate(part['edges']):
            o=occ(m[i],prefix+'/edges/'+str(n));row=g.nodes[o][1];v=row['revision'];a=g.nodes[v][1]
            require(v not in uid_set and a['origin']==o and a.get('edition_content_sha256',a['content_sha256'])==digest(e) and a['reasoning']==e['reasoning'] and a['edge_id']==e['edge_id'] and a['kind']==e['relation'] and a['src']==e['source']['canonical_ref'] and a['dst']==e['target']['canonical_ref'] and row['status']==a['status'],'current/source claim mismatch')
            uid_set.add(v);edges.append(dict(e,edge_id='xact-rev-'+v,source_edge_id=e['edge_id'],origin=o,revision=v,status=a['status'],evidence_gap=a['gap']))
        for n,e in enumerate(part['unresolved']):
            o=occ(m[i],prefix+'/unresolved/'+str(n));row=g.nodes[o][1];require(row['status']=='open','resolved without review');pending.append(dict(e,origin=o,status='open'))
    collect(11,'',c);initial=len(edges);require(initial==960 and len(pending)==21,'baseline counts')
    for i,req in enumerate(d[12:],12):
        require(req['schema']=='akn4eu/change@1' and req['operation_id']==digest({k:v for k,v in req.items() if k!='operation_id'}),'unexpected transaction')
        docs.append(dict(document_key=req['document_key'],artifact_sha256=m[i]['source_sha256'],source_sha256=req['source_sha256'],operation_id=req['operation_id']));x=req['cross'];pairs.extend(x['pairs']);rejected.extend(x['rejected']);collect(i,'/cross',x)
    registry=sorted(x['document_key'] for x in docs);keys=sorted(tuple(sorted(p['document_pair'])) for p in pairs)
    require(len(set(registry))==len(registry) and keys==list(combinations(registry,2)),'pair coverage')
    require(collections.Counter(enc(p) for p in pairs)==collections.Counter(row['details'] for l,row in g.nodes.values() if l=='PairReview'),'pair record drift')
    require(uid_set=={uid for uid,(l,p) in g.nodes.items() if l=='RelationAssertion' and re.fullmatch(r'/(?:cross/)?edges/[0-9]+',g.nodes[p['origin']][1]['ptr'])},'unclaimed cross revision')
    from revisions import augment_view
    return augment_view(g,dict(schema='akn4eu/current-assessment@1',logical_sha256=g.nodes['release'][1]['logical_sha256'],documents=docs,pairs=pairs,edges=edges,unresolved=pending,rejected=rejected,baseline_count=initial,delta_count=len(edges)-initial,dispositions=dict(collections.Counter(a['status'] for a in edges))))

def export(path,target,original=None):
    target=Path(target); require(not target.exists() and not target.is_symlink(),'output already exists');g=open_graph(path);m,d=recover(path)
    if original is not None:rawdesc,rawbase=baseline(original)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        out=Path(temp)/'export';out.mkdir()
        for i,(a,x) in enumerate(zip(m,d)):
            if original is not None and i<12 and 'edition' in a:
                from public_view import verify
                verify(x,a,rawdesc[i],rawbase[i]);(out/Path(a['source']).name).write_bytes(raw(rawdesc[i],rawbase[i]))
            elif original is not None and i<12:
                a=restore_wrapper(a,rawdesc[i]);x=restore_fields(x,parse(a.get('sealed','{}')),rawbase[i]);require(sha(raw(a,x))==a['source_sha256'],'recovery mismatch');(out/Path(a['source']).name).write_bytes(raw(a,x))
            name=Path(a['json']).name;require(not (out/name).exists(),'duplicate path');(out/name).write_text(payload(x),encoding='utf-8')
        (out/'dispositions.jsonl').write_text(''.join(enc({'origin':uid,**{k:p[k] for k in ('ptr','artifact','status','why','links','reasoning','revision') if k in p}})+'\n' for uid,(l,p) in sorted(g.nodes.items()) if l=='Occurrence' and p['status']!='preserved'),encoding='utf-8')
        (out/'assertions.jsonl').write_text(''.join(enc(dict(p,historical_mapping=True) if l=='HistoricalAssertion' else p)+'\n' for uid,(l,p) in sorted(g.nodes.items()) if l in ('RelationAssertion','HistoricalAssertion')),encoding='utf-8')
        # A judicial overlay is neither an act-pair review nor an original file.
        from judgments import history
        events=history(g)
        if events:
            ledger=out/'judgment-history.json';require(not ledger.exists(),'duplicate path')
            ledger.write_text(payload(events),encoding='utf-8')
        if len(d)>=12:(out/'current-assessment.json').write_text(payload(current_view(g,m,d)),encoding='utf-8')
        (out/'inventory.json').write_text(payload(metrics(g)),encoding='utf-8');os.rename(out,target)

def migration(root):
    import units, claims, cross
    m,d=baseline(root);u,aliases,h,comp=units.inventory(d,m);dec=claims.classify(d,m);other=cross.classify(d,m)
    # The CRA unresolved list is in both review scopes. It is one source list,
    # not two decisions; require exact same disposition and preserve both audits.
    shared=dec.keys()&other.keys()
    require(shared=={(5,'/unresolved_article_level_references/'+str(n)) for n in range(29)},'unexpected decision overlap')
    for key in sorted(shared):
        a,b=dec[key],other.pop(key)
        require(a['status']==b['status']=='open' and a['src']==b['src'] and a['dst']==b['dst']=='' and not a.get('links') and not b.get('links'),'unresolved classification conflict')
        dec[key]=dict(a,cross_assessment=b)
    dec.update(other)
    from dispositions import withhold
    withhold(dec,d,m)
    protected=set()
    for i,x in enumerate(d):
        for a in ('canonical_edges','cross_document_relations','edges','unresolved','structural_edges','judicial_canonical_edges'):
            for j,e in enumerate(x.get(a,[])):require((i,'/'+a+'/'+str(j)) in dec,'missing '+str((i,a,j)))
        for b,status in [('/metadata/case_law_research/exclusions','historical'),('/metadata/case_law_research/excluded_or_pending_candidates','review'),('/metadata/case_law_research/unresolved_targets','open'),('/unresolved_article_level_references','open'),('/intentional_absences','review'),('/metadata/intentional_absences','review'),('/external_legal_references','review')]:
            try:items=at(x,b)
            except (KeyError,TypeError):continue
            if isinstance(items,list):
                for j,v in enumerate(items):dec.setdefault((i,b+'/'+str(j)),dict(status=status,why='preserved '+b.split('/')[-1],src='',dst=''))
        y,sealed=public_copy(x)
        if sealed:
            protected.update(at(x,k) for k in sealed)
            prior=m[i]
            if '/metadata/source_file_ref' in sealed:m[i]=seal_wrapper(prior,x['metadata']['source_file_ref'])
            require(raw(restore_wrapper(m[i],prior),restore_fields(y,sealed,x))==raw(prior,x),'recovery failed');m[i].update(sealed=enc(sealed),public_view_sha256=sha(raw(m[i],y)))
        d[i]=y
    G=materialize(d,m,u,aliases,h,comp,dec);a=metrics(G)
    require(a['source_occurrences_main_lists']==5441 and a['distinct_producer_ids']==5370 and a['repeated_producer_ids']==64,'core count drift')
    require(a['labels'].get('PairReview')==45 and a['labels'].get('JudicialDecision',0)>=8,'pair or judicial drift')
    def safe(obj):
        data=enc(obj);return not PRIVATE.search(data) and not any(value in data for value in protected)
    for label,row in G.nodes.values():require(safe(row),'private transport detail in '+label)
    for edge in G.edges:require(safe(edge),'private transport detail in relationship')
    return G

if __name__=='__main__':
    # Adapters must see the same Graph class when invoked via this CLI.
    sys.modules['graph']=sys.modules[__name__]
    import argparse
    p=argparse.ArgumentParser();p.add_argument('action',choices=['export','audit']);p.add_argument('database',type=Path);p.add_argument('out',type=Path,nargs='?');p.add_argument('--restore-from',type=Path);a=p.parse_args()
    if a.action=='export':export(a.database,a.out,a.restore_from)
    else:print(payload(metrics(open_graph(a.database))))
