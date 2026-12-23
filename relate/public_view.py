"""Historical edition replay and reviewed, separate commentary translations."""
from pathlib import Path
import graph as g

DIGEST='6adab8c9456970656df28261fc09d3cb8d82260c8aa463efc6a4801ff86b2654'
raw=Path(__file__).with_name('editorial.json').read_bytes()
g.require(g.sha(raw)==DIGEST,'editorial manifest drift')
EDITS=g.parse(raw)

TRANSLATION_HEADING = '## Editorial translations (German to English)'
_TRANSLATION_FIELDS = {'origin', 'field', 'original_sha256', 'text'}


def inherited_text(G):
    """Snapshot immutable text and provenance, including encoded nested fields.

    Occurrences include mirrors and unresolved targets without a judicial edge.
    Do not include dispositions: an explicit legal revision may retire an edge,
    but even then its prior reasoning, sources and quotations are immutable.
    """
    records = {}
    for uid, (label, row) in G.nodes.items():
        if (label in ('JudicialDecision', 'Rationale', 'EvidenceAnchor', 'SourceArtifact') or
                (label == 'LegalUnit' and (row.get('ecli') or row['type'] in ('case_law', 'judicial_decision')))):
            records[uid] = label, g.enc(row)
        elif label == 'Occurrence':
            records[uid] = (label, row['artifact'], row['ptr'], row['shape'],
                            tuple(row['names']), tuple(row['cells']), row.get('reasoning'), row.get('why'))
        elif label in ('RelationAssertion', 'HistoricalAssertion'):
            # A mapping revision changes visibility only. Compare the same original
            # assertion fields in both roles; the revision audit checks the role change.
            records[uid] = ('RelationAssertion', *(row.get(k) for k in ('origin', 'src', 'dst', 'details',
                            'reasoning', 'assessment', 'gap', 'content_sha256', 'edition_content_sha256')))
    return records


def translations(G, notes):
    """Resolve explicit translation selections against the unmodified predecessor.

    A fenced JSON array under TRANSLATION_HEADING in the reviewed batch notes
    carries each selector, original SHA-256 and exact English text. Using notes
    keeps the selection inside the existing order, aggregate QA and replay wire
    format. The result is a Change annotation, never a quote or a source edit.
    """
    lines = notes.split('\n')
    positions = [i for i, line in enumerate(lines) if line == TRANSLATION_HEADING]
    if not positions:
        return []
    g.require(len(positions) == 1, 'duplicate editorial translation section')
    tail = lines[positions[0] + 1:]
    g.require(tail[:2] == ['', '```json'] and '```' in tail[2:], 'editorial translation block')
    rows = g.parse('\n'.join(tail[2:tail.index('```', 2)]))
    g.require(type(rows) is list and rows, 'editorial translations must be a nonempty array')
    files = {r['blob'] for r in g.locked()}
    german_cases = {uid: p['origin'] for uid, (label, p) in G.nodes.items()
                    if label == 'JudicialDecision' and p['ecli'].startswith('ECLI:DE:')}
    decision_origins = set(german_cases.values())
    units = {t for s, k, t, _ in G.edges if k == 'UNIT' and s in german_cases}
    output = []
    seen = set()
    for row in rows:
        g.require(type(row) is dict and row.keys() == _TRANSLATION_FIELDS and
                  all(type(value) is str for value in row.values()), 'editorial translation fields')
        origin, field = row['origin'], row['field']
        label, cell = G.nodes.get(origin, (None, {}))
        g.require(label == 'Occurrence' and cell['artifact'] in files and cell['shape'] == 'object' and
                  (origin, field) not in seen, 'invalid or duplicate editorial translation origin')
        if origin in decision_origins:
            allowed = {'holding', 'procedural_posture', 'later_history'}
        else:
            kind, assertion = G.nodes.get(cell.get('revision'), (None, {}))
            g.require(kind == 'RelationAssertion' and assertion['origin'] == origin and
                      (assertion['src'] in units or assertion['dst'] in units), 'not German judicial commentary')
            allowed = {'holding', 'procedural_posture', 'reasoning'}
        g.require(field in allowed and field in cell['names'], 'not an editorial commentary field')
        raw_cell = cell['cells'][cell['names'].index(field)]
        original = g.parse(raw_cell) if raw_cell else None
        digest = row['original_sha256']
        g.require(type(original) is str and g.sha(original) == digest and
                  EDITS.get(digest) == row['text'] and original != row['text'],
                  'editorial translation is not bound to the predecessor and catalog')
        seen.add((origin, field))
        output.append(dict(row, kind='commentary_translation', source_language='de', target_language='en'))
    return output


def check_translation_annotations(G, notes, details):
    """Require the exact annotation inventory implied by the reviewed notes."""
    expected = translations(G, notes)
    g.require(('editorial_translations' in details) == bool(expected) and
              details.get('editorial_translations', []) == expected,
              'editorial translation readback drift')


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
    """Replay the fixed v1.0.1 editorial edition; not for new publications."""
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
