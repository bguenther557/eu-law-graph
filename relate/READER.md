# Read one EU Law Graph release

For [numbered batches](BATCH.md), `changes_since` exposes the members and the measured change against the direct predecessor. Do not equate the count of stored records with the count of substantive units. For a corrected unit, inspect `text_basis`, `text_revision`, `text_as_of`, `text_source_celex`, `notice_date` where present and `oj_text` as well as `text`. An address ending in `@oj:eng` can have a derived corrected reading; it does not turn a later corrigendum into the original publication. With an open reader `r`, call `revisions.history(r, ref)` from the [revision module](REVISIONS.md) to trace a unit or assertion, including withdrawals. Check the original witnesses, re-evaluated evidence and the links to the predecessor. See [source profiles](PROFILES.md) for the status and wording of guidance and judgments.

For `celex:32022L2555@oj:eng/article-Art19-Para1`, when present, `resolve_unit` returns
the derived English reading ("by 17 January 2025"), the original paragraph in `oj_text`
("on 17 January 2025") and both source records under `first_admission.sources`. The latter
include the exact URLs, byte digests and the English instruction in 32022L2555R(04), OJ L,
2023/90206, 22 December 2023. The first `text_revision` points to the notice occurrence:
`revisions.history` lists **later** revisions only. `text_as_of` at admission denotes the
notice date, not a general legal-status cutoff. This is not an official consolidation.

Use `bguenther557/eu-law-graph` for both `current.json` and release downloads. The `repo` field on a pre-rename manifest records the name at publication. The reader accepts only the three pinned historical manifests under that identity and always downloads from the current repository. Use the exact `name` from the verified manifest. New releases contain `eu-law-graph.rl`; the three historical manifests identify `akn4eu.rl`. Upgrade the reader before switching releases. Never edit a manifest or try a fallback asset.

Use Python 3.12+ with `relate-db==1.7.0`. No server, credentials, Relate CLI or build tools are required. A compact edition is a normal `.rl` file. Treat `tag`, `release_id`, `asset_id`, `size` and `sha256` as edition-specific even when the reviewed `operation_id` and `logical_sha256` do not change. The graph records mappings, not official legal determinations. Check the cited official sources before relying on them.

Start with an authenticated `current.json` from a pinned repository revision. Independently verify the GitHub release, tag, build commit, asset metadata and QA report against that manifest. A hash can bind bytes to a trusted manifest; it cannot authenticate the manifest itself. Never substitute `latest`.

```python
from tempfile import TemporaryDirectory
from reader import Reader, download

manifest = 'current.json'  # keep this verified file fixed throughout the session
ref = 'celex:52026XC06005@oj:eng/guidance-point-127'
with TemporaryDirectory() as work:
    asset = download(manifest, work)
    with Reader(asset, manifest) as reader:
        print(reader.resolve_unit(ref))
        offset = 0
        while offset is not None:
            page = reader.neighbors(ref, offset=offset)
            for item in page['items']:
                print(item['uid'], item['kind'], item['peer_ref'], item['effect'])
            offset = page['next_offset']
```

`download()` returns the actual `Path` in a fresh subdirectory, not a shared cache entry. It requests the manifest's numeric asset ID directly from the fixed public GitHub repository over HTTPS. Only one HTTP 302 to a GitHub release-asset path on `release-assets.githubusercontent.com` or `objects.githubusercontent.com` is allowed. No credentials, generic URLs, proxy settings or stale copies are used. Length and SHA-256 are checked on disk before rename. `Reader` rechecks the file before opening it read-only and compares graph release metadata with the manifest. Reuse an open reader for multiple queries; close it before deleting the temporary directory.

## German statutes

Use the unit address, for example `gii:bsig_2025@2027-01-01:deu/par-30-abs-2`. `resolve_unit` also accepts an address below it, such as `…/par-30-abs-2-s-2-nr-4`. It then returns the stored unit and adds `passage`, `passage_locator`, `char_start`, `char_end` and `unit_ref`. `neighbors` with such an address returns all relations of the unit. An address that is only a prefix, for example `…/par-30`, fails and names the units below it. `explain` adds `pinpoint` to each anchor in a statute. It is derived from the position of the quotation. Sentence numbers are counted by this project; the official source does not print them. Numbers and letters are printed. The date in the key is the day for which the wording was checked. If a transitional rule suspends the stored wording, `resolve_unit` says so in `applicability`; otherwise this field is `null`. `neighbors` and `explain` give the same note under `src` or `dst` for each end of a relation that it concerns. The note states the position on the date in the key. Check whether the event it names has occurred since. Quote it together with the text. Check later amendments in the official source.

## Historical mappings and alternate references

Only an explicit, reviewed mapping correction changes visibility. `coverage` lists active expressions, units and assertions. Where present, `historical_mappings`, `historical_units` and `historical_assertions` count the archived mapping separately. Occurrences and support records continue to include the original evidence. Old releases show the original parallel inventory.

For a single reviewed alias, `resolve_unit`, `neighbors` and `case_law` use the registered unit and report `requested_ref`, `mapping_event`, `mapping_decision`, `mapping_targets` and `mapping_reason`. The original assertion endpoints and evidence are never rewritten. If an address has no counterpart or covers multiple targets, `resolve_unit` reports `resolved: false` with the disposition and exact target list; neighborhood queries then reject rather than choosing an arbitrary provision. Query each target separately.

Use `mapping_history OLD_UID` for the archived expression (`expr:` prefix), unit or assertion. The result includes the original properties, disposition, incident revision IDs for a unit, source and review bindings. `explain REVISION_UID` continues to provide full historical support, marking a hint from a superseded mapping with `historical_mapping: true`. Its original status is not a current projection. `revisions.history(r, uid)` includes the review event for both sides of the comparison. A stored alternate quotation is evidence of a mapping, not another authentic edition.

## Local CLI

For the three original releases, use `akn4eu.rl` in place of `eu-law-graph.rl` below.

```sh
python reader.py current.json eu-law-graph.rl coverage
python reader.py current.json eu-law-graph.rl resolve_unit "$REF"
python reader.py current.json eu-law-graph.rl neighbors "$REF" --status hint --offset 0 --limit 50
python reader.py current.json eu-law-graph.rl explain "$REVISION_UID"
python reader.py current.json eu-law-graph.rl case_law "$REF"
python reader.py current.json eu-law-graph.rl changes_since "$PREVIOUS_LOGICAL_SHA256"
```

- Use an exact expression-qualified reference. An unknown reference fails; it is not an empty result. Every successful operation returns JSON with `logical_sha256`.
- `neighbors` defaults to `confirmed`; request `hint`, `open`, `historical` and `structure` separately. `perspective` is relative to the queried unit. `src`, `dst`, `direction` and `kind` keep the assertion's own orientation. A self-loop appears once. Never count a repeated legacy `edge_id` as a single revision. Hints retain the original reasoning and gap; an unresolved endpoint has no invented locator.
- `explain` takes the assertion `uid` from a hit. It returns `assertion`, `occurrence`, `anchors`, `rationales` and `reviews`, not just the first page of support. More than 10,000 records of any one support type raises an error rather than emitting a partial account.
- `case_law` returns one page per status in `by_status`; judicial references are not necessarily interpretations. `coverage` counts occurrences separately from assertions and pages the expression inventory under `expressions`. Empty results describe this release only.
- `changes_since` covers the immediate predecessor, not arbitrary history. Pass `null` on the CLI (`None` in Python) for a baseline. The current logical digest returns an empty delta; unrelated digests fail.
- Each page has `items`, `offset`, `limit`, `total`, `has_more`, `next_offset`. The four paged operations accept `--offset` and `--limit` (default 50, maximum 200). Follow `next_offset` until `null` for each requested set. Do not mix pages across releases. A failed operation is not a negative finding.

Run the independent tests with `python -m unittest -v test_reader`. They use real temporary `.rl` files and offline HTTP fixtures; no published asset is required.
