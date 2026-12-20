"""Bound migration dispositions, not corrections to any source assertion."""

# Specific to the SHA-locked source inventory. A later ingest is not subject to
# these addresses. No reference, legal effect, quote, or original review is edited.
GAPS = {
    8: {
        123: 'Article 6(1) is not one of the paragraphs inserted by amendment point (8). That point refers back to paragraph 1, not vice versa.',
        128: 'The source identifies Article 6(1), not the separate insertions (1a) to (1c) in point (8). A back-reference cannot establish this direction.',
        133: 'The citation concerns Article 10(2), points (f) and (g). Point (9) changes paragraphs 1, 5 and 6; the shared article does not resolve the pinpoint.',
        141: 'Point (19) refers to Article 6(1). The changes made by point (8) concern inserted paragraphs 1a to 1c, not paragraph 1.',
        157: 'Article 70(2) is cited, but the selected amendment replaces Article 70(8).',
        166: 'Article 17(3) is cited, whereas point (11) replaces Article 17(2).',
        169: 'The reference is to Article 2(13). Point (2) replaces paragraphs 2 and 7. Point (3) inserts paragraph 13 and has its own separate record.',
        171: 'Article 6(6) and (7) are cited, not the insertions in Article 6(1a) to (1c) addressed by point (8).',
        172: 'Point (10) replaces the second subparagraph of Article 11(1), not the cited Article 11(3).',
        174: 'The cited delegations in Article 43(5) and (6) are not the change to Article 43(3) in point (19).',
        178: 'The cited obligation is Article 50(2); point (20) changes Article 50(7).',
        181: 'References to Article 6(5), (2) and (1) do not select the new paragraphs introduced by point (8).',
    },
    9: {
        89: 'Point 167 cites CRA Article 13(2). Shared discussion of the duty does not expressly identify point 156.',
        137: 'Point 249 retains the assessment duty despite certification, without an express reference to point 156.',
        147: 'Point 240 does not expressly direct the reader to point 232. The absence of input concerns the preceding review in point 239.',
        357: 'The repeated Annex I standard is not an express forward reference from point 157 to point 164.',
    },
    11: {
        765: 'Point 9 cites Article 26 as a whole; the choice of paragraph 1 rather than 2 remains open in qa1-blocked-cra-02. Neither paragraph is selected by this migration.'
    }
}

def withhold(records, docs, manifest):
    if len(docs) != 12 or len(manifest) != 12:
        raise ValueError('baseline only')
    for i, group in GAPS.items():
        name='edges' if i == 11 else 'canonical_edges'
        for n, gap in group.items():
            pointer=f'/{name}/{n}'
            prior=records[i,pointer]
            e=docs[i][name][n]
            kind='references_with_role' if i==11 else 'references'
            if prior['status']!='confirmed' or e['relation']!=kind:
                raise ValueError('unexpected prestate at '+pointer)
            links=list(prior.get('links', []))
            if i==11:
                if docs[i]['unresolved'][1]['unresolved_id']!='qa1-blocked-cra-02' or records[i,'/unresolved/1']['status']!='open':
                    raise ValueError('unbound counterevidence')
                links.append([11,'/unresolved/1'])
            records[i,pointer]=dict(prior, status='hint',why=gap,links=links,
                prior_assessment=prior,review_basis='bounded pinpoint and direction review; preservation only')
