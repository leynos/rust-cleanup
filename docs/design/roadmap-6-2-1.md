# Draft evaluation for roadmap 6.2.1

Status is **draft evaluation only**. Phase 5 is a prerequisite and remains
unchecked at main `8710b3cbe01fd5a80e1670035f5e49f7d6d63e45`. Default-on and
private scheduled service acceptance have not been established for this
candidate. This draft does not mark 6.2.1 complete and does not authorize an
expanded deletion policy. Revisit after 5.1.1 and 5.1.2 and their tested
rollback paths. This evaluates the named candidates separately.

## Evidence and current boundary

The accepted contract is in [ADR 001](../../../../../rust-cleanup/docs/adr-001-combined-target-and-artefact-cleanup.md), with the recognized layout and
conservative ownership rule in [ADR 004](../../../../../rust-cleanup/docs/adr-004-conservative-partial-output-evidence.md). [Design §11.10](../../../../../rust-cleanup/docs/design-doc.md) gives the deferred
scope. Useful primary records are the [Cargo lock matrix](../../../../../rust-cleanup/docs/design/cargo-lock-matrix.json), [access-time evidence](../../../../../rust-cleanup/docs/design/access-time-evidence.json), [pinned upstream corpus](../../../../../rust-cleanup/docs/design/upstream-corpus.json) and recorded [Cargo/ownership rules](../../../../../rust-cleanup/docs/design-doc.md#112-cargo-sweep-reference-and-compatibility-boundary).
The working evidence index is [extensions.md](../../extensions.md).

The current recognized groups require a supported layout, corresponding
fingerprint metadata, a complete manifest of supported outputs, A2 last-use
evidence, source and link vetoes, ownership evidence, the wide reclaim-unit
veto, an acquired non-blocking outer lease and fresh acquired inner guards.
Known orphan, ambiguous, unsupported, cross-device, no-output, foreign and
unknown cases remain preserved. Whole-target selection is fixed before group
planning. Both whole and partial strategies share measured recovery. None of
the proposals below can relax those contracts or make critical mode a bypass.

The pinned lock matrix records Cargo 1.96.0–1.99.1 legacy and 1.100.1
per-unit. The source inventory is not universal proof of future Cargo formats.
`docs/design/upstream-corpus.json` includes orphan, per-unit, legacy container,
nested target, mixed profile, examples and incremental fixtures. They are
comparative selection fixtures, not permission to delete every upstream
candidate. The fixture names demonstrate where upstream and this cleaner
intentionally differ. The older real Cargo lock/removal witnesses establish
why the current vetoes matter. After phase 5, re-run all positive destructive
experiments in independently owned target trees against the installed
candidate. Historical source or wheel evidence on another revision is not
transferable.

ADR 002 keeps the process-lifetime lease with participating writers and
requires uncertainty to preserve the tree. ADR 003 keeps bounded telemetry
vocabulary and requires exporter failure not to change cleanup. ADR 005 keeps
Cyclopts and tested CLI precedence and rejects implicit interface changes.
These decisions constrain any extension as well as the current cleaner.

## Individual proposals

| Proposal and recommendation | Evidence and user value | Responsible owner and cost | Safety and pressure interaction | Minimum evidence for a later implementation decision |
| --- | --- | --- | --- | --- |
| Separate build directories. **Defer.** | The Cargo lock matrix records a split layout where the target profile has `.cargo-lock` and `.cargo-artifact-lock`, while the separate build profile holds `.cargo-build-lock`. A target-only lock check cannot infer all writers. Supporting more roots could recover real bytes, but changes which paths and ownership units the cleaner treats as one. | Cargo maintainers must establish a versioned owner map; lease maintainers must define common custody over both roots; operators own configuration and deployment. Costs include canonical alias mapping, more root inspections, lock acquisition across profiles and cross-device accounting. | Any missing, unknown, busy, late or differently rooted guard preserves the full related unit. Acquire in one documented order without waiting; no partial success that lets a writer proceed. Use one filesystem-scoped recovery policy. Do not scan arbitrary build directories as ordinary target roots. | Real Cargo builds/checks/tests/clean and interrupted operations with target and build roots split, moved, shared and reused. Both same-device and cross-device layouts. Active and queued writers under each lock, conditional lock arrival, aliases, parent substitution, candidate outside configured roots, dry preview, full clean/rebuild and restart after removal. Require positive stale recovery with exact lock names and an independent no-delete control. |
| Orphan recovery. **Reject suffix-only recovery.** | `upstream-corpus.json` records the `orphans` and `legacy-containers` differences. A hash-named output without a corresponding recognized fingerprint has no matched owner or last-use record. The current policy deliberately preserves it. Removing it may save space, but may cause missing dependencies or suppress a required producer rerun. | Cargo format maintainers own a durable positive owner/generation record and lifecycle. The cleaner owns bounded lookup and guard integration. Writers must update/invalidate any record across builds, clean and crash. This is ongoing per-build cost, not just a scanner change. | An orphan stays unknown at every pressure level. A new positive record could only permit a precisely matched member after target-wide vetoes and locks succeed. Never infer ownership from a filename suffix or from absence of other metadata. Never use a record to authorize arbitrary tree traversal. | Versioned real-cargo crash cases around fingerprint/output creation and deletion, generation rollovers, outputs reused under old names, copied/linked outputs, same hashes across profiles and both layouts. Include orphan dep-info and suffix collisions. Show a rebuild repairs every allowed removal and a negative control that has same-looking but foreign output. Verify atomic record update and identity substitution, no-atime preservation and bounded reads. |
| Incremental caches. **Defer.** | The legacy container corpus keeps `incremental`. `fallback_survey.py` can recognize an `RSIC` magic, but the magic identifies cache shape rather than an exclusive session owner or last use. Active, interrupted and shared compiler sessions can occupy the same tree. | Compiler maintainers must define session ownership, completion and recovery. Cargo maintainers own integration across commands. Cleaner maintainers can then consume a complete bounded manifest. Costs include potentially many entries and expensive recompile after eviction. | Do not classify a session as stale from mtime, directory name or magic alone. Preserve live, queued, uncertain, shared or unsupported sessions even in critical pressure. Any eligibility remains inside the common lease and budget, with the entire session represented in the plan. | Strict/relatime/disabled atime; one and multiple rustc processes; active, queued, abandoned and interrupted sessions; shared caches and links; session-generation rollover; race with incremental check/build/test; destructive positive removal followed by a successful incremental and full rebuild. Include output loss controls and resource counts at representative scale. |
| Example outputs. **Defer.** | Corpus records an example under `examples/`; current policy preserves it. The legacy Cargo fixture documents why a fingerprint hash cannot necessarily map to the final example binary. A6 recognizes products can continue executing after Cargo has released its locks. | Cargo maintainers need a unique package/workspace/feature owner map. Cleaner maintainers need content and alias validation. Operators own a later visibility/opt-in choice if ownership is proven. Cost includes process checks and cross-package alias resolution. | Do not prune by filename or assume profile lock means no running example. A running or uncertain example preserves the reclaim unit. No priority boost under pressure. Count actual removed paths and bytes, not an estimate. | Multiple workspace packages with same names, feature changes, custom/triple profiles, legacy/per-unit maps, detached execution, active process and executable mapping checks, aliases/hard links, exact lock and symlink substitutions, interrupted delete, and real rerun/rebuild after positive removal. |
| Unhashed final products. **Defer.** | The recorded `debug/probe` final product is kept. Without a hash-linked fingerprint, a filename is not enough to join a binary to one fingerprint group. Reused/copied products and executable hard links complicate ownership. | Cargo maintainers own producer/consumer provenance. Cleaner maintainers own a durable alias graph tied to identities. Operators define whether recovered space justifies repeated compilation. Cost includes alias index, identity rechecks and more `exec`/process inspection. | Products may be used after target locks are dropped. Preserve unknown links and running/unlinked executables. Any new rule must not split one ownership group across filesystems or remove a replacement. Pressure cannot promote candidates lacking provenance. | Real build/run/test for copied and linked products, exact inode and device substitutions, feature/profile variants, detached process and open/unlinked files, shared names across packages, partial failure, cancellation and successful build/run after removal. Independent path graph and identity oracle. Measure inspection/lease time. |
| Finer profile ownership. **Reject a narrower unit veto on current evidence.** | ADR 001 A6 and `test_cargo_witness_running.py` show a running test can lose self-restart or library access. A triple-target build can run host-profile build script output. Profile-local activity is therefore not a valid ownership boundary. | Cargo process/target maintainers and build-lease owners must define complete read/write dependency edges, including detached children and caches. The cleaner would pay fresh inspection per group and maintain a potentially changing dependency graph. | Preserve the existing wider reclaim-unit veto. A live, queued, uncertain or uncooperative participant protects all outputs in its proven unit. Do not trade the invariant for throughput or bypass it at critical pressure. | Before reconsideration, require directed real interleavings for cross-profile reads/writes, host/target build scripts, detached and reparented children, running binaries, conditional locks and uncertain inspection. Prove graph completeness with independent tests. Compare measurable contention improvements and require same safe rebuild guarantees on both layouts. |
| Per-unit partial-output fallback. **Prioritize a bounded recognition study after phase 5; do not add deletion authority in this evaluation.** | Existing fallback survey and access-time witnesses document a possible false negative for a partially cleaned per-unit target. This is a discovery omission, distinct from pruning members of an accepted target. Current structural evidence and source/link vetoes remain conservative. | Discovery/compatibility maintainers own positive target signatures. Cargo owners validate each grammar. Cleaner owners measure added depth, fallback reads and ordinary traversal count. | Admission adds only a target to the same full safety checks. It grants no wider group recognition. If the boundary or ownership evidence is unknown, preserve it. Do not move it into a second cleaner. | Real partially cleaned Cargo 1.100.1 and legacy target positives; source tree lookalikes and package/build roots; nested/cross-device target; malformed markers, symlinks, mounts, unreadable and exhausted scan budgets. Prove candidate is complete then a stale known unit is removed with all other gates; prove negatives stay untouched. Measure one inventory and no unexpected extra traversal. |

## Provisional outcome

Keep separate build-directory discovery, orphan deletion, incremental eviction,
example removal, unhashed product pruning and finer ownership out of core
operation. No finding supports pressure-specific exceptions. A narrowly bounded
study of per-unit partial-target recognition is the only candidate worth
prioritizing because the reported issue is admission false-negative and can be
studied without granting any new member deletion right. This remains a future
research task after phase 5; it does not authorize implementation now.

Keep nested targets and fingerprint directories at unrecognized depths outside
the current grammar. Other platform support also needs its own owner and native
witnesses. Do not bundle those with the named proposals.

The evaluation is not complete under the roadmap because phase 5 is not
satisfied. Its recommendations are provisional inputs for later design
review. Before accepting any extension, record owner, compatibility domain,
accepted safety change, pressure behavior, negative controls, positive
rebuildable witness, costs and rollback in a separate ADR or approved design
amendment. Current decision preserves all accepted invariants.

## Research boundary

The current question is governed by the repository's pinned corpus, ADRs and
Cargo witnesses. No external research was needed. A future proposal about
changed Cargo grammar or compiler session behavior needs a new exact question
and current primary-source research, followed by real-version witnesses. The
upstream corpus alone cannot establish native ownership or recovery.
