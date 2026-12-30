# Draft evaluation for roadmap 6.1.1

Status is **draft evaluation only**. Phase 5 is a prerequisite and remains
unchecked at main `8710b3cbe01fd5a80e1670035f5e49f7d6d63e45`. The combined
operation is not yet default-on and the private systemd acceptance is not
complete. This document cannot mark roadmap item 6.1.1 complete or authorize a
new policy. Revisit the recommendations after 5.1.1 and 5.1.2, including their
rollback receipts. It proposes no code changes.

## Basis and common rule

The current policy and exclusions are in [ADR 001](../../../../../rust-cleanup/docs/adr-001-combined-target-and-artefact-cleanup.md), particularly §§
“Access-time evidence”, “Default operation” and “Deferred scope”. The operative
limits are in [design §11.10](../../../../../rust-cleanup/docs/design-doc.md). For the
selection details, see the [pinned upstream corpus](../../../../../rust-cleanup/docs/design/upstream-corpus.json), [access-time evidence](../../../../../rust-cleanup/docs/design/access-time-evidence.json) and [lock matrix](../../../../../rust-cleanup/docs/design/cargo-lock-matrix.json).
The preliminary index at `../../extensions.md` contains the more detailed
source-level notes and pinned upstream 0.8.0 paths.

A future retention filter can narrow only the already safe, fixed eligible
set. It must not override the outer reclaim-unit veto, a required or uncertain
lock, active or queued participants, changed identity, unknown evidence,
whole-target selection, positive age cutoff, or measured shared recovery
budget. Pressure and critical mode cannot turn unknown evidence into
permission. One command, one inventory, and one recovery policy remain
requirements. No estimated saved bytes count as recovered space.

Existing scale evidence is a warning about costs, not an extension benefit.
The historical 300-target × 40-unit XFS case in
`docs/design/cleanup-baseline.json` recorded 14,426 planning scans for both
off and preview, medians of 6.205 and 11.167 seconds, and peak RSS medians of
36,608 and 45,568 KiB. There are no extension-specific savings measurements.
Every proposal must measure incremental work against the phase 5 installed
candidate and report time to measured recovery, lease duration, contention,
scan count, memory, and rebuild cost.

ADR 002 keeps the process-lifetime lease with participating writers and
requires uncertainty to preserve the tree. ADR 003 keeps bounded telemetry
vocabulary and requires exporter failure not to change cleanup. ADR 005 keeps
Cyclopts and tested CLI precedence and rejects implicit interface changes.
These decisions constrain any extension as well as the current cleaner.

## Individual proposals

| Proposal and recommendation | Evidence and likely value | Cost and accountable owner | Safety contract and pressure behavior | Evidence required before implementation |
| --- | --- | --- | --- | --- |
| Installed-toolchain filtering. **Defer.** | Upstream's rustup/rustc list is a candidate retention hint. Agents can use private toolchains, wrappers, alternate homes, or move work. The recorded tool version cannot establish that output is unused. | The toolchain discovery and compatibility maintainer owns data semantics. Operators own an explicit retention list. Lookup and refresh add process startup and cache invalidation. | Treat a match as an additional preservation reason for an otherwise eligible group. Missing rustup, lookup error, malformed output, conflicting roots, or concurrent toolchain changes preserve it in every mode. It cannot bypass group guards or the 2d positive age rule. | Real private, nightly, custom and multiple-home toolchains. Lookup unavailable and malformed output. Toolchain change and path replacement during planning. Positive stale group with a matching retained toolchain and negative control showing no absent-toolchain false grant. Compare subprocess/scan cost on the installed service. No mandatory rustup dependency without separate scope decision. |
| Explicit compiler identities. **Defer separately from toolchain listing.** | Fingerprint identity is structured provenance. A filename suffix cannot prove compiler identity. Missing or partial metadata is already conservatively represented. | Cargo compatibility maintainers own versioned decoding. Operators own any allowlist. Bounded JSON/content reads and compatibility updates add maintenance and atime-sensitive I/O. | Identity can only preserve a matched group. Missing, unreadable, conflicting, future-version and unknown records preserve. Apply in every mode; critical pressure has no override. Never use a compiler identity alone as deletion proof. | Cargo 1.96.0–1.99.1 legacy plus 1.100.1 per-unit, custom/triple profiles, partial JSON, same suffix with changed compiler, different suffix with same compiler, record replacement and no-atime mounts. An independent oracle checks classification and existing required locks still protect writers. |
| Stamp creation. **Decline as a cleaner responsibility.** | Upstream's stamp writes `sweep.timestamp` in the target. This creates an additional writer and state whose identity may outlive or mismatch a target. The cleaner already has persisted mode state and uses A2 last-use evidence. | If ever proposed, an external workflow or operator tool owns creation and lifecycle. Cleaner ownership would require synchronization, durability, generation linkage and cleanup. | Preview, disabled mode, failed admission and pressure recovery must not create or refresh a marker. A marker must never make a candidate more eligible or replace last-use evidence. | A separate accepted design would need atomic creation, target-generation binding, concurrent writes, interrupted write, replacement/link attacks and recovery after target recreation. This is a new writer protocol requiring phase 5 and ADR review. |
| Stamp or file consumption. **Defer as an independent read-only proposal.** | A user-controlled retention file could express opt-out that Cargo metadata cannot. A stale or replayed marker can preserve too much or incorrectly lower an age threshold. | A workflow/operations owner defines marker syntax, ownership and expiry. Cleaner maintainers own bounded reads, provenance, diagnostics and compatible parsing. | If accepted, intersect its result with A2 and choose the stricter positive age cutoff. Never consume or rewrite the marker. Missing, malformed, unreadable, future, conflicting, replaced or stale input preserves the unit. All modes share the same decision. | Exact boundary/equality and clock tests; malformed, missing, future and replayed marker; atomic replacement while scanning; permissions and symlink tests; preview byte/atime immutability; new-use evidence; state persistence; real Cargo positive removal. Budget bounded file reads and measure scan cost. |
| Size quotas. **Defer eviction; permit a separate advisory report proposal only if an operator supplies demand.** | Upstream sorts by age and accumulates reported sizes. Apparent member sizes do not equal freed bytes for hard links, sparse files, shared extents, or open unlinked files. Current recovery is measured from filesystem usage. | Capacity owner must define quota scope, attribution, filesystem boundaries and ties. Cleaner owner must integrate with the common inventory and recovery budget. Sorting costs O(n log n) for n groups plus inode/alias accounting. | A quota may only choose a subset of already eligible groups. It cannot expand eligibility, set a synthetic measured recovery value, or start a second reclaim loop. Reread usage after partial failures. Across filesystems, account independently and preserve unresolved pressure/status 3. | Cases for exact equality, overshoot, hard-link aliases in and across units, sparse/shared files, zero actual recovery, concurrent consumption, multiple filesystems, failed removal and post-failure reread. Compare ranking and accounting to an independent inode-aware oracle. For advisory reporting, prove it is labelled estimate and never affects deletion or status. |
| Zero-age `--all`. **Reject inside the combined policy.** | Upstream maps `--all` to age zero. The accepted contract requires positive whole-day artefact age, default 2d, independently of whole-target TTL. Fresh-use and changed-atime witnesses show age is a retention signal. Zero age can repeatedly remove immediately reused output and force rebuilds. | The product owner would have to propose a distinct purge operation. Operators would own an explicit destructive workflow and separate review. | Keep zero invalid in CLI and TOML in all modes. Pressure/critical cannot make fresh groups eligible. If a separate purge is later considered, it must not be a hidden alternative inside the common sweep and requires a new ADR and user-consent boundary. | Existing zero/sub-day input tests remain mandatory. Any new purge proposal needs exact confirmation, installed-command tests, fresh-use positive control, running and queued writer exclusions, full positive/negative Cargo matrix, cancellation, status and rebuild evidence. No evidence in the present roadmap justifies it. |

## Provisional outcome

The four named areas are evaluated independently. Keep installed-toolchain
filters, explicit compiler identity filters, stamp consumption and quota
reporting deferred pending an accountable user and a measurable need. Decline
stamp creation in the cleaner and zero-age `--all` inside the combined policy.
A quota-based eviction policy remains deferred because size estimates conflict
with measured recovery and add a competing selector. No recommendation changes
the current day-based policy.

Roadmap completion remains blocked by its explicit phase 5 prerequisite, not by
a missing code implementation. Owner ratification and a durable ADR or design
update are required for any later scope expansion.

## Research boundary

No external research was needed for these repo-specific decisions. The pinned
cargo-sweep corpus and accepted Cargo/access-time witnesses answer the current
questions. Additional upstream/version research is required only if a later
proposal identifies a precise unsupported format or API behavior.
