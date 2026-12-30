# 3.1.2 Attempt one group: revalidate it and remove its members

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: APPROVED (2026-12-26, at `13fa6bc`, with Q1 to Q6 answered and seven
corrections, all recorded below). `EP-M1` and the first part of `EP-M2` are
done; the group attempt is not yet written.

Original branch: `roadmap-3-1-2`. It was cut from `20d3b76` and moved on
2026-12-26 onto `33fca88`, the accepted end of 3.1.1's `EP-M1` (old head
`1a425b3`), later onto `21a7e64`, and on 2026-12-27 onto the head of 3.1.1's
third part (`b1ac266`), the original boundary. It will be replayed again as the
layers below merge: 3.1.1 and, below it, tasks 2.2.2 and 1.3.5, which the
roadmap requires.

Roadmap item: `3.1.2` in `docs/roadmap.md`: "group revalidation and confined
member removal with fingerprint metadata removed last".

## Purpose / big picture

`rust-cleanup` removes whole Cargo build directories ("targets"). A later
release will also remove old *groups* (the files of one compiled item) from a
target that is kept. A target holds *profiles* such as `target/debug`; a
group's *fingerprint* is the small directory by which Cargo decides whether the
item must be built again.

Task 3.1.1 builds three parts: a *profile guard* (Cargo's own lock files, taken
without waiting), a second look at a group under that guard, and a remover that
unlinks only what the second look listed. This task composes them with the
other checks a removal needs into one operation, the *group attempt*, which
takes one planned group and ends in one record: `completed`, `preserved` with a
reason, or `failed` with a reason and the members removed.

**Nothing a user runs changes.** No command reaches the group attempt, and a
test holds that. Task 3.2.1 connects it to the sweep, takes the build-tree
lease (the lock that launched builds hold), and runs attempts in bounded
batches.

After this task, a test can show: a group that was rebuilt, used, or moved
since planning is left whole; a removal that fails part way leaves the
fingerprint that was not yet reached; and targets, shared directories, lock
files and unrecognized files survive the tested schedules. Under A3, an
uncooperating actor may move the original held group directory outside the
target; operations can still follow that original held directory. This is no
universal guarantee for arbitrary concurrent moves.

## Constraints

- No command path imports or calls the group attempt, or anything it alone
  uses. Output, events, exit statuses, and decisions are unchanged.
- Nothing is unlinked except by 3.1.1's remover, from a listing made under the
  guard. This task adds no unlink and no `rmdir`.
- No lock call waits. No lock file is created, truncated, renamed, or removed.
- The edits to 3.1.1's modules are none. A missing capability is asked of their
  owner.
- No build-tree lease, batch, event, counter, or setting (3.2.1 and 3.2.2).
- Every doubt preserves: an error before the first unlink gives `preserved`.
- At most 400 lines in a module and four parameters in a function. No new
  dependency. British English, Oxford spelling; no host, user, or private
  repository names.
- Do not touch `tests/contracts/`, `scripts/`, workflows, or tool pins.

## Design

### What the caller gives

The caller gives the planned `ArtefactGroup` (target, profile, hash, layout,
last use, top-level members, digest, link groups), the planned identity of the
target (device and inode, as `TargetCandidate.identity` holds it), and the
ports the whole-target checks already use: the build detector factory, the path
identity reader, the scope resolver and roots, the evidence checker, and the
mount check (`deletion_checks.DeletionChecks`), with a clock and the invocation
(captured time, age policy, mount classifier).

The preview's records are not an input to removal. A dry run's
`GroupDisposition` says what was planned then; a real run plans afresh.

### Order of one attempt

Steps 1 to 4 check the target and run before the guard, so that no build waits
for them. Steps 6 to 10 run under it.

1. target identity: the path still holds the planned device and inode;
2. scope: still a real directory inside a scan root;
3. evidence: discovery would still accept it (`run.evidence` or the sweep's
   `DeclineReasonChecker`);
4. mount check on the target, and the access-time class of the profile's mount,
   asked of a new classifier;
5. take the profile guard, without waiting;
6. a fresh process inspection of the target;
7. running programs of the profile (Q4);
8. `revalidate`: the group listed again, its digest and last use equal to the
   plan's, still old enough, an eligible kind, no mount in the profile;
9. the time spent so far (Q3);
10. `remove_group`, which checks the held locks before the group and again
    before the first fingerprint file, and each member before its unlink;
11. release the guard.

A target swapped between step 1 and step 5 needs no check of its own: the
digest holds the device and inode of every member, so step 8 refuses it.

**Step 4 asks the access-time class afresh.** `revalidate` does not ask it, and
the invocation's `MountClassifier` answers from its first look. The attempt
makes a new one each time and classes the fingerprint directory; anything but a
usable class preserves with the class's reason and stops the target. So a
remount to `noatime` in mid-run stops the target. The unit test fakes the
second answer; a real remount has not been tried. Design section 11 says to
establish the class "once per mount"; `EP-M2` dates an amendment there: once
for planning, and again for each removal.

**Step 6 answers for a Cargo that the locks do not show.** With `cargo build`
held in `build.rs`, `cargo clean` and a second build to the end leave the first
Cargo alive, its locks on unlinked files. The guard is then acquired, and the
first Cargo later writes into the profile (found in the review of 3.1.1, on
1.99.1 and 1.101.0). Only looking at processes can stop this, and the look must
come after the guard is held. Probed on 1.101.0 for how that Cargo was started
(2026-12-26, `unlocked_cargo_probe.py` in the scratch directory):

| Started                                  | Step 6    | Step 7 |
| ---------------------------------------- | --------- | ------ |
| in the project                           | active    | yes    |
| its working directory since deleted      | uncertain | yes    |
| elsewhere, `--manifest-path` and a path  | active    | yes    |
| elsewhere, `--manifest-path=` and a path | free      | yes    |
| elsewhere, a relative `--manifest-path`  | free      | yes    |
| elsewhere, `--target-dir=` the project's | active    | yes    |

*Table 1: What answers for an unlocked Cargo held in its build script. "Yes":
the build script runs from the profile, so step 7 finds it.*

Where step 6 says free, step 7 answers only while that Cargo runs a program
from the profile; while it runs `rustc`, step 6 sees the compiler's working
directory. Between the two jobs neither sees it. That Cargo takes, in effect,
no lock, so ADR 001 A3's promise is what bounds the harm: a later build
recovers.

The whole-target checks of the Cargo lock probe and of target-wide activity are
**not** run. The probe would see our own lock. The target's newest modification
time is not a group's age, and earlier groups change it.

Evidence (step 3) may read a fingerprint record normally where a no-atime read
is refused. It runs before step 8, so such a read moves the last use and the
group is kept.

### A group used between the plan and the guard

`revalidate` computes the last use again from fresh `lstat` results and
requires it to **equal** the planned one, then asks the age rule again. A group
used since planning is therefore kept, whether or not it would still be old
enough. This is stricter than judging the age alone.

It works because of `relatime`, the mount default: a read moves an access time
that is older than the modification time or more than 24 hours old. An eligible
group's times are all at least the age limit (a whole day or more) old, so any
read of its fingerprint moves one. A mount that records no access times
preserves every group. Cargo takes the profile's locks before it reads a
fingerprint, so under the guard no admitted build reads one unseen.

### What one group's outcome means for the rest

The attempt returns, with its record, what it stops: nothing, the profile, or
the whole target. The batch (3.2.1) obeys it.

| What happened                                               | Record      | Stops                 |
| ----------------------------------------------------------- | ----------- | --------------------- |
| guard `busy`, `unsupported`, or `unknown`                   | `preserved` | the profile           |
| `revalidate` gives the group's own reason, locks current    | `preserved` | nothing               |
| `revalidate` gives a mount, or the held locks have changed  | `preserved` | the profile           |
| the target's identity, scope, evidence, or mount            | `preserved` | the target            |
| the access-time class, asked afresh, is not usable          | `preserved` | the target            |
| build inspection says active or uncertain                   | `preserved` | the target            |
| a running program lies under the profile                    | `preserved` | the profile           |
| step 9: checks and listing took too long, `batch-hold-time` | `preserved` | the profile           |
| `remove_group` gives a reason and has removed nothing       | `preserved` | the profile           |
| it gives a reason after a removal, `removal-failed` too     | `failed`    | the profile           |
| an interrupt, `cancelled`; any other exception, the latter  | either      | the exception goes on |

*Table 2: A busy guard preserves at once; nothing waits or retries. A guard's
answer is the profile's: a running build is about to use these groups, and A3
ends work there.*

Where the profile or the target stops, its groups not attempted are recorded
`preserved` with the reason that stopped it. A profile whose checks and listing
take longer than `BATCH_MAX_HOLD_SECONDS` is therefore kept, after holding its
locks once, and is reported as `batch-hold-time`; without the stop it would
hold them that long for every group and remove nothing.

An interrupt or unexpected exception is never swallowed, but partial work is
reported first (the `cancelled-batch` contract case): the attempt hands its
record to `ports.record` on the way out and the exception propagates. Every
attempt records exactly once, with `cancelled` for an interrupt and
`removal-failed` for anything else.

**The list of removed members.** The attempt owns it and passes it to
`remove_group`, which appends a name, removes it, and only then takes the next;
the attempt is its only reader. When `remove_group` returns, every entry was
removed. When an exception passes through, every entry but the last was
removed, and the last may or may not have been (it may not even have been
attempted, since an interrupt can land between the append and the call): the
remover's parent handles have closed before the caller handles the exception. A
fresh-path lookup cannot confirm the uncertain entry if its original parent
moved. The later attempt must retain the confirmed prefix, discard the
uncertain final name from confirmed members, and report a potentially changed
failed attempt even when no member is confirmed. An error before any append
still preserves. The existing disposition format permits a failed record with
no confirmed members. Qualify this correction in the group-attempt layer; do
not infer removal from a missing replacement pathname.

### Time under the guard

A `cargo` started while we hold the guard waits for it. The bound is one group
attempt: the next attempt takes the guard again, sees the waiting `cargo` in
its inspection, and stops the profile. An attempt has no deadline once it has
unlinked, because abandoning it leaves a part-removed group (design §11.6).
Before its first unlink it may be abandoned freely (step 9).

Measured for this plan (2026-12-26, 32 CPUs, load average about 40, about 400
processes): one process inspection takes 0.05 s at the median of 20 and 0.14 s
at worst. 3.1.1 will report the cost of one revalidation in a profile with
20,000 names; EP-M2 reports the whole attempt. At 0.05 s an inspection, a 5 s
batch holds at most about 100 groups, not 512 (Q1).

### The order of removal, and each half-removed state

The order is A3's: outputs in path order, then fingerprint files in path order,
then the unit's own directories, deepest first. Cargo recovers from every
leading part of it, witnessed on every certified row for every eligible kind
(`tests/test_cargo_witness_removal.py`, with the test harness). This task
witnesses the same states made by the production attempt, by failing the n-th
unlink or `rmdir` for every n and then building.

| Stopped                           | On disk                | A later sweep                              |
| --------------------------------- | ---------------------- | ------------------------------------------ |
| before the first unlink           | the group whole        | plans it as before                         |
| with some outputs left            | fingerprint whole      | a candidate again, when old enough (Q5)    |
| with no output left               | fingerprint whole      | preserved, `no-output`                     |
| with part of the fingerprint left | no output              | preserved, `no-output` or unwitnessed kind |
| with all files gone               | empty unit directories | preserved, counted as an unknown entry     |

*Table 3: Fingerprint files are reached only when every output is gone. The
later-sweep column is this plan's reading of `artefact_kinds` and
`artefact_layout`; EP-M3 writes each row as a test with a handwritten result.*

Unlinking outputs changes the modification time of a unit's *own* directory (a
per-unit unit directory), so such a part-removed group looks recently used and
waits the age limit again. In the legacy layout the outputs lie in shared
directories, which date no group.

Two of these states stay until whole-target removal takes the target: a whole
fingerprint with no output, and empty unit directories. This is a known cost,
stated in the design: about 20 KiB for such a fingerprint (five small files and
their directory in 4 KiB blocks, measured on 1.99.1 and 1.100.1) and 4 KiB for
each empty directory. It arises only from a removal that stopped part way.

### Running programs

No profile lock is held while a test binary, a doc test, or a `cargo run`
program executes (3.1.1, witnessed), and under `cargo run` the detector answers
free. A probe for this plan (`running_probe.py` in the scratch sidecar; 1.99.1
and 1.100.1) started programs, then unlinked every file under
`target/debug/deps` and `build`:

| Running program                     | Kept working                    | Failed afterwards                                    |
| ----------------------------------- | ------------------------------- | ---------------------------------------------------- |
| `cargo run` binary                  | code and loaded dylib; respawn  | a later `dlopen` of the dylib by path                |
| test binary from `deps` or unit dir | code and loaded dylib; its test | `current_exe()` gains "(deleted)"; respawn; `dlopen` |

*Table 4: Unlinking takes a name away, not a mapping. The next build succeeded
in every case.*

So removal cannot change or crash code already loaded. It can make a later open
by path fail: a program running itself again, loading a plugin or a dylib late,
or reading a file under `deps` or `OUT_DIR`. Build script run units are
preserved whole, so `OUT_DIR` survives.

Which programs can meet it: `cargo test` and `cargo nextest` stay as processes,
so the target is active and nothing is removed. A `cargo run` program, or a
binary started directly, is unseen. It meets removal only if it outlives the
age limit less one day: Cargo read the fingerprints when it built, which under
`relatime` leaves access times at most 24 hours old. **With
`stale_after = "1d"` that margin can be nothing.** Step 7 closes the common
case.

**Step 7.** `runs_within(directory, proc_root)` takes a directory and no
artefact type, so that whole-target removal can use it later. It returns
`MATCH` when a process's executable lies below the directory, compared by whole
path components, so `debug-old` is not below `debug`. After an unlink the link
reads `… (deleted)`; only its last component changes, so it still counts. It
returns `UNKNOWN` when `proc_root` itself cannot be listed. Both veto removal.

A process that has exited is passed over. A link the kernel refuses (`EACCES`),
which is every other user's and our own processes that are not dumpable: the
check reads the world-readable `cmdline` and counts an absolute `argv[0]` below
the directory; otherwise it passes the process over. Preserving on any refusal
would keep every profile for ever: `systemd` and `(sd-pam)` always refuse.
(2026-12-26: first approved for our own processes only; the desk widened it to
all, which only keeps more.)

Limits, stated in A6 and later the users' guide: a process of any user that
refuses and names itself relatively or falsely; one whose first argument is
refused too, as under `hidepid=1`, where counting it would keep every directory
for ever; one the table does not show, as under `hidepid=2` or 4; one in
another mount namespace, which shows its own path; a program started after the
check, since `exec` takes no lock; a script or a program elsewhere that only
reads or loads files here; a hard link run from outside; and a process whose
first thread has exited while others run. Any user can keep a directory by
naming a process after it, which loses nothing.

Cost measured on 2026-12-26 (load average 66, 32 CPUs, about 430 processes):
reading every link takes 0.02 s at the median and 0.04 s at worst; the build
inspection and the links together 0.045 s and 0.09 s.

### Modules

- `rust_cleanup/group_attempt.py`: `attempt_group`, `AttemptPorts`, `Attempt`
  (the `GroupDisposition` and what it stops, Table 2).
- `rust_cleanup/running_programs.py`: `runs_within(directory, proc_root)`, as
  step 7 describes.

### Interfaces and dependencies

From 3.1.1, owned by pd-pressure, as agreed in writing on 2026-12-26 and kept in
`evidence/roadmap-3-1-1/interface-agreed-with-3-1-2.md` in the scratch
directory; built by its `EP-M2` to `EP-M4`:

- `profile_guard.profile_guard(target: Path, profile: PurePosixPath)`, a
  context manager giving `GuardOutcome(result, reason, held)`; `held` is set
  exactly when the result is `acquired`. `HeldProfile` has `target`, `profile`,
  and `current()`.
- `group_relisting.revalidate(held, group, invocation)`, giving a
  `CheckedGroup` (opaque here beyond `.group`) or a `PreservationReason`:
  `revalidation-changed` (digest, last use, age, locks no longer current), a
  kind's own reason, `inventory-unavailable`, or `member-other-device` for a
  mount at or below the profile. A closed guard raises `RuntimeError`.
- `group_removal.remove_group(checked, completed)`, giving a
  `PreservationReason` or `None`. It appends each file's and directory's path,
  relative to the target, before removing it, and takes it off again on
  `OSError`; so an empty list means nothing was removed. `None` means every
  listed file is gone. Removal-operation errors yield `removal-failed`; failed
  reads can yield `inventory-unavailable`, while gone/replaced paths yield
  `revalidation-changed`. Other exceptions propagate.
- Neither takes a deadline or a cancellation argument.
- `FileLockProbe` is never called under the guard.

Owned here:

```python
@dataclasses.dataclass(frozen=True, slots=True)
class Attempt:
    record: GroupDisposition
    stops: Stops  # NOTHING, PROFILE, or TARGET


def attempt_group(
    planned: GroupDisposition, identity: FileIdentity, ports: AttemptPorts
) -> Attempt: ...
```

`planned` carries the group and its estimate; `identity` comes from the planned
candidate, as `ArtefactGroup` holds none. `AttemptPorts` includes `record`,
called once with each attempt's disposition. A `preserved` record has a reason
and no members; a `failed` one may have no confirmed members after an uncertain
attempt.

## Tolerances (exception triggers)

Net lines per milestone against its own base, excluding this file. History:
2.1.2's first production figure doubled; 3.1.1's `EP-M1` came in under; test
limits around deletion have risen on every task.

| Milestone | Production: estimate, limit | Tests: estimate, limit | Documentation: limit |
| --------- | --------------------------- | ---------------------- | -------------------- |
| `EP-M1`   | 0, 10                       | 200, 320               | 80                   |
| `EP-M2`   | 230, 330                    | 420, 600               | 120                  |
| `EP-M3`   | 20, 60                      | 360, 520               | 40                   |
| `EP-M4`   | 0, 20                       | 220, 350               | 120                  |

*Table 5: Limits, in lines.*

2026-12-26: `EP-M2` part 2 has its own test limit of 420 lines, set by the
desk, because part 1's tests took 403 of the 600. Its real-Cargo witness
modules have a separate limit of 140 lines. The desk's 20% rule holds for both.

Stop and report when: a limit is reached; a witness disagrees with Table 3 or
4; 3.1.1's interfaces cannot express Table 2; an existing assertion must
change; any command path would need the new code; a gate fails three times.

## Risks

- Risk: a check is skipped or reordered and a group is removed that should not
  be. Severity: high. Likelihood: medium. Mitigation: one planted fault for
  each step of the order, each caught.
- Risk: 3.1.1 is still in progress and its interfaces move. Severity: medium.
  Likelihood: high. Mitigation: EP-M1 needs none of them.
- Risk: a program unseen by both inspections loses a file it opens later.
  Severity: medium. Likelihood: low. Mitigation: Q4, the age limit, and the
  users' guide in 3.2.
- Risk: between a member's check and its unlink, a writer that takes no lock
  replaces it. A3 states this; nothing here can close it.
- Risk: the per-group inspection leaves batches mostly inspecting. Severity:
  low for safety. Mitigation: measured, and left to 4.2.2.

## Progress

- [x] 2026-12-30. EP-M1R planning at dbfb79dc and 01e58897 led to the
  teardown repair at 3aad561f and the hosted receipt at 7931debe. The local
  seven gates passed with 3,054 tests, 722 optional skips and six snapshots.
  See the pinned native section below for the 25 running-program cases,
  workflow IDs and inspection limits. That evidence supersedes earlier pending
  statements for those commits only.

- [x] 2026-12-28 01:31 UTC. Applied the first layer from `919339a3` to
  `001a186e` on `marathon-3-1-2-running`. The original four branches remain
  intact. All 25 cases in `make cargo-witness` with
  `CARGO_WITNESS_SELECT=test_cargo_witness_running` passed across the five
  certified versions. This layer adds no call from the cleanup command.

- [x] (2026-12-26) Reconnaissance, inspection timing, running-program probe,
  and this draft.
- [x] (2026-12-26) Approved, with Q1 to Q6 and seven corrections.
- [x] (2026-12-26) `EP-M1` witness what a running program and a waiting build
  meet: 25 cases over the five certified rows, 93 s. Seven wrong records, each
  seeded in a copy of the matrix on 1.100.1, each failed its witness on an
  assertion. No production code; about 165 lines of tests.
- [x] (2026-12-26) `EP-M2`, part 1: `runs_within`, ADR 001 A6, and the
  unreachability test. Thirteen faults seeded in a copy each failed a test;
  one, counting a relative first argument, survived until its cases ran from
  inside the profile. 105 lines of production code and 403 of tests, against
  `EP-M2`'s 420 and 600 for both parts. Reading `argv[0]` of every refused link
  later made them 102 and about 440; the host's table then gave no unexpected
  error (296 links read, 84 refused) and an empty directory answered no 20
  times.
- [x] (2026-12-27) Replayed onto `b1ac266` (old boundary `21a7e64`, old head
  `69d35a2`). 3.1.1's amendment takes A5, so this task's is A6.
- [ ] `EP-M2`, part 2: the group attempt and its preservation cases, when
  3.1.1's interfaces exist in code. With it: `INV-unlocked`, witnessed with
  real Cargo on every certified row for each way of Table 1; `INV-atime`; and
  the rows that name 3.1.2 in 3.1.1's list of where each of planning's reasons
  to refuse is asked again. The witnesses assert the attempt's answer,
  `active-build`, and not which step gave it, so that a mended detector changes
  nothing.
- [ ] `EP-M3` injected failures, later sweeps, and survival properties.
- [ ] `EP-M4` real-Cargo stages, documents, roadmap.

## Surprises & discoveries

- (2026-12-26) The age margin that protects a running program is the limit
  less one day, not the limit, because `relatime` may leave an access time up
  to a day old.
- (2026-12-26) Under `cargo run` the running binary is the profile-root copy,
  which no group holds; it survived, and could start itself again.
- (2026-12-26) All five certified rows gave the results first probed on 1.99.1
  and 1.100.1, so the matrix records them once, under `every_row`.

- (2026-12-26) The build detector, as released, reads `--manifest-path` only
  when its value is a separate absolute argument. Cargo started elsewhere with
  `--manifest-path=…` or a relative one, and held in `build.rs`, is reported
  free (Table 1). With its locks in place the lock probe still keeps the
  target. Not changed here; reported to the desk.

## Decision log

All dated 2026-12-26. Put by the journeyman, answered by the desk.

- **Q1.** A fresh inspection for every group, as design §11.6. `EP-M2` reports
  the rate; 4.2.2 may propose a change with measurements. At about 0.05 s an
  inspection a 5 s batch removes about 100 groups, not 512.
- **Q2.** A group's own mismatch preserves that group alone. A guard that is
  `busy`, `unsupported`, or `unknown`, anything about the target or a build,
  and anything the remover finds stop the profile. No new reason. The
  journeyman adds, under the same rule: a mount below the profile, and held
  locks that changed, stop it too.
- **Q3.** Checks and listing over `BATCH_MAX_HOLD_SECONDS` with nothing
  unlinked preserve with `batch-hold-time`, and stop the profile.
- **Q4.** A profile with a running executable under it is preserved
  (`active-build`), with ADR 001 amendment A6 (A5 until the replay of
  2026-12-27), and `runs_within` written for any directory.
- **Q5.** A later sweep may remove the rest of a part-removed group whose
  fingerprint is whole.
- **Q6.** Steps 1 to 4 run before the guard.

## Outcomes & retrospective

`EP-M1` and the first part of `EP-M2`: the witnesses hold what a running
program and a waiting build meet, and `runs_within` answers for any directory.
Nothing calls it yet.

## Conformance basis

Design §§11.4 to 11.6; ADR 001 with A1 to A5, and A6 added here; ADR 002;
roadmap 3.1.2; the contracts of 1.1.2 (`GroupDisposition`,
`PreservationReason`); 3.1.1's plan, D13 (the split) and its note that 3.1.2
must test that a waiting `cargo` is seen.

| Requirement                                           | Milestone |
| ----------------------------------------------------- | --------- |
| Fresh inspection, evidence, confinement, identity     | M2        |
| Changed members or paths fail closed before mutation  | M2        |
| A group used since planning is kept                   | M2        |
| Partial failure keeps remaining fingerprint evidence  | M3        |
| Targets, containers, locks, unknown, external survive | M3        |
| A waiting `cargo` preserves the rest                  | M1, M2    |
| Each half-removed state recovers                      | M4        |
| No command reaches it                                 | M2        |

## Context and orientation

- `rust_cleanup/artefact_contracts.py`: `ArtefactGroup`, `GroupDisposition`,
  `BATCH_MAX_HOLD_SECONDS`, `is_artefact_eligible`.
- `rust_cleanup/deletion_checks.py`: the ordered checks of a whole-target
  deletion, whose ports this task reuses.
- `rust_cleanup/active_build.py`: `ProcActiveBuildDetector.snapshot().detect`.
- `rust_cleanup/artefact_inventory.py`: `Invocation`.
- `tests/artefact_trees.py`, `tests/cargo_removal_support.py`,
  `tests/cargo_witness_holding.py`: generated trees and real-Cargo support.

## Plan of work

Each milestone is test first: the test is written, seen to fail for its reason,
then made to pass. Faults are planted in a copy of the package and must be
caught three times in three, after the unfaulted copy passes.

### `EP-M1` Witness what a running program and a waiting build meet

No production code. `tests/test_cargo_witness_running.py` commits the probe as
witnesses on every certified row, with Table 4's results written by hand and
recorded in `docs/design/cargo-lock-matrix.json`; and shows that the production
detector reports a target active while a `cargo build` waits for a held profile
lock. End state: the facts the design rests on are held by tests. Recovery:
revert.

### `EP-M2` The group attempt

`group_attempt.py`, `running_programs.py`, and ADR 001 A6. Tests in
`tests/test_group_attempt.py` over built trees, one for each row of Table 2,
and the unreachability test: the import graph, read from the source of every
module reachable from each entry of `[project.scripts]` (every `import`
statement, those inside functions included, and every string that names one),
holds none of the new modules, nor 3.1.1's. Its control plants an import in a
copy and the check finds it. It reports the rate of attempts. Remaining:
failures part way and the properties.

### `EP-M3` Failures, later sweeps, and survival

`tests/test_group_attempt_failures.py`: `OSError` at the n-th unlink and
`rmdir`, for every n, both layouts; the record, the files left, and Table 3's
next inventory, all by hand. `tests/test_group_survival_properties.py`: drawn
targets, groups, links, and changes between plan and attempt.

### `EP-M4` Real Cargo, documents, roadmap

`tests/test_cargo_witness_attempt.py`: for every eligible unit and every n, the
production attempt stopped at n, then an ordinary build succeeds and restores
what a later build needs. Run with `CARGO_WITNESS_SELECT`, never the whole
witness suite locally. Design §11.6, developers' guide, and the roadmap
checkbox.

Time: on this host under a load of 66 the existing removal witness takes 409 s
for one row, 225 s of it the three prefix tests, which stop at every n. The new
module does the like once more, so at most about 4 minutes a row here. CI's
whole witness job takes under 2 minutes a row, within its 30. Every n is kept.

## Concrete steps

From the worktree root, one at a time through the shared gate queue, with
`PYTEST_XDIST_WORKERS=4`: `fmt`, `check-fmt`, `lint`, `typecheck`,
`markdownlint`, `nixie`, `audit`, `test`; and
`make cargo-witness CARGO_WITNESS_SELECT=…` for the new witness modules. Logs
go to `evidence/roadmap-3-1-2` in the scratch directory.

## Validation and acceptance

Accepted when each scenario below passes as a test, each planted fault of Table
5 is caught, and all gates exit 0.

- Given a planned group that a build then read, when it is attempted, then it
  is `preserved` as `revalidation-changed` and no file has moved.
- Given a removal whose third unlink fails, when it ends, then it is `failed`,
  lists two members, and the fingerprint files are all there.
- Given a `cargo build` waiting for the guard, when the next group is
  attempted, then it is `preserved` as `active-build` and the profile stops.
- Given a fixture with an old group, when `rust-cleanup` runs, dry or real,
  then the group is still there.

## Verification plan

Expected values are written by hand from a tree the test builds, never taken
from the code under test. Every claim that something survives has a planted
fault that removes it, and every claim that something is refused has a control
in the same test where it is allowed.

| Invariant       | Claim                                                                                                                                                                                          | Planted fault                                                 |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `INV-closed`    | Any change of identity, scope, evidence, mount, member, or path before the first unlink leaves every file.                                                                                     | Skip each step 1 to 4, 6 to 9, in turn.                       |
| `INV-used`      | A moved last use keeps the group, though still old enough.                                                                                                                                     | Compare the digest only.                                      |
| `INV-last`      | While any output of the group remains, every fingerprint file remains.                                                                                                                         | Remove in plain path order; continue after an error.          |
| `INV-honest`    | Confirmed members form a completed prefix. An interrupted uncertain tail is discarded and FAILED means may have changed, even with zero confirmed members.                                     | Count the failed member; report `completed`.                  |
| `INV-target`    | The target and its `CACHEDIR.TAG` survive.                                                                                                                                                     | Remove empty parents up to the target.                        |
| `INV-shared`    | The profile and `deps`, `build`, `.fingerprint`, and per-unit package directories survive, even when empty.                                                                                    | Remove a directory that emptied.                              |
| `INV-locks`     | Lock files survive with their inodes.                                                                                                                                                          | Add a lock name to the listing.                               |
| `INV-unknown`   | A file the plan and listing do not name survives, inside a unit's directory too.                                                                                                               | Remove the unit's directory recursively.                      |
| `INV-external`  | Unlisted objects survive the tested link/substitution schedules. A3 still permits following the group's original held directory if an uncooperating actor moves it outside the target.         | Unlink by path; follow a link when listing.                   |
| `INV-others`    | Other groups, recent ones and same-named ones included, survive.                                                                                                                               | Take roots by name prefix instead of by hash.                 |
| `INV-running`   | A profile with a running executable is kept, after an unlink too; the same program run from outside, or from `debug-old` beside `debug`, keeps nothing.                                        | Do not look; look before the guard; compare by string prefix. |
| `INV-unlocked`  | The listed visible Cargo/program schedules give `active-build` under the guard; late launches, hidden processes and the documented between-jobs gap remain outside this observation guarantee. | Look before the guard; skip step 6; skip step 7.              |
| `INV-atime`     | A mount that records no access times when the attempt asks preserves, whatever planning was told.                                                                                              | Use the invocation's classifier.                              |
| `INV-nowait`    | A held lock preserves at once.                                                                                                                                                                 | Take the lock without `LOCK_NB`.                              |
| `INV-unreached` | No console entry point reaches the new modules, or 3.1.1's.                                                                                                                                    | Import `group_attempt` inside a function of the sweep.        |

*Table 6: Invariants and the faults that must be caught.*

Skipping a step must be caught by a test that reaches only that step: each case
disturbs one thing and leaves the rest sound, and asserts the reason, so that
another check cannot mask the fault. `INV-external` and `INV-others` are
properties over drawn trees; each change class is counted, and a class never
drawn fails the test. Faults in 3.1.1's remover are planted in a copy, without
editing its files.

Assumed, not verified here: `flock`, `openat`, inode identity, `relatime` as
`mount(8)` describes it, and the certified lock matrix. No formal method: the
schedules of a remover without locks against it cannot be excluded, and A3
states the guarantee.

## Idempotence and recovery

Every step is an edit and a test run. Each milestone is a commit; revert it to
undo it. All removal in tests is below temporary directories or `build/`. The
replay is recorded with its old head and the boundary `20d3b76` before it
starts.

## Revision note

2026-12-27: replayed onto `b1ac266`; the amendment on running programs is
renumbered A6, and the outcomes of the first layer are stated.

2026-12-26: approval recorded: Table 2's stops, the list of removed members,
step 7's rules and cost, the remains left for good, the unreachability test,
`EP-M4`'s time, and the move onto `33fca88`.

2026-12-26: first draft. The same day, 3.1.1's interface was agreed in writing
with its owner: `remove_group` fills a list given by the caller, so the attempt
records partial work when an exception passes through; the under-guard identity
step is gone, the digest covering it. 3.1.1 is now at `33fca88`; the replay
takes its final head.

Revision note, 28 December 2026. The first layer now targets the published
third guard layer. The next layer must carry the group attempt onto this base
and recheck both the refusal and interruption paths.

### Adopt the currently qualified guard/removal predecessor

The current PR121 head is 4b50457d964533efc51fd50fd9fdce1088d2ca4d, based on
ad6eda45b24f4dbc266e0c6666dba9d1b0b3dec8. Whole-master assessment 8193014553
supports its EP-M1–M4 implementation with no remaining confirmed in-scope
production defect or verification failure. Its independent unlink
parent/sentinel oracle resolves the earlier confinement evidence gap. All five
exact hosted workflows pass, including native 52566684810; local seven gates
pass 2,989 tests, 697 optional skips and six snapshots, with CodeScene clear.
Native legacy rows pass 121 each; modern 1.100.1 passes 133 with two documented
skips; 1.94.1 supplies a negative; stable drift was skipped. These are guard
primitive witnesses, not installed combined-cleaner or concurrent acceptance.
Formal review and saved pre-merge reconciliation remain separately open.

This stopped source layer at 3cde759baffe80ea402d84d2218546af6d001adf
implements EP-M1 and only the running-program part of EP-M2. Preserve that
actual scope and original branches. The master plan's remaining attempt,
failure-history and rebuild milestones are delivered by its existing upper
layers; they are not complete merely because the process probe exists here.
Keep the accepted A6 limitations: a process observation is no acquired lease,
can miss later launches and invisible programs, and cannot replace the wider
reclaim-unit protection or fresh participating-writer checks. No cleanup
command may gain a call to this probe in this adoption.

After a focused dependency/design challenge, forward-merge that exact PR121
head once into the isolated marathon-123-integrated worktree. Preserve newer
mount policy, original-process ownership, atime-preserving fingerprint-child
listing and removal-oracle fixes. Reconcile both documentation/configuration
histories rather than overwriting either. Run the seven gates with serialized
two-worker pytest, the current exact-head pinned native witnesses and
CodeScene. Retain the real running-program positive/negative witness and its
existing controls; mocked process readers do not replace Cargo evidence. Record
the merged source and precise executed rows before assessment or readiness. No
whole 3.1.2 completion is claimed at this partial layer.

Own pre-integration allowance is this ExecPlan and 80 net non-plan prose lines,
zero new executable/configuration lines. Incoming predecessor changes are
separately identified. Any actual integration defect requires a bounded repair
checkpoint before implementation. The original per-milestone source budgets and
no-command-call/no-new-dependency constraints remain unchanged. Do not
continually restack every upper branch while this layer is being qualified.

Revision 2026-12-29: adopt the source-qualified guard stack into the next
process-witness layer without transferring its historical native/whole-plan
claims or marking unfinished milestones complete.

### Reconcile adoption findings before integration

Assessment 8193284354 identifies one waiting-witness resource defect and three
contract/qualification corrections. Add EP-M1R as a bounded witness-lifetime
repair plateau; preserve all original milestone budgets as historical subjects
rather than silently expanding them. Its comparison base is be24dd98. Allow 240
net executable test/support lines across the existing waiting witness and at
most two new focused modules, zero production/configuration changes and 80
non-plan prose lines. ExecPlans are excluded. The original limits rose around
deletion tests and EP-M2 was already split; this separate repair owns the
previously missing failure/timeout verification, not a new product feature.

Repair the waiting case's lifetime from immediately after process creation
through both observation and communicate. Remove the leader-only kill in
_while_waiting and use the existing support._stop interface in a guaranteed
finally. Its currently qualified implementation is cargo_witness_process.stop
at predecessor 4b50457d, which preserves original errors, bounds every recovery
stage, refuses reaped/reused group authority and uses an original pidfd for
recovery. Do not duplicate that lifecycle logic or signal a stored late PGID.

Write the caller correction against that existing interface first; then
forward-merge the qualified predecessor before running any fault/native
witness. Do not execute a compiler while the known leaky composition remains.
Use the predecessor's bounded_worker and harmless group-case driver for actual
Python process/pipe-holder failure and timeout witnesses. Keep its exclusive
waiter, default SIGCHLD, subreaper and original-handle fallback obligations.
Observe leader reaping and descendant SIGKILL before independent fallback; a
kernel-alarm SIGALRM is not cleanup evidence. Trap lost group authority and
cleanup failures separately, preserving the original exception. Plant omitted
teardown and leader-only cleanup faults; the intended controls must fail and
all owned children must still be retired by the independent fixture.

Require RUST_CLEANUP_CARGO_WITNESS=required on the final native candidate, not
the permissive default 1. Record the four removal/retention cases plus the
waiting-build case for every certified version, with other skips separately.
Rerun the console-entry-point unreachability test and its existing controls.
Fake process ports, real harmless processes and real Cargo remain separate
evidence boundaries. All project gates precede the milestone push.

The plan now states the primitive's actual error mapping and bounds
INV-unlocked/INV-external by the documented visibility and A3 limits. The later
interrupt-accounting assumption is independently falsified using the exact
upper-layer anchored.py at 464b1a86 in a private synthetic tree: entry_gone
returns True after the parent is moved, while the original output remains.
Receipt: guard-review-dec29/pr123-interrupt-accounting-counterexample/
receipt.json. No Cargo or real build tree was used. The upper group-attempt
layer must get a bounded repair before qualification: retain confirmed prefix,
discard uncertain tail and use failed/may-have-changed semantics under the
existing record format. This avoids a new parent-handle API and does not claim
unknown work as completed; pressure must reread after possible partial work.
Retaining original parent handles in a new caller protocol is an alternative
with wider interface/ownership cost and is not adopted here. Do not alter that
upper implementation within this process-only layer.

Revision 2026-12-29: record the reviewed witness-lifetime repair, mandatory
native rows, corrected invariant bounds and independently evidenced future
accounting obligation before implementation. No new deletion policy is made.

### Adopt final acceptance corrections from 8194559336

The accounting invariant is a confirmed prefix rather than exact knowledge of
every removed path after an interrupt. The later PR126 layer must exercise
interrupts before append, between append and unlink, after unlink and after a
confirmed prefix. FAILED with no confirmed members is potentially changed for
pressure rereads. Current affected-retained-target counts do not include that
case; they must not be described as exact changed-target counts. Resolve that
downstream distinction in the bounded accounting layer without altering this
process-only layer's production code. No new issue is needed: the existing
PR126 acceptance obligation owns it.

Both the real harmless observation-failure and communication-timeout controls
must invoke the revised waiting-case caller itself. Their omitted-finally and
leader-only teardown faults replace only that caller's cleanup interface. The
normal communication occurs after releasing held locks. Observe the original
leader reaped and original descendant killed by SIGKILL before the driver's
independent fallback. Testing stop directly does not satisfy this obligation.

The driver owns its descendants through original pidfds and finite kernel
alarms. bounded_worker owns only its direct worker. A worker crash or deadline
that prevents its retirement receipt is a failed witness, never evidence of
nested retirement. Do not continue native qualification on missing teardown
evidence; retain the exact original process evidence for recovery. Alarm exit
is a protective failure bound, not successful cleanup. The successful-path
claim is confined to schedules where the driver returns its observed receipt;
there is no claim to contain arbitrary detached descendants.

The opening confinement summary now carries A3's moved-held-directory limit; A6
process visibility remains an observation rather than a lease. These five
concrete review corrections are adopted before implementation.

### Waiting-case repair execution evidence

The caller correction was written first, then exact qualified predecessor
4b50457d was forward-merged cleanly before any process faults ran. Only the
waiting caller changed; its observation function no longer kills a leader.
Normal communication follows lock release and guaranteed existing-helper
teardown covers observation errors, timeouts and lock-release failures.

The focused suite passes 19 cases, including existing console-unreachability
checks and their planted controls. Two harmless real-process histories each
observe original leader reaping, closed pipes and descendant SIGKILL before
independent fallback; both original descendants are then reaped. The initial
instantaneous waitid observation raced exit reporting, so the oracle now waits
for at most one second without reaping before evaluating the original status.
Alarm exit cannot satisfy that oracle.

Three actual caller defects were exercised and exact bytes restored: the
original caller fails six focused cases; omitted teardown and leader-only
teardown each fail both real observation/timeout cases. Each history passes
before the defect and after restoration. Receipt
pr123-waiting-final2-controls.json binds final helper/test/caller hashes in
leased marathon-qualified-dec29. The two new test/support modules plus caller
total 237 net Python lines against be24dd98, within the separately reviewed240
allowance. This is no product, configuration or primitive-interface change. All
seven gates and mandatory exact-head native25 running cases are still pending;
no Cargo ran locally.

The third lint failure reached the original stop/report threshold. Work paused
for inspection: the successive findings were assertion diagnostics, mock
attribute spelling for the dead-code tool, and repeated test scaffolding. No
product defect or required protection was waived. Continue under the same
reviewed allowance by sharing the single fixed waiting-case invocation and
checking the driver-owned merged pipe directly. Do not add a duplication
exception or configuration change. Repeat final-hash fault controls after this
small consolidation and keep the earlier failed gate receipts.

The final scaffolding consolidation uses a finite five-exit caller test:
normal, observation failure, communication timeout, lost authority and refused
group stop. A single fixed invocation and a private exception-identity
assertion serve only these normative cases. The normal case still proves
communication follows lock release; both real descendant cases remain separate.
The focused suite passes19, typecheck and duplication now pass without
configuration or exception changes. Repeat actual faults on these exact bytes,
then rerun the full gates. Earlier failed scaffolding attempts remain evidence,
not passes.

The final integrated local milestone passes all seven gates: 3,054 tests, 722
optional skips and six snapshots. Final-byte controls repeat the original
caller six failures and both omitted/leader-only faults two failures each, with
successful before/restored runs and matching caller/helper/test hashes. Final
fault receipt: pr123-waiting-final2-controls.json. The entire gate history
remains retained; no intermediate failed run is called green. At this local
checkpoint, hosted native cases and source assessment were pending. The
subsequent qualification below records their results; formal review and
whole-programme completion remain open. No Cargo ran locally and no
installed/default/pressure completion is claimed.

### Pinned native and scoped source qualification at 3aad561f

Exact source3aad561f6485ccfcbaa6655cededabea704824e2 passes all four hosted
workflows: CI52583787990, Act52583788095, mount52583788256 and
native52583788398. Required mode executes all25 running-module cases, five each
on1.96.0/1.97.1/ 1.98.1/1.99.1/1.100.1. Legacy rows pass126 each; modern
passes138 with two documented skips. The1.94.1 negative passes; stable drift
was skipped. The retained503955-byte native log has SHA-256
dab42acb507702647bac68b659cd8b7ada68112ad8e61cc6b879b6cf943e0f30.

Scoped source response8195777610 binds base4b, head3aad and planblob
8e0fb13faf74fd5166001376f6fd62b52d479b79. It finds no confirmed production/test
defect, API incompatibility or native-witness non-vacuity failure in EP-M1,
running-program EP-M2 part1 and EP-M1R. The synthetic checkout tree was
verified equal to that head. The reviewer did not rerun tests or inspect full
private fault/gate/CodeScene logs; those remain lead-reported. Static
unreachability is not proof against arbitrary dynamic imports. The requested
pending-status correction is recorded by this documentation checkpoint; no
executable byte changes or new native execution is represented by it.

This is not whole-plan clearance, formal approval or readiness. PR123 remains
draft while the parent programme is unfinished. A saved Unit Architecture
pre-merge blocker has unavailable details/freshness and must be refreshed or
reconciled before merging; do not waive it from the scoped verdict. The next
layer owns conservative interruption accounting and its full own acceptance.

### EP-M2 part 1. Component spelling property

Review 8135719335 requests generated coverage and an explicit failure contract.
Response 8215302524 found no need for a third verdict. The initial property
checkpoint retained the Boolean query. The later explicit A6 contract below
supersedes that result type. No change to runtime, process access or Cargo
fixtures. Charge the property to EP-M2 part 1 and keep the existing test module
below 400 lines.

- [x] Generate private table entries, a symlinked directory alias, a sibling
  with a shared prefix, doubled separators, parent components and a deleted
  suffix. Compare link text by whole components against the resolved directory.
  For refused links compare both absolute argument spellings with both
  directory spellings. Derive expected locations from fixture geometry.
  Relative arguments alone give no location. Retain the named regressions.
- [x] Update the inventory. Run the focused suite and inventory test. In
  leased copies substitute a text prefix and omit argument resolution. Each
  must fail between passes. Repeat CodeScene, seven gates and hosted checks.
  Keep the prior receipt if the cases disagree with the accepted contract.
  Never interpret a process observation as an acquired guard.

### EP-M2 part 1. Make uncertainty explicit before PR126

Reviews 8218353737 and 8218869759 distinguish the saved Unit Architecture check
from the accepted A6 policy. Keep the veto unchanged. The current Boolean
collapses a match and an unexpected failure. Give this internal query a named
result and keep the projection at the attempt port in PR126. No other
production caller exists. Do not widen observation or change the accepted
exceptions, lease, guard, telemetry, pressure or removal policy.

The proof is by the first decisive observation. Before each process every
earlier comparison was a permitted non-match. The first match ends the scan. An
unexpected error ends it with uncertainty. Either ends in preservation,
including when reversing the observations would change the diagnostic. Only
exhaustion permits the next independent check. A negative answer cannot certify
writer absence. The process table can change during inspection.

- [x] In PR123 return MATCH, NO_MATCH or UNKNOWN. Keep short-circuiting over
  Boolean comparisons. Catch unexpected operating system errors at the query
  boundary. Retain local exit and refusal cases. Check exact answers for
  missing roots, read failures, refused arguments and departed processes.
  Direct two synthetic reads in each order and verify no fixture was modified.
- [x] Add fixed alias and second-process controls to the generated property.
  Keep its change within 60 test lines. In separate copies omit directory
  resolution, omit argument resolution and substitute a string prefix. Require
  the fixed cases to reject each fault. Replace UNKNOWN with NO_MATCH and
  require failed reads to detect it. Restore every original before continuing.
- [ ] Document the result in A6 and the developers' guide. Limit the API
  change to 180 changed Python lines and 60 prose lines outside this plan. Run
  the focused cases, inventory, CodeScene and seven gates. Refresh the saved
  check. No independent release of this query.
- [ ] PR126 must project the result explicitly. Test all three outcomes
  through the default adapter and the attempt, including reachability of
  revalidation and removal. Budget 50 Python lines there. Keep heads separate
  until both gates pass. Restore the earlier pair if veto behaviour differs.

The Boolean implementation failed all three ordered cases after introducing the
enum. The corrected query passed all 67 focused cases. Mapping a failed read to
NO_MATCH, ignoring directory resolution, comparing a text prefix and omitting
argument resolution each failed a directed case between passes. PR126 has the
corresponding adapter plan at 39da20a2.

### EP-M2 part 1. Keep failed argument resolution distinct from absence

Review 8219506397 found that the default realpath mode can discard read errors.
At d911a692 the seven gates passed with 3,087 tests, 693 skips and six
snapshots. That receipt precedes this correction. Preserve the A6 literal match
even when resolution would fail. If neither literal matches, only a missing
path is ordinary negative evidence. Other resolution errors veto removal. Use
the existing query boundary and
[Python 3.14 realpath](https://docs.python.org/3.14/library/os.path.html#os.path.realpath)
with `ALLOW_MISSING`. Keep departed and doubly refused processes unchanged.

- [x] Build a private directory loop and a missing component. Require UNKNOWN
  for a loop outside the directory, MATCH for an already matching argument, and
  NO_MATCH for the unrelated missing name. Establish the failure before repair.
  Exercise a refused link and the real argument file. Check that directory
  modification times, target contents and table entries do not change. Access
  times are outside this fixture assertion.
- [ ] Remove the stricter comparison and the early literal answer separately
  between passing controls. Repeat the focused and ordered gates. Reconcile the
  saved check and carry the repair into PR126 before any merge. Keep the
  previous pair if the A6 refusal rules change. Limit this follow-up to 65
  changed Python lines. No lease or lock authority follows.

The real loop outside the selected directory previously yielded NO_MATCH
instead of UNKNOWN. The other five ordered and filesystem controls passed.
After repair all 70 focused checks passed. Reinstating default realpath mode
failed only the outside loop. Dropping the literal comparison failed only the
inside loop. Both restorations passed all three filesystem controls, including
the unrelated missing path. The reader left the four directory modification
times, paths, program and command bytes unchanged. The two Python files changed
by 45 lines including the controls.

### EP-M2 part 1. Keep reader failures at the observation boundary

At cb57b19f all seven gates passed with 3,090 passes, 693 skips and six
snapshots. Review 8220170460 confirmed the loop repair. The PR126 rehearsal
with this head passed 245 focused cases. The four omissions each failed one
directed check between passes. Review and published adoption remain open.

The reader's strict resolver requires an existing name. The cached argument
resolver allows partial answers on errors. Neither supplies the missing-only
contract. Extend ProcReader with a dedicated program lookup and process
directory close for this query. Keep the strict directory lookup, table
enumeration, lock checks and unrelated readers unchanged. A close failure is
not evidence of departure. The descriptor must be released once even when
reading fails. Unexpected non-OS errors still propagate.

- [ ] Exercise an unrelated absolute argument with a refused resolver and a
  programming error. Require UNKNOWN and propagation respectively. On a real
  descriptor report a departure or permission error after closing. Neither may
  permit removal. Check closure on success, refused link and failure. Establish
  the previous result before repair. Retain the real loop controls.
- [ ] Place closure outside the link exceptions. Retain literal matches and
  ALLOW_MISSING. Limit the change to 90 Python lines. Challenge the resolver
  and close handling independently in private copies between passes. Recheck
  process and inventory suites, CodeScene, seven gates and review. Rejoin PR126
  only after this repair settles. Restore the prior pair if a literal match or
  uncertainty stops vetoing the attempt.

### EP-M3. Preserve a primary reader failure during close

At 42c87bf2 the EP-M2 follow-up passed 200 focused tests and all seven gates
with 3,094 passes, 693 skips and six snapshots. Both injected bypasses failed
their two controls between passes. Review 8221440194 identified an untested
combination. An OS error from closing the process directory can hide an earlier
programming error or cancellation and turn it into UNKNOWN.

- [ ] Use the existing reader and real directory close. Inject a programming
  error or interruption on read, followed by a close error. Assert primary
  identity, one close and one bounded secondary note. Contrast a successful
  close and a close interruption during an OS read failure. Require the
  deficient implementation to fail before repair.
- [ ] Reuse the independent preserve_primary helper from the PR131 reporting
  prerequisite, in errors.py. Keep its bytes identical. Carry the same import
  into PR126 on the next join and drop the later local definition. Only a
  propagating non-OS failure takes priority over the close. Do not hide a close
  interruption behind an OS error that would become UNKNOWN. Do not consult an
  ambient exception from the caller. Retain the permission fallback and the
  disappearance rules.
- [ ] Limit the change to 90 Python lines. Repeat the reader, observation
  and entry-point tests, bypass protection in a private export and repeat
  CodeScene, seven gates and review. If either cancellation is lost, retain the
  stopped integration and revise before adoption.
