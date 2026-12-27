# Sealed package protocol — retired

**Publication is paused.** The project will not provision a dedicated release signing key. The former publisher has been retired, not switched to accepting unsigned requests. Its entry point no longer accepts manual dispatches and grants no repository permissions. Existing releases, their evidence and the [public reader](READER.md) are unaffected. Private preparation and read-only CI do not authorize any public transfer.

## Historical design only — not operating instructions

The remainder documents the original contract for historical verification. The original workflow bytes are retained only as a non-executable [test fixture](retired-graph-package.yml.txt). Its checks remain intact. Do not issue new tickets for this route or re-enable a legacy writer.

`graph-package.yml` accepts one authenticated phase at a time. A technical merge, planning job, review, branch or package is not permission to release. Never publish private input, the build environment, a signing key or its private evidence. The signing key is not a GitHub access token. The public verification key is pinned in the workflow source. A valid signature is necessary but does not replace the operator's scope, source, reuse, privacy and approval controls. For an unapproved candidate the process ends with private verification, without staging.

## Material and trust

The producer applies the [batch](BATCH.md) to the exact active predecessor with the pinned Relate engine, checks the computed version, verifies its delivery and seals `eu-law-graph.rl`, `candidate.json`, `qa.json` and `changes.md` once. The request, review and a restricted public provenance projection accompany these bytes for verification only. The reproducible transport index binds lengths, order, file names and SHA-256 values; the signature binds its digest and the graph and candidate hashes. `elg_bundle.py` defines the limits and decoding. Do not execute files from the transport tree or include a private session, directory or case file in that tree. **Every blob on a branch of a public repository is public.** Stage only after the explicit public handoff decision and disclosure checks.

- The build revision B is the graph software used by the producer. The release tag targets B. The workflow revision P must be the current reviewed main revision H at the time of each dispatch. This permits later compatible publisher maintenance without retagging or rebuilding. Verify the same predecessor bytes at B and at the pre-activation head. After activation the reader phase uses its direct parent for this check.
- The signed, canonical `elg/package-dispatch@1` ticket includes the repository, order, operation, semantic version, phase, workflow run number, B, P, H, staging commit and content commitments. A separate ticket is required per action. Reject re-runs, another actor, a changed head or an unverified key. A later unrelated issue is not part of this dispatch identity. The package does not expire just because time passes. Hosted runner and provider execution limits still apply.
- Only `wire/<order>/` from the exact authenticated staging revision supplies data. The runner checks the order, current control branch and physical input again. It verifies the existing graph without generating another one. The final job step rechecks the signed bytes against the verification record. All data phases use the same release concurrency group. Do not modify the selection during delivery.

## Commitments and interruption

1. `draft` creates a draft and transfers the graph. Retain the exact release and asset IDs.
2. `finish` verifies that same graph, transfers the approved QA and notes and the derived manifest, and publishes the immutable release. Its existence alone does not activate it.
3. `audit` verifies the published assets with read-only permissions. Keep the release and all four asset IDs stable.
4. `activate` changes only `current.json`, using the expected pre-activation head on the server. No unconditional fallback.
5. `reader` verifies the direct child and fresh downloads without write permissions. Read the resulting graph through the [reader](READER.md). Only then may a separately scoped issue disposition be considered.

The control branch is checked immediately before writes. A changed tip, stop marker or unreadable branch prevents the next write. A submitted call cannot be recalled. The operator must protect the staging namespace against deletion and reset. Keep unknown effects blocked and reconcile against the original ticket, attempt, release and asset identities before any continuation. Never treat silence, a stale observation, or a timed-out job as a fresh grant. A cancelled action is not proof of no effect. If a valid prefix cannot be established, escalate; do not retry an uncertain release creation or overwrite an asset.

The historical workflow's jobs are disabled. Keep historical artifacts and tests under their original contract; never replay an earlier release authorization. Run the separate read-only contract workflow for code reviews. A software test or manual dispatch without a correct ticket must not publish data.
