# Source profiles for `akn4eu/change@1`

This extends the [append contract](HANDOFF.md). The closed fields, publication grant, case-law audit, two instrument and two aggregate reviews, pair-by-pair decisions, projections, hashes and evidence checks still apply. The adapter checks consistency **offline**. It does not retrieve a document or certify its status, translation, attribution, rights, completeness, legal interpretation or review. Never use a test fixture as evidence or as a submission.

## Identity before extraction

Resolve an official final publication, not a proposal, draft, summary or machine translation. Check the issuer, title, identifier, edition, dates, language, final status and full text including annexes against that specific publication. Record the SHA-256 of the actual bytes, not a digest of a landing page or extracted text. A URL pattern does not prove that the publication exists or that the bytes match the text. Stop on an unexpected redirect, different edition, absent full text or unresolved rights. Do not repair a supplied identifier. Seek a separately reviewed revision for a correction or a second manifestation, not another copy of an existing work.

| Source | Expression and binding |
| --- | --- |
| Acts and consolidated texts | Existing `celex:` keys and exact matching EUR-Lex route. The date on a consolidated edition is not its adoption date. |
| Notices before 1 October 2023 | Literal `5YYYYXCMMDD(NN)` with a real issue date and positive two-digit sequence. The issue date must equal `publication_date`. Examples: `celex:52023XC0914(01)@oj:eng` and `celex:52023XC0918(01)@oj:eng`. Do not replace the suffix with an OJ page, issue or serial. |
| Act-by-act notices | `5YYYYXCNNNNN`, positive five-digit serial; OJ publication from 1 October 2023 in the indicated year. |
| English XHTML | `delta.XHTML` binds individual CELEX numbers to exact Publications Office CELLAR paths **and** byte hashes. Never guess a language from a slot or transplant a UUID. Other official EUR-Lex routes retain the original edition/language checks. |
| Final issuer PDFs | Only exact keys in `delta.FINAL_GUIDANCE`, with their exact official URL, byte hash and document date. `metadata.celex` is JSON `null`, not an empty string, C-number or fabricated CELEX. Check the official register and OJ for a canonical publication or already represented work before using a PDF. |

The Commission PDF profiles are `commission-guidance:C2025-5052-FINAL@final:eng`, `commission-guidance:C2025-5053-FINAL@final:eng` and `commission-guidance:C2025-7719-FINAL@final:eng` (`COMMUNIC`, provider `European Union`). Use the actual publication date; the printed C-number date alone is not proof of publication. `enisa-guidance:ISBN9789292047047-V1.0@final:eng` is ENISA's technical implementation guidance, version 1.0 (`REPORT`, provider `European Union Agency for Cybersecurity`). Use its publisher release date, 2025-06-26, for both dates; no separate day of adoption is inferred. All these profiles use `doc`, language `en`, and `akn4eu_frbrprescriptive: false`. A pinned PDF does not establish that no CELEX exists. New bindings require independent source verification, a reviewed allowlist change and tests.

`commission-guidance:C2026-5252-FINAL@final:eng` is a historical registry key only. It and `celex:52026XC06013@oj:eng` designate the same work for duplicate prevention. Do **not** infer verbatim equivalence, merge text or append the OJ edition as new guidance against that predecessor.

## Guidance units and citations

Retain headings, source order, locator, actual section path, pages and verbatim text. Do not turn an ordinal into a printed paragraph number. Each substantive guidance unit has `semantic_type: guidance_point`:

| Unit | `type` | Local ID | `guidance_point_number` |
| --- | --- | --- | --- |
| Printed point | `article_paragraph` | `guidance-point-001` etc. | Positive printed integer |
| Unnumbered unit | `article_paragraph` | `guidance-unnumbered-001` etc. | `null` |
| Annex unit | `annex_point` | `annex-` plus a stable local token | `null` |

These IDs are technical. Keep original printed labels in locators. The existing relation families still apply. Do not invent a relation to satisfy a minimum count. Guidance cannot create binding obligations; even an annex under `annex_to_provision` cannot assert binding effect. Treat guidance annexes as guidance in cross-document links. An outgoing cross-document assertion still requires the third exact `source_status` anchor and its specific allowed relation, mode and effect. Preserve documented intentional absences and unresolved items.

`delta.validate` screens literal citations only in the closed source-text and verbatim quote columns. The limited routes are ELI publication references on `data.europa.eu`, recognized EUR-Lex CELEX text links and the specified ENISA publication link (see `CITATION_URL`). No arbitrary EU-host paths, credentials, appended parameters, fragments, encoded substitutes, email or file paths. This exception does **not** apply to rationales, summaries, notes or reviews. It never rewrites the stored text. Each quoted slice must still match its source, offsets and SHA-256; verify source text against the official bytes separately. If a necessary passage fails privacy or rights review, withhold it and report the gap rather than editing the quotation. The scanner is not an anonymizer.

## Judgments

Use `instrument.case_law` and a `judicial_decision` unit with the existing node fields. Keep `decision.ecli`, `court`, `official_url`, `source_sha256`, `decision_date`, `verified_on`, `holding`, `procedural_posture`, `later_history`, `notice`. Decision date ≤ verification date ≤ research cutoff. Use an official pinpoint and the **original wording in the verified source language** for text and evidence. Write the holding, procedural posture, later-treatment analysis, weight, limitations and rationales in English. A language flag cannot prove this: compare the official header, dispositive part, reasons, paragraph boundaries and any later treatment during independent review. An order, opinion, referral question, party submission, press release or headnote is not a judgment holding.

* EU: keep `celex`, ID `judgment-<CELEX>`, `court` `C` or `T`, `6YYYYCJNNNN` or `6YYYYTJNNNN`, and `ECLI:EU:<court>:<decision year>:<positive serial>`. The CELEX year is the filing year, not necessarily the judgment year. Use the exact matching EUR-Lex `TXT` URL in the instrument language. The original EU shape remains valid. For the extended shape supply **all** of `docket`, `decision_type: judgment`, `source_language` (instrument language), `analysis_language: en`. Check the leading case number against the filing year and ordinal, including any printed suffix or joined cases in the source review. Unsupported identities stay out.
* Germany: **omit** `celex`; use `judgment-<literal ECLI>` and all four extended fields, with `source_language: de` and `analysis_language: en`. Keep the actual German `Urteil` text and pinpoint, not a translation. `german_judgment` checks the supplied ECLI, court, decision date, docket, form and route against one another. Only the BGH civil `ZR` PDF on `www.bundesgerichtshof.de`, BAG `AZR` decision page on `www.bundesarbeitsgericht.de`, and BVerwG `C` PDF on `www.bverwg.de` in the exact supported formats are admitted. Do not generate a URL or ECLI from those patterns. Other courts, order types, alternate routes and opaque identifiers require reviewed profiles. No aggregator is an official source.

Judgment edges use only the existing `judicial_to_legislation` family, `inter_document` scope, `judicial` mode, directed canonical edge from case to supported unit and inverse inbound projection. Anchor the case side with the judgment node ID. `applies` and `reviews_validity_of` cannot target recitals or guidance. German courts cannot assert EU validity outcomes here. Keep the existing relation meanings; a citation alone is not interpretation. Do not place a judgment in the ordinary act-to-act cross table or invent case-to-case edges.

For every append pass the trusted, current graph's `JudicialDecision` properties as `existing_judgments=` to `delta.validate`, including all decisions already staged in that batch. The additional index uses `ecli` and `celex` strings (empty CELEX for German decisions in the graph projection). Legacy text-only callers have only a local-ID collision guard, not a complete case registry. Also check the underlying decision, court/date/docket, source manifestations, earlier instances and existing relations before admitting anything. One judgment is one document, not a new judgment per affected act. Add supported missing links to existing judgments through reviewed corrections, not by cloning a decision.

Run `python -B -m unittest test_delta test_profile` beside the adapter. Public identifiers in the fixtures test syntax and route matching only. Their texts, mappings and simulated reviews make no legal claims.
