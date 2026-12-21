# New judgments about existing instruments

Use one `judgment` row in the `revisions` array of `akn4eu/batch@1` per newly published decision, **not** per affected act. One decision can support several independently grounded links. Never resubmit the act or put this decision in an act-pair assessment. The issue key is the **literal verified ECLI**, including case and punctuation. Count it once toward the intake limit. The batch owner checks the publication window, the issue, permission, review identities, aggregate QA, version and release. A graph check alone cannot establish any of these facts.

This path only adds a new decision with at least one confirmed link. It cannot change a previous decision, revive a retired claim, promote a hint or close an unresolved candidate. Hold those changes for a separate, explicitly authorized revision. The original source documents, aliases, alternative mappings, decisions, evidence and pair assessments are not rewritten.

## Exact public row

Every listed field is required and objects are closed. Use the same canonical JSON as [BATCH.md](BATCH.md): `H(x) = graph.digest(x)`; `SHA(b) = graph.sha(b)` for original bytes or literal UTF-8 text. All digest fields and actor commitments are 64 lowercase hex characters, without prefixes. Dates are `YYYY-MM-DD`.

| Field | Value |
|---|---|
| `schema`, `action`, `prior` | `akn4eu/revision@1`, `judgment`, `null` |
| `predecessor` | Logical digest of the verified active predecessor, shared across the batch |
| `issue_key` | `proposal.decision.ecli`, without a prefix added by the adapter |
| `author` | Opaque commitment to the authenticated author, not an account name |
| `as_of`, `reason` | Evidence cut-off no later than the batch date; specific English explanation of the addition |
| `proposal`, `sources`, `reviews` | Objects and ordered arrays below |

### Proposal

`proposal` has exactly `decision`, `text`, `text_sha256`, `locator`, `authority`, `links`. Use a contiguous, verified, publicly reusable passage of the judgment in its source language, its literal `SHA(text)` and exact paragraph, operative point or bounded range. Never join disconnected extracts into an apparent quotation. `authority` explains the court's weight and limits in English. A summary, headnote, referral, party argument, press release, order or opinion cannot replace a judgment holding. `links` is a nonempty array.

`decision` uses the **extended** [judgment profile](PROFILES.md#judgments) in `delta.judgment`: `ecli`, `court`, `official_url`, `source_sha256`, `verified_on`, `decision_date`, `holding`, `procedural_posture`, `later_history`, `notice`, `docket`, `decision_type` (`judgment`), `source_language`, `analysis_language` (`en`), plus `celex` **only** for EU decisions. Explain the holding, posture, later history and attribution/reuse conditions in English. `source_sha256` covers the **entire original official manifestation**, not the selected excerpt. Record the actual judicial identifier, filing year, date and court route; do not generate or repair an ECLI, URL or docket from a pattern.

* EU: `C` or `T`, source language `en`, judgment-sector CELEX and the matching official English EUR-Lex `TXT` URL. Local ID `judgment-<CELEX>`.
* Germany: `BGH` civil `ZR`, `BAG` `AZR` or `BVerwG` `C` in the exact supported official formats. Source language `de`; omit CELEX entirely. Local ID `judgment-<literal ECLI>`. Keep the German evidence verbatim.

`judgments.unit_ref(row)` is `<literal ECLI>/<local ID>`. This namespace identifies a judicial `LegalUnit`, **not** another registered act or expression. Deduplication compares ECLI case-insensitively without rewriting it, judgment CELEX, known local aliases, decision court/date/docket, official URL and manifestation digest. A legacy provider number is not a CELEX. Check all joined cases, aliases, earlier instances, later treatment, existing judgments and open or rejected leads independently. Unsupported or ambiguous identities stay out.

### Ordered sources

`len(sources) == 1 + len(proposal.links)`. Every witness carries `official_verified`, `public`, `rights_cleared`, `privacy_checked`, all literal `true`. These flags describe an external verification; they do not grant permission.

1. `sources[0]` adds `prior` (`null`), `ecli`, `published_on`, `official_url`, `source_sha256`, `locator`, `quote`, `quote_sha256` to the four flags. ECLI, URL and full byte digest match `decision`; `locator`, `quote`, `quote_sha256` exactly match the proposal's locator, complete selected text and text digest. Require `decision_date ≤ published_on ≤ verified_on ≤ as_of`. Verify the publication date independently, not by assuming it equals the decision date.
2. `sources[i+1]` is the [original-law witness](REVISIONS.md#official-evidence) for zero-based link `i`: four flags plus `prior`, `celex`, `published_on`, `official_url`, `source_sha256`, `locator`, `quote`, `quote_sha256`. `prior = revisions.prior(G, target_ref)` contains `uid`, `origin`, `row_sha256`, `content_sha256`. Quote and locator match the target anchor exactly. Require publication by the decision date and the verified original English URL. Repeated targets still need a witness in each position. Keep one digest per URL and one publication date per work; never reuse one file's bytes for another identity.

### Each link

| Field | Value |
|---|---|
| `source` | `{document_key: <literal ECLI>, canonical_ref: judgments.unit_ref(row)}` |
| `target` | `{document_key, canonical_ref}` resolving exactly to a current text-bearing unit of an existing registered English OJ expression |
| `relation_family`, `scope`, `directionality`, `assertion_mode` | `judicial_to_legislation`, `inter_document`, `directed`, `judicial` |
| `relation`, `legal_effect` | `interprets`, `applies` or `reviews_validity_of` with `interpretive`; material citation alone uses `references` with `none_asserted` |
| `confidence`, `review` | `high`, `{"status":"accepted","independent_qa_rounds":2}` |
| `reasoning`, `narrowness` | English explanation grounded in both passages; why this exact provision and not a broader or narrower one |
| `evidence` | Exactly two `delta.cross_anchor` records, source then target |

Each anchor has `document_key`, `canonical_ref`, `anchor_role`, `quote`, `locator`, `char_start`, `char_end`, `quote_sha256`, `node_text_sha256`. Roles are `judicial_source`, `referenced_target`. Locators equal the proposal locator and the stored unit locator respectively. Use half-open Unicode code-point offsets into the selected judgment passage and the entire current target text, respectively. Bind each literal quote and its full text separately. The official file hash is a different commitment.

Apply `delta.endpoint` and `delta.local_semantics`. Supported targets are exact `article_paragraph`, `recital` and `annex_point` addresses, including supported historical spellings and OJ guidance points. No act-level, structural, alternate, retired, consolidated, derived-corrigendum, missing or judicial target. If the quotation lies inside a narrower stored child, hold the broader link. Never widen the target to evade an unsupported child type. Independently check the printed numbering, expression in force, exceptions, temporal scope and whether an annex contains operative text rather than a heading. A text match cannot establish these facts.

* A recital interpretation additionally requires `interpretation_quote`, an exact substring of the source anchor explicitly construing the recital. `applies` and `reviews_validity_of` cannot target recitals or guidance.
* Only `reviews_validity_of` adds `validity_outcome` (`valid`, `invalid`, `partially_invalid`), `validity_subject_ref` (exact target ref), `validity_subject_evidence_id` (`H(evidence[0])`), `validity_subject_quote` (literal substring of that source anchor identifying the reviewed subject) and `separable_norm: true`. Only the supported EU courts qualify. Verify that the operative decision actually addresses the separable norm, not merely its legal basis. The digest identifies the reviewed anchor; it does not prove that interpretation.
* No duplicate predicate for one decision and target. Citation-only `references` cannot accompany a substantive link to that same target. No authored inverse, mirrors, edge ID or review commentary. Pinpoints, authority, posture and edge ID are derived into the assertion.

## Review and authentication boundary

`reviews` contains exactly two ordered records. Each has `round` (integer 1 then 2), `reviewer` (opaque actor commitment), `outcome` (`pass`), `subject_sha256` (`judgments.subject(row) = H(row excluding only reviews)`), `previous_sha256` (`null`, then `H(reviews[0])`), `report_sha256` (`SHA` of exact, independently obtained report bytes including any final newline) and `checks`.

Every check must equal `pass`. The exact keys in `judgments.CHECKS` are `official_text`, `expression_and_date`, `evidence`, `prior_and_lineage`, `dependencies`, `omissions`, `reasoning`, `rights_and_privacy`, `identity_and_aliases`, `authority_and_history`, `narrowest_target`, `direction_and_effect`. No author may review the judicial selection. The two reviewers must differ and report digests must not be reused. QA1 examines the official full decisions and provisions, including missing links and contradictions. QA2 independently challenges the integrated selection and the first report. Re-review changes. The two additional batch reviews bind the final ordered rows **including** their item reviews.

**Before submission**, the authorizing controller must independently authenticate the author, reviewer identities, report verdicts, subjects, previous-report chain, evidence, reuse and publication rights. Bind the official header, locator, extract and exact file using the original bytes and independent comparison. No provider enrichment or private reports belong in a public row. The controller can check the authenticated records in memory:

```python
item_digest = judgments.verify_bindings(
    row, author=trusted_author_commitment,
    reports=[(trusted_qa1_record, raw_report_1), (trusted_qa2_record, raw_report_2)],
    sources=trusted_ordered_witness_and_file_pairs,
)
```

Each external record is an independently authenticated copy of the exact corresponding public metadata object, paired with nonempty raw `bytes`. Supply one pair per witness in `sources` order, even when two witnesses use the same file. The result is `H(row)`; bind it and the exact batch bytes in the separate authorization. Never construct the trusted side from the request. This helper checks equality and hashes, not signatures, provenance, PDF extraction, legal merit or permission. Public replay via `apply` checks the commitments only. Without independent authentication, withhold the item.

## Batch integration and readback

Partition `batch.revisions` by `action == 'judgment'`, preserving relative order. Check the original logical and file digests **before** detaching `Release`. Stage ordinary revisions first; then `judgments.apply(G, rows, op, predecessor)` once for the judgment partition, before appending new instruments. A detached graph relies on the caller's verified predecessor; the intermediate fingerprint may already differ. A stale target snapshot fails. Do not mix an edit to a judicial target with intake against its earlier reading. For subsequent instrument appends, include every staged `JudicialDecision` in the trusted registry passed to `delta.validate` and check source and docket collisions. Only the batch owner seals, once.

`apply` returns `None`, does not seal and assigns changes only after all rows validate. Discard the whole candidate on failure. `AnalysisRun` events use `akn4eu/judgment@1`, a separate ledger from ordinary revisions. `index` is the position **within the judgment partition**. Scalar `/@judgment/…` occurrences identify their contextual target artifact and source occurrence; they are not fields in the original file. Judgment bytes are bound by `SourceManifestation`, not by that contextual artifact. `graph.recover` ignores the overlays. Neither the act registry nor its pair table changes.

Run `graph.audit(G)`, `revisions.audit_history(G)` and `judgments.audit_history(G)` before sealing and after read-only reopen. Reconcile `judgments.history(G_or_reader, uid=None)` with the exact submitted rows for the operation. Filter by event, literal ECLI, unit, target or revision. `Reader.case_law` returns the active kind with perspective; `judgments.view(assertion, owner_ref)` derives `interpreted_by`, `applied_by`, `validity_reviewed_by` or `referenced_by` only for confirmed inbound views. `Reader.explain` returns both anchors and both review commitments. Preserve older statuses and reasons separately. For offline protocol tests run `python -B -m unittest -v test_judgments` beside the adapters. All fixture texts, reviews and verdicts are synthetic and inadmissible for publication.
