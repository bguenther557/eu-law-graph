# EU Law Graph

*Our edge? Every edge has a reason.*

EU Law Graph connects EU legislation and German federal statutes. It also links provisions to guidance and judgments. Each confirmed relationship comes with a rationale and references to its supporting passages. Use it to find a passage, inspect the rationale behind a mapping, or challenge it against the official sources. This project is independent of the EU and is not an official AKN4EU XML distribution.

## Scope

The graph covers EU and German federal law on information security, artificial intelligence and data protection. It includes cross-sector rules and their interpretation. Sector-specific coverage is limited to **telecommunications, managed services (MSPs), data centre services, managed security services (MSSPs) and finance**.

The deciding question is who the rule directly governs and in what capacity. A rule for another sector does not qualify just because an IT supplier serves that sector. Common product-security and digital identity rules can apply across industries. A rule addressed only to providers of a different regulated service is assessed separately. Amendments and implementing measures follow their operative scope.

This is a research boundary, not a conclusion about legal applicability. Original text, citations, historical versions and verified links remain intact, including references to instruments outside the selection.

### Legislation covered

The following acts are in [v2.0.0 — The Eagle Release](https://github.com/bguenther557/eu-law-graph/releases/tag/v2.0.0). Each act appears once, even if the graph contains more than one version or mapping. A citation alone does not count as coverage.

**Data protection**

- Regulation (EU) 2016/679 — General Data Protection Regulation (GDPR)

**Artificial intelligence**

- Regulation (EU) 2024/1689 — Artificial Intelligence Act (AI Act)
- Regulation (EU) 2026/1744 — Digital Omnibus on AI
- Commission Implementing Regulation (EU) 2026/1755 — AI Act evaluations of general-purpose AI models and proceedings on fines

**Cybersecurity and product security**

- Directive (EU) 2022/2555 — NIS 2 Directive (NIS2)
- Commission Implementing Regulation (EU) 2024/2690 — NIS2 cybersecurity risk management and significant incident criteria for specified providers
- Regulation (EU) 2024/2847 — Cyber Resilience Act (CRA)
- Commission Implementing Regulation (EU) 2025/2392 — CRA categories of important and critical products with digital elements
- Commission Delegated Regulation (EU) 2026/881 — CRA grounds for delaying the dissemination of notifications

**Digital operational resilience in finance**

- Regulation (EU) 2022/2554 — Digital Operational Resilience Act (DORA)
- Commission Delegated Regulation (EU) 2024/1772 — DORA incident and cyber threat classification and materiality thresholds
- Commission Delegated Regulation (EU) 2024/1774 — DORA ICT risk management tools and simplified framework
- Commission Delegated Regulation (EU) 2025/301 — DORA reporting deadlines and content for major ICT-related incidents, and voluntary notifications of significant cyber threats
- Commission Implementing Regulation (EU) 2025/302 — DORA forms, templates and procedures for incident reporting and cyber threat notifications

**German federal statutes**

- BSI-Gesetz (BSIG) — BSI Act
- Bundesdatenschutzgesetz (BDSG) — Federal Data Protection Act
- Telekommunikationsgesetz (TKG) — Telecommunications Act

The graph stores the German wording as of 1 January 2027, with explanations in English. The English names above are for orientation only. The texts come from [Gesetze im Internet](https://www.gesetze-im-internet.de/). The [Federal Law Gazette](https://www.recht.bund.de/) is authoritative. Check the `applicability` note and any later amendments before relying on a provision.

For example, [look up](./relate/READER.md#german-statutes) `gii:bsig_2025@2027-01-01:deu/par-30-abs-2` to compare § 30 Abs. 2 BSIG with Article 21(2) of the NIS 2 Directive. The [German source profile](./relate/PROFILES.md#german-federal-statutes) distinguishes transposition of a directive, implementation of a mandate in a regulation, use of an opening clause and a simple citation. A citation alone does not establish transposition. No link certifies complete or correct implementation.

### Commission guidance covered

Guidance explains legislation but is not binding.

- C(2025) 5053 final — Guidelines on the definition of an AI system (AI Act, Article 3)
- C(2025) 5052 final — Guidelines on prohibited AI practices (AI Act, Article 5)
- C/2026/6005 — Guidelines on transparency obligations (AI Act, Article 50)
- C(2026) 5252 final — Guidance on the Cyber Resilience Act

Judgments are reported separately. **To check another release,** use the [reader’s `coverage` query](./relate/READER.md) on the file selected by `current.json`.

## Which file is current?

**Only [current.json](./current.json) at a pinned `main` commit selects the operative graph.** Download the `.rl` file identified by its `name` field from that exact release. Never select by date, by filename alone or by the GitHub “latest” shortcut. Each release includes `manifest.json`, `qa.json` and `changes.md`. The release manifest identifies the graph asset, byte length, SHA-256, logical graph digest, build commit, predecessor and reviewed operation. The Git source archive alone does not include that binary.

**Repository rename.** Use `bguenther557/eu-law-graph` for all downloads. Historical releases still record `bguenther557/AKN4EU` in their signed-off metadata. Use the current reader with the unmodified manifest. New releases use `eu-law-graph.rl`. The three earlier releases retain `akn4eu.rl`. Upgrade older readers that hard-code that filename. The `akn4eu/` schemas are unchanged. The rename changes no legal text or mapping.

For read-only legal research, agents need only the native `.rl` file and a compatible reader after verifying the release. No archive extraction, Relate CLI or rebuild is required. A storage-only edition can have a new release tag, asset ID and file SHA-256 with the same legal operation ID and logical digest. Always use the tag and asset ID from the pinned manifest, not a tag guessed from the operation ID.

The eleven instrument files and `cross-relations-mappings.md` at [the migration baseline](https://github.com/bguenther557/eu-law-graph/tree/8088ea1a49ba457d2cd384ad3d7b93f1623d9e6a) are **historical, read-only reconstruction inputs**, not current mappings or publication targets. `requests/` contains sealed transaction inputs of releases up to v1.1.0, not an alternative editable graph. Even a public release or a completed request is not an activation receipt. If the manifest or asset cannot be verified, stop: do not fall back to those files.

## Read locally

Use Python 3.12+ with `relate-db==1.7.0`. No server, personal token or private automation is needed. Pin the repository revision first. Compare the selected release and tag commit, `immutable` status, asset ID, byte count and SHA-256 against GitHub's release information and the manifest. Check that the release's `manifest.json` agrees with `current.json`; the release notes are not an integrity record. The example uses a temporary read-only copy and never submits a change.

```sh
python3 -m venv .venv
. .venv/bin/activate
# Linux x86-64, CPython. Use an independently verified matching wheel on other platforms.
python -m pip install --no-deps --only-binary=:all: --require-hashes -r relate/requirements.lock
cd relate
python - <<'PY'
from tempfile import TemporaryDirectory
from reader import download, Reader
manifest = '../current.json'
ref = 'celex:52026XC06005@oj:eng/guidance-point-127'
with TemporaryDirectory() as work:
    db = download(manifest, work)
    with Reader(db, manifest) as r:
        print(r.resolve_unit(ref))
        for status in ('confirmed', 'hint', 'open', 'historical'):
            offset = 0
            while offset is not None:
                page = r.neighbors(ref, status=status, offset=offset)
                for hit in page['items']:
                    print(status, hit['kind'], hit['perspective'], hit['peer_ref'])
                    print(r.explain(hit['uid'])['rationales'])
                offset = page['next_offset']
PY
```

See the [reader guide](./relate/READER.md) for case law, change history, paging and local CLI usage. To audit a verified file use `python graph.py audit FILE.rl` in `relate/`. `python graph.py export FILE.rl OUTPUT_DIR` creates a disposable logical export in a new directory. It contains reconstructed source records, separate assertion and disposition ledgers, and an inventory. Source records preserve their original claims and review fields **even when those claims were withheld from confirmed paths**. In particular, the historical central payload alone does not describe assessments made after migration. Use the assertion ledger or the graph for current status. Transport-only storage locators are replaced by commitments; an authorized recovery against the exact originals can restore those fields. No database or JSON export should be edited in place.

For all current cross-act assessments use `current-assessment.json` from that export. Its `edge_id` is revision-qualified; `source_edge_id` preserves the producer value. For each new expression inspect the separate operation record and its pair and review decisions. The original source wrapper is not the active review verdict.

## Interpreting the graph

- `LegalAct → LegalExpression → LegalUnit` distinguishes work, edition and address. Guidance is not binding legislation. An expression derived from an amending text is not an official consolidation. `PART_OF` means immediate structure only.
- `SourceArtifact` and `Occurrence` preserve origin and ordered fields. Identify a source occurrence by the pinned path, Git blob and JSON Pointer. Producer `edge_id` values recur across files. The two mappings of Implementing Regulation (EU) 2025/2392 are distinct; `Comparison` records explain overlap, different granularities and differing predicates. Do not select one by size or assume an ID match proves equivalence.
- A `RelationAssertion` records an assessment revision. Inspect its `SOURCE`, `TARGET`, `REASON`, `ANCHOR`, `REVIEW` and `ORIGIN` links. Verify the legal effect, qualifiers, exceptions, residual requirements and any comparison limits. `CANONICAL_RELATION` is a derived projection of **confirmed mappings only**. Never count source mirrors as additional claims.
- `hint` preserves a research lead and original grounds, not a confirmed link. `open` means that an address or assessment remains unresolved. Missing endpoints, excluded candidates, earlier decisions and incomplete coverage must not be interpreted as legal negatives. Review `Occurrence`, `ReviewDecision` and `PairReview` for these cases. `qa.json` distinguishes source counts from projection counts.
- A judgment points to legislation, not the reverse. `interprets`, `applies`, `reviews_validity_of` and `references` mean different things. A citation is not a holding. A case summary is not the text of the judgment. Check the decision, actual object of review and pinpoint before reliance.
- Formal references, coordination, analytical comparisons and terminology are separate families. Analytical comparisons do not establish compliance, equivalence, displacement, legal priority or transitive effects. A confidence label cannot create binding force.

## Batches and revisions

[Version rules and batch contract](./relate/BATCH.md) describe how additions, corrections and withdrawals become one reviewed snapshot. Use the `changes.md` asset for the complete release notes. Older builds also retain notes under `docs/releases/`. Compare the direct predecessor with `changes_since`, then inspect the affected addresses and their evidence. Earlier tags and source checksums are not renamed. The historical source files used for migration are no longer required at the root of `main`.

## Corrections and provenance

[Open an issue](https://github.com/bguenther557/eu-law-graph/issues) with a release tag, revision UID, source and target addresses, the disputed interpretation and exact official pinpoints. Do not include private material. New expressions use the [reviewed handoff](./relate/HANDOFF.md), both directions of every affected pair and independent reviews, including omissions. The snapshot is built and verified privately, and exactly those bytes are published without rebuilding them. The [package workflow](./relate/PACKAGE.md) describes an automated transport that v1.2.0 did not use. Activation changes only the manifest pointer. A fresh reader query checks the active release against the expected change. Revisions must preserve their predecessor and original grounds. A new interpretation must never be smuggled in through a structural correction.

**Official sources prevail.** Check [EUR-Lex and the Official Journal](https://eur-lex.europa.eu/), [CURIA](https://curia.europa.eu/) and the relevant official national court publications. The mappings and interpretations are AI-assisted, unofficial research, not legal advice. They may be incomplete, incorrect or outdated. [AKN4EU](https://op.europa.eu/en/web/eu-vocabularies/akn4eu) informs the structure; no official conformance or endorsement is claimed.

Source: European Union, EUR-Lex and cited official authors or courts. Source-specific acknowledgments, retrieval providers and reuse conditions remain attached to the original records and attribution ledger. Discovery services are not normative authority. Where applicable, [Open Legal Data](https://de.openlegaldata.io/) database contents are subject to [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The [repository license](./LICENSE) applies only to original selection, structure, software and analysis; it does not relicense third-party texts, provider enrichment, [trademarks](./docs/TRADEMARK_POLICY.md) or official emblems.
