"""Semantic release policy. Count graph content, never storage or audit growth."""
import re
import graph as g

BASE_MANIFEST = '1fe5acb7addc2ea5210953ab1232c4d0f77bf770b77204b3e2217ee84376b4b6'
SEMVER = re.compile(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)',re.ASCII)
SUBSTANTIVE = frozenset('article_paragraph point recital annex_point article subunit subpoint derived_unit preamble_citation case_law judicial_decision operative_clause preamble_legal_basis binding_formula preamble_text recommendation_point guidance_point'.split())
STRUCTURE = frozenset('heading chapter section conclusion footnote document_title legal_act preamble_acting_entity preamble_enacting_formula preamble_title_part title annex_header annex_class preamble_whereas_formula preamble_recital_introducer enacting_formula legal_expression'.split())

def next_version(old, nodes, edges, new_nodes, additions, removals, ontology):
    g.require(isinstance(old,str) and SEMVER.fullmatch(old),'version format')
    g.require(all(type(i) is int and i>=0 for i in (nodes,edges,new_nodes,additions,removals)) and removals<=edges,'invalid inventory')
    g.require(ontology in ('breaking','new_act_class','additive','same'),'unreviewed ontology change')
    a,b,c=map(int,old.split('.'))
    if ontology in ('breaking','new_act_class') or new_nodes>nodes:
        return f'{a+1}.0.0'
    if ontology=='additive' or new_nodes or 2*additions>edges:
        return f'{a}.{b+1}.0'
    return f'{a}.{b}.{c+1}'

def inventory(G):
    nodes=set(); edges=set()
    for uid,(label,p) in G.nodes.items():
        if label=='LegalUnit':
            kind=p['type'];g.require(kind in SUBSTANTIVE|STRUCTURE,'unknown unit class: '+kind)
            if kind not in SUBSTANTIVE or not p['text'].strip() or p.get('retired') is True:continue
            # A judgment and its text-bearing unit form one address. Versions of one
            # address do not add a unit, nor do parallel copies of the same text.
            doc=p['doc'].removesuffix('~alternative')
            nodes.add(('judgment',p['ecli']) if p.get('ecli') else (doc,p['local']))
        elif label=='RelationAssertion' and p['status']=='confirmed':
            g.require(p['identity'] not in edges,'duplicate active assertion');edges.add(p['identity'])
    return nodes,edges

def baseline_policy():
    from pathlib import Path
    b=Path(__file__).with_name('vocabulary.json').read_bytes()
    g.require(g.sha(b)=='5a55eaa13f2e87d88e90ca20f6bd302afad0c4f3ce37cd2364e2ec67c4c85007','baseline vocabulary drift')
    return g.parse(b)

def policy(G,manifest,admitted=()):
    """Supporting German statutes is no new class of law. The first admitted statute is."""
    import delta
    docs=[p['doc'] for l,p in G.nodes.values() if l=='LegalExpression'] if G else []
    statutes=any(delta.federal(key) for key in (*docs,*admitted))
    spec=sorted([g.enc([k,kind]) for k,kinds in delta.FAMILIES.items() if k!='national' or statutes for kind in kinds.split()] + [g.enc([k,s,t,kind]) for k,(s,t,kinds) in delta.LOCAL_RULES.items() for kind in kinds.split()]+[g.enc(['role',role]) for role in delta.REFERENCE_ROLES])
    contract={'classes':['eu-legislation','eu-guidance','judgment']+['german-federal-statute']*statutes,'rules':spec,'units':sorted(SUBSTANTIVE),'structural':sorted(STRUCTURE),'inverse':delta.INVERSE,'symmetric':sorted(delta.SYMMETRIC)}
    if g.sha(g.enc(manifest)+'\n')==BASE_MANIFEST:
        info=dict(version='1.0.0',ontology=baseline_policy())
    else:
        info=g.parse(G.nodes['change:'+manifest['operation_id']][1]['details'])
        g.require(info.get('version')==manifest.get('version') and manifest['tag']=='v'+info['version'],'unknown version base')
    old=info['ontology'];change='same'
    if old!=contract:
        change='additive'
        if set(contract['classes'])-set(old['classes']):change='new_act_class'
        if (any(set(old[k])-set(contract[k]) for k in ('units','structural','rules','classes'))
            or any(contract['inverse'].get(k)!=v for k,v in old['inverse'].items()) or old['symmetric']!=contract['symmetric']):change='breaking'
    return info['version'],change,contract

def consolidated(G, rows):
    """Only a reviewed, exact mapping migration may reduce active unit counts."""
    removed = set()
    for row in rows:
        if row['action'] != 'canonicalize_mapping':
            continue
        archived, registered = set(), set()
        for binding in row['proposal']['units']:
            uid = binding['prior']['uid']
            label, unit = G.nodes[uid]
            history = binding['decision'] != 'retain'
            g.require(label == ('HistoricalUnit' if history else 'LegalUnit') and not unit['ecli'],
                      'mapping unit inventory drift')
            if unit['type'] in SUBSTANTIVE and unit['text'].strip() and not unit.get('retired'):
                (archived if history else registered).add((unit['doc'].removesuffix('~alternative'),unit['local']))
        removed.update(archived - registered)
    return removed


def verify_consolidation(G, rows, delta):
    removed = consolidated(G, rows)
    expected = ({'nodes_consolidated': len(removed), 'consolidated_sha256': g.digest(sorted(removed))}
                if removed else {})
    g.require({k:delta[k] for k in ('nodes_consolidated','consolidated_sha256') if k in delta} == expected
              and delta['nodes_before'] + delta['nodes_added'] - len(removed) == delta['nodes_after'],
              'mapping delta drift')


def measure(before,after,old,ontology,*,consolidated=frozenset()):
    nodes,edges=before; nn,ne=after
    added_nodes=len(nn-nodes);added=len(ne-edges);removed=len(edges-ne)
    g.require(nodes-nn == consolidated,'substantive unit removal needs a reviewed migration')
    migration = (dict(nodes_consolidated=len(consolidated),consolidated_sha256=g.digest(sorted(consolidated)))
                 if consolidated else {})
    return dict(**migration,predecessor_version=old,ontology_change=ontology,nodes_before=len(nodes),nodes_after=len(nn),nodes_added=added_nodes,
                confirmed_before=len(edges),confirmed_after=len(ne),confirmed_added=added,confirmed_removed=removed,
                version=next_version(old,len(nodes),len(edges),added_nodes,added,removed,ontology))
