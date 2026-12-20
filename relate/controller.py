"""Local-only graph acceptance. This code cannot publish or grant authorization."""
from pathlib import Path
import sys
import graph as g, release, reader, successor

def prepare(db,request,out):
    graph=successor.extend(db,request);op=request['operation_id'];fp=graph.fingerprint()
    r=dict(operation_id=op,logical_sha256=fp,request_sha256=g.digest(request),status='pass',qa1=g.digest(request['qa']['aggregate'][0]),qa2=g.digest(request['qa']['aggregate'][1]))
    g.require(r['qa1']!=r['qa2'],'identical reviews');out.mkdir(mode=0o700)
    for path,b in release.split_request(request).items():
        dest=out/path;dest.parent.mkdir(exist_ok=True,parents=True);dest.write_bytes(b)
    (out/'requests'/op/'review.json').write_text(g.enc(r)+'\n',encoding='utf-8');g.require(release.join_request(out,op)==request,'transport roundtrip')
    return r

def check(db,m):
    with reader.Reader(db,m) as client:
        a=client.coverage();g.require(a['canonical_relations']==a['assertions']['confirmed'],'projection count')
        if m['document_key']=='baseline':
            ref='celex:52026XC06005@oj:eng/guidance-point-127';client.resolve_unit(ref);n=client.neighbors(ref,limit=5)
            g.require(n['items'] and n['total']>=1 and client.explain(n['items'][0]['uid'])['rationales'],'smoke retrieval')
    return dict(logical_sha256=a['logical_sha256'],operation_id=a['operation_id'],units=a['units'],pair_reviews=a['pair_reviews'],assertions=a['assertions'])

def main(cmd,folder,*args):
    folder=Path(folder);db=folder/'akn4eu.rl';m=g.parse((folder/'manifest.json').read_bytes());result=check(db,m)
    if cmd=='open':return result
    if cmd=='prepare':return prepare(db,g.parse(Path(args[0]).read_bytes()),Path(args[1]))
    G=g.open_graph(db);g.require(G.fingerprint()==m['logical_sha256'],'manifest logical digest mismatch')
    if cmd=='contains':return dict(present=successor.contains(G,args[0]))
    g.require(cmd=='verify','command');desc,data=g.recover(db);lock=g.locked();g.require(len(data)>=len(lock) and all(all(desc[n][k]==v for k,v in x.items())for n,x in enumerate(lock)),'baseline drift')
    detail=g.parse(G.nodes['change:'+m['operation_id']][1]['details']);g.require(all(detail[k]==m[k] for k in ('document_key','source_sha256')),'request scope mismatch')
    known={d['document_key'] for d in data[11]['documents']};g.require(len(known)==10,'baseline registry')
    from itertools import combinations
    observed=[]
    for l,row in G.nodes.values():
        if l=='PairReview':observed.append(tuple(sorted(g.parse(row['details'])['document_pair'])))
    prev=None
    for d in data[12:]:
        op=d['operation_id'];rec=G.nodes['change:'+op][1];info=g.parse(rec['details']);g.require(g.digest(d)==info['request_sha256'] and rec['predecessor']==d['predecessor'] and info['source_sha256']==d['source_sha256'] and info['document_key']==d['document_key'] and d['document_key'] not in known,'append receipt drift');known.add(d['document_key']);prev=op
    g.require((prev or release.INITIAL)==m['operation_id'] and (detail.get('request_sha256') or g.LOCK)==m['request_sha256'],'head operation mismatch')
    g.require(sorted(known)==successor.registered(G) and sorted(observed)==list(combinations(sorted(known),2)),'pair inventory drift')
    return dict(result,artifacts=len(data),document_key=m['document_key'],expression_and_pairs_verified=True,request_sha256=m['request_sha256'])
if __name__=='__main__':print(g.enc(main(*sys.argv[1:])))
