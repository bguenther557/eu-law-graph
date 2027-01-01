"""Append a single reviewed EU expression. No model calls, no permissive imports."""
import graph as g

STATUTE=('norm_number','segments','applicability')  # fields that only units of a statute carry

def contains(graph,op):
    row=graph.nodes.get('change:'+op)
    return bool(row and row[0]=='Change' and row[1]['operation_id']==op)

def registered(G):
    return sorted(p['doc'] for l,p in G.nodes.values() if l=='LegalExpression' and not p['derived'] and '~alternative' not in p['doc'])

def extend(path,req):
    G=g.open_graph(path);old=G.nodes['release'][1];prev=old['logical_sha256']
    del G.nodes['release']
    details=append(G,req,prev)
    g.seal(G,req['operation_id'],prev,details)
    return G

def append(G,req,prev):
    from judgments import validate_member
    req=g.parse(g.enc(req));registry=registered(G)
    known=validate_member(G,req,prev,registry)
    op=req['operation_id'];g.require(not contains(G,op),'replay: verify rather than append')
    key=req['document_key'];inst=req['instrument'];cross=req['cross'];units={};aliases={};tree=[];dec={}
    desc=g.source('change-'+op+'.json',req);origin=lambda p:g.occ(desc,p)
    def put(p,state,why,s='',t='',links=()):
        g.require((0,p) not in dec,'duplicate disposition');dec[0,p]=dict(status=state,why=why,src=s,dst=t,links=[[0,x] for x in links])
    eids={e['edge_id']:f'/instrument/canonical_edges/{j}' for j,e in enumerate(inst['canonical_edges'])}
    for group in ('nodes','headings','case_law'):
        for n,u in enumerate(inst[group]):
            p=f'/instrument/{group}/{n}';ref=u['canonical_ref'];aliases[0,u['id']]=ref
            units[ref]=dict(i=0,ptr=p,doc=key,local=u['id'],type=u['type'],text=u['text'],locator=u['locator'],ecli=u.get('decision',{}).get('ecli',''),section_path=u['section_path'],semantic_type=u.get('semantic_type',u['type']),**{k:u[k] for k in STATUTE if k in u})
            for k in ('outbound_relations','inbound_relations'):
                for j,e in enumerate(u[k]):put(f'{p}/{k}/{j}','mirror','exact reviewed projection',links=[eids[e['edge_id']]])
    for j,e in enumerate(inst['structural_edges']):
        p=f'/instrument/structural_edges/{j}';s,t=aliases[0,e['source']],aliases[0,e['target']];tree.append(dict(i=0,ptr=p,src=s,dst=t));put(p,'structure','immediate parent',s,t)
    for j,e in enumerate(inst['canonical_edges']):put(eids[e['edge_id']],'confirmed','new dual-reviewed instrument record',e['source'],e['target'])
    for j,e in enumerate(inst['intentional_absences']):put(f'/instrument/intentional_absences/{j}','review','bounded absence',e['source'])
    for group,status in [('edges','confirmed'),('pairs','review'),('reviews','review'),('unresolved','open'),('rejected','historical')]:
        for j,e in enumerate(cross[group]):
            put(f'/cross/{group}/{j}',status,e.get('disposition','integrated cross-act review'),e.get('source',{}).get('canonical_ref',''),e.get('target',{}).get('canonical_ref',''),[e['subject']] if group=='reviews' else [])
    for group in ('aggregate','instrument'):
        for j in range(2):put(f'/qa/{group}/{j}','review','source-bound independent review')
    for e in cross['edges']:
        if e['source']['canonical_ref'].endswith('/preamble-citation-2'):
            from revisions import _basis_target
            _basis_target(G,G.nodes[e['source']['canonical_ref']][1],{'doc':e['target']['document_key']})
        for a in e['evidence']:
            if a['canonical_ref'] in known:
                loc=G.nodes[a['canonical_ref']][1]['locator'];g.require(a['locator']==loc,'prior locator drift')
    g.materialize([req],[desc],units,aliases,tree,[],dec,previous=G)
    for (i,p),z in dec.items():
        o=G.nodes[origin(p)][1];g.require(o['status']==z['status'],'new assertion failed: '+p)
        if p.startswith('/cross/reviews/'):
            rid='review:'+origin(p);subject=origin(g.at(req,p)['subject']);rev=G.nodes[subject][1].get('revision')
            if rev:G.nodes[rid][1]['revision']=rev;G.link(rev,'REVIEW',rid)
    # Check the emitted links, including pair/rejection decisions that have no
    # assertion revision. Review rounds keep the member-local source pointers.
    from provenance import GraphAccess, Replay
    replay=Replay(GraphAccess(G), [])
    stored=G.nodes['file:'+desc['blob']][1]
    for group in ('edges', 'pairs', 'unresolved', 'rejected'):
        for n, datum in enumerate(cross[group]):
            row=G.nodes[origin(f'/cross/{group}/{n}')][1]
            reviews=replay.member_reviews(stored, row, datum, row.get('revision', ''))
            if row.get('revision'):
                replay.links(row['revision'], 'REVIEW', ['review:'+row['uid'], *reviews], 'member assertion review links')
    import delta
    if key != delta.NIS_KEY:  # NIS2 projects both witnesses together at materialization.
        at=inst['metadata']['source_attributions']['records'][0];src=origin('/instrument/metadata/source_attributions/records/0')
        vid=G.put('SourceManifestation','meta:'+src,origin=src,sha256=req['source_sha256'],url=req['official_url'],details=g.enc(at));G.link(vid,'ORIGIN',src);G.link('expr:'+key,'MANIFESTATION',vid)
    for u in inst['case_law']:
        a=u['decision'];src=origin(units[u['canonical_ref']]['ptr']+'/decision');mid=G.put('SourceManifestation','meta:'+src,origin=src,sha256=a['source_sha256'],url=a['official_url'],details=g.enc(a));G.link(mid,'ORIGIN',src);G.link('judgment:'+u['canonical_ref'],'MANIFESTATION',mid)
    g.require(registered(G)==sorted([*registry,key]),'unexpected registry change')
    return dict(summary='Added '+key+' including instrument, case-law audit, two-way pair assessments and review decisions.',artifact=desc['blob'],source_sha256=req['source_sha256'],document_key=key,request_sha256=g.digest(req),pairs=len(cross['pairs']),instrument=len(inst['canonical_edges']),cross=len(cross['edges']),open=len(cross['unresolved']),rejected=len(cross['rejected']))
