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

## Addendum: 2026-12-11

The planner now depends on the narrower `LeaseInspector` port, which exposes
`inspect` and one scoped `inspection_pass`; the command-side `LeaseGuard` adds
`try_exclusive`, so the query path never receives an acquisition capability.
`atomic_publish` and `lease_revalidation` are the shared publication and
pre-execution helpers described in the developers' guide.

## Addendum: 2026-12-16

The launcher exits 2 for every refusal, and a workload can exit 2 as well, so a
status alone cannot say whether the workload started. Rather than spend a
distinct exit status that a workload could still collide with, the launcher
takes an opt-in `--refusal-fd` descriptor and writes one bounded
`refusal=<class>` line to it on refusal only. A dedicated status was rejected
because the workload's status is passed through unchanged, so any launcher-only
number can be produced by a workload too; a side channel the workload never
inherits is the only way to attribute the status without parsing text. The
marker's five classes match the resolution and acquisition phases, and
`--print-units` remains a valid pre-check for the `unresolved` class alone.

## Addendum: 2026-12-17

Planning reads `/proc/locks`, and a read of that file can miss a lock that is
held throughout. The kernel returns at most one page per `read` (about 4 KiB,
or roughly 58 entries) and resumes the next `read` by position rather than from
a snapshot, so locks that other processes take and drop between two reads can
shift an entry past the reader. With 150 locks held by two other processes and
those locks taken and dropped continuously, the old reader missed a held lock
in 2 of 20731 reads, against 0 of 40311 reads without churn. A miss made
`inspect` answer "unheld", which is the unsafe direction for a query.

What the table can be trusted for is asymmetric. A listed lock is held. Only
absence is unreliable. That holds even for a table that arrived in one piece,
because it may have shrunk before the `read` that found its end, moving an
entry from the second page behind the reader. The reader therefore always reads
the table four times with different read sizes, so the page boundaries fall on
different entries, and takes the union. A lock is now missed only if every pass
skips it. A first design accepted a table only when two consecutive reads
agreed. It was dropped because a neighbour that churns continuously makes both
reads tear at the same boundary, so they agree and both omit the same lock.

This lowers the miss rate; it does not prove there is none, and the planner's
answer remains a forecast. Two alternatives that would be exact were rejected.
A transient exclusive `flock` probe on the lock file detects any holder, but it
makes a managed build's non-blocking shared acquisition (`--no-wait`) fail
while the probe is held. A transient shared probe cannot see shared holders.
Safety does not rest on the planner: the reclaimer takes the real exclusive
lock without waiting and refuses a held lease even when planning missed it. A
miss can therefore only mislead a dry run or a plan that deletion then refuses.

The reader's contract is pinned by generated tests in
`tests/test_lease_inspection_properties.py`. They check that where the bytes of
a table are split into reads never changes what is parsed, that the answer is
exactly the union of what the passes delivered, and that it is `None` when, and
only when, a pass cannot be read. They do not claim that a lock held throughout
is always returned: only an inode that at least one pass saw is promised.

## Addendum: 2026-12-22 (exec)

The launcher first ran the workload as a child and waited for it. A signal sent
to the launcher alone then ended the launcher and left the build running, so a
wrapper that put the launcher in front of `cargo` changed what stopping `cargo`
meant. The launcher now execs the workload.

Nothing needed a surviving parent. The refusal marker is written only before
the workload starts, the 126 and 127 statuses come from a start that failed,
and the kernel, not the launcher, releases the leases. Forwarding signals was
rejected: it cannot forward `SIGKILL`, and it would have to reproduce process
groups, stop and continue, terminal handling, and death by signal, each of
which exec gives unchanged.

This addendum supersedes wording above, which is left as accepted.

- Under "Supervisor lifetime contract": "The launcher holds the shared leases
  itself and passes the open descriptors to the workload it execs", with
  "normal completion releases when the launcher and every child have exited"
  and "a killed launcher does not release the lease while an inherited child
  still runs". Now the launcher takes the shared leases and execs the workload
  in its own process, so no launcher process remains to hold them. Normal
  completion releases when the workload and every process that inherited its
  descriptors have exited. Killing the workload does not release the lease
  while a process it started still holds a descriptor. Killing every holder
  still releases at once.
- Under "Consequences": "The launcher intentionally keeps the workload in the
  caller's process group and lets an inherited descriptor outlive a killed
  launcher". Now the workload runs in the launcher's own process, so it stays
  in the caller's process group, and an inherited descriptor can outlive it in
  a process it started.

What this changes for a caller:

- Signals reach the workload, and death by signal is reported as such. The
  launcher used to translate it into an exit status of 128 plus the number.
- The workload receives every descriptor the caller left inheritable, such as a
  GNU Make jobserver, where the child process received only the standard
  streams and the lease descriptors. The marker descriptor is made
  non-inheritable first.
- `SIGPIPE` and `SIGXFSZ` are restored to their defaults, because CPython
  ignores them and an ignored signal stays ignored across exec.
- The launcher's own buffered output is flushed before exec.

## Addendum: 2026-12-22 (unleased start on refusal)

A wrapper that stands in front of every `cargo` must not stop a build because a
lease cannot be taken. It cannot do that from outside: `--print-units` finds
only the resolution refusals, so an unusable registry passes it and the real
run then exits 2 without starting Cargo, and reading `--refusal-fd` needs a
surviving parent, which exec removed.

`--unleased-on-refusal JOURNAL` is the opt-in answer. The launcher appends
`<time> kind=refused pid=<pid> class=<class> detail=<reason>` to the journal,
says so on standard error, and execs the workload. The default stays
fail-closed. The option excludes `--refusal-fd`, because a marker means that
the workload did not start. A journal that cannot be written in full is
reported and does not stop the workload.

### The lock rule

**An unleased start skips a lock only when no cleaner could be holding it. In
every other case it waits or refuses.**

Before an unleased start the launcher resolves the output directories afresh,
takes a shared lock on every lock file that covers them, waits for a cleaner
that holds one, and lets the workload inherit the locks. It does this without
requiring the version marker to match, so a cleaner from another release is
still waited for. It then resolves again and locks what is new, until the held
set covers the current one; after four rounds it refuses.

The cleaner locks only a regular file that it owns and could open for writing,
in a registry directory it owns beneath ancestors that no other account can
rename. The grouping of failures follows from that.

| What the launcher meets                                                                                                                   | Result                             |
| ----------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| No registry directory, or one the cleaner would reject                                                                                    | Skips                              |
| A lock entry that is a symbolic link, not a regular file, or another user's                                                               | Skips                              |
| No lock file, and `ENOSPC`, `EDQUOT`, `EROFS`, `EACCES` or `EPERM` on creating it                                                         | Skips                              |
| An existing lock file that cannot be opened for writing for one of those reasons                                                          | Locks it through a read-only open  |
| `EMFILE`, `ENFILE`, `ENOLCK`, `EIO` or any other errno, on the registry, a lock file or resolution, or any `flock` failure but contention | Refuses with status 2 and says why |
| Held locks that cannot be made inheritable                                                                                                | Refuses with status 2              |
| Output directories still changing after the last round                                                                                    | Refuses with status 2              |

_Table 2: When an unleased start goes ahead without a lock._

No `flock` failure is evidence that nothing holds a lock. A seccomp filter can
make the launcher's `flock` report `ENOSYS` or `EOPNOTSUPP` while a cleaner
outside the filter holds the lock. The consequence is that where the registry's
filesystem has no `flock` at all, leased and unleased starts are both refused,
so the registry must be on a filesystem that supports it.

A skipped lock is named on standard error. Errors met while resolving paths
that describe the paths themselves (`ENOENT`, `ENOTDIR`, `EISDIR`, `ELOOP`,
`EACCES`, `EPERM`) leave the directory unresolved; they do not refuse.

### What can be named

When the invocation cannot be resolved, as with `--config`, an alias or an
unsupported wrapper, the launcher still locks every output directory that it
can name from the environment, the configuration files, the workspace,
`--target-dir` and `--build-dir`. **A directory redirected only by `--config`,
or only by an alias, is not covered.**

| Class                  | With the option                                                                      |
| ---------------------- | ------------------------------------------------------------------------------------ |
| `unresolved`           | Runs, holding the locks of the directories that can still be named.                  |
| `registry-unavailable` | Runs, holding every lock file that can still be reached.                             |
| `busy`                 | Refuses. It arises only with `--no-wait`, and a held tree is never started unleased. |
| `environment-changed`  | Runs, holding the locks of the directories as they are now.                          |
| `descriptor-handoff`   | Refuses if there are locks to pass on, and runs only if there are none.              |

_Table 3: What each refusal class does with `--unleased-on-refusal`, subject to
the lock rule._

An empty command line is still refused, since there is nothing to run.

The accepted gap: an unleased workload may not be visible to the cleaner, and
only the cleaner's process, Cargo-lock and activity checks then protect its
tree. That is the protection an unwrapped build has, and the journal line makes
it countable. Re-running the lease protocol after `environment-changed` was
rejected, because a directory that keeps moving would never start the build.

Appending to the launcher's own journal was chosen over running a
caller-supplied reporting command, which would put a second program, and its
failures and delays, between the caller and the build.

## Addendum: 2026-12-25 (`--config`)

The launcher refused every `--config`. In use, nearly all of them set compiler
flags or code generation, so ordinary builds ran without a lease and buried the
refusals that mattered.

It now reads Cargo's `--config` with Cargo's file-or-`KEY=VALUE` rule, order
and relative bases, each observed with real Cargo and repeated by
`tests/test_cargo_witness_config.py`. It still refuses what it cannot read or
decide: unparsable or unreadable input, `include`, an `[alias]` for the
subcommand being run, and an `[env]` table naming a Cargo directory variable.

The directories that would be written without `--config` are leased as well as
any it names, so reading it never narrows protection.

A `--config` after an external subcommand is read as strictly as any other. It
may be that program's own, but a forwarder passes it to Cargo, and a lease on
the usual directories alone would hide that. A `cargo deny` policy file is
readable and names no directory. An unreadable one costs only a log line, since
`--unleased-on-refusal` still starts it holding the usual locks.

The section "What can be named" above now applies to an undecidable `--config`
only. A readable one that names no directory is leased as the usual directories.

A value that names nothing is an assignment, and so is one that names a path
Cargo could not examine either, text too long for a file name included
(`ENAMETOOLONG`, which now also counts among the errors that describe a path).
A host failure while looking is not an answer, so the start is refused.

Running `cargo config get` to resolve the values was rejected: it needs a
nightly toolchain, and the launcher does not run Cargo before leasing.

## Addendum: 2026-12-25 (nothing to lease)

A version or help query outside a workspace names no tree, so it was refused
and logged although it could write no build output. A closed set of Cargo
commands that compile nothing now starts with no lease there, when no option,
variable or configuration names a directory. The set is closed rather than
inferred: `install` builds in a temporary directory, and an unknown subcommand
may build.

## Addendum: 2026-12-27 (supervised lease custody)

[Buildlimits RFC 0004](https://github.com/leynos/buildlimits/issues/138) and
[rust-cleanup issue 70](https://github.com/leynos/rust-cleanup/issues/70)
define a single-use handoff for a directly invoked, trusted adapter. The
maintainer jointly ratified the two participants subject to review and
integration checks on the final pinned revisions. The default launcher protocol
stays intact.

Only contained, uncached writers qualify. The operator must verify the
executable and pin both participants. The launcher cannot verify the adapter.
There is no custody guarantee for detached writers. Custodian death can release
the kernel lock while a writer survives. In that case the persistent link
blocks upgraded cleaners only. This is a deletion interlock, not a guarantee
that the kernel lock survives every writer.

Root and exact-path acquisition can yield several descriptors for one lock.
Strict offers select one per device and inode before applying the offer bound.
Aliases stay owned until exec or rollback and cannot enter the workload. Before
reporting refusal, check marker identity against both protocols' listed
descriptors, including the control endpoint.

The producer forks before replacing itself. The child retains shared locks
while the adapter queues. A trusted supervisor places the blocked writer in a
fresh, contained scope and sends one read-only control-group events handle with
an `arm` packet. The custodian verifies the populated scope, creates a unique
hard link to each registry lock, checks inode identity and synchronizes the
directory before replying `armed`. Only this reply permits execution. A refusal
or disconnect before arm cannot release a writer.

The custodian removes its own links only on observed emptiness or kernel
removal of the original group. An unreadable group, failed acknowledgement or
dead custodian can leave pending links behind. The cleaner checks link counts
after obtaining exclusive locks, so the fence survives process loss. This
assumes a trusted supervisor, a private persistent registry supporting hard
links, no migration or late entrants and no detached writers. The protocol
conveys neither arbitrary paths nor permission to reclaim by age.
