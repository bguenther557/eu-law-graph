"""One read, a growing pair registry and one seal. Never publish an intermediate state."""
from pathlib import Path
import re
import delta, graph as g, successor, versioning as v, public_view

CHECKS='official_sources rights attribution language privacy complete_inventory instrument_reviews case_law impact samples both_directions footnotes implicit terminological omissions rejected zero_pairs inherited_gaps revision_lineage projections duplicate_check version notes'.split()
FIELDS='schema operation_id predecessor parent_manifest_sha256 run_id lane changes revisions qa document_key source_sha256 date notes version issues'
DISCLAIMER='The .rl file and all other repository content are AI-generated.'
# The old global projection is part of exactly one published operation's replay.
_V101_OPERATION='7901615ca8dca993395a8b62d2d8c6b04b3693271fe024d36aa7fd417188b00c'
_V101_REQUEST='a40a0729632486dbacc056aa4d4566b2cd5bc6a09c4ab3e9b6ccd697f28b427e'

def subject(r):return delta.digest(r,'operation_id','qa')
def documents(r):return [{k:c[k] for k in ('document_key','source_sha256')} for c in r['changes']]
def notes_path(r):return 'docs/releases/'+r['date']+'-v'+r['version']+'.md'

def admissions(changes,revs):
    cases=[n['decision']['ecli'] for c in changes for n in c['instrument']['case_law']]
    cases.extend(x['issue_key'] for x in revs if x['action']=='judgment')
    g.require(len(set(cases))==len(cases),'duplicate judgment in order')
    notices={x['sources'][1]['celex'] for x in revs if x['action']=='corrigendum'}
    return len(changes)+len(cases)+len(notices)

def initial_scope(key):
    return key.startswith(('celex:3','celex:5')) or key in delta.FINAL_GUIDANCE

def revision_scopes(rows):
    keys=[x['issue_key'] for x in rows];g.require(len(set(keys))==len(keys),'duplicate revision')
    owners={key:key for key in keys};notices={};impacts={}
    for row in rows:
        if row['action'] not in ('source_correction','corrigendum'):continue
        key=row['issue_key'];proposal=row['proposal']
        if 'edits' in proposal:  # one kind of transcription error in one act is one issue
            g.require(type(proposal.get('bundle')) is str,'bundle')
            owners[key]=notices.setdefault((row['prior']['uid'].split('/')[0],proposal['bundle']),key)
        if row['action']=='corrigendum':
            code=row['sources'][1]['celex'];doc=row['prior']['uid'].split('/')[0]
            identity=(doc,code,proposal['before'],proposal['after'])
            owners[key]=notices.setdefault(identity,key)
        for item in proposal['incident']:impacts.setdefault(item['uid'],owners[key])
    for row in rows:
        if row['action'] in ('replace','withdraw'):
            key=row['issue_key'];owners[key]=impacts.get(row['prior']['uid'],key)
        if row['action']=='densify':
            # A new link that relies on a changed passage belongs to that
            # correction. Mere adjacency to a corrected article is not enough.
            changed={owners[text['issue_key']] for text in rows
                     if text['action'] in ('source_correction','corrigendum') and 'before' in text['proposal']
                     for a in (row.get('proposal') or {}).get('evidence',[])
                     if a['canonical_ref']==text['prior']['uid'] and a['quote']
                     and a['quote'] not in text['proposal']['before']
                     and (a['quote'] in text['proposal']['after'] or text['proposal']['after'] in a['quote'])}
            if len(changed)==1:owners[row['issue_key']]=next(iter(changed))
    return owners

def validate(r,m):
    delta.fields(r,FIELDS,'batch');g.require(r['schema']=='akn4eu/batch@1','batch schema')
    for key in ('operation_id','run_id','source_sha256','predecessor','parent_manifest_sha256'):delta.check_sha(r[key],key)
    g.require(r['operation_id']==delta.digest(r,'operation_id') and r['document_key']=='batch:'+r['run_id'],'batch identity')
    _content(r,m)
    if r['revisions']:
        import revisions, judgments
        for row in r['revisions']:
            if row['action']=='judgment':
                g.require(row['predecessor']==r['predecessor'],'judgment predecessor')
                judgments._envelope(row)
            else:
                revisions._envelope(row,r['predecessor'])
    delta.fields(r['qa'],'aggregate','joint review');reports=delta.array(r['qa']['aggregate'],'joint review')
    g.require(len(reports)==2,'two corpus reviews required');who={c['qa']['author'] for c in r['changes']};prev=None;target=subject(r)
    for i,report in enumerate(reports,1):
        delta.fields(report,'round reviewer subject_sha256 previous_sha256 outcome checks report','joint report')
        delta.public_json(report);actor=report['reviewer'];delta.prose(report['report'],'empty report')
        g.require(re.fullmatch('[a-z][a-z0-9-]{1,63}',actor) and actor not in who,'joint reviewer conflict');who.add(actor)
        g.require(type(report['round']) is int and report['round']==i and report['subject_sha256']==target and report['previous_sha256']==prev and report['outcome']=='pass' and report['checks']==dict.fromkeys(CHECKS,'pass'),'joint review mismatch')
        prev=g.digest(report)

def _draft(r,m):
    """Private shape only. A draft can never be submitted to validate/fold."""
    delta.fields(r,FIELDS.replace(' operation_id','').replace(' qa',''),'batch draft')
    g.require(r['schema']=='akn4eu/batch@1', 'draft schema')
    if delta.array(r['revisions'],'revisions'):
        import revisions
        for row in r['revisions']:
            revisions.conditional(row,r['predecessor'])
    for key in ('run_id','source_sha256','predecessor','parent_manifest_sha256'):delta.check_sha(r[key],key)
    g.require(r['document_key']=='batch:'+r['run_id'],'draft identity')
    # Bind draft bytes for the PDF identity check only, never a QA verdict.
    g.require(all('operation_id' not in c for c in r['changes']), 'not a draft')
    _content(r,m,draft=True)

def _content(r,m,*,draft=False):
    g.require(m['logical_sha256']==r['predecessor'] and g.sha(g.enc(m)+'\n')==r['parent_manifest_sha256'],'stale active edition')
    changes=delta.array(r['changes'],'instruments');revs=delta.array(r['revisions'],'revisions');lane=r['lane']
    g.require(lane in ('special','weekly','night') and (changes or revs),'empty or unknown run')
    if lane=='special':g.require(len(changes)==5 and not any(c['instrument']['case_law'] for c in changes) and not any(x['action']=='judgment' for x in revs) and r['parent_manifest_sha256']==v.BASE_MANIFEST,'one initial set of five')
    elif lane=='weekly':g.require(admissions(changes,revs)<=5,'weekly intake exceeded')
    else:g.require(changes and not revs,'nightly scope')
    delta.bind_pdf_order(dict(r,changes=[dict(c,operation_id=g.digest(c)) for c in changes]) if draft else r)
    for member in changes:
        delta.first_admission_sources(member)
    g.require(all(x['as_of']<=r['date'] for x in revs),'revision postdates batch')
    g.require(g.digest([x['source_sha256'] for x in changes])==r['source_sha256'],'source set')
    keys=[x['document_key'] for x in changes];subjects=keys+list(revision_scopes(revs).values())
    g.require(len(keys)==len(set(keys)) and len({c['source_sha256'] for c in changes})==len(keys),'duplicate document')
    issues=r['issues'];g.require(type(issues)==dict and set(issues)==set(subjects) and all(type(n) is int and n>0 for n in issues.values()) and len(set(issues.values()))==len(issues),'issue scope')
    delta.date(r['date']);g.require(v.SEMVER.fullmatch(r['version']),'version format')
    note=delta.prose(r['notes'],'missing notes');delta.public_json(note)
    g.require(note.startswith('# ') and 'v'+r['version'] in note.splitlines()[0] and '\n## TL;DR\n' in note and DISCLAIMER in note and note.endswith('\n'),'English release note contract')
    g.require(set(re.findall(r'(?<!\w)#([1-9]\d*)\b',note))==set(map(str,issues.values())),'release note issues')

def check_unique(G):
    identities={};judgments=set();sources=set()
    for l,p in G.nodes.values():
        if l=='JudicialDecision':
            for k in ('ecli','celex'):
                if p.get(k):
                    key=k,p[k].upper();g.require(key not in judgments,'duplicate judgment');judgments.add(key)
        if l=='SourceManifestation' and p.get('sha256'):sources.add(p['sha256'].removeprefix('sha256:'))
    for doc in successor.registered(G):
        work=delta.work(doc);identities.setdefault(work,set()).add(doc)
    return identities,judgments,sources

def fold(G,r,m):
    old=G.nodes['release'][1];op=r['operation_id'];prev=r['predecessor']
    g.require(old['operation_id']==m['operation_id'] and old['logical_sha256']==prev and not successor.contains(G,op),'replay or drift')
    for l,p in G.nodes.values():
        if l=='Change':g.require(g.parse(p['details']).get('run_id')!=r['run_id'],'run already released')
    version,level,contract=v.policy(G,m,[c['document_key'] for c in r['changes']]);before=v.inventory(G)
    g.require(G.fingerprint()==prev,'changed predecessor')
    historical=op==_V101_OPERATION
    if historical:
        g.require(r['parent_manifest_sha256']==v.BASE_MANIFEST and g.digest(r)==_V101_REQUEST,
                  'historical editorial replay binding')
    translations=[] if historical else public_view.translations(G,r['notes'])
    inherited=None if historical else public_view.inherited_text(G)
    del G.nodes['release']
    if r['revisions']:
        import revisions
        edits=[x for x in r['revisions'] if x['action']!='judgment']
        cases=[x for x in r['revisions'] if x['action']=='judgment']
        revisions.apply(G,edits,op)
    if r['revisions'] and cases:
        import judgments
        judgments.apply(G,cases,op,prev)
    if historical:
        public_view.apply(G)
    members=[];identities,judgments,sources=check_unique(G)
    for c in r['changes']:
        key=c['document_key'];work=delta.work(key)
        g.require((key.endswith(':eng') or delta.federal(key)) and work not in identities and c['source_sha256'] not in sources,'duplicate work, edition or language')
        g.require(not (key.startswith('celex:52026XC06013@') and delta.LEGACY_GUIDE in successor.registered(G)),'known parallel publication')
        published=delta._published(c['instrument']['metadata'])
        g.require(delta.date(c['instrument']['metadata']['document_date'])<=delta.date(r['date']) and
                  (published is None or published<=delta.date(r['date'])),'unpublished expression')
        meta=c['instrument']['metadata']
        g.require(meta['case_law_research']['cutoff_date']<=r['date'] and all(x['verified_on']<=r['date'] for x in meta['source_attributions']['records']),'source verified after batch date')
        if r['lane']=='special':g.require(initial_scope(key),'initial scope')
        members.append(dict(successor.append(G,c,prev),operation_id=c['operation_id']))
        identities,judgments,sources=check_unique(G)
    if inherited is not None:
        final=public_view.inherited_text(G)
        g.require(all(final.get(uid)==row for uid,row in inherited.items()),'inherited source or commentary drift')
    after=v.inventory(G);delta_stats=v.measure(before,after,version,level,consolidated=v.consolidated(G,r['revisions']))
    g.require(r['version']==delta_stats['version'],'incorrect release version: expected '+delta_stats['version'])
    g.require(not any(l=='LegalUnit' and p['type']=='judicial_decision' and not p['ecli'] for l,p in G.nodes.values()),'judicial identity')
    details={k:r[k] for k in ('document_key','source_sha256','parent_manifest_sha256','version','date','run_id','issues','notes','qa','lane')}
    details.update(ontology=contract,documents=documents(r),members=members,delta=delta_stats,request_sha256=g.digest(r),
        revision_order=[x['issue_key'] for x in r['revisions']],revision_scopes=revision_scopes(r['revisions']),revisions_sha256=g.digest(r['revisions']),artifact=op,summary=r['notes'].split('## TL;DR\n',1)[1].strip().split('\n\n',1)[0])
    if translations:details['editorial_translations']=translations
    g.seal(G,op,prev,details);return G

def extend(path,req,manifest):
    r=g.parse(g.enc(req));validate(r,manifest)
    g.require(g.sha(Path(path).read_bytes())==manifest['sha256'],'predecessor bytes')
    return fold(g.open_graph(path),r,manifest)