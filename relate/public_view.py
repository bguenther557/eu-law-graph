"""Deterministic English editorial layer for the fixed migration baseline only."""
from pathlib import Path
import graph as g

DIGEST='6adab8c9456970656df28261fc09d3cb8d82260c8aa463efc6a4801ff86b2654'
raw=Path(__file__).with_name('editorial.json').read_bytes()
g.require(g.sha(raw)==DIGEST,'editorial manifest drift')
EDITS=g.parse(raw)

def convert(value):
    if not value:return value
    direct=EDITS.get(g.sha(value))
    if direct is not None:return direct
    if '\n' in value:
        return '\n'.join(EDITS.get(g.sha(s),s) for s in value.split('\n'))
    return value

def project(value):
    if isinstance(value,dict):return {k:project(x) for k,x in value.items()}
    if isinstance(value,list):return [project(x) for x in value]
    return convert(value) if isinstance(value,str) else value

def changed(value):
    if not isinstance(value,str):return False
    if convert(value)!=value:return True
    if value.startswith(('[','{','"')):
        try:obj=g.parse(value)
        except ValueError:return False
        return obj!=project(obj)
    return False

def encoded(s):
    if s and s[0] in ('{','[','"'):
        try:obj=g.parse(s)
        except ValueError:return convert(s)
        new=project(obj)
        if new!=obj:return g.enc(new)
    return convert(s)

def verify(y,x,original,source):
    pub,sealed=g.public_copy(source)
    g.require(x['blob']==original['blob'] and g.sha(g.raw(original,source))==original['source_sha256'],'wrong recovery source')
    if '/metadata/source_file_ref' in sealed:original=g.seal_wrapper(original,source['metadata']['source_file_ref'])
    g.require(g.payload(project(pub))==g.payload(y) and x['prefix']==convert(original['prefix']) and x['suffix']==convert(original['suffix']) and g.sha(g.raw(x,y))==x['edition_sha256'],'editorial reconstruction mismatch')

def apply(G):
    fixed={r['blob'] for r in g.locked()};files=[p for l,p in G.nodes.values() if l=='SourceArtifact' and p['blob'] in fixed]
    if not files:return
    g.require(len(files)==len(fixed),'incomplete baseline')
    if all(x.get('edition')==DIGEST for x in files):return
    g.require(not any('edition' in x for x in files),'mixed edition')
    def rebuild(b,path=''):
        row=G.nodes['o:'+b+':'+path][1];obj=row['shape']=='object';names=row['names']
        vals=[g.parse(v) if v else rebuild(b,path+'/'+g.esc(names[i] if obj else i)) for i,v in enumerate(row['cells'])]
        return dict(zip(names,vals,strict=True)) if obj else vals
    for label,row in G.nodes.values():
        if label=='SourceArtifact':continue
        if label=='Occurrence' and row['artifact'] in fixed:
            row['cells']=[encoded(c) for c in row['cells']]
        for k in ('reasoning','holding','details','identifier','assessment','gap','why'):
            if k in row and isinstance(row[k],str):row[k]=encoded(row[k])
    for x in files:
        for k in ('prefix','suffix'):x[k]=convert(x[k])
        y=rebuild(x['blob']);x.update(edition=DIGEST,edition_sha256=g.sha(g.raw(x,y)))
        # Original content hashes and revision UIDs remain immutable provenance.
        for key in ('canonical_edges','edges','cross_document_relations','judicial_canonical_edges'):
            for i,e in enumerate(y.get(key,[])):
                origin=G.nodes[g.occ(x,'/'+key+'/'+str(i))][1]
                if 'revision' in origin:
                    p=G.nodes[origin['revision']][1]
                    if p['content_sha256']!=g.digest(e):p['edition_content_sha256']=g.digest(e)
    g.audit(G)
