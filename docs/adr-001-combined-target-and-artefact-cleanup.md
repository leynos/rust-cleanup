# ADR 001: Combine target and artefact reclamation

## Status

Accepted (2026-12-16). Amended 2026-12-24 and 2026-12-26; see
[Amendments](#amendments).

Whole-target and fingerprint-group cleanup run in one sweep, with whole-day
artefact age. The first release recognizes a conservative set of Cargo profile
shapes and both Cargo group layouts, preserves everything else, and mutates a
group only under an acquired per-group profile guard nested inside a per-batch
build-tree lease from [ADR 002](adr-002-process-lifetime-build-tree-leases.md).

## Date

2026-12-16.

## Context and problem statement

Parallel coding agents keep target directories active while accumulating old
build outputs. Whole-target retention cannot reclaim old outputs from a target
whose aggregate modification time remains recent. In a space-constrained host,
waiting for that entire target to become cold leaves useful reclamation work
unavailable.

The current Python sweep already owns root discovery, build protection,
per-filesystem pressure, recovery, and mode persistence. Running another
cleaner after it would introduce a second discovery/planning path and decisions
outside the common pressure budget. Cargo-sweep provides a reference for
fingerprint-age selection, but it is a binary rather than an embedded Python
planner and its current README marks it unmaintained.[^upstream]

The build-tree leases of
[ADR 002](adr-002-process-lifetime-build-tree-leases.md) were accepted after
this ADR was proposed, so partial cleanup composes with them rather than
assuming a separate protocol.

## Decision drivers

- Reclaim old artefact groups from retained targets during the same invocation.
- Judge artefact age only as finely as access times support: whole days, not
  the whole-target TTL.
- Preserve active agents' output and coordinate mutation with Cargo.
- Avoid duplicate root walks, descendant deletion plans, and inflated counts.
- Keep unsupported layouts and uncertain ownership conservative.

## Options considered

| Option                                                       | Consequence                                                                                                            |
| ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| Run `cargo sweep` after target cleanup.                      | Separate traversal and recovery accounting; subprocess output does not provide a shared typed deletion plan.           |
| Remove arbitrary files by modification time.                 | Does not implement fingerprint/hash-group semantics and can leave inconsistent Cargo metadata.                         |
| Add native fingerprint-group planning to the existing sweep. | Reuses the invocation and filesystem decisions, but requires an explicit Cargo-layout and lock compatibility boundary. |

*Table 1: Integration options and their consequences.*

## Decision outcome

Extend the existing sweep with a shared per-target planning inventory and two
operation kinds: whole-target deletion and fingerprint-group pruning. Select
whole targets first and suppress every descendant group operation. For retained
targets, plan old fingerprint groups independently of aggregate target mtime.

Artefact age is a positive whole number of days, `2d` by default, set by
`[cleanup.artefacts] stale_after` or `--artefact-stale-after`. A shorter unit
is a configuration error. The one value applies in normal, pressure, and
critical modes and is not inherited from the modes' `stale_after`; whole-target
cleanup keeps its own limits. Partial cleanup therefore does not free artefacts
used within the limit, even when the disk is nearly full.

Implement the time-selection semantics in the standard-library runtime, using
pinned cargo-sweep source as a compatibility reference rather than a runtime
dependency. Retain the current invocation lock and whole-target guard path.
Require an acquired, supported profile guard for partial cleanup;
`LockProbe.holds_lock() is False` is insufficient because it also represents
some unsupported lock cases.

The detailed contracts, exceptions, and verification obligations are in
[design §11](design-doc.md#11-proposed-combined-target-and-artefact-cleanup).
The [roadmap](roadmap.md) orders delivery and keeps compatibility evidence as a
delivery gate.

### Supported compatibility scope

The first release recognizes two profile shapes within an accepted target root:
a direct profile, `<target>/<profile>`, and a target-specific profile,
`<target>/<intermediate>/<profile>`, with any profile name. A profile must be a
real same-device directory that holds a real `.fingerprint` directory, a real
`build` directory with at least one per-unit group, or both. An intermediate
directory is admitted only if it is not itself a profile, holds no
`.rustc_info.json`, and has a profile child.

Both Cargo group layouts are recognized. The legacy layout is the cargo-sweep
model of hash-suffixed entries in `.fingerprint`, `deps`, `build`, and the
profile root. The per-unit layout, which stable Cargo 1.100.1 writes by
default, keeps each unit in `build/<package>/<hash>/` with `fingerprint`,
`out`, and `run` members. Recognizing it is deliberate: a legacy-only scope
would ratify a feature that reclaims nothing under current stable Cargo by
default. In a mixed profile each group belongs to one layout by grammar and
hashes never join groups across layouts. Cargo-sweep 0.8.0 has no rule for the
per-unit layout, so roadmap tasks 1.2.2 and 2.1.2 compare against the semantics
restated in
[design §11.2](design-doc.md#112-cargo-sweep-reference-and-compatibility-boundary),
not against upstream output.

### Preservation of orphan and unknown entries

Partial cleanup removes only members of a recognized group whose own evidence
is complete, and never sweeps the complement of a keep set. It preserves orphan
hashes, unknown names, ambiguous `build` children, per-unit directories that
hold unrecognized entries, unsupported layouts and separate build directories,
nested target roots, links, cross-filesystem members, and every profile whose
guard is not acquired. It also preserves the retained target, its profiles,
lock files, and cache markers.
[Design §11.2](design-doc.md#112-cargo-sweep-reference-and-compatibility-boundary)
states each rule.

### Access-time evidence

Fingerprint access time is an eviction heuristic, not a liveness oracle. The
sweep checks each mount once instead of keeping an approval list: strict and
coalesced (`relatime`) mounts are both eligible, so partial cleanup runs
wherever the scan roots reach. The mount is found from the mount ID of the
opened fingerprint directory, which does not depend on `st_dev`, and
cross-checked with `statvfs`. A mount with disabled access times, or with
unreadable or conflicting evidence, preserves its partial candidates, and the
run says which mount and why, so the user can remount with `relatime` or
`strictatime`, or leave partial cleanup off.

Under `relatime` the kernel refreshes a read file's access time only about once
a day, so a recorded age is trustworthy to about a day. That is why the age is
in whole days. With `1d`, a group in daily use can briefly pass the limit
before its next read refreshes it. A pruned group is rebuilt, which is rebuild
cost, not a safety failure, because the build-tree lease, the profile guard,
and revalidation still exclude concurrent writers. The report marks coalesced
confidence.

The mount-ID lookup was checked on XFS, ext4, tmpfs, overlay, and 9p mounts,
including bind mounts. No btrfs mount was available, so btrfs is unverified;
roadmap 1.2.2 tests it.

The per-unit age rule reads the newest access time among a unit's fingerprint
children. It rests on a probe run on 2026-12-16 with Cargo 1.100.1 on a
strict-atime filesystem: a no-op build, an incremental build, and a no-op check
each refreshed the newest fingerprint child access time of every unit they
reused, and a control unit that no command consulted stayed backdated.
[Design §11.7](design-doc.md#117-access-time-and-resource-limits) and
[§11.2](design-doc.md#112-cargo-sweep-reference-and-compatibility-boundary)
carry the detail.

### Profile mutation guard

The profile guard is the per-group Cargo lock set that partial cleanup must
acquire without waiting; roadmap 3.1.1 calls it a "profile mutation lease". It
is distinct from the build-tree lease of ADR 002. The "lease" wording of
roadmaps 4.2.1 and 4.2.2 and the contract file's `lease_state` field likewise
mean the profile guard, and roadmap 1.1.2 decides whether to rename that field.

The guard holds one cumulative exclusion set. Admitting a certified Cargo row
can enlarge the set but never shrink it, and the guard returns `acquired` only
when every lock in the set exists and is held; a missing or unlisted lock gives
`unsupported` and preserves the profile. Roadmap 1.2.1 records the certified
matrix in
[design §11.6](design-doc.md#116-concurrent-build-guards-and-mutation-protocol).
No row is certified at acceptance, so partial cleanup cannot mutate until that
task lands, and the proposal's requirement to record the matrix before
acceptance is retired. Adding or narrowing a row does not amend this ADR;
changing the rule does.

### Composition with build-tree leases

Partial cleanup is a further consumer of the exclusive build-tree lease of ADR
002, through the same `LeaseGuard.try_exclusive` port that whole-target
reclamation uses. Each rule is scoped to one reclaim unit in one filesystem
plan.

- The build-tree lease is the outer exclusion, taken once per batch; the profile
  guard is the inner exclusion, taken per group inside it. Both are acquired
  without waiting, so the cleaner never waits for a build, and a busy profile
  guard preserves that group while the batch continues. A launched build takes
  them in the same order.
- A unit recorded `lease-held` or `lease-unknown` at planning, or containing any
  planned whole-target operation in that plan, contributes no groups. The
  whole-target veto is fixed when the plan is made. Otherwise the unit's groups
  run as one batch under one acquisition; if the acquisition fails they are
  preserved for the invocation, with no retry.
- The scope is the whole reclaim unit, which may span several retained targets,
  so a build-tree lease on one target withholds all of them. This deliberately
  narrows R5's per-target veto and only removes candidates.
- Batch bounds, a group count and a hold time, are checked between groups. Every
  group taken uses one slot of the count whatever its outcome, so the plan
  fixes the cap. Groups follow the unit-batched order of
  [design §11.5](design-doc.md#115-disjoint-planning-and-common-recovery).
- A preview counts groups withheld by a build-tree lease, by the whole-target
  veto, or by the cap as preserved, not planned.

Roadmap 1.1.2 fixes the numeric bounds and the preview representation. Roadmap
3.2.1 and 4.1.1, which integrate group mutation into the sweep, take the
build-tree lease as stated here, and roadmap 4.2.2 measures hold time, overrun,
and groups reclaimed under many-agent load. No build-tree lease state, registry
format, build-tree lease identity, or launcher behaviour changes.
[Design §11.6](design-doc.md#116-concurrent-build-guards-and-mutation-protocol)
and [§11.8](design-doc.md#118-reporting-compatibility-and-deployment) carry the
detail.

### Default operation

The completed feature runs both strategies by default.
`[cleanup.artefacts] enabled = false` and `--no-artefacts` restore
whole-target-only selection
([design §11.3](design-doc.md#113-retention-policy-and-proposed-configuration)).
Settings live in `$XDG_CONFIG_HOME/rust-cleanup/config.toml` (default
`~/.config`), and Cyclopts defines the three artefact switches; moving the
existing command from argparse to Cyclopts is separate code work. Development
previews may stay opt-in until roadmap 5.1.1. Partial cleanup applies to every
target under the scan roots, with one global switch and no per-filesystem
setting. The default is unconditional: no later measurement gates it, a
shortfall measured by roadmap 4.2.2 is handled by amending this ADR, and so is
any change to the default.

### Deferred scope

The first release excludes toolchain-installed filtering, explicit toolchain
hashes, timestamp markers, target-size quotas, `--all`, orphan-hash recovery,
`incremental`, `examples`, and unhashed final-output pruning. It also excludes
separate build-directory discovery, nested target roots, fingerprint
directories at other depths, more permissive profile-scoped build ownership,
Windows support, and any relaxation of active build protection in critical
mode. Each needs its own evidence and decision; the roadmap's
[extension phase](roadmap.md#6-evaluate-extensions-after-the-combined-policy-is-established)
evaluates them. See [design §11.10](design-doc.md#1110-deferred-scope).

## Consequences

The deployment keeps one command and timer. A shared filesystem budget stops
both strategies when recovery is measured. Target counters retain their
existing meaning; new group counters describe partial cleanup separately.

Access times remain a recency heuristic, especially under `relatime`. Known
disabled or unavailable access-time evidence preserves partial candidates.
Artefacts used within the age limit survive even under critical pressure, so
partial cleanup alone may not restore headroom.

Cargo internal layouts and locks can change. Unknown hashes, unsupported
profiles, and uncertain guards may leave reclaimable space untouched. The
compatibility rule is settled here; roadmap 1.2.1 certifies lock-protocol rows
and roadmap 1.2.2 tests detection on common filesystems, and neither can infer
correctness from one Cargo version or one successful lock experiment. The
current whole-target concurrency limits remain documented rather than being
hidden by the stronger partial-cleanup protocol.

Partial cleanup also adds build-tree lease contention. A
`rust-cleanup-lease --no-wait` workload that shares a unit is refused while a
batch holds it, and a waiting launcher waits at most
`k × (maximum hold time + one group attempt)` more per invocation for `k`
batches on units it shares, with no unconditional ceiling because one group
attempt has none. Where agents build continuously under the launcher, partial
reclamation may approach zero. The veto, acquisition, and batch apply to the
whole reclaim unit, which may span several targets, a deliberate narrowing of
R5's per-target veto. One planned whole-target operation in a shared unit
withholds partial cleanup from all of its retained targets for that plan.

## Amendments

A1 to A3 and the two notes are dated 2026-12-24, and A4 to A6 are dated
2026-12-26.

### A1: required and conditional guard locks

This amendment supersedes wording under
[Profile mutation guard](#profile-mutation-guard) above, which is left as
accepted: the guard returns `acquired` only when every lock of the cumulative
set exists and is held. It now reads:

> The guard holds one cumulative exclusion set. Each lock in it is either
> required or conditional. A lock may be conditional only when real-Cargo
> evidence shows that holding the required locks keeps every admitted writer
> out, including one that creates that lock while the guard holds them. The
> guard returns `acquired` only when every required lock exists and every lock
> of the set that exists is held. A missing required lock, or a lock name that
> no admitted row lists, gives `unsupported`. A profile with a visibly
> insufficient set contributes no groups to a batch.

The intended sets are `.cargo-lock` and `.cargo-build-lock` as required, and
`.cargo-artifact-lock` as conditional, because `check` and `clippy` never
create it. Roadmap 1.2.1 must still show the case of a conditional lock created
while the required ones are held; if it cannot, that lock becomes required.

### A2: age from last use

This amendment supersedes wording under
[Access-time evidence](#access-time-evidence) above, which is left as accepted:
the per-unit age rule reads the newest access time among a unit's fingerprint
children. It now reads:

> A group was last used at the newest of the access and modification times of
> its fingerprint directory's immediate children and the modification times of
> its own directories: the fingerprint directory and, in the per-unit layout,
> the unit, `out`, and `run` directories. A group with no fingerprint child is
> unknown and preserved.

In the legacy layout a group's outputs sit in directories that other groups
share, so those directory times say nothing about one group and are not read:
only the group's own `.fingerprint/<name-hash>` directory and its files count.
This keeps more than cargo-sweep, which reads access times alone, and is a
deliberate difference from it. Mounts with disabled access times stay
preserved, because modification times show writes but not reuse.

### A3: removers that take no lock

This amendment supersedes wording under
[Profile mutation guard](#profile-mutation-guard) above, which is left as
accepted: that holding the cumulative set is what protects a profile being
cleaned. With [A1](#a1-required-and-conditional-guard-locks), it now reads:

> The lock set excludes the admitted writers. It does not exclude a remover
> that takes no lock: a full `cargo clean`, `rm -rf target`, or any other tool.
> Such a remover is not a writer for the admission rule, and protection must not
> depend on knowing which one ran. It can remove the lock files, after which a
> build creates new ones that the cleaner does not hold, even in a profile
> directory that survived and that the cleaner has open. Partial cleanup
> therefore:
>
> - removes relative to directory handles, with the group's own directories
>   opened by handle too: component by component, following no link, each
>   member then checked and unlinked by its final name in its parent's handle;
> - checks that every held lock is still the file at its name, comparing device
>   and inode with those of the descriptor held, before each group and again
>   before that group's fingerprint is removed;
> - in both layouts, checks each member's identity (device, inode, size,
>   modification time, and change time, as the manifest records them)
>   immediately before its unlink;
> - treats members of one unit that share a device and inode as a link group:
>   every name is checked in full before the group's first unlink, and later
>   names are checked again without the change time, which that unlink has
>   moved. Groups form among outputs only: a unit in which any fingerprint file
>   shares an inode with another member, output or fingerprint, is preserved
>   whole;
> - removes only the members the manifest lists, so a file that a new build adds
>   is never touched, and removes a directory only when it is empty.
>
> A failed check ends work in that profile. If nothing of the group has been
> removed, the group is preserved with `revalidation-changed`. Once something
> has been removed, it is recorded `failed`, with the removed members listed.
> Roadmap 3.1.1 decides whether failed records gain a reason.
>
> **Eligible kinds.** A unit is eligible for partial removal only if real-Cargo
> witnesses show, for its kind, that with any one of its removed files missing
> the next build either restores it or succeeds without it. A kind with no such
> witness is preserved, with its own reason. Outputs are removed before the
> fingerprint, and in an order witnessed to leave, after each removal, a unit
> that a later build recovers.
>
> The guarantee is this, and no more: a build that takes no lock may lose an
> output and fail, but a later ordinary build recovers without a manual clean.
> It does not promise that no file such a build wrote is ever removed.

Added 2026-12-27: a unit holding a file named `.cargo…lock`, as Cargo's own
lock files are, is preserved whole. No remover removes such a file, so the unit
could never go.

Added 2026-12-26: the lock check cannot see a Cargo that took its locks before
such a remover deleted the files. It goes on writing while the cleaner holds
the new ones, so only process inspection can find it (design §11.6).

Added 2026-12-27: nor does a lock show a running test, doc test, or `cargo run`
program, for Cargo holds none while they run. The limits of the guard are
listed in
[design §11.6](design-doc.md#116-concurrent-build-guards-and-mutation-protocol).

Added 2026-12-27: the sentence above that a failed check ends work in that
profile has one exception. A remover that refuses one group for good would then
keep every younger group of the profile for ever. So a refusal ends work for
that group only, when all of these hold:

- nothing of the group has been removed;
- every held lock is still the file at its name; and
- listing the group again finds it as it was checked.

Any other refusal ends work in the profile, as before. The groups that follow
are checked in full, the processes among them, so what may be removed is
unchanged.

**Why not a stronger promise.** No check can exclude a process that takes no
lock. After the locks are removed, such a build can open a listed output
without changing its metadata; the member check passes, the file is unlinked,
and the build writes to an inode with no name. A member replaced between its
check and its unlink is removed too. The change time is part of the identity
because a writer cannot set it back after rewriting a file and restoring its
size and modification time. It also makes a new hard link look like a change,
which only preserves more. A rewrite within the same filesystem timestamp tick
as the recorded change time is not detected.

**The window for a link group** runs from the group check to its last unlink: a
rewrite in that time that restores size and modification time is not seen on
the second and later names. The change time read after the cleaner's own unlink
is never recorded, which would accept such a rewrite as the new truth. A name
outside the unit, such as an uplifted output, that another process adds or
removes moves the change time. Before the group check that preserves the unit;
inside the window it is not seen, and the group's remaining names are removed.
Legacy build script units hold such a pair (`build-script-build` and its hashed
name). A group is therefore removed whole when nothing intrudes, and may not be
when something does.

**A moved directory is followed** (added 2026-12-27). Members are unlinked
through handles opened before the first removal, so a directory of the group
that a process taking no lock moves during a removal, out of the target too, is
followed: only the group's own unchanged files go, but at the new place, and
the list of removed members names the old path. The lock check, asked again
before the fingerprint, walks only from the target to the profile, so it stops
at a moved profile or target and not at a moved directory below the profile. A
walk before each unlink would narrow the window and could not close it.

**Witnessed order.** Members are removed in path order (compared component by
component), outputs before fingerprint files, a link group together at the
place of its first name. On every certified row, for every eligible unit, an
ordinary build recovered after each file removal in that order and after each
directory removal, and nothing stayed missing beyond the files named below.
Directories go after the files, deepest first, and only the unit's own: its
fingerprint and build directories (legacy) or its hash directory (per-unit),
with what is below them. Directories that units share, the per-unit
`build/<package>/` among them, stay even when empty. Any other order is
unwitnessed.

**Witnessed kinds.** On Linux, on every certified row, a unit of each of these
kinds recovered from the loss of any one of its files: `lib` (including
`proc-macro`, `cdylib`, and `staticlib` targets), `bin`, `test-lib`, `test-bin`,
`test-integration-test`, `test-bench`, `example`, `build-script` (the compiled
script), and `doc-lib`. Some files are not restored, and the build passes
without them: dep-info (`*.d`), the fingerprint's `*.json` and `output-*` files,
`invoked.timestamp`, and a build script's `root-output` and `stderr`. Split
debug information (`.dwo`, `.dwp`, unpacked `.o`) was not witnessed: a unit
that holds any is preserved. So is every kind not listed.

**Selection.** A unit whose manifest lists no output is not selected, so that a
small fingerprint, left so by an interrupted removal or because the outputs lie
elsewhere, stays until the target goes, which is harmless, where removing it
would free almost nothing and make the next build redo the unit. In the legacy
layout an example unit is one: its binary lies in `examples/`, which is
preserved.

**Build script run units are preserved whole, in both layouts.** With only a
generated file under `out/` removed, Cargo never runs the script again: every
later build failed with status 101 on 1.99.1 (legacy) and 1.100.1 (per-unit),
also after the source changed, until the unit was cleaned by hand.

Alternatives not taken:

- *Remove the script's record file first* (`output`, or `run/stdout`). Cargo
  then runs the script again. A new build that rewrites the record and loses a
  generated file between that file's check and unlink is still broken for good.
- *Remove the fingerprint first* for these units. It recovers, but reverses
  outputs-before-fingerprint, which every other unit relies on.
- *Move the whole run unit directory aside with one rename, then delete it*, so
  that the record and `out/` go together. This is a candidate for a later task,
  not part of this design; it would have to handle files that are not in the
  manifest.

Real-Cargo witnesses show that `clean` waits for none of the profile locks
tested, that the held-lock check catches both a full and an interrupted clean,
and which kinds recover (`tests/test_cargo_witness_clean.py` and
`tests/test_cargo_witness_removal.py`). `tests/test_removal_interleavings.py`
runs the schedules above one step at a time. The harness is not the guard,
which roadmap 3.1.1 implements and tests.

Added 2026-12-27: with roadmap 3.1.1 the harness is gone, and those schedules
run against the guard and remover themselves.

### A4: a fingerprint file with another name

Dated 2026-12-26. This amendment supersedes wording under
[A3](#a3-removers-that-take-no-lock) above, which is left as accepted: that a
unit is preserved when a fingerprint file shares an inode with another member.
It now reads:

> A unit is preserved whole when any of its fingerprint files has another name,
> inside the unit or anywhere else, or when the link count of one is unknown.

A plain read through another name, of an output that is the same file, renews
the access time that dates the unit. Under `strictatime` every such read sets
the time to the present, so once that name goes the unit is kept for a full age
limit from the last read. Under `relatime` the kernel moves the time only when
it is not newer than the modification or change time, or is more than a day
old, so it can lag a read by up to a day, and a time in the future is usually
not moved.

### A5: a profile whose builds moved is judged like any other

Dated 2026-12-26. This amendment relaxes a requirement that
[design §11.6](design-doc.md#116-concurrent-build-guards-and-mutation-protocol)
and roadmap 3.1.1 made: that a profile built the ordinary way and then moved to
a separate `build.build-dir` be preserved, by a signal other than lock names.
The requirement is dropped.

It is dropped because it cost much and guarded against nothing found. The only
signal witnessed, that an uplifted output no longer shares an inode with a unit
file, says nothing for a profile with no uplifted output, as one built only by
`check` or `clippy` is, and every such profile would then have been preserved.
`tests/test_cargo_witness_holding.py` shows, on every certified row:

- builds through the separate directory write no unit in the old profile;
- both forms of build succeed with the old profile's units removed;
- built in turn with and without the setting, each form waits for the held lock
  set of the old profile;
- a former target directory now used only as a build directory keeps all three
  lock names, and its writer is stopped by `.cargo-build-lock`, which alone of
  the three stops it.

A separate build directory is still not discovered or cleaned: its own profiles
lack `.cargo-lock`.

### A6: a target with a running program is preserved

Dated 2026-12-26, and amended 2026-12-27. This amendment adds a veto to those
under [Profile mutation guard](#profile-mutation-guard) above. A guard stops
Cargo, not what Cargo started: `cargo test` releases its locks before the test
binaries run. Witnesses on every certified row
(`tests/test_cargo_witness_running.py`) show that a test binary whose files are
removed under it can no longer start itself again, or open its library by path.

> No profile of a target below which a running process's executable lies is
> touched: its groups are preserved, with the active-build reason. The
> executable counts after its file is unlinked.

The whole target is asked about, not the group's profile: a build for a triple
runs its build script from `debug` while it writes `<triple>/debug`. So a
long-running program from any profile keeps every profile of its target.

The check, `runs_within` in `rust_cleanup/running_programs.py`, takes any
directory, so that whole-target removal can use it too. The group attempt of
roadmap 3.1.2 calls it under the guard, before a group is removed; no command
reaches that attempt yet.

A6 implementation note, 2026-12-30. The query returns `UNKNOWN` when the
process table cannot be listed, the directory cannot be resolved, or looking at
a process fails unexpectedly. Both `UNKNOWN` and `MATCH` veto removal. The
first decisive observation wins. Reversing a match and a failure can change the
answer but preserves the veto. Only `NO_MATCH` permits the remaining checks. It
means the permitted comparisons found no match.

The kernel refuses the executable link of another user's process, and of a
process that is not dumpable even to its own user. Such a process counts only
when its first argument is an absolute path below the directory, because
counting every refusal would preserve every profile on any host. So a program
that another user started by its absolute path counts, as a service may be; one
typed relatively, as after `sudo target/debug/tool`, does not. Any user can
keep a directory from being cleaned by naming a process after it. That is
acceptable: nothing is lost, only kept. The check misses:

- a process of any user that refuses the link and names itself relatively or
  falsely;
- a process whose first argument the kernel refuses as well, as another user's
  is under `hidepid=1` (`noaccess`);
- a process that the process table does not show, as another user's is under
  `hidepid=2` (`invisible`) or `hidepid=4` (`ptraceable`);
- a process in another mount namespace, which shows its own path;
- a program run through a bind mount, which shows another path;
- a process whose first thread has exited while others run;
- a program started after the check, since `exec` takes no lock;
- a script, or a program elsewhere, that only reads or loads files here; and
- a hard link run from outside.

The access-time age limit is the remaining protection for these.

### Note: the guard field in the case file

Dated 2026-12-24. Roadmap 1.1.2 renamed the contract file's `lease_state` field
to `guard_result`, and its outcome
`release-lease-and-report-partial-work-without-rollback` to
`release-guard-and-report-partial-work-without-rollback`, so that "lease" means
only the build-tree lease.

This note supersedes wording under
[Profile mutation guard](#profile-mutation-guard) above, which is left as
accepted: the `lease_state` field, and that roadmap 1.1.2 decides whether to
rename it.

### Note: the move to Cyclopts

Dated 2026-12-24. The existing command has moved from argparse to Cyclopts under
[ADR 005](adr-005-cyclopts-cleaner-command-line.md). [Default operation](#default-operation)
above calls that move separate code work; it is complete. That move did not add
the three artefact switches, which belong to the artefact work.

[^upstream]: [cargo-sweep source at revision 94a7cf0](https://github.com/holmgr/cargo-sweep/tree/94a7cf012d40d314896c0fa6986132b0a1e931ba),
             version 0.8.0; [README maintenance notice](https://github.com/holmgr/cargo-sweep/blob/94a7cf012d40d314896c0fa6986132b0a1e931ba/README.md).
