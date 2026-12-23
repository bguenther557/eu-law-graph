"""Local-only graph acceptance. This code cannot publish or grant authorization."""
from pathlib import Path
import sys
import graph as g, release, reader, successor

def recover_order(G, op, actual, ledgers):
    """Reconstruct one exact public order, including both reviewed event streams."""
    import batch, delta, public_view
    change = G.nodes['change:' + op][1]
    data = g.parse(change['details'])
    g.require(op in ledgers and all(x['operation_id'] in actual for x in data['members']),
              'missing batch history or member')
    request = {key: data[key] for key in ('parent_manifest_sha256', 'run_id', 'lane', 'qa',
               'document_key', 'source_sha256', 'date', 'notes', 'version', 'issues')}
    request.update(schema='akn4eu/batch@1', operation_id=op, predecessor=change['predecessor'],
                   changes=[actual[x['operation_id']] for x in data['members']], revisions=ledgers[op])
    g.require(g.digest(request) == data['request_sha256'] and delta.digest(request, 'operation_id') == op
              and batch.documents(request) == data['documents']
              and batch.revision_scopes(ledgers[op]) == data['revision_scopes'], 'batch order readback drift')
    delta.bind_pdf_order(request)
    public_view.check_translation_annotations(G, request['notes'], data)
    return request

def prepare(db,request,out,manifest=None):
    if manifest is not None:
        import batch
        graph=batch.extend(db,request,manifest)
        actual={x['operation_id']:x for x in request['changes']}
        g.require(recover_order(graph, request['operation_id'], actual, g.reviewed_rows(graph)) == request,
                  'prepared batch differs from request')
    else:
        graph=successor.extend(db,request)  # historical replay, never a dispatch permit
    op=request['operation_id'];fp=graph.fingerprint()
    r=dict(operation_id=op,logical_sha256=fp,request_sha256=g.digest(request),status='pass',qa1=g.digest(request['qa']['aggregate'][0]),qa2=g.digest(request['qa']['aggregate'][1]))
    g.require(r['qa1']!=r['qa2'],'identical reviews');out.mkdir(mode=0o700)
    if manifest is not None:
        note=out/batch.notes_path(request);note.parent.mkdir(parents=True)
        note.write_bytes(request['notes'].encode())
    for path,b in release.split_request(request).items():
        dest=out/path;dest.parent.mkdir(exist_ok=True,parents=True);dest.write_bytes(b)
    (out/'requests'/op/'review.json').write_text(g.enc(r)+'\n',encoding='utf-8');g.require(release.join_request(out,op)==request,'transport roundtrip')
    return r

def check(db,m):
    with reader.Reader(db,m) as client:
        a=client.coverage();g.require(a['canonical_relations']==a['assertions']['confirmed'],'projection count')
        if 'version' in m:
            import judgments
            for event in judgments.history(client):
                if event['operation_id'] != m['operation_id']:
                    continue
                unit = client.resolve_unit(event['unit'])
                row = event['request']
                g.require(unit['ecli'] == row['issue_key'] and unit['text'] == row['proposal']['text']
                          and len(event['revisions']) == len(row['proposal']['links']) > 0, 'judgment unit drift')
                for rev in event['revisions']:
                    g.require(client.explain(rev).get('judgment_event') == event, 'judgment readback drift')
        if m['document_key']=='baseline':
            ref='celex:52026XC06005@oj:eng/guidance-point-127';client.resolve_unit(ref);n=client.neighbors(ref,limit=5)
            g.require(n['items'] and n['total']>=1 and client.explain(n['items'][0]['uid'])['rationales'],'smoke retrieval')
    return dict(logical_sha256=a['logical_sha256'],operation_id=a['operation_id'],units=a['units'],pair_reviews=a['pair_reviews'],assertions=a['assertions'])

def main(cmd,folder,*args):
    folder=Path(folder);m=reader._manifest(folder/'manifest.json');db=folder/m['name'];result=check(db,m)
    if cmd=='open':return result
    if cmd=='prepare':return prepare(db,g.parse(Path(args[0]).read_bytes()),Path(args[1]),m)
    G=g.open_graph(db);g.require(G.fingerprint()==m['logical_sha256'],'manifest logical digest mismatch')
    if cmd=='contains':
        if not successor.contains(G,args[0]):return dict(present=False)
        old=g.parse(G.nodes['change:'+args[0]][1]['details']);return dict(present=True,version=old.get('version'))
    g.require(cmd=='verify','command');desc,data=g.recover(db);lock=g.locked();g.require(len(data)>=len(lock) and all(all(desc[n][k]==v for k,v in x.items())for n,x in enumerate(lock)),'baseline drift')
    detail=g.parse(G.nodes['change:'+m['operation_id']][1]['details']);g.require(all(detail[k]==m[k] for k in ('document_key','source_sha256')),'request scope mismatch')
    known={d['document_key'] for d in data[11]['documents']};g.require(len(known)==10,'baseline registry')
    from itertools import combinations
    observed=[]
    for l,row in G.nodes.values():
        if l=='PairReview':observed.append(tuple(sorted(g.parse(row['details'])['document_pair'])))
    if 'version' in m:
        import batch,versioning as v
        from collections import Counter
        g.require(all(detail[k]==m[k] for k in ('date','run_id','version','documents','parent_manifest_sha256','request_sha256')) and m['tag']=='v'+detail['version'],'manifest edition drift')
        g.require([g.digest(x) for x in detail['qa']['aggregate']]==[m['reviews']['qa1'],m['reviews']['qa2']],'review binding')
        actual={x['operation_id']:x for x in data[12:] if x['schema']=='akn4eu/change@1'}
        ledgers=g.reviewed_rows(G)
        expected=[];runs=set();versions=set()
        for label,row in G.nodes.values():
            if label!='Change' or row['operation_id']==release.INITIAL:continue
            event=g.parse(row['details']);g.require(event['run_id'] not in runs and event['version'] not in versions,'duplicate run or release');runs.add(event['run_id']);versions.add(event['version'])
            recover_order(G,row['operation_id'],actual,ledgers)
            for member in event['members']:
                oid=member['operation_id'];expected.append(oid);item=actual[oid]
                g.require(item['predecessor']==row['predecessor'] and g.digest(item)==member['request_sha256'] and all(member[k]==item[k] for k in ('document_key','source_sha256')) and item['document_key'] not in known,'batch member drift')
                known.add(item['document_key'])
        g.require(Counter(expected)==Counter(actual.keys()) and len(actual)==sum(d['schema']=='akn4eu/change@1' for d in data[12:]),'wrong aggregate membership')
        g.require(sorted(known)==successor.registered(G) and sorted(observed)==list(combinations(sorted(known),2)),'pair inventory drift')
        for record in detail['members']:
            item=actual[record['operation_id']];inst=item['instrument']
            for u in inst['nodes']+inst['headings']+inst['case_law']:
                unit=G.nodes[u['canonical_ref']][1];g.require(unit['text']==u['text'] and unit['locator']==u['locator'],'member unit drift')
            for group,edges in (('/instrument/canonical_edges/',inst['canonical_edges']),('/cross/edges/',item['cross']['edges'])):
                for j,edge in enumerate(edges):
                    src=G.nodes['o:'+record['artifact']+':'+group+str(j)][1];a=G.nodes[src['revision']][1]
                    g.require(a['status']=='confirmed' and a['content_sha256']==g.digest(edge),'member edge drift')
        nodes,edges=v.inventory(G);g.require((len(nodes),len(edges))==(detail['delta']['nodes_after'],detail['delta']['confirmed_after']),'delta readback')
        v.verify_consolidation(G,ledgers.get(m['operation_id'],[]),detail['delta'])
        g.current_view(G,desc,data)
        return dict(result,artifacts=len(data),document_key=m['document_key'],documents=m['documents'],expression_and_pairs_verified=True,request_sha256=m['request_sha256'],delta=detail['delta'],issues=detail['issues'],notes_sha256=g.sha(detail['notes']))
    prev=None
    for d in data[12:]:
        op=d['operation_id'];rec=G.nodes['change:'+op][1];info=g.parse(rec['details']);g.require(g.digest(d)==info['request_sha256'] and rec['predecessor']==d['predecessor'] and info['source_sha256']==d['source_sha256'] and info['document_key']==d['document_key'] and d['document_key'] not in known,'append receipt drift');known.add(d['document_key']);prev=op
    g.require((prev or release.INITIAL)==m['operation_id'] and (detail.get('request_sha256') or g.LOCK)==m['request_sha256'],'head operation mismatch')
    g.require(sorted(known)==successor.registered(G) and sorted(observed)==list(combinations(sorted(known),2)),'pair inventory drift')
    return dict(result,artifacts=len(data),document_key=m['document_key'],expression_and_pairs_verified=True,request_sha256=m['request_sha256'])
if __name__=='__main__':print(g.enc(main(*sys.argv[1:])))
