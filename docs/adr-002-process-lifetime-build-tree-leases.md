# Architectural decision record (ADR) 002: Process-lifetime build-tree leases

## Status

Accepted. Implemented by the lease registry, the managed launcher, and the
cleaner integration described here.

## Date

2026-12-10.

## Context and problem statement

A Cargo build can own its output tree for a long time without writing to it.
When compilation is queued behind a shared admission limit, the target
directory stays idle for tens of minutes while the build is still very much
alive. The cleaner's inactivity cutoff cannot tell that state apart from an
abandoned tree.

The existing protection is necessary but not sufficient. Process ownership is a
snapshot, and Cargo's profile-lock probe releases its lock before the deletion.
Neither establishes that a build cannot acquire the tree between the last check
and `shutil.rmtree`. The incident in `leynos/dev-env-rocky#495` recorded missing
`.rmeta` files and failed dependency-file writes immediately after a pressure
sweep, with the sweep as the strongest but unconfirmed match.

The cleaner and the build launcher must therefore agree on one stable lease
identity per reclaimable unit, and the kernel must release that lease when the
last legitimate holder exits. No PID, modification time, or heartbeat can
provide that guarantee.

## Decision drivers

- Distinguish an idle tree from an idle writer that still owns it.
- Preserve the imported cleaner's scope, watermarks, dry-run behaviour, and
  conservative checks. Do not run two independent sweepers.
- Release protection automatically when the last process using the output
  exits, including after cancellation, a killed launcher, or a surviving
  supervised child.
- Protect an ancestor candidate that contains a leased child.
- Keep uncertainty conservative: an unanswerable lease preserves the tree.
- Keep target paths out of exported telemetry while remaining diagnosable.

## Requirements

### Functional requirements

- A managed build takes shared leases before starting Cargo or waiting for
  admission, and holds them through compilation and supervised work.
- Cleanup takes the matching exclusive lease non-blocking and holds it until
  deletion finishes.
- A candidate whose lease is busy is skipped; an identity, registry, or lock
  capability that cannot be established preserves the tree and reports why.
- Pressure and critical modes change which unleased trees are eligible, never
  whether a leased tree may be removed.
- Every skip and deletion has a bounded local receipt naming the sweep, the
  candidate, the mode, and the decision.

### Technical requirements

- The registry lives in owner-controlled local state outside every reclaimable
  tree, uses persistent lock files, and never truncates, unlinks, or rotates a
  lock inode while clients may use it.
- Both sides normalize a path through one function, so a lease on a nested tree
  covers every ancestor candidate that contains it.
- Multiple units are acquired in a consistent bytewise order.
- The strict guarantee is documented only for trees whose writers and cleaner
  all participate in the protocol.

## Options considered

### Option A: exact-path lock per target directory

Hash the resolved target directory and lock that path. This matches the common
case but cannot protect an ancestor candidate that contains the leased tree: a
lock on a child is invisible to a cleaner deleting its parent.

### Option B: overlap index of live descendant leases

Cleanup enumerates the registry for descendants before deleting a candidate.
The index can change after enumeration, so it races unless builders also take
an enclosing lock. Maintaining and rechecking a changing index adds a second
protocol to get right.

### Option C: one managed reclaim root on both sides

Map every target or build directory to the outermost ancestor shaped like a
reclaimable output root, and lease that unit on both sides. A nested build
leases its enclosing candidate, and cleanup leases the same unit it offers for
deletion. Occasionally preserving an idle sibling is preferable to deleting an
active child.

| Topic                      | A: exact path | B: live index | C: managed root |
| -------------------------- | ------------- | ------------- | --------------- |
| Protects nested child      | No            | Racy          | Yes             |
| One acquisition rule       | Yes           | No            | Yes             |
| Over-preserves siblings    | No            | No            | Sometimes       |
| Race-free for participants | No            | No            | Yes             |

_Table 1: Reclaim-unit identity options._

## Decision outcome / proposed direction

Use option C with a process-lifetime `flock` protocol.

- `lease_identity.reclaim_unit` maps a path to its outermost ancestor that is
  named `target` or holds `.rustc_info.json` or `CACHEDIR.TAG`.
- `cargo_settings`, `cargo_env`, `cargo_wrapper`, `cargo_config`,
  `cargo_workspace`, and `cargo_dirs` resolve Cargo's target and build
  directories from configuration, environment, command line, and workspace
  discovery without creating output or invoking Cargo. Wrapper environment
  changes are applied before resolution. Configuration includes, unsupported
  build-directory templates, an unverifiable `package.workspace` pointer, and
  Cargo command aliases are refused rather than guessed. `build_lease_units`
  leases every directory any visible spelling names and every ancestor of each
  one, so a marker that appears later cannot move the cleaner's unit outside
  the held set.
- `lease_registry.LeaseRegistry` stores one persistent lock file per unit
  beneath `$XDG_STATE_HOME/rust-cleanup/leases` (with the home fallback), with a
  `.unit` sidecar recording the canonical path and a versioned marker file.
- `lease_launcher` acquires shared leases in bytewise order, then passes the
  descriptors into the wrapped workload. The descriptors are inheritable, so
  the lock lasts until the last process holding one exits. Their numbers are
  published in `RUST_CLEANUP_LEASE_FDS` for a supervisor that must pass them on
  explicitly.
- The planner inspects the kernel lock table without writing registry state.
  The reclaimer acquires it non-blocking, revalidates the recorded device and
  inode, the build and Cargo-lock checks, activity, evidence, and scope under
  the held lease, deletes, and only then releases.
- `receipts.LocalReceipts` writes one bounded JSONL file per sweep under
  `$XDG_STATE_HOME/rust-cleanup/receipts`, including targets preserved before
  planning with decision `target-unresolved` and mode `unknown`. Exported
  telemetry keeps aggregate, path-free counters.

### Supervisor lifetime contract

The launcher holds the shared leases itself and passes the open descriptors to
the workload it execs. `flock` releases a lock when the last descriptor for
that open file description closes, so:

- normal completion releases when the launcher and every child have exited;
- a killed launcher does not release the lease while an inherited child still
  runs;
- killing every holder releases immediately, with no expiry inference.

A deployment that supervises the workload through systemd should keep the
workload and its consumers in one cgroup (`ExitType=cgroup`, group-wide
cancellation) and must not let a detached consumer outlive the lease without an
explicit handoff. A wrapper that starts the real workload with `close_fds=True`
must pass the descriptors named by `RUST_CLEANUP_LEASE_FDS`. The launcher never
releases protection early to compensate for a supervisor that cannot express
that lifetime; unsupported supervision is a deployment defect, not a reason to
weaken the lease.

### Registry compatibility

Participants must share one registry identity: the same user, the same effective
`HOME`/`XDG_STATE_HOME`, and therefore the same registry directory and marker
version. Two registries that do not share the marker content must not operate
together; cleanup reports `lease-unknown` and preserves the tree, and the
launcher refuses to start. The registry must be private (`0o700`) and on a
filesystem whose advisory locks are supported.

### Rollout

Document the launcher and cleaner integration for `dev-env-rocky`, identify the
deployed package and launcher revisions, and rehearse with one opted-in
workload before widening coverage. Do not disable the timer globally, raise a
threshold, or depend on the admission service as the correctness fix. Roll back
the paired integration only after participating work drains; deployment and
publication remain operator actions.

## Goals and non-goals

- Goals:
  - Protect a queued or running managed build from reclamation.
  - Reclaim the tree once its lease ends and it becomes eligible again.
  - Preserve the tree on every unanswerable lease question.
  - Keep the existing pressure policy and single cleaner.
- Non-goals:
  - Protecting trees written by unmanaged tools that do not take a lease.
  - Coordinating with a cleaner that does not use this registry.
  - Inferring liveness from PIDs, timestamps, or heartbeats.
  - Network-filesystem lock portability or multi-user registries.

## Migration plan

1. Ship the lease registry, identity resolution, launcher, and cleaner
   integration in one change; keep the existing process and Cargo-lock checks
   for unmanaged callers.
2. Update the users' and developers' guides and index this ADR.
3. In `dev-env-rocky`, wrap one opted-in gate workload with
   `rust-cleanup-lease -- ...` and record the deployed package and launcher
   revisions.
4. Rehearse a queued build behind the admission barrier beside an equally old
   unleased control; require `lease-held` for the build and `deleted` for the
   control.
5. Widen coverage only after the rehearsal succeeds. Roll back the paired
   integration after participating work drains.

## Known risks and limitations

- A writer that does not participate can still be deleted under the existing
  snapshot checks; the strict guarantee applies only to participating trees.
- A workload that drops its inherited descriptors without passing them on is
  outside the guarantee; the launcher publishes the descriptor numbers to make
  an explicit handoff possible.
- A path replaced between the final identity check and `shutil.rmtree` remains
  a residual race shared with the previous design.
- Bind mounts, hard-linked directories, and conflicting registry identities
  cannot be distinguished by path normalization. Ambiguous cases are expected
  to preserve the tree, but the protocol does not detect every alias.
- The registry must be on a filesystem with working `flock`; unsupported
  capabilities are reported as unknown rather than as free.
- The launcher intentionally keeps the workload in the caller's process group
  and lets an inherited descriptor outlive a killed launcher. A supervisor that
  cannot preserve that lifetime must not claim the guarantee.

## Architectural rationale

The lease protocol keeps the domain policy free of infrastructure: the planner
and reclaimer depend on `LeaseGuard`, `TreeLease`, and `FileIdentityGetter`
ports, while the registry and launcher are adapters. It strengthens the
existing conservative checks rather than replacing them, keeps one scheduled
cleaner and one pressure budget, and makes the remaining trust boundary
explicit. The kernel's own close-on-last-descriptor behaviour is the only
lifetime mechanism, which avoids inventing a second liveness protocol.

## Refusal reporting

The launcher exits 2 when it refuses to start a workload, and a workload can
return 2 itself, so a wrapper that must fall back on a refusal cannot read the
status alone. Three alternatives were rejected. A marker file would go stale
and needs a path convention. A distinct refusal status still collides with a
workload that returns it. A mode that runs without a lease would weaken the
guarantee that a managed workload never degrades to an unleased one.

The launcher instead accepts an opt-in `--refusal-fd N`: the write end of a
pipe the caller owns. On a refusal, and only then, it writes one line naming
one of `unresolved`, `registry-unavailable`, `busy`, `environment-changed`, or
`descriptor-handoff`. Statuses, `--print-units`, and the admission policy are
unchanged. The workload never inherits the pipe, and it is never published in
`RUST_CLEANUP_LEASE_FDS`. A caller treats one complete recognized line as proof
of refusal and an empty pipe as proof of nothing, because a usage error or an
earlier crash also leaves it empty. Whether to retry without a lease, and the
cleanup protection that gives up, is the wrapper's explicit policy, not the
launcher's. See
[design section 12.2](design-doc.md#122-build-side-shared-leases).

## Addendum: 2026-12-11

The planner now depends on the narrower `LeaseInspector` port, which exposes
`inspect` and one scoped `inspection_pass`; the command-side `LeaseGuard` adds
`try_exclusive`, so the query path never receives an acquisition capability.
`atomic_publish` and `lease_revalidation` are the shared publication and
pre-execution helpers described in the developers' guide.
