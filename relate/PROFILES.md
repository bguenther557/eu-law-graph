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

## German federal statutes

`delta.FEDERAL` lists the admitted statutes: BSIG, BDSG and TKG. A new entry needs source verification, review and tests.

**Source.** The consolidated wording published by the Federal Ministry of Justice and the Federal Office of Justice on `www.gesetze-im-internet.de`. The official version is the Federal Law Gazette. `official_url` is `https://www.gesetze-im-internet.de/SLUG/xml.zip` and `source_sha256` covers the archive as downloaded. The service replaces this file with every build and keeps no earlier one, so the digest identifies the edition and the address alone does not. Before admission compare every section with a second official rendering, and compare the state of amendment, commencement clauses and transitional rules with the Gazette.

**Key.** `gii:SLUG@YYYY-MM-DD:deu`, for example `gii:bsig_2025@2027-01-01:deu`. The date is the day for which the wording was checked. It is not the date of entry into force, of the last amendment or of the service build, and it does not mean that every provision already applies. `consolidation` in the attribution record adds the document number and build date of the service, the first promulgation and its status lines verbatim. It must hold that promulgation ≤ build date ≤ date in the key ≤ `verified_on`. `metadata` uses `celex: null`, language `de`, `akn4eu_document_name: FEDERAL_STATUTE`, root `act`, prescriptive `true`. A later wording of an admitted statute is no new work and cannot be appended yet. That needs its own reviewed rule. Published keys and unit IDs, including those with `-neNNNN`, must then stay addressable.

**Units.** German wording is the only text. Explanations are English. No translation is stored as law.

| Printed unit | `type` | Local ID | Locator |
| --- | --- | --- | --- |
| Subsection | `article_paragraph` | `par-30-abs-2` | § 30 Abs. 2 BSIG |
| Section without subsections | `article_paragraph` | `par-1` | § 1 BSIG |
| Numbered definition, if the section is split | `article_paragraph` | `par-2-nr-22` | § 2 Nr. 22 BSIG |
| Numbered row of an annex | `annex_point` | `annex-1-nr-1.1.1` | Anlage 1 Nr. 1.1.1 BSIG |

Sentences, numbers and letters are addresses inside a unit, not units. The text is stored once. `segments` maps each address to its place: `s-2@211-900 s-2-nr-4@430-560`. Numbers and letters are printed. Sentences are counted, because the source does not number them. A subsection with one sentence has no sentence level. If one sentence contains two lists with the same numbers, those numbers have no address.

Two sections can be in force under one number, such as § 66 BSIG since 26 November 2026. Both then carry the serial of their official norm number (`par-66-ne0069`, `par-66-ne0071-abs-1`) and the section title in the locator. Neither has the plain address. `norm_number` replaces the page fields. `section_path` follows the arrangement of the service, which can differ from the Gazette.

`applicability` is empty or an English note that starts with `As of YYYY-MM-DD: ` and the date of the key, so that it stays true when the law moves on. It says that the stored wording is not applicable yet or no longer, why, until when and where the applicable wording is printed. Example: § 66 BSIG keeps the earlier definition of critical installation (§ 2 Nr. 22 BSIG) in force until an ordinance under the KRITIS-Dachgesetz takes effect. A repealed section without text keeps its heading only, with the repeal as the note.

An address shows that a cited place exists, not that the citation is right. After renumbering a statute can point to the wrong subsection. Compare the subject matter before you add a relation. Judgments inside the package of a statute are not covered.

**Relations to EU law.** Keep three statements apart:

| Statement | Relation |
| --- | --- |
| The statute turns a provision of a directive into national law | `transposes` |
| It carries out or supplements a mandate that a regulation gives to the Member States (“shall”) | `implements_regulation` |
| It uses an option of a regulation (“may”) or its express reference to Member State law as a possible basis | `exercises_opening_clause` |
| It merely names the other provision | `explicitly_references`, `references_with_role` |

The first three form the family `national`. They run from a statute to an article or annex of an EU act and are analytical assessments with `legal_effect: none_asserted`. `bridge_proposition` states the basis, `residual_differences` must name what differs or was compared, and the disclaimer is `delta.NATIONAL_DISCLAIMER`. The code checks only directive against regulation; whether a regulation commands or permits is for author and reviewers to decide. Silence of a regulation is neither. If the statute goes beyond a directive, `transposes` covers the corresponding part only. A reference alone proves no transposition, and none of these relations asserts that transposition is complete or correct. `implements`, `delegated_under`, `has_legal_basis_in`, `amends` and `repeals` from a statute to an EU act are refused, and so is any formal relation from EU law to a statute. List these assessments under `implicit` in the pair record. Other statutes cited by a statute stay in `unresolved` as `gii:SLUG` without a date, because such a reference normally follows the wording in force at the time.

**Corrections.** Relations of an admitted statute can be replaced or withdrawn with the admitted file. Its text cannot be corrected under this version of the contract.

## Judgments

Use `instrument.case_law` and a `judicial_decision` unit with the existing node fields. Keep `decision.ecli`, `court`, `official_url`, `source_sha256`, `decision_date`, `verified_on`, `holding`, `procedural_posture`, `later_history`, `notice`. Decision date ≤ verification date ≤ research cutoff. Use an official pinpoint and the **original wording in the verified source language** for text and evidence. Write the holding, procedural posture, later-treatment analysis, weight, limitations and rationales in English. A language flag cannot prove this: compare the official header, dispositive part, reasons, paragraph boundaries and any later treatment during independent review. An order, opinion, referral question, party submission, press release or headnote is not a judgment holding.

* EU: keep `celex`, ID `judgment-<CELEX>`, `court` `C` or `T`, `6YYYYCJNNNN` or `6YYYYTJNNNN`, and `ECLI:EU:<court>:<decision year>:<positive serial>`. The CELEX year is the filing year, not necessarily the judgment year. Use the exact matching EUR-Lex `TXT` URL in the instrument language. The original EU shape remains valid. For the extended shape supply **all** of `docket`, `decision_type: judgment`, `source_language` (instrument language), `analysis_language: en`. Check the leading case number against the filing year and ordinal, including any printed suffix or joined cases in the source review. Unsupported identities stay out.
* Germany: **omit** `celex`; use `judgment-<literal ECLI>` and all four extended fields, with `source_language: de` and `analysis_language: en`. Keep the actual German `Urteil` text and pinpoint, not a translation. `german_judgment` checks the supplied ECLI, court, decision date, docket, form and route against one another. Only the BGH civil `ZR` PDF on `www.bundesgerichtshof.de`, BAG `AZR` decision page on `www.bundesarbeitsgericht.de`, and BVerwG `C` PDF on `www.bverwg.de` in the exact supported formats are admitted. Do not generate a URL or ECLI from those patterns. Other courts, order types, alternate routes and opaque identifiers require reviewed profiles. No aggregator is an official source.

Judgment edges use only the existing `judicial_to_legislation` family, `inter_document` scope, `judicial` mode, directed canonical edge from case to supported unit and inverse inbound projection. Anchor the case side with the judgment node ID. `applies` and `reviews_validity_of` cannot target recitals or guidance. German courts cannot assert EU validity outcomes here. Keep the existing relation meanings; a citation alone is not interpretation. Do not place a judgment in the ordinary act-to-act cross table or invent case-to-case edges.

For every append pass the trusted, current graph's `JudicialDecision` properties as `existing_judgments=` to `delta.validate`, including all decisions already staged in that batch. The additional index uses `ecli` and `celex` strings (empty CELEX for German decisions in the graph projection). Legacy text-only callers have only a local-ID collision guard, not a complete case registry. Also check the underlying decision, court/date/docket, source manifestations, earlier instances and existing relations before admitting anything. One judgment is one document, not a new judgment per affected act. Add supported missing links to existing judgments through reviewed corrections, not by cloning a decision.

Run `python -B -m unittest test_delta test_profile` beside the adapter. Public identifiers in the fixtures test syntax and route matching only. Their texts, mappings and simulated reviews make no legal claims.
