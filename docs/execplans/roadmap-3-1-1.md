# 3.1.1 Hold a profile's locks while groups are removed from it

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: IN PROGRESS (2026-12-29; exact integrated requalification). Historical
`EP-M4` acceptance was at `d54ac01`, with follow-up `21a7e64` and the review
fixes of 2026-12-27. The plan was approved at `894fc5d`, with conditions; Q1 to
Q3 are answered in the Decision log. Preserve those historical subjects while
qualifying the current predecessor and remover together.

Branch: `roadmap-3-1-1`, a layer of a stack. It was cut from `126efc9`, the
head of `roadmap-2-1-2-m4-r2`, which holds the inventory, configuration, and
groups this task consumes. It has since been replayed onto the finished roadmap
1.2.3, whose head is now the exclusive boundary of this layer; commit hashes in
the dated entries below name the earlier history. The published stack stands on
`b4fd483`. `126efc9`, `33fca88`, `692493b`, and `062ebfa` are earlier bases and
heads, kept as history.

Roadmap item: `3.1.1` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` removes whole Cargo build directories ("targets"). A later
release will also remove old *groups* (the files of one compiled item) from a
target that is kept. A target holds *profiles* such as `target/debug`, and
Cargo coordinates writers to a profile with *lock files* in it, locked with the
kernel's `flock`.

This task builds what a removal needs before it may touch one file: a *profile
guard* that takes those locks without waiting, a way to look at a group again
under the guard and confirm that it is the group that was planned, and a
remover that unlinks only what that second look listed. **No command calls any
of it in this task.** Nothing a user runs changes; roadmap 3.1.2 composes these
parts with the sweep's other checks, and 3.2.1 is the first to remove a group
from a real target.

After it, a test can show: with a `cargo build` running, the guard answers
`busy` and nothing changes; with the guard held, `cargo build` waits; a group
that changed since planning is kept; and a removal stops at the first thing
that is not as recorded.

## Decisions taken by the design, and those taken here

Taken already (design §§11.4, 11.6, 12; ADR 001 with A1 to A3; this plan does
not reopen them):

- the certified lock set: `.cargo-lock` and `.cargo-build-lock` required,
  `.cargo-artifact-lock` conditional; a missing required lock or an unlisted
  Cargo lock name gives `unsupported`;
- only existing regular files are opened, without following links, none is
  created or removed, and locks are never waited for;
- the build-tree lease is outside the profile guard, one batch a unit (at most
  512 groups and 5 seconds), and one guard a group attempt;
- under the guard: fresh process inspection, the group listed again, an equal
  digest, an unmoved last use that still passes the age limit, then each member
  checked before its unlink;
- the removal order, link groups, eligible kinds, and the meaning of a failed
  check (A3).

Taken here (D1 to D10 in the Decision log): the lock order, how each failure
maps to a guard result, the open mode, the filesystems accepted (Q2), how a
group is listed again, a mount check on the profile, a reason on failed
records, the module boundaries, and the split with 3.1.2 (Q3).

## Questions put to the desk (answered; see D11 to D13)

- **Q1. A profile whose builds moved to a separate build directory.** The
  roadmap entry and design §11.6 require that it be preserved by a signal other
  than lock names. The only signal witnessed is that an uplifted output (the
  copy Cargo places at the profile's root) no longer shares an inode with a
  unit file. It says nothing for a profile with no uplifted output, which the
  design then requires preserving too: every profile built only by `check`,
  `clippy`, or `test` would never be pruned, which is much of what agents
  build. No hazard guarded by that requirement was found. After the move, Cargo
  writes no unit under `target/<profile>`; it uplifts there under
  `.cargo-lock`, which the guard holds, and uplifted names are unhashed, so no
  group contains one. A move back takes the locks the guard holds.
  **Recommendation:** amend ADR 001, design §11.6, and the roadmap entry to
  drop the requirement (such a profile holds only abandoned units), with
  witnesses in `EP-M1` that no command writes a unit there after the move and
  that the next build succeeds with old units removed. If retained, `EP-M3`
  adds the inode signal and preserves what it cannot settle (about 70
  production and 120 test lines more).
- **Q2. Which filesystems may be pruned.** The design does not say what the
  guard does where `flock` does not exclude. Cargo takes **no lock at all** on
  NFS (its `util::flock`, as `rust_cleanup/cargo_locks.py` records; not
  witnessed here) while the guard's `flock` there can succeed, so the guard
  would report `acquired` beside a running build. Other hosts sharing CIFS, 9p,
  virtiofs, or FUSE mounts are also invisible to it. **Recommendation:** an
  allow-list, `ext2`, `ext3`, `ext4`, `xfs`, `btrfs`, `f2fs`, `bcachefs`, `zfs`,
  `tmpfs`, and `overlay`; anything else is `unsupported` with a new reason,
  `guard-filesystem-unsupported`. A user on another filesystem loses partial
  cleanup, never safety. A deny-list would fail open on the next network
  filesystem.
- **Q3. The split with 3.1.2.** The 3.1.1 entry requires A3's member checks and
  removal order; 3.1.2 is titled "group revalidation and confined member
  removal". **Recommendation:** 3.1.1 delivers the guard, the second listing,
  and the remover, unreachable from any command; 3.1.2 composes them with
  process inspection, scope and evidence checks, dispositions, injected
  failures, and properties over the composition. No roadmap text changes.

## What Cargo holds, and what follows

The committed witnesses (`tests/test_cargo_witness*.py`,
`docs/design/cargo-lock-matrix.json`) show that, on every certified row, the
writer commands wait while the required locks are held, and that either
required lock alone blocks them. They do **not** show which mode Cargo takes,
or how long it holds it. Probes run for this plan on 2026-12-26 (scripts and
logs in the scratch sidecar, `evidence/roadmap-3-1-1/`) found the following on
1.96.0, 1.97.1, 1.98.1, 1.99.1, and 1.100.1. `EP-M1` makes each a committed
witness before any code relies on it.

| Moment                                | `.cargo-build-lock` | `.cargo-lock` | `.cargo-artifact-lock` |
| ------------------------------------- | ------------------- | ------------- | ---------------------- |
| compiling in `build`, `test`, `run`   | exclusive           | shared        | exclusive              |
| the same, and `rustdoc`, in `doc`     | exclusive           | shared        | exclusive              |
| the same in `check`, in a new profile | exclusive           | shared        | absent                 |
| `rustdoc` compiles doc tests (`test`) | free                | free          | free                   |
| test binary and doc test run          | free                | free          | free                   |
| the binary of `cargo run` runs        | free                | free          | free                   |

*Table 1: Lock state seen by another open file description, witnessed on every
certified row by `tests/test_cargo_witness_holding.py`.*

A second probe (1.96.0, 1.99.1, 1.100.1; `build` and `check`) held only the
host profile's locks, `target/debug`, and ran the command with `--target`: each
time Cargo waited and the host profile did not change. The committed witnesses
hold only the triple's profile, so this is new evidence for pruning
`target/debug` beside `--target` builds.

Three consequences.

1. The guard must take `LOCK_EX`. A shared lock would coexist with Cargo's
   shared hold of `.cargo-lock`.
2. **The guard cannot protect a running test, doc test, or `cargo run`
   program.** Doc tests compile against the profile's libraries after Cargo has
   released every lock. For tests and doc tests the `cargo` process remains, so
   the fresh process inspection sees the build. Under `run` Cargo replaces
   itself with the program, and the detector answers free (observed by the desk
   with the released detector). A group holds no uplifted binary, which has no
   hash, but the program may load libraries of the profile while it runs: a
   limit, which only the age rule narrows. The guard must never be treated as
   sufficient alone.
3. `cargo clean` without `-p` waits for nothing (A3); the held-lock check is
   what notices it.

Not witnessed by these probes: the lock state while `rustc` and `rustdoc`
themselves run (witnessed since, see the Decision log), `cargo fix`,
`cargo run` below the newest row for exclusion, other operating systems, and
filesystems other than the one the probes ran on.

## Design

### Lock files, order, and meaning

The guard opens the target with `O_DIRECTORY | O_NOFOLLOW`, then each profile
component below it the same way, and requires the target's device. It reads the
filesystem type of the descriptor's mount (`atime_mounts.mount_id` and
`mount_table.parse_mount_entries`). It lists the profile's Cargo lock names and
applies `lock_file_shortfall`. It then takes, in this order:

1. `.cargo-build-lock`;
2. `.cargo-lock`;
3. `.cargo-artifact-lock`, if present, looked for **after** 1 and 2 are held,
   so that no admitted writer can create it unseen (witnessed: it does not
   appear while a writer waits).

Each is opened relative to the profile handle with
`O_RDWR | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC`, never `O_CREAT` or `O_TRUNC`,
checked to be a regular file, and locked with `LOCK_EX | LOCK_NB`. Cargo opens
them for writing, so on overlay both sides reach the same upper inode. After
the last, the names are listed again and each held descriptor's device and
inode compared with its name's.

| What is seen                                         | Result and reason                             |
| ---------------------------------------------------- | --------------------------------------------- |
| required lock absent (also: vanished before opening) | `unsupported`, `guard-lock-missing`           |
| conditional lock absent                              | continue                                      |
| another `.cargo*lock` name                           | `unsupported`, `guard-lock-unlisted`          |
| filesystem type not accepted (Q2)                    | `unsupported`, `guard-filesystem-unsupported` |
| `flock` gives `ENOTSUP`, `EOPNOTSUPP`, `ENOSYS`      | `unsupported`, `guard-filesystem-unsupported` |
| `flock` would block                                  | `busy`, `guard-busy`                          |
| name is a link, FIFO, or directory                   | `unknown`, `guard-unknown`                    |
| any other error, `ENOLCK` and `EACCES` included      | `unknown`, `guard-unknown`                    |
| mount table or descriptor unreadable                 | `unknown`, `guard-unknown`                    |
| names or inodes changed during acquisition           | `unknown`, `guard-unknown`                    |

*Table 2: Every outcome but `acquired` closes all descriptors and keeps the
group.*

`HeldProfile.current()` is true only while target and profile, walked again
without following links, still lead to the held directory, every held name
still leads to the held descriptor, and the set of lock names is the set seen
at acquisition.

### Coexistence with the build-tree lease

A build takes the build-tree lease (`rust-cleanup-lease`, shared, may wait) and
then Cargo's locks (Cargo, may wait). The cleaner takes the build-tree lease
(exclusive) and then the guard, and **never waits for either**. A cycle of
waiters needs every member to be waiting, so the cleaner cannot be in one:
there is no deadlock whatever order Cargo takes its own locks in. This task
does not take the build-tree lease; 3.2.1 does (design §11.6). The guard's
docstring and the developers' guide state the order.

Starvation:

- A launched build never meets the guard, which is held only inside a batch
  that excludes it. It waits at most `k × (5 s + one attempt)` for `k` batches
  (design §11.6); this task changes neither bound.
- An unmanaged build (`cargo` run directly) meets only the guard. `flock` is
  not fair, and the next group's acquisition can overtake a woken `cargo`. The
  wait is still bounded by the batch, so **the guard may be used only inside a
  bounded batch**. Also, the fresh process inspection under the next guard sees
  the waiting `cargo` and preserves the rest; 3.1.2 must test that it does.
- Builds that never pause starve the cleaner. That is accepted (design §11.6).

The existing `FileLockProbe` briefly takes `LOCK_EX` on `.cargo-lock`. It opens
its own file description, so under the guard it would report the profile held
by the guard: **revalidation under the guard must not call it.** Elsewhere its
momentary lock can make the guard answer `busy`, which only keeps a group. The
whole-target stage and the artefact stage run one after the other in a sweep,
and the invocation lock or, across lock paths, the non-blocking locks keep two
sweeps apart. The whole-target path keeps its own behaviour, including treating
an unsupported lock as free; nothing here changes it.

### Listing a group again (the use of 2.1.2's digest and last use)

`revalidate(held, group, invocation)` works only from the held handles:

1. Keep the group unless the guard is current, nothing is mounted at or below
   the profile, and every directory above its roots, with every container of a
   legacy profile, passes planning's `barred` (`barred_above`).
2. For the legacy layout, read the names in `.fingerprint`, `build`, `deps`,
   `native`, and the profile root, and take those with the group's hash. They
   must be exactly `group.roots`; a new or missing one keeps the group. For the
   per-unit layout the root is the unit directory.
3. Walk each root by handle, following no link, into `Member` records relative
   to the target, as the planning collector makes them. No file is opened, so
   no access time of a file moves. Listing can move a directory's, and no
   directory's access time is evidence for a unit that is planned.
4. Derive the fingerprint and own directories with `group_shape`, which
   planning uses too, and call `manifest_of`.
5. Keep the group unless all hold: the digest equals `group.digest`; the last
   use equals `group.last_used`; `is_artefact_eligible` still says yes at the
   invocation's captured time; `member_reason` and `unit_reason` give nothing;
   no fingerprint file has a second name.

The result is a `CheckedGroup`: the held profile, the fresh listing, and its
link groups. `remove_group` accepts nothing else, and refuses one whose guard
has closed. So "only acquired leases authorize mutation" is carried by the
types, with one runtime check.

The digest has no access time, so step 4's second clause is what catches a
build that only read the group. Under `relatime` a read within a day of the
last recorded one moves nothing; the age limit's whole days are what cover it.

### Removal

`remove_group(checked, completed)` follows A3. Before anything goes it asks
`current()` and `barred_above`, and refuses a listing that `member_reason`
keeps, a lock name, or anything outside the group's roots. It opens each
directory once, from its parent's handle, and compares it with what the second
listing saw there, all before anything is removed. It checks each link group in
full before its first unlink (later names without the change time), checks and
unlinks each member by its final name, asks `current()` again before each link
group of the fingerprint, and removes the listed directories after the files,
deepest first. The harness that showed A3 is deleted and its cases run against
this remover, so there is one implementation.

## Constraints

- No command path calls the guard, `revalidate`, or `remove_group`. Output,
  events, exit statuses, and decisions of the command are unchanged.
- No lock file is created, truncated, renamed, or removed by the guard.
- No lock call waits.
- No change to the build-tree lease, its registry, the launcher, or
  `FileLockProbe`'s behaviour.
- No new dependency, option, or configuration key. Linux only, as the certified
  matrix is. At most 400 lines in a module and four parameters in a function.
- Do not touch `tests/contracts/`, `scripts/`, workflows, or tool pins. The
  approval excepts the path filter of the `cargo-witness` workflow.
- British English, Oxford spelling; no host, user, or private repository names.

## Tolerances (exception triggers)

Net lines per milestone against its own base (`git diff --numstat`), excluding
this file. JSON under `docs/design/` counts as documentation.

| Milestone | Production: estimate, limit | Tests: estimate, limit | Documentation | Files |
| --------- | --------------------------- | ---------------------- | ------------- | ----- |
| `EP-M1`   | 5, 15                       | 340, 560               | 110, 180      | 10    |
| `EP-M2`   | 300, 400                    | 450, 600               | 50, 80        | 11    |
| `EP-M3`   | 260, 350                    | 420, 560               | 40, 70        | 10    |
| `EP-M4`   | 230, 310                    | 200, 320               | 50, 80        | 10    |

*Table 3: Limits are about one and a third times the estimates.*

`EP-M4`'s test figure is net of the deleted harness (275 lines); its added
lines must not exceed 600.

History: estimates here have been low. 2.1.2's first production figure doubled,
mostly docstrings; 1.3.3's test limit rose from 500 to 900 and on to 1,230;
1.3.5's from 1,450 to 1,650; 1.1.2, 1.2.1, and 1.2.2 rose repeatedly. Causes:
docstrings lint requires, and checks that review asked for around deletion. The
estimates count docstrings, and this task is all deletion checks, hence the
wider margin.

Also stop and report when: a witness in `EP-M1` disagrees with Table 1 on any
certified row; an existing assertion must change other than those that move
from the harness to the production remover; any command path would need to call
the new code; a gate fails three times.

## Risks

- Risk: the guard is taken for proof of safety. Severity: high. Likelihood:
  medium. Mitigation: Table 1 in design §11.6; 3.1.2's composition requires
  process inspection; the guard's docstring says so.
- Risk: a filesystem accepted by type does not exclude (an overlay whose lower
  layer is remote, a `zfs` or `btrfs` setup never witnessed). Severity: high.
  Likelihood: low. Mitigation: Q2's list; the users' guide names it in 3.2.
- Risk: a later Cargo moves its locks or takes finer ones. Severity: high.
  Likelihood: medium. Mitigation: unlisted names are `unsupported`; the weekly
  witness holds current stable to the newest row. A release that keeps the
  names and stops locking would not be caught by either before the witness run:
  process inspection is then the only cover.
- Risk: the second listing differs from the planning one for an unchanged
  group, so nothing is ever removed. Severity: medium. Likelihood: medium.
  Mitigation: a differential property over generated targets, and real Cargo
  layouts.
- Risk: between a member's check and its unlink it is replaced by a process
  that takes no lock. Severity: medium. Likelihood: low. Mitigation: none can
  close it; A3 states it.

## Progress

- [x] (2026-12-26) Reconnaissance, lock probes, and this draft.
- [x] (2026-12-26) Plan approved by the desk, with Q1 to Q3 answered.
- [x] (2026-12-26) `EP-M1` witnesses: 90 cases pass on the five rows; seven
  seeded faults fail.
- [x] (2026-12-26) `EP-M1` amendment of D11: ADR 001 A5 (drafted as A4), design
  §11.6, and the roadmap entry.
- [x] (2026-12-26) `EP-M2` profile guard, begun on `EP-M1` at 33fca88. Replayed
  above 2.2.2 and 1.2.3, onto 062ebfa, on 2026-12-26, before `EP-M3`.
- [x] (2026-12-26) `EP-M3` second listing and revalidation, above 062ebfa.
- [x] (2026-12-26) `EP-M4` confined remover, above the review's fixes.
- [x] (2026-12-27) Changes from the assessments; task complete.

## Surprises & discoveries

- (2026-12-26) Cargo takes `.cargo-lock` **shared** while compiling on every
  certified row; the probe's docstring says exclusive. `EP-M1` corrects the
  sentence.
- (2026-12-26) Every profile lock is free while tests, doc tests, and `run`
  binaries execute (Table 1).
- (2026-12-26) The committed witnesses never held the host profile alone during
  a `--target` build.
- (2026-12-26) A writer whose build directory is a former target waits for
  `.cargo-build-lock` alone; neither other lock stops it. A guard that took
  only the names Cargo's target profile takes would miss it.
- (2026-12-26) A build moved to a separate build directory also waits for the
  held set in the old profile, and writes no unit there.
- (2026-12-26) The environment holds an editable install of the worktree, so a
  fault planted in a copy is not imported unless the copy leads `PYTHONPATH`.
  The first `EP-M2` fault run passed every fault for this reason; the run now
  includes a case that fails unless the copy is what is imported.

- (2026-12-26) Review of `EP-M2` and `EP-M3` found two gaps, fixed before
  `EP-M4`. `current()` stayed true for a profile moved away, so it now walks
  target and profile again. A target root marker above the members changed no
  member, so `revalidate` now asks planning's `barred` of every directory from
  below the target down to the roots. Planning records a marked `deps` or
  `build` as preserved and still groups what is in it; `revalidate` refuses
  such a group.
- (2026-12-26) Two planted changes to the guard are equivalent, and no test can
  catch them: without `O_NONBLOCK`, opening a FIFO for reading and writing does
  not block; and `listing.roots != group.roots` is implied by the digest, which
  covers every root.

- (2026-12-27) An independent review of the finished task found nothing that
  blocks. Two removal checks had no test and now have one each, each failing
  with its line taken out: a later name of a link group replaced after the
  first unlink, and a listed directory swapped for another empty one. It also
  found that a directory moved during a removal is followed; ADR 001 A3 and the
  remover's docstring state that limit.

### Where each of planning's refusals is asked again

The list the review showed to be missing. "Target checks" are the ones 3.1.2
repeats on the whole target before and between groups. The build-tree lease is
taken outside the guard, once a batch, by 3.2.1.

| Planning refuses                            | Asked again                                                   |
| ------------------------------------------- | ------------------------------------------------------------- |
| lease held or unknown, whole target in unit | 3.2.1's build-tree lease, once a batch (ADR 001); also 4.1.1  |
| active build, Cargo lock                    | the guard (locks); 3.1.2's process inspection                 |
| inventory unavailable                       | `revalidate`: a listing that fails                            |
| atime evidence read refused                 | nowhere: it gives no group, and the listing reads no file     |
| atime class of the mount                    | 3.1.2's target checks                                         |
| link, other device, nested target root      | `revalidate`: members by the listing, above them by `barred`  |
| unrecognized or ambiguous entry, orphan     | `revalidate`: it changes the members, roots, or digest        |
| unsupported layout                          | `revalidate`: losing what makes a profile changes the listing |
| nothing below a directory that is a profile | `barred_above`: the directory above a nested profile          |
| fingerprint unknown                         | `revalidate`: the digest covers the fingerprint directories   |
| unwitnessed kind, no output, shared         | `revalidate`: `unit_reason`                                   |
| mark below a root: target, cache, holding   | `revalidate` lists and refuses all three; the remover too     |
| fingerprint file with a second name         | `revalidate`: `unit_reason`, from each member's link count    |
| non-file in a fingerprint directory         | `revalidate`: `unit_reason`                                   |
| not stale                                   | `revalidate`: last use and eligibility                        |
| group caps for a batch or a run             | nowhere: a group over a cap is never offered for removal      |

Planning now asks the same of the containers: a link, another device, or a mark
in one keeps the legacy groups of the profile, so the two agree.

In a directory on the way to the roots only `.rustc_info.json` marks a target,
as in planning: a `CACHEDIR.TAG` added to the profile does not keep a group. In
a container any mark does.

- (2026-12-26) With `deps` a link, planning selects a legacy group by its
  visible outputs, and removing them with the fingerprint would orphan the rest
  for ever. `revalidate` now refuses a legacy group unless every container it
  could lie in may be looked into; an absent one is allowed.
- (2026-12-26) Lines of the review's fix, granted by the desk: 113 net
  production lines against 70, about half of them the docstrings lint requires,
  and `barred` moved to `artefact_manifest` so that planning and `revalidate`
  ask one rule; then 20 production and 40 test lines for the containers.

- (2026-12-26) `EP-M4`, departures from this plan's text: there is no `Removal`
  result (see Interfaces); `remove_group` asks `barred_above` again after
  `current()` and before anything goes, since a target root or a moved profile
  above the members changes none of them, and answers `revalidation-changed`;
  it can also answer `shared-fingerprint`.
- (2026-12-26) The harness's cases, carried over: the fourteen schedules keep
  their names in `tests/test_removal_interleavings.py` and now drive the
  production guard, listing, and remover (the replaced-lock case sees the guard
  answer `unknown` and hold nothing); the property is
  `tests/test_group_removal_properties.py`; the real-Cargo cases (undisturbed,
  full `clean`, interrupted `clean`, every eligible unit removed, every prefix
  recovered) keep their names and use the production guard and remover.
- (2026-12-26) What D4's figures mean for a large legacy target, as an estimate
  for 4.2.2 to start from: with two to four names in `deps` to a unit, 20,000
  names are some 5,000 to 10,000 groups. At about 200 revalidations in 5 s that
  is 25 to 50 batches before inspection and removal, and 3.1.2's 0.05 s for the
  process inspection is then the larger part. The figures are for one host at a
  load of about 14, with 20,000 names in `deps` alone. A listing of the
  container kept between groups would save the time and lose the look taken
  again; 4.2.2 must argue for it if it wants one.

- (2026-12-26) The walk above the roots asked for one name by listing whole
  directories, `deps` among them. It now asks with `stat`. D4 measured again,
  as before (20,000 names in `deps`, 30 runs, two passes, load 9 to 16): legacy
  37.3 and 37.4 ms median with the listings, 29.1 and 25.1 ms with `stat`;
  per-unit 1.1 and 1.2 ms, then 1.0 ms. The 24 ms above, and the batch figures
  that follow from it, stand for the legacy layout.
- (2026-12-26) Time from the remover's first check to its last unlink, five
  runs each: 0.6 ms median for a unit of 4 files, 7.8 ms for 100, 158 ms (worst
  160) for 2,000, about 80 µs a file. Nothing in the remover bounds it; the
  batch does. `current()` and the places above the members are asked at the
  start, and `current()` again before each of the fingerprint's link groups.
  Between those, the comparison per entry catches a member rewritten, replaced,
  retyped, or newly linked before its own unlink, and each unlink goes through
  the parent's handle, so a directory swapped for a link redirects nothing. It
  does not catch a change between a member's `stat` and its unlink; locks
  removed while outputs go, until the fingerprint's check; a target root marker
  or a moved profile appearing after the start, where the handles still reach
  the listed members; or anything unlisted, which is never touched.
- (2026-12-26) `EP-M4` faults, each planted alone in a copy, after an unfaulted
  copy passed (43 cases), with the tests that failed: `current()` not asked
  (`test_locks_gone_before_the_group_keep_it_all`,
  `test_a_change_above_the_members_keeps_them_all[moved_away]`); the places
  above not asked (the same, `[_marked]`); the second check removed
  (`test_locks_lost_after_the_outputs_keep_the_fingerprint`); the member check
  removed (`test_a_changed_member_stops_the_removal`,
  `test_removal_keeps_its_invariants`, and 7 more); plain path order
  (`test_a_whole_unit_goes_and_nothing_else` and 13 more); unlink by path
  (`test_removal_keeps_its_invariants`,
  `test_an_open_writer_can_lose_its_output`,
  `test_locks_lost_after_the_outputs_keep_the_fingerprint`); recursive
  directory removal (`test_an_unlisted_file_survives_with_its_directory`);
  climbing past the unit
  (`test_the_directories_above_the_unit_stay_when_emptied`, added because
  nothing caught it); the closed check removed
  (`test_a_closed_guard_removes_nothing`); the error swallowed
  (`test_a_removal_that_fails_is_not_counted`); a build script run unit admitted
  (`test_a_marked_group_is_counted_and_not_recorded[run-unit]`, and with real
  Cargo `test_real_units_are_classed_as_recorded`; the recovery cases of one
  row alone do not see it).
- (2026-12-26) At the replay above 2.1.2 `M3`, where `artefact_layout.py` is
  400 lines, the move of `barred` must come before or with the lines `EP-M3`
  adds there.
- (2026-12-27) Delivered as three stacked pull requests: the lock witnesses and
  guard, the second listing, and the remover. This branch's layers were
  replayed onto 1.2.3 at `2ca5e1c`, where ADR 001 already had an A4, so this
  task's amendment is A5.
- (2026-12-27) On replay, planning records a group's fingerprint and own
  directories as it groups (2.1.2's `_Found`), so only the relisting asks
  `group_shape`; `INV-same` holds the two together.
- (2026-12-27) `os.closerange(-1, 0)` closes every descriptor on a Python built
  with `close_range(2)`: it clamps the first number to 0 and passes -1 as the
  last, which the kernel reads as the largest. The Pythons `uv` installs here
  are built without it, so only CI showed it. `close_all` skips negative
  numbers; `/usr/bin/python3` (3.14.8), built with it, confirms both behaviours.
- (2026-12-27) A second look at a record made from a listing may answer
  `revalidation-changed` or the unit's own reason for the same tree, in old
  code as in new. It happens where the newest thing in the group is a directory
  that no listing has read yet. The listing records its access time and then
  reads it, which under `relatime` moves that time only once the file system's
  clock has ticked (about 4 ms here) since the directory was made. If the time
  moves past every other time in the group, the last use differs and is
  compared first. Setting the access time after the modification time, as the
  differential test does, makes the answer the same every time.
- (2026-12-27) `rust_cleanup/artefact_layout.py` is at 395 of the 400 lines
  allowed. Whatever adds to it next should plan a split first.

- (2026-12-26) A target root marker or a holding directory deep inside a
  group's roots passed `revalidate` when planning's record already held it; a
  cache marker was refused only because planning's walk left it out of the
  digest. `revalidate` now refuses all three at any depth as
  `nested-target-root`, and the remover refuses a listing that holds one, both
  through 2.1.2's `artefact_members.member_reason`, taken whole from 9c08a3c; a
  holding directory is one named with the prefix. `revalidate` also asks each
  fingerprint file for its link count, which the digest does not hold, and
  keeps a group with more than one as `shared-fingerprint`. 2.1.2 `M4` names
  planning's half of that; align at the replay.

- (2026-12-26) A unit of 2,000 nested directories, with the usual limit of
  1,024 open files: `revalidate` answers `inventory-unavailable` in about 6 s,
  as listing holds a handle a level, so it never reaches the remover. The
  remover was worse: it opened every parent from the profile and kept each
  step, so about 45 nested directories ran it out, and it answered
  `revalidation-changed` (at 200: nothing removed). It now opens each directory
  from its parent's handle, one handle each. The bound left is the number of
  directories in a group against the limit: a wide group above it passes
  `revalidate` and is then kept as `revalidation-changed`. No eligible kind
  writes directories of its own: a build script's run unit, whose `out` can be
  any tree, is not eligible, `incremental` is no member, and the rest of a unit
  is flat.
- (2026-12-27) On replay, a fingerprint file's other names are counted by
  planning's own `unit_reason`, from `Member.nlink`, which the relisting fills;
  the separate look of `revalidate` is gone. The container rule lists each
  container's names, so the timings above, taken before it, understate a
  revalidation in a profile with many names.
- (2026-12-27) Independent review, F1: the remover refused a lock-named member
  that planning and `revalidate` passed, so such a unit was attempted for ever.
  `member_reason` asks it now (`unrecognized-unit-entry`), and the remover
  keeps its own refusal. F4: the mount table is asked at the second look only.
- (2026-12-27) Lines granted by the desk for the container rule: 31 added and 3
  removed in `group_relisting`. The remover creates and renames nothing, so it
  cannot leave a mark in a container that would keep the next group of a batch.

## Decision log

All dated 2026-12-26, journeyman, proposed.

- Rulings on limits after `EP-M3`: 18 files granted for `EP-M4`, and 21 then
  accepted; for review work, test lines and files up to 20% over a limit may be
  taken with a dated note, while production lines are asked about first.

- D1. Take `.cargo-build-lock`, `.cargo-lock`, then `.cargo-artifact-lock`.
  Deterministic, and the conditional one is looked for under the required two.
  Order does not matter for deadlock, since the guard never waits.
- D2. Open lock files read-write, as Cargo does, so that overlay copy-up cannot
  give the two sides different inodes; an unwritable lock is `unknown`.
- D3. Map failures as Table 2; unlike the probe, an unsupported `flock` is
  never "free".
- D4. List only the group again, not the profile. Relisting a profile for each
  of 512 groups would not fit a 5 s batch.
- D5. Keep the whole profile when something is mounted at or below it
  (`mount_probe.mount_reason`): a bind mount on the same device passes every
  device and identity check, and removal would empty its source.
- D6. A failed record carries a reason (A3 leaves this to 3.1.1):
  `revalidation-changed` when a check failed, `removal-failed` (new) on an
  error. `GroupDisposition` allows a reason for `failed`, and still requires
  one for `preserved`. A person reading a report can then tell a disturbed
  profile from a disk fault.
- D7. Modules: `anchored` (handle-relative opening and listing),
  `profile_guard`, `group_relisting`, `group_removal`.
- D8. Cancellation needs no handler: every descriptor is owned by a context
  manager, is close-on-exec, and the kernel releases the locks when the process
  dies. `check_cancel` between groups belongs to the batch (3.2.1).
- D9. Tests intercept `os.unlink` and `os.stat` to act between steps; the
  remover carries no test hook.
- D10. No build-tree lease is taken here (design §11.6 gives it to 3.2.1 and
  4.1.1).

The desk's ruling of 2026-12-26 accepted D1 to D10, with the notes below.

- D11 (Q1). The requirement to preserve a moved profile is dropped, on evidence
  only. The amendment to ADR 001, the design, and the roadmap is the last
  commit of `EP-M1`, dated, saying what was relaxed and why, after the
  witnesses pass on every certified row; if one disagrees, work stops. Besides
  the two proposed, they cover the reverse case (a former target directory now
  only a build directory: the held set stops `check`, `build`, and
  `test --no-run`) and alternation (both forms wait for the held set, or the
  moved one writes nothing in the profile).
- D12 (Q2). The allow-list and `guard-filesystem-unsupported`. Limits to state
  in the design now, and in the users' guide in 3.2: no type check can see a
  local filesystem exported to and written by another host, or a container's
  overlay written by the host through its upper directory, where the two sides
  lock different inodes.
- D13 (Q3). The split with 3.1.2 as proposed.
- On D2: on overlay, opening read-write can copy a file up and change its inode
  number. Names are compared with descriptors only after every open, and
  `INV-none-made` claims nothing about inode numbers there.
- On D4: `EP-M3` measures one revalidation in a profile with 20,000 names in
  `deps`, and reports groups per 5 s batch before `EP-M4`. No optimization
  first.
- On D6: `guard-filesystem-unsupported` and `removal-failed` each need a phrase
  in `render_artefacts.PHRASES`, which a test there enforces.
- On D8: an interrupt between `os.open` returning and the descriptor being owned
  cannot be excluded in Python. The process ends on it, and the kernel releases
  what it held.
- `EP-M1` also witnesses what the production active-build detector says while a
  test binary, a doc test, and a `cargo run` program execute. Active is
  required for the first two on every row; free under `run` is recorded as an
  observed fact, not as wanted. The detector is not changed here.
- `EP-M1` limits: 560 test lines, 180 documentation lines. The new production
  modules may be added to the `cargo-witness` path filter. Before `EP-M2` the
  branch is replayed above 2.2.2 and 1.2.3. Only the new witness module is run
  locally, on all rows.
- (2026-12-26) Replay: `EP-M1` and `EP-M2`, at 692493b on the base 126efc9
  (exclusive), moved onto 062ebfa, which is 1.2.3 above 2.2.2. 692493b is left
  as it was.
- (2026-12-26) `EP-M2`: the errno sets of `cargo_locks` are now public
  (`HELD_ERRNOS`, `UNAVAILABLE_ERRNOS`), so that the guard and the probe read
  `flock` errors alike; the probe's behaviour is unchanged.
- (2026-12-26) `EP-M2`: `anchored` gives every descriptor it opens to a list
  the caller closes, as `open_directory(path, opened)` and
  `open_below(parent, relative, opened)`, so that an interrupt between two
  components leaves nothing open.
- (2026-12-26) `EP-M2` faults, each planted alone in a copy and each failing
  the guard's tests after an unfaulted copy passed (71 cases, five of them real
  Cargo): an unsupported `flock` taken as acquired (3 failed), `LOCK_SH` (6), a
  refusal keeping earlier descriptors (31), acquisition outside the context
  manager (1), `O_CREAT` (3), `O_TRUNC` (18), the conditional lock looked for
  first (1), `current()` comparing names only (6), an inheritable descriptor
  (1), the profile opened by joined path (8), no device check (1), no file
  system check (1), and release before yield (8, real-Cargo rows among them).
- (2026-12-26) The desk raised `EP-M2`'s limits to 520 production and 750 test
  lines, and granted 13 files for 11. Measured against 33fca88: production 486,
  tests 747, 13 files. The cause: the estimates were about 1.6 times low in
  both columns, mostly docstrings that lint requires, on the tests' nested
  functions too.
- (2026-12-26) `EP-M2` accepted at 692493b. The desk granted new limits for
  Table 3: `EP-M3` production 480, tests 850, documentation 80, 13 files;
  `EP-M4` production 450, tests 700 net and at most 950 added, documentation
  90, 14 files. For `EP-M3` and `EP-M4`: `tests/test_unreached_modules.py`
  arrives with 3.1.2 and will name these modules, and 3.1.2's `runs_within`
  looks for running programs, so this task does not.
- (2026-12-26) `EP-M3`: a listing that finds an entry gone answers
  `revalidation-changed`; any other read error, `inventory-unavailable`.
- (2026-12-26) `EP-M3`: `cargo doc` alone on a crate writes no unit that
  partial removal may take (its groups have no output), so the real-Cargo case
  for documentation builds first.
- (2026-12-26) `EP-M3` faults, each planted alone in a copy, each failing after
  an unfaulted copy passed: a subdirectory left out of the listing (4 failed);
  `run` left out of a unit's own directories (1); no digest comparison (19); no
  last-use comparison (2); eligibility not asked (1); only `group.roots` read
  (7); `unit_reason` not asked (3); no mount check (4); `current()` not asked
  (2); a fingerprint file read (24); `FileLockProbe` called (2); a linked
  container listed (1); a gone entry reported as unavailable (2). Planning and
  relisting share `group_shape`, so the table's "own directories miss `run`"
  can no longer make them differ; planning's own tests catch it.
- (2026-12-26) D4 measured, one revalidation with 20,000 names in `deps`, load
  average about 14: legacy 24.4 ms (worst 32.3), about 200 groups in a 5 s
  batch before inspection and removal; per-unit 1.0 ms, about 5,000, as a
  unit's listing does not read `deps`. Nothing was optimized.
- (2026-12-27) Assessment of `EP-M1`: the compiler witnesses stopped before
  `rustc` ran. The library now includes a FIFO in one more witness, so that the
  real `rustc` and `rustdoc` wait on it while the locks are read, on every row
  and command; the modes are those recorded.
- (2026-12-27) Assessment of `EP-M2`: one interrupt during the release left
  locks open. `lease_lock.close_all` now closes the rest and then raises it,
  for every caller. A second interrupt can still leave some open.
- (2026-12-27) Assessment of `EP-M3`, three repairs. Planning looks no deeper
  than a profile, so the second look keeps a nested profile whose parent holds a
  `.fingerprint` or a `build`: more than planning keeps, as Cargo puts neither
  there otherwise. A container that was a directory at the look above the
  members, and is not one at the listing, keeps the group. A differential test
  changes a target after planning, row by row of the table above, and holds
  that whatever the second look accepts a fresh walk lists with the same roots
  and digest. `barred_above` moved to `group_surroundings`, as the relisting
  module was full.
- (2026-12-27) File count: `EP-M3` had 15 files besides this plan against a
  limit of 13, within the 20% rule. The repairs on assessment add five, to 20:
  `group_surroundings` and its differential test, the repository layout, and,
  for the ruling on fingerprint directories, `artefact_kinds` and the design.
- (2026-12-27) Ruling on assessment: a unit with anything but files in a
  fingerprint directory is kept as `unwitnessed-kind`, at planning and at the
  second look. The last use takes every member there, a directory too, and
  listing a directory moves its access time, so the two looks did not agree
  about one. No witness covers such a unit, and Cargo writes none. With it, no
  directory's access time is evidence for a unit that is planned. ADR 001 A2
  stands.
- (2026-12-27) The look above the members records the device and inode of the
  directory it opened, the one whose marks it asked. No test: a swap between
  the status and the open can only be made by interposing on `open`.
- (2026-12-27) Second assessment of `EP-M2`. An interrupt raised after a close
  had returned made the retry close that number again, which another file may
  have taken. `close_all` now notes each file before closing it, and leaves a
  number that no longer shows it. A stranger that opens the same file in that
  window would still be closed.
- (2026-12-27) Release, narrowed: one interrupt raised during a close is
  covered. One before the release starts, or a second during it, can leave a
  lock held until the process ends. No signal is masked, and nothing in the
  command catches `KeyboardInterrupt` and goes on. The roadmap entry carries
  the same clarification.
- (2026-12-27) `HeldProfile.current` lets an `OSError` out instead of answering
  `False`. A directory gone from the path is still `False`: that is an answer,
  not a failed read.
- (2026-12-27) Second assessment of `EP-M3`. `member_reason` moved down from
  `EP-M4` with its test: the second look applies it here, as the developers'
  guide says any second listing must. A profile that cannot be read makes the
  second look `inventory-unavailable`. A test reads a fingerprint file on disk
  and shows an equal digest, a moved last use, and a kept group.
- (2026-12-27) Assessment of `EP-M4`. A name is not a directory: one swapped in
  after the second listing, holding a second link to a listed output, passed
  the member comparison. The remover now compares the device and inode of every
  directory it opens, before anything goes: a listed one with its record, a
  container or package directory with what the look above the members saw. A
  directory moved after its handle is opened is still followed (ADR 001, A3).
- (2026-12-27) File count: `EP-M4`'s layer has 29 files besides this plan, 28
  granted on assessment and `group_surroundings`, where the walk above the
  members now lives. Above 21 (18 granted and the 20% rule) are one helper
  module of the milestone itself (`profile_guard_support`), shared at the
  duplication gate's asking; six from the repairs after review
  (`artefact_members`, the verification inventory, and the nested, container,
  lock-name, and veto tests); and `group_surroundings`.
- (2026-12-27) Sizes, accepted on assessment. Before the second repairs: `EP-M1`
  tests 572 of 560, `EP-M2` tests 885 of 750 and production 521 of 520. Those
  repairs, granted 25 production and 120 test lines, add a net 19 production
  and 170 test lines to `EP-M2`, most of the tests in the property over the
  locks: 540 and 1,055. The test grant is passed by 50.
- (2026-12-27) Third assessment of `EP-M2`. The retry could still close a
  stranger that had opened the same file under the number, and free its lock
  early. The retry and the comparison are gone: `close_all` closes each number
  once with `os.closerange`, and empties the list, in one call into C, which no
  interrupt splits. This replaces the two entries above on the release: an
  interrupt during it closes everything, and only one before it starts can
  leave a lock held until the process ends. A test sends real `SIGINT`s to a
  child.
- (2026-12-27) Third assessment of `EP-M3`. `barred_above` returns what it
  found rather than filling its caller's dictionary, `relist` requires the
  directories, and the marks are read by two named functions. The second look
  still reads its own `/proc/self/fd` link: the bytes of the kernel's path are
  what the mount table is matched against, and the row is answered, not changed.
- (2026-12-27) Third assessment of `EP-M4`. `remove_group` answers
  `inventory-unavailable`, as the second look does, for what it could not read;
  what is gone or swapped (`ENOENT`, `ENOTDIR`, `ELOOP`) stays
  `revalidation-changed`. This adds a third reason to D6. The veto on a shared
  fingerprint is now asked by the remover, not by the grouping of links.
  Declined: a result object in place of `completed`, which could not leave an
  interrupted caller an exact list; and an injected remover, as faults are
  injected by patching.
- (2026-12-27) The desk extends the test tolerance of `EP-M2` to the lines added
  by the third and fourth rounds of review. The signal test now counts the
  interrupts raised by the release itself and fails when there is none, and the
  walk by handle has a generated property.
- (2026-12-27) Fourth assessment of `EP-M3`. `barred_above` returns a
  `Surroundings` of named fields, and `CheckedGroup` and `revalidate` say that
  their answer is a snapshot and not a permission.
- (2026-12-27) Fourth assessment of `EP-M4`. The developers' guide says that the
  guard, the second look, and the remover are adapters, faulted at the system
  call in their own tests, and that the port above them is 3.1.2's. Declined:
  an injected `unlink` and `rmdir` inside the remover, a result object in place
  of `completed`, and injected reads of `mountinfo` and `/proc/self/fd`.
- (2026-12-27) Sixth assessment of `EP-M2`. `close_all` has a generated property
  over its list, with `closerange` recorded. The order test already held
  `.cargo-build-lock` before `.cargo-lock`; the conditional lock is now made as
  the second required one is taken, so that a look between the two would miss
  it.
- (2026-12-27) Sixth assessment of `EP-M3`. The verdict on a fresh listing is a
  pure function, `revalidation_verdict`; it answers the manifest where nothing
  keeps the group, so that the listing is reduced once. The second look takes
  planning's rules from the domain and keeps no copy. The read of the profile's
  device moved inside the handler, where a failure is `inventory-unavailable`;
  nothing else behaves differently. Declined: injecting the mount table and the
  `/proc/self/fd` read.
- (2026-12-27) The desk granted part 2, for the sixth round, 85 net production
  lines and 135 net test lines, in place of 45 and 90. Keeping one exported
  copy of each rule the second look asks is the point of the change, and most
  of the excess is docstrings that lint requires.
- (2026-12-27) Review of part 2: the differential case that builds a second unit
  put it outside the nested profile, so it tested nothing there. It now builds
  it beside the first, and asserts that planning finds both.
- (2026-12-27) Sixth assessment of `EP-M4`. A contract test holds that a failed
  `GroupDisposition` is accepted with a reason and without one, and that a
  planned one with a reason is rejected. No behaviour changed.
- (2026-12-28) In `EP-M3`, follow the package marker repair in #111. A
  per-unit package contains the unit yet falls outside its digest. Plant each
  known mark there after planning, under a nested profile. The second look must
  refuse all three, even with unchanged members. A cache tag above the profile
  and a plain file with the holding prefix must still pass. Reuse the container
  check through held handles on the path from the profile to the unit. Keep the
  profile and its parent on their existing rule. Run
  `pytest tests/test_group_nested.py` and the adjacent group tests. If the
  controls fail, hold the dependent removal work for repair. Before the change,
  the new cache tag and holding directory both passed revalidation. After the
  change, all 130 tests in `tests/test_group_*.py` passed, including both
  refusals and the positive control.

## Outcomes & retrospective

`EP-M1` (2026-12-26): the witnesses agree on every certified row, and the
requirement to preserve a moved profile is dropped. Production changed by one
docstring. 423 test lines of 560.

`EP-M2` (2026-12-26): accepted at 692493b, within the raised limits in the
Decision log. The guard takes every certified lock of one profile without
waiting, and no command calls it. Its release of descriptors is one call into C.

`EP-M3` (2026-12-26): accepted at 19ceeea, within the raised limits. Review of
`EP-M2` and `EP-M3` then found that a profile moved away, a new target root
above the members, and a linked container each passed; all are refused since
f93da17.

`EP-M4` (2026-12-26): accepted at d54ac01. The harness is gone and no command
reaches the guard, the listing, or the remover. 341 production lines added of
450, 765 test lines added of 950 (213 net of 700). 23 files against 18 granted:
helpers the duplication gate asked to be shared, the exceptions it records in
`pyproject.toml`, the plan, and the follow-up on the walk above the roots.

Follow-up (21a7e64): nested trees at any depth, linked fingerprint files, and
one directory handle for each directory. The whole layer above 062ebfa adds
1,462 production lines and 2,821 test lines over 42 files.

Assessments (2026-12-27): the second look keeps a tree of its own and says what
is unreadable, and so does the remover. No command calls any of it until 3.1.2.

Lessons: the estimates were low by about a half again, mostly docstrings; the
gaps review found were questions planning asks that the second look did not,
and a list of them (above) is what made them visible.

## Context and orientation

The starting point, at `126efc9`; the published base is `b4fd483`:

- `rust_cleanup/artefact_vocabulary.py`: `CERTIFIED_LOCKS`, `LockSet`,
  `lock_file_shortfall`, `GuardResult`, `PreservationReason`.
- `rust_cleanup/artefact_contracts.py`: `Member` (identity of one entry),
  `ArtefactGroup` (`target`, `profile`, `hash`, `layout`, `last_used`, `roots`,
  `digest`, `links`), `is_artefact_eligible`, `GroupDisposition`.
- `rust_cleanup/artefact_manifest.py`: `Listing`, `manifest_of`.
- `rust_cleanup/artefact_layout.py`: `find_groups`, which fixes each layout's
  roots, fingerprint directories, and own directories.
- `rust_cleanup/artefact_kinds.py`: `unit_reason` (kind, no output, shared
  fingerprint).
- `rust_cleanup/artefact_collect.py`: the planning walk's records.
- `rust_cleanup/cargo_locks.py`: the whole-target probe; its error sets.
- `rust_cleanup/lease_registry.py`, `reclamation.py`: the build-tree lease.
- `tests/removal_harness.py` (deleted in `EP-M4`),
  `tests/test_removal_interleavings.py`: A3 one step at a time.
- `tests/cargo_witness_support.py`: pinned toolchains, `witness`, `held`.

Gates, one after another:
`make fmt check-fmt lint typecheck markdownlint nixie audit test`, and
`make cargo-witness` for witness changes.

## Interfaces

Agreed with the author of the 3.1.2 plan on 2026-12-26.

- `profile_guard(target: Path, profile: PurePosixPath)`, a context manager
  giving
  `GuardOutcome(result: GuardResult, reason: PreservationReason | None,
  held: HeldProfile | None)`.
  `held` is set only when `acquired`, `reason` only otherwise. `HeldProfile`
  has `target`, `profile`, and `current()` (`EP-M2`).
- `revalidate(held, group: ArtefactGroup, invocation:
  artefact_inventory.Invocation) -> CheckedGroup | PreservationReason`
  (`EP-M3`). `CheckedGroup` holds the group, the guard and the fresh listing,
  and is opaque beyond `.group`. Reasons: `revalidation-changed` (digest, last
  use, age, locks not current, an entry gone), those of `barred`,
  `member_reason`, and `unit_reason`, `shared-fingerprint`,
  `inventory-unavailable`, and `member-other-device` for a mount at or below
  the profile. A closed guard raises `RuntimeError`, and a guard on another
  profile `ValueError`.
- `remove_group(checked, completed)`, with `completed: list[PurePosixPath]`,
  returning `PreservationReason | None` (`EP-M4`). The caller owns the list, of
  target-relative files and directories. A name is appended before its `unlink`
  or `rmdir` and popped on `OSError`, so an empty list means nothing was
  removed and the group is preserved with the reason, and a non-empty one with
  a reason means `failed`; after an interrupt it may name one more than went,
  never fewer. `None` means every listed file is gone; a directory left because
  it holds unlisted content is no failure. Reasons: `revalidation-changed`,
  `shared-fingerprint`, `removal-failed`, `inventory-unavailable`. `OSError` is
  caught; `KeyboardInterrupt` and the rest propagate, and the guard's context
  manager releases.
- One name is appended, removed, and only then is the next appended. On a
  normal return every entry of `completed` was removed; when an exception
  passes through, every entry but the last was, and the last may or may not
  have been. `EP-M4` tests this.
- No time or cancellation argument; only `invocation.now`.
- The caller does not call `FileLockProbe` under the guard. The guard does not
  protect a running test, doc test, or `run` program. `ArtefactGroup` carries
  no target identity: take it from the candidate. 3.1.2 tests that a `cargo`
  waiting on the guard is seen by the next inspection.

## Conformance basis

Design §§11.4, 11.6, 11.9, and 12; ADR 001 with A1 to A3; ADR 002; roadmap
3.1.1, requiring 1.2.1 and 2.1.2; R6 (acquired build guard).
`combined-sweep-cases.json`: `lock_cases`, and the concurrency cases
`build-starts-after-planning`, `unknown-lock-protocol`,
`guard-state-unreadable`.

| Requirement                                             | Milestone  |
| ------------------------------------------------------- | ---------- |
| Only acquired leases authorize mutation                 | M2, M3, M4 |
| Busy, unsupported, unknown preserve                     | M2         |
| Failed multi-lock acquisition releases earlier locks    | M2         |
| Cancellation leaves no lock held or replacement created | M2, M4     |
| Handle-relative, component by component, no links       | M2, M3, M4 |
| Held locks checked before each group and fingerprint    | M2, M4     |
| Each member checked; witnessed order; link groups       | M4         |
| Eligible kind, output listed, shared fingerprint        | M3         |
| Moved build directory (dropped by A5)                   | M1         |
| Failed record's reason                                  | M4 (D6)    |

## Milestones

Each is one pull request, green on its own. At the end of each, check that the
command imports none of the new modules, and that Table 3 holds.

### `EP-M1` Witness what the guard rests on

No production change but one docstring.

| Test (in `tests/test_cargo_witness_holding.py`)                          | Stated fault, seeded in a copy of the matrix                                                   |
| ------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------- |
| `test_locks_and_detector_while_cargo_works`                              | `.cargo-lock` recorded exclusive; a lock recorded held while tests run; the detector misstated |
| `test_host_profile_locks_stop_a_target_build`                            | control `nothing`: unheld, the host profile is written                                         |
| `test_units_written_after_a_build_directory_move`                        | a moved build recorded as writing units; control `ordinary` writes them                        |
| `test_builds_succeed_with_the_old_units_removed`                         | none seeded: it asserts that real builds succeed                                               |
| `test_held_locks_stop_a_writer_whose_build_directory_is_a_former_target` | the lock that alone blocks it recorded as none                                                 |
| `test_alternating_builds_each_meet_the_held_set`                         | the moved form recorded as not waiting                                                         |

All 90 cases passed on the five certified rows on 2026-12-26. On 1.100.1 each
seeded fault failed its test with an assertion, after the unfaulted copy
passed. The gates are files that the crate's build script, tests and binary,
and wrappers around `rustc` and `rustdoc`, write and wait on; their support is
`tests/cargo_witness_holding.py`. Also: the matrix fields, design §11.6, the
developers' guide, one docstring, and, last, the dated amendment of D11.
Recovery: revert. Remaining: everything else.

### `EP-M2` The profile guard

`anchored`: `open_directory`, `open_below`, `names_at`, `stat_at`.
`profile_guard`: `_filesystem_reason`, `_lock_names`, `_open_lock`,
`_lock_result`, `_take`, `HeldProfile.current`, `profile_guard` (context
manager yielding a `GuardOutcome`). Vocabulary: one reason.

| Test                                                         | Stated fault                                  |
| ------------------------------------------------------------ | --------------------------------------------- |
| each row of Table 2 gives its result (and `lock_cases`)      | unsupported `flock` returns `acquired`        |
| a child holding each lock in turn, `LOCK_SH` and `LOCK_EX`   | the guard takes `LOCK_SH`                     |
| failure at the second or third lock frees the first          | a descriptor is left open                     |
| `KeyboardInterrupt` at every call frees all                  | acquisition outside the context manager       |
| no file appears or changes, for every outcome                | `O_CREAT` added to the open                   |
| conditional lock created during acquisition is taken or kept | it is looked for before the required two      |
| a lock replaced or a new name appears: `current()` false     | `current()` compares names only               |
| a child given `close_fds=False` holds nothing                | `O_CLOEXEC` removed by `os.set_inheritable`   |
| a link or swapped component is not followed                  | the profile is opened by joined path          |
| nfs and an unlisted type are `unsupported` (crafted table)   | the type check is skipped                     |
| real Cargo waits for the production guard, each row, `build` | the guard releases its locks before it yields |

Remaining after it: the second listing and removal.

### `EP-M3` The second listing

`group_relisting`: `_root_names`, `_members_below`, `_shape`, `relist`,
`revalidate`, `CheckedGroup`.

| Test                                                                 | Stated fault                                    |
| -------------------------------------------------------------------- | ----------------------------------------------- |
| property: the relisted digest and last use equal planning's          | the listing omits a subdirectory (control)      |
| real Cargo build, check, doc layouts relist equal, both layouts      | per-unit own directories miss `run`             |
| any one change of name, type, size, mtime, ctime, inode keeps        | the digest comparison is removed                |
| access time alone moved keeps                                        | the last-use comparison is removed              |
| a group no longer old enough keeps                                   | eligibility is not asked again                  |
| a new same-hash root keeps                                           | only `group.roots` are read                     |
| run build script, shared fingerprint, no output keep under the guard | `unit_reason` is not called                     |
| a mount below the profile keeps                                      | the mount check is removed                      |
| revalidation moves no file's access time; a directory's may move     | a fingerprint file is read                      |
| `FileLockProbe` is never called under the guard                      | the whole-target check list is reused unchanged |

Remaining after it: removal. Recovery: revert; nothing calls it.

### `EP-M4` The confined remover

`group_removal`: `_link_groups`, `_unchanged`, `_remove_link_group`,
`_remove_directories`, `remove_group`.

| Test                                                             | Stated fault                                |
| ---------------------------------------------------------------- | ------------------------------------------- |
| every schedule of `test_removal_interleavings`, production code  | each schedule's own, as now                 |
| locks removed or replaced before the group: nothing removed      | `current()` not asked                       |
| the same before the first fingerprint: fingerprint stays         | the second check removed                    |
| any one member changed: stop, members listed, the rest intact    | the member check removed                    |
| fingerprint files go last, in path order                         | plain path order                            |
| a parent swapped for a link to outside: outside untouched        | unlink by path                              |
| an unlisted file survives, and its directory                     | the directory is removed recursively        |
| lock names, containers, and the profile always survive           | directory removal climbs past the unit      |
| a `CheckedGroup` used after its guard closed raises              | the closed check removed                    |
| `OSError` on the n-th unlink: `failed`, `removal-failed`         | the error is swallowed and counted complete |
| property: under drawn changes, only listed members ever go       | the member check removed                    |
| real Cargo recovers after each eligible unit is removed this way | a build script run unit is admitted         |

Remaining after it: the composition of 3.1.2. Recovery: revert, restoring the
harness with it.

## Acceptance scenarios

Suggested behaviour tests, each a test in the tables above rather than a new
framework:

- Given a profile with a running build, when the guard is asked for, then it
  answers `busy` and the profile is unchanged.
- Given a held guard, when `cargo build` starts, then it waits, and it finishes
  after the guard closes.
- Given a planned group that a build has since rewritten, when it is
  revalidated, then it is kept as `revalidation-changed`.
- Given a removal under way, when `cargo clean` removes the lock files, then
  nothing further is removed. (Corrected 2026-12-27: A3 promises less. The
  locks are asked before the group and before each link group of the
  fingerprint, so no fingerprint entry is removed; outputs already listed and
  unchanged may still go. A file rebuilt since has another inode, and stays.)
  (Narrowed 2026-12-27: "no fingerprint entry" holds for a loss still visible
  when the locks are asked before a fingerprint link group; one between that
  question and the unlink is not seen (A3).)

## Verification plan

Each test is written first and seen to fail (red), then made to pass, then
refactored. The invariants, each with its evidence above:

- `INV-excl`: while `current()` is true under the guard, no admitted writer
  writes in the profile (real Cargo, M1 and M2). Assumes the matrix; does not
  cover tests running, unadmitted writers, or removers that take no lock.
- `INV-all`: the guard holds every lock of the set or none (M2).
- `INV-none-made`: no lock file's existence or size changes (M2). Opening
  existing files for writing can copy up an overlay inode; this accepted
  exception is checked by comparing the acquired descriptor with its live name
  after all required opens.
- `INV-confined`: nothing outside the group's listed members changes (M4,
  property over generated targets with links, mounts faked by device, and
  interposed changes; non-vacuity: each change class must be drawn and reach
  the remover).
- `INV-same`: a removed group had, under the guard, the planned digest and last
  use (M3, M4).

Each milestone's command is `make test`, with `make cargo-witness` where a row
uses real Cargo; its evidence is the gate log and the fault run, kept in the
scratch sidecar. Faults are planted in copies of the production code, each
caught by the named test, and recorded here with the outcome. An obligation is
discharged when the test passes, its control shows the case was reached, and
its fault fails it. `flock` semantics, `openat`, and the kernel's inode
identity are assumed. No formal method is used: the schedules of a lock-free
remover cannot be excluded, and A3 states the guarantee.

## Idempotence and recovery

Each milestone is edits, tests, and a commit; revert the commit to undo it. The
probes and witnesses work below `build/` and delete their crates. The replay is
recorded with its old head and boundary before it starts.

## Revision note

2026-12-26: first draft.

2026-12-26: read through against the code at 21a7e64. Design, Interfaces,
Outcomes, and the replay boundary brought up to date.

2026-12-27: the changes asked for by assessment are recorded in the Decision
log. Progress, Outcomes, and the bases brought up to date. Status is now
COMPLETE and the roadmap entry is ticked.

### Guard review on 28 December 2026

Keep the lock order and final name check unchanged. The conditional open is
still lazy and follows both required acquisitions. Only a descriptor other than
`None` joins the held set, including descriptor zero. Separate the trial clock
deadline from the minimum counts in the release test. The moved-build witness
still selects its pattern separately for each container and now delegates
removal of its matched entries to a local fixture helper.

Compared with `ac9d52bc`, 1,125 injected guard schedules gave identical call
order, opened descriptors and outcomes, including refused and missing locks,
changed evidence and read failures. On 378 simulated interrupt histories the
trial counts, clock reads and results agreed. Both synthetic layout fixtures
preserved the same containers and writer sequence. These comparisons cover the
fixture logic only. The 78 focused guard and release tests also passed before
and after extraction, including real locks and interruptions. The comparison
did not invoke Cargo or extend the exclusion claim.

### Adopt the qualified relisting predecessor for EP-M4

The current PR120 head is ad6eda45b24f4dbc266e0c6666dba9d1b0b3dec8. It carries
the actual qualified guard predecessor and the reviewed unsupported-fingerprint
child atime repair. Its source assessment 8189581459 finds no implementation
failure in the scoped repair. Seven integrated local gates pass on Python
3.14.10: 2,920 tests, 697 optional skips and six snapshots. Exact-head CI
52550779370, Act 52550779403, mount 52550779472 and native 52550779397 pass.
The native 1.96.0/1.97.1/1.98.1/1.99.1 rows pass 121 cases each; 1.100.1 passes
133 with two documented skips; 1.94.1 supplies one negative. Stable drift was
skipped on this PR event. None of these results is installed-wheel or managed
concurrency acceptance.

Before the forward merge, reconcile the remaining inline finding 5069754790:
barred_above rechecks target markers above group roots, while member_reason
uses the listing made during revalidation inside the roots. The design now
states that exact limit, including a new internal .rustc_info.json remaining
while listed files may go. This is a truthful documentation correction, not a
new marker scan or relaxation of participating-writer protection. Product
removal, fixed planning, output-before-fingerprint order and A3 rules stay
unchanged. No live agent tree is used as a test fixture.

Forward-merge the exact current relisting tip once after the plan challenge.
Retain all newer mount/process ownership and relisting fixes; preserve both
histories in any documentation conflicts. Check that a refused provisional
listing cannot reach removal through the normal revalidation result. Run all
local gates, directed relevant controls and the pinned actual-Cargo witness
workflow on the integrated head before whole-master completeness assessment. Do
not transfer older native identities or mark current qualification complete
from the historical checkbox. Upper branches wait for this layer to stabilize.

Own pre-integration changes are bounded to this plan and 80 non-plan prose
lines in the existing design document. ExecPlans are excluded. No new source
helper, API, dependency, safety policy or implementation module is planned
here. Any actual integration defect requires its own bounded repair checkpoint
before implementation. The full source and native qualification, remaining
review threads and whole-plan verdict remain open.

Revision 2026-12-29: qualify the current predecessor/remover together, preserve
historical acceptance and correct the marker-check claim before integration.

### EP-M4 integration challenge reconciliation

Assessment 8191230811 accepts forward integration subject to explicit hand-off
controls. Add a supported positive for both legacy and per-unit layouts that
obtains CheckedGroup through ordinary planning/revalidation and actually
removes the unit. Add both refusal partitions for an unsupported direct
fingerprint child: changed original plan and matching provisional baseline with
unwitnessed-kind. No removal call is allowed on a reason; preserve the unknown
child without enumerating it or moving judged atime. These supplement the
existing hand-built adapter fixtures rather than crediting those fixtures as
normal hand-off evidence. Seed universal refusal and erroneous hand-off to show
the positive and refused oracles fail.

Map confinement classes to actual reached cases: test_group_vetoes.py covers
container, unit and package replacements; test_group_removal.py covers changed
member identities, lost guards, output/fingerprint order, per-operation errors
and interrupt one-name-ahead accounting. Existing directed cross-device cases
cover mount refusal; generated rewrite/hard-link properties are not credited as
generating fake devices. Execute these on the integrated candidate and retain
seeded controls for each claimed changed protection. Reconcile the CheckedGroup
docstring with the same above-root marker limit as the design.

The concrete challenge reveals required qualification tests, not a new safety
policy. Revise the pre-integration source budget from zero to 160 net test
lines in at most one new focused test module, four net source-docstring lines,
zero configuration and the existing 80 non-plan prose lines. ExecPlans remain
excluded. Reuse relisting_support, existing guard fixtures and the real
remover; no new helper framework or adapter. Merge before authoring these
controls so their target is the actual accepted predecessor API. If required
work exceeds these bounds, revise the plan before further implementation.

Revision 2026-12-29: adopt the independent challenge’s normal hand-off,
non-vacuity and exact marker wording requirements before the forward merge.

### Review reconciliation on 29 December 2026

The existing work is carried forward without rewriting its history in
`marathon-119-integrated`, head `9b86c70489cbea14d2bd2c6b1ab478684aed8e7c`, for
PR #119. The current published base is
`ebc5a56cb306a945cdd01dbc507c8045d5964b36` on `roadmap-1-2-3`. The original
worktree remains untouched. The scope remains roadmap 3.1.1, ADR 001 A1–A3 and
design §11.6; no command gains removal behaviour.

The independent review requests a narrower filesystem-policy seam. The accepted
architecture already makes `profile_guard` a syscall adapter, with
`AttemptPorts` above it in 3.1.2. Preserve that boundary: accept an optional
mount-table reader, called freshly for each acquisition, and isolate the
existing mount-ID/type decision in a pure function. Reuse `mount_table` parsing
and the existing accepted-type set without expansion. Do not introduce a second
syscall framework or cache mount evidence. Document the distinction between an
injectable evidence source and the higher application port.

The review also identifies unbounded fixture teardown. Before running new Cargo
witnesses, make failure and timeout paths use the existing owned-process group
stop/reap helper. Test its use with harmless owned processes. Ensure a signal
sender waiting for the first descriptor close can be stopped if an external
interrupt arrives first. No unrelated process or worktree is a test fixture.
Preserve the descriptor-release assertion and positive reclamation controls.

Proof obligations are: acquisition still takes every certified lock in its
existing order or releases all acquired descriptors; unknown mount evidence
preserves the profile; every injected mount read is fresh; missing paths map to
a false current-identity result while other read failures remain errors; and
every started fixture process is reaped on both normal and exceptional paths.
Read-only assertions concern file existence and size, with the already accepted
overlay copy-up inode exception. A hard-link busy claim applies only to two
certified lock names in the same profile, not an arbitrary external hard link.

This is one review-repair milestone, preceded by this planning checkpoint.
First record a design challenge on the actual source and the proposed seam.
Then add failing tests for the teardown histories and pure policy boundaries,
implement the repairs, and clarify the three documentation inaccuracies and
portable lock basename assertion. Keep modules below 400 lines; use existing
fixture helpers rather than unrelated abstractions. Run focused tests and
actual disposable Cargo acceptance under managed build admission, followed by
`make check-fmt`, `make typecheck`, `make lint`,
`make test PYTEST_XDIST_WORKERS=2`, `make audit`, `make markdownlint`,
`make nixie` and staged CodeScene review. A native lane that cannot execute
remains blocked. Commit and push repairs as checkpoints until the whole
milestone passes. Record per-thread evidence, reply to genuine and conflicting
findings, and request the ordinary formal review only through the existing
queue discipline. No merge is permitted while required review or acceptance
remains unresolved.

Recovery is a forward corrective commit; retain the original head and finite
scratch evidence. No owner decision is needed for these accepted-contract
repairs. Agent launches remain suspended following the owner's warning;
lead-owned CodeGraph MCP exploration and independent GitHub source challenges
provide the available planning review path.

Independent challenge
[8181682047](https://github.com/leynos/rust-cleanup/pull/119#issuecomment-8181682047)
accepts the narrower adapter seam. Required cases include duplicate accepted
mount entries, conflicting types, malformed/empty/unmatched/unreadable tables,
fresh results across acquisitions, lock disappearance between listing and stat,
and propagation of other read failures. The two-argument guard remains valid.
The pure mount-policy extraction belongs in a small feature module because the
current guard is already 396 lines. A repository sweep found the shared parser
but no equivalent profile-lock policy; the atime classifier has deliberately
different ambiguity rules and must not replace this decision.

The same challenge requires owned process-group identity before signalling,
including an exited leader whose descendant holds a pipe. The proposed fixture
rule retains the exclusive direct child unreaped until failure teardown, using
a non-reaping exit observation in the polling harness. Its reserved process ID
then prevents group-ID reuse through the signal. Successful communication may
reap normally. A caller that already reaped the child grants no later group
signal authority. Bound both communicate and direct-child wait, preserve
teardown failure rather than claiming retirement, and test timeout after the
group signal. This assumes the harness is the only child waiter and its
compiler fixtures do not deliberately escape their session. It does not prove
arbitrary descendant retirement. Confirm this ownership refinement separately
before editing fixture teardown; the independent mount-policy work is eligible.

The mount-policy checkpoint passes the ordered local gates at `98198319`: 2,750
tests, 682 optional skips and six snapshots under CPython 3.14; no new staged
CodeScene findings. The actual predecessor policy agrees on 1,530 bounded
inputs. The initial focused diagnostic run used Python 3.15; it is superseded
by the full baseline run, not passed off as baseline qualification. New tests
first failed in ten cases and passed the permission-error control; source
freshness and missing-name handling now pass. No new Cargo witness has run and
the complete review-repair milestone remains open.

Source challenge
[8181807952](https://github.com/leynos/rust-cleanup/pull/119#issuecomment-8181807952)
adds automatic-reaping and Popen interrupt controls. The
[CPython 3.14 subprocess implementation](https://github.com/python/cpython/blob/3.14/Lib/subprocess.py)
confirms that `communicate()` and `wait()` can reap after KeyboardInterrupt,
and `kill()` first polls. Therefore the new fixture-only process helper must
refuse a late group signal after either operation loses the original child.
Preserve both the original failure and any teardown failure in an exception
group. Do not infer whole-group retirement from a successful signal or child
wait alone.

Before launching a fixture, require Python's default SIGCHLD disposition and
explicitly reinstall it in that process to clear automatic-reaping flags. The
harness remains the sole waiter and signal-disposition writer. Validate that
disposition and a non-reaping own-child observation immediately before a group
signal; any unavailable, foreign or reaped identity refuses. Keep the leader
unreaped while polling and while awaiting its exit before a snapshot. After
signalling, bound communication and direct-child wait separately. Close only
the owned pipe endpoints when communication cannot finish, retain the fixture
tree and report failure. A successful ordinary completion grants no later group
signal. These assumptions apply only to controlled witness processes, not the
product cleaner or arbitrary escaped descendants.

A repository sweep found no existing equivalent of this witness-specific
non-reaping group-stop helper. The existing support file is 400 lines, so move
that I/O boundary into `cargo_witness_process.py`; keep its callers fixed to
owned Cargo fixtures. Add trapped tests first, then real harmless child/group
controls inside an independently bounded Python process. Include live and
exited-unreaped leaders, an already-reaped leader with a signal trap, automatic
or competing reaping, real communicate interruption with inherited stdout,
group-signal errors and a post-signal communication timeout. Every control
reports direct-child reaping and any unresolved descendant limit. This is
fixture robustness, not a general supervisor or additional cleaner. The
signal-sender regression also needs an independent worker deadline; a future
timeout cannot make executor shutdown bounded by itself.

The real group controls use an isolated, independently bounded worker with
Linux's process-local child-subreaper flag, so the deliberately orphaned pipe
holder is adopted and explicitly reaped. The fixed children additionally have a
kernel alarm. Final fixture recovery uses held original pidfds, never a
remembered reaped group ID. This test-only use follows the
[Linux subreaper contract](https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html);
it adds no runtime dependency or host-global setting. Ten initial trapped and
real cases passed under CPython 3.14, including actual communicate interruption
and an actual competing waiter. The descriptor-sender defect first failed its
independent deadline control, then all five descriptor cases passed. Final
baseline gates, mutation controls, source review and real Cargo remain pending.

The teardown failure boundary catches BaseException only to re-raise it, or to
aggregate it with the original failure already in flight. This permanent,
fixture-only boundary preserves both unexpected adapter errors and interrupted
teardown, rather than hiding the original operation. New TypeError and
KeyboardInterrupt fault cases fail before the correction. Default SIGCHLD
validation is shared by launch preparation and the group-signal check; it is
not a general signal policy. Keep the sender's retrying join in the active
trial frame: moving the join behind a function call exposed a real pending
interrupt at helper entry. Classification runs only after the sender is joined.

The two outer-deadline implementations now share `bounded_worker`, after a
repository sweep found no existing equivalent. The helper owns only its direct
multiprocessing child and IPC endpoints; fixed targets retain responsibility
for their nested original handles and alarms. This removes the actual copied
shutdown logic. Exact import/helper-call duplication exceptions retain their
existing follow-up; no threshold or runtime exemption is broadened.

Revision 2026-12-29: replace the remaining personal guard wording noted in
review 5085259887. This changes prose only; native evidence remains bound to
02a1d987 and no process or guard behaviour changes.

### Follow-up: group-signal failure recovery

Source challenge 8184511904 accepts the mount-policy seam and confirms all
seven original threads, but finds an additional cleanup failure: an exception
from the group signal bypasses drainage, original-child reaping and pipe
closure. Reporting that failure does not establish retirement. The current real
tests record reaping after test-only pidfd fallback, which cannot prove the
helper itself recovered. This finding blocks completion of the repair.

Before implementation, challenge this bounded repair: obtain an original pidfd
only after the controlled child/non-reaping authority checks, retain it through
the group signal, and on signal failure attempt direct-child stop via that
original descriptor. Never signal a remembered reaped PGID. Always attempt
bounded drainage and close owned streams on failure, retaining group-signal,
original-operation and recovery failures. An escaped descendant remains
incomplete teardown; direct-child recovery does not certify group retirement.
No universal descendant enumeration or process framework is introduced.

Add a real live-child group-signal-refusal case with the group boundary
explicitly injected to refuse, while actual original-pidfd stop and reaping
run. Capture the helper result before the test's final fallback, and assert
that the direct child is already reaped and its pipes closed. For lost group
authority, require zero late group signals and explicit failed teardown; record
pre-fallback status rather than crediting fallback as helper success. Retain
independent worker deadlines and the fixed child's kernel alarm.

Expected changes are confined to the existing process helper and its two
teardown test modules, at most 150 net Python lines, no new module or runtime
product change. Commit this plan checkpoint, obtain a source-plan challenge,
then use failing tests, bounded implementation, actual negative controls and
full Python 3.14 gates before the next implementation checkpoint. Native Cargo
evidence remains bound to 02a1d987 until a new exact-head run executes.

Revision 2026-12-29: record the newly evidenced signal-failure cleanup blocker
and a bounded original-handle recovery proposal. The guard policy assessment is
positive; merge and complete-plan conformance remain open.

The follow-up challenge 8184675196 accepts the proposed ownership ordering
subject to explicit failure handling. Acquire the pidfd only after original
child identity is established; a remembered PID after loss is never reopened.
If pidfd acquisition fails, retain that error and still attempt the authorized
group signal while its controlled child remains unreaped. Treat ESRCH from
group signalling as failed evidence, attempt held-child recovery if available,
and retain unknown group retirement. Interruptions enter the same recovery.

After any signal-path failure, attempt bounded communication, each owned stream
close and bounded direct-child wait independently. Aggregate all failures,
including pidfd close, without hiding interruption or the original operation. A
small test-only failure collector is confined to these recovery stages; it is
not a product port or general process framework. Close the held pidfd on every
path. Real pre-fallback assertions must be separate from final resource
custody. Add explicit acquisition/signal/drain/close/wait fault cases and
verify no original-handle or group signal follows lost authority.

Revision 2026-12-29: define acquisition failure, ESRCH, interruption and
all-stage aggregation from the accepted source-plan challenge. Implementation
and actual recovery evidence remain pending.

### Signal-failure recovery source outcome

The helper retains an original pidfd only after controlled non-reaping child
checks. Pidfd acquisition failure is retained while an authorized group attempt
still runs. Failed group signalling, including ESRCH/interruption, attempts
held-child recovery. Every pidfd close, communication, owned-stream close and
bounded wait is independently attempted; one failure propagates unchanged and
several propagate together. The original operation remains visible. Lost
authority never grants a late group signal or stale-PID open. Descriptor zero
is covered. Direct-child recovery does not prove group retirement when its
group operation failed.

The real refusal control observes helper failure, child return status and
closed pipes before any test-only fallback. Its positive path passes. Eight
initial cases failed against the prior helper. Final source passes all local
Python 3.14.10 gates: 2,777 tests, 682 optional skips, six snapshots,
formatting, types, lint, audit, Markdown/spelling and Nixie. CodeScene reports
no introduced finding. The change is 150 net Python lines across the three
planned files, within the 150-line limit; no product code or new module changes.

A first source candidate passed deterministic gates but introduced a CodeScene
complex-method finding. Before publication, separate the existing controlled
identity check into the local _require_group helper, leaving command recovery
in _signal_owned. Its scope is this test adapter only, not a new product port.
AST comparison verifies the authority and recovery bodies are unchanged across
that extraction; this is structural evidence, not a universal I/O proof. Final
gates and all controls were repeated on the refined source.

Four actual before/red/after controls remove held-child recovery, abort later
recovery stages, open a remembered PID before authority checks, and omit the
bounded wait. They produce 1/5/4/5 failures respectively. The first uses a real
harmless child and kernel alarm; fallback retains final custody, while only the
helper's pre-fallback state supplies acceptance. All source bytes restore
exactly. Controls are retained under guard-review-dec29/signal-controls-final;
pr119-signal-source-freeze.json binds final source and gate evidence.

Native Cargo evidence remains at 02a1d987 until this new exact source runs.
Independent source assessment and ordinary required checks remain outstanding;
the master plan and stack are not complete from these source results.

Revision 2026-12-29: record bounded signal-failure recovery, pre-fallback real
acceptance, full source gates, structural refinement and four controls.
Preserve native, group-retirement and whole-plan boundaries.

### Alarm-independent real-child verification

Source assessment 8185568979 accepts the repaired helper and finds a remaining
oracle gap: the six-second safety alarm can supply a reaped child during the
five-second communication interval after scheduling delay. Strengthen the
pre-fallback assertion to require return status -SIGKILL and one observed group
refusal. Remove the redundant reaped-boolean field; the original return status
already precedes fallback. The total Python repair remains 150 net lines.

A directed real-process counterexample removes held-child termination and
inserts two seconds before group refusal. The safety alarm then retires the
child before the communication deadline. The strengthened oracle rejects that
actual alarm result; a deliberately weakened non-None-status oracle accepts the
same defective execution. Original bytes restore exactly and the positive
control passes again. This falsifies the old oracle's sufficiency rather than
relying on an unobserved timing assumption. Four other recovery controls are
repeated at the strengthened source and still fail 1/5/4/5 before restoration.
All local Python 3.14.10 gates pass again: 2,777 tests, 682 optional skips and
six snapshots, with no introduced CodeScene finding.

Exact-source native run 52520990666 at f9c7907090e7d4d8a08f25f7ca4ad47e038add09
completed successfully on hosted Python 3.14.11. Pinned 1.94.1 supplies one
uncertified negative; 1.96.0, 1.97.1, 1.98.1 and 1.99.1 each pass 118 cases;
1.100.1 passes 130 with the two documented row-own extra triple-command skips.
Stable drift passes 130 with two skips, and its provisioning log reports rustc
1.101.0. It is a drift observation, not certification of a new Cargo version;
actual Cargo version text was not retained separately by this workflow. The
full retrieved log is 551,860 bytes, SHA-256
f84bb3c13fb16651b6e7dde4b1844e5b2da3d04b18dd1fa1dc04232d9cca4c7a.

The helper and production guard bytes are unchanged from that native subject;
only the real-control receipt/assertions and living documentation change here.
Do not call the native run an exact-head run for this later checkpoint or an
installed-wheel, managed-service or platform-matrix acceptance. New exact
integrated qualification and ordinary required checks remain separate.

Revision 2026-12-29: require original SIGKILL evidence before fallback,
demonstrate the alarm false-positive with a real delayed execution, and record
completed native results with exact subjects and limits.

### Reconcile the actual predecessor before guard integration

The live target ref roadmap-1-2-3 is now
92d292585d5904ec69d26708f7ea64e1b789fd5f, verified with git ls-remote. The PR's
cached baseRefOid still reports ebc5a56c; that ancestor carries PR115 but does
not contain the later PR116 checkpoint. The target name is correct, but the
current guard branch has not yet integrated its latest contents. Do not confuse
the cached base snapshot with the live predecessor tip.

PR116's 92d29258 source has recorded local gates (2,663 tests, 562 optional
skips, six snapshots), native run 52427158765 and C/P assessments 8171064256
and 8171096791. It is stable while awaiting its existing managed review queue.
Adopt it once by forward merge before moving any PR120/PR121 branch. Preserve
all original refs and histories; do not reimplement its atime repair or rebase
other branches while this layer is changing.

Inspect and resolve any overlap in the Cargo witness support using both
accepted changes. Run all integrated baseline gates in order and preserve fresh
mutation/native scope. The older exact f9c79070 run remains historical
component evidence, not acceptance of the new integrated candidate. This
reconciliation changes no guard, age, deletion or pressure safety decision. The
remaining removal milestones and whole-plan completeness stay open.

Revision 2026-12-29: distinguish the cached base from the actual target tip and
schedule one bottom-up adoption of the qualified PR116 predecessor before
restacking guarded revalidation and removal.

The forward integration is conflict-free and changes only PR116's atime
precondition witness and living plan. All seven integrated local gates pass on
Python 3.14.10: 2,781 tests, 682 optional skips and six snapshots. Staged
CodeScene reports no introduced finding. The former native run remains bound to
f9c79070; the integrated merge requires a fresh native run and current-head
checks. Guard implementation and process cleanup bytes remain unchanged.

### Adopt the current guard predecessor for EP-M3

PR119 is now source-stable at 9ce85503ab507fabb331b79209dcf6d77ab540f3, whose
tree equals integrated checkpoint d8241efe. It contains the actual PR116
predecessor 92d29258 and the reviewed guard/process-cleanup repairs. Assessment
8188062245 finds this slice consistent with EP-M1/EP-M2 source requirements and
no current Unit Architecture source blocker. The stored old assessment still
requires refresh, and formal review remains a separate merge obligation.

Its seven local gates pass: 2,781 tests, 682 optional skips and six snapshots.
Exact-head CI 52536817686, Act 52536817733, mount 52536817719 and native
52536817685 pass. The native rows retain one 1.94.1 negative, 118 positive
cases each for 1.96.0, 1.97.1, 1.98.1 and 1.99.1, and 130 with two documented
skips for 1.100.1. Stable drift was skipped on this PR event and is not claimed
as a pass.

Forward-merge that exact predecessor into this EP-M3 branch, preserving both
histories and resolving any shared-plan append conflicts by retaining their
separate evidence subjects. Do not copy old unit/revalidation code over newer
inventory, atime or guard fixes. Inspect the integrated diff against the exact
predecessor, run all gates, and refresh source and actual native evidence
before moving PR121. No roadmap task is completed by this restack. Guard
acquisition, second listing and confined removal remain separate review slices.

Revision 2026-12-29: adopt the qualified current guard tip bottom-up and retain
exact-subject evidence boundaries before fresh EP-M3 verification.

### Investigate judged directory access-time mutation in EP-M3

The integrated restack passed formatting, types and lint. Its first full test
process was interrupted with status 143 and no result; that is not a pass. The
unchanged retry completed with 2,915 passes, 697 optional skips,six snapshots
and one failure: per-unit-directory-gone in the differential fingerprint test.
Preserve both logs. The merge resolution is retained in leased recovery before
aborting the uncommitted merge so this repair plan can be committed first.

The concrete hypothesis is that _members_below records a fingerprint child that
is a directory, then enumerates it. That enumeration can advance the very
access time used by amendment A2. The next listing can therefore give
revalidation-changed before the unwitnessed-kind veto. The test currently
expects only the latter veto. Do not simply widen its accepted reasons or
suppress the test. First establish a directed enumeration trap and an actual
metadata witness; source inspection alone does not certify native atime modes.

Fingerprint child directories are always unsupported partial candidates. If the
hypothesis holds, record the child but do not descend into it: the existing
unit-kind veto must preserve the complete group. Derive fingerprint roots from
the existing layout/group-shape helper, preserving both grammars; never infer
identity by joining hashes across them. All other group members must retain the
existing held-handle traversal, device/link checks and complete manifest
behaviour. Do not open unsupported children merely to determine that they are
unsupported.

Constrain a justified fix to the existing relisting module and differential
test: at most 30 net production lines and 50 net test lines, no new module or
abstraction. Challenge the hypothesis, precedence, traversal completeness and
non-vacuity before implementation. If falsified, retain the evidence and
reassess rather than implementing the predicted fix. Restore the exact current
guard predecessor once the bounded repair is qualified. The production safety
invariants and whole-target semantics do not change.

Revision 2026-12-29: record the actual failed integrated gate and a falsifiable
atime hypothesis before any repair; no CI or acceptance is claimed from an
interrupted test run.

The actual owned-filesystem hypothesis witness confirms that as_listed advances
the fingerprint child's directory atime in both layouts. The legacy verdict is
unwitnessed-kind; per-unit gives revalidation-changed in the recorded run.
Unowned contents remain intact. This demonstrates a real observation mutation,
not a universal mount qualification. Preserve the exact before/after
nanoseconds and teardown receipt in
guard-review-dec29/pr120-atime-hypothesis.json.

### Reconcile the EP-M3 atime challenge 8188880593

The challenge confirms the mechanism and requires explicit incomplete-listing
safety, precedence and non-vacuity. Keep revalidation_verdict's root/digest/
last-use/eligibility comparisons before its member and unit vetoes. A real
planned group changed afterwards must remain revalidation-changed. A synthetic
matching baseline may reach unwitnessed-kind; these are distinct controls.

Every pruned node must remain recorded as a direct directory child of a
fingerprint root derived by group_shape. That structural fact makes unit_reason
reject the complete group; a pruned listing must never produce CheckedGroup.
Document the exception to all-descendant traversal in Listing's existing
contract and the relisting module. Do not introduce another data model or
represent unvisited links/markers as detected. No eligible supported group is
pruned. The existing supported positive must retain a complete member manifest.

Extend the enumeration trap to both layouts and debug and tri/debug profiles;
assert the unsupported child is recorded, its descendants unvisited, its actual
atime unchanged, and a supported positive produces CheckedGroup with all paths.
A separate disposable probe on the same filesystem must establish that ordinary
enumeration can advance directory atime in the native witness. If not, retain
that observation as inconclusive while the directed trap still runs.

The additional contract and control obligations justify revising this bounded
repair to 30 net production lines, 90 net test lines and 20 non-plan prose
lines, counted against 9ed8ec53. Source behaviour remains in group_relisting.py
and the existing differential test; the existing Listing docstring and
developer guide receive the truthful traversal exception. No new module, model
or weakened reason precedence is authorized. This is a test-completeness scope
revision, not permission to increase production work. Preserve the initial two
failing traps and actual moving-atime witness. Full gates and planted controls
precede source acceptance and re-integration of the actual guard tip.

Revision 2026-12-29: adopt all challenge obligations, distinguish changed plans
from synthetic baselines and bound the additional nested-profile/positive
controls and truthful Listing documentation.

### Fingerprint-child observation repair evidence

The old walk fails both initial enumeration traps and all four refined
layout/profile cases. The repair passes 104 focused differential/revalidation/
rule cases. It derives target-relative fingerprint roots before descent,
records each unsupported direct directory child without enumerating it and
retains the existing unit veto. Listing's contract now states the refused
subtree exception. Supported positives retain all 10 legacy or 8 per-unit
members. Actual changed plans report revalidation-changed before a matching
synthetic refused listing reports unwitnessed-kind. No unvisited marker/link is
claimed.

The actual disposable witness observes XFS device 2113, mount ID 678, flags
4096, rw/relatime, with the classifier's coalesced class and no unavailable
reason. A separate directory probe on that same filesystem advances from
1798468926599798849 to 1798555326597646336 nanoseconds on ordinary enumeration.
The four repaired layout/profile rows retain their exact respective initial
atimes: 1798468926604872823, 1798468926614898804, 1798468926624513735 and
1798468926633839234. Unknown contents remain intact and the owned tree is
confirmed absent afterwards. This is one actual filesystem observation, not
strictatime/noatime/platform-matrix or Cargo qualification.

Five actual before/red/after controls remove pruning, omit the veto node, prune
supported output too, bypass comparison precedence and substitute the wrong
layout grammar. They fail 4/4/4/4/2 cases respectively, all positives pass
again and exact source bytes restore. The native witness and control receipts
are retained in leased guard-review-dec29/pr120-atime-repair-witness.json and
pr120-atime-controls/receipt.json. CodeScene reports no introduced finding. The
own change is 16 net production/docstring lines, 60 net test lines and 12 guide
lines, within 30/90/20. Full gates and source assessment remain to be completed
before the guarded predecessor is integrated again.

All revised-source baseline gates now pass on Python 3.14.10: 2,877 tests, 697
optional skips, six snapshots, formatting, types, lint and dependency audit.
The final guide's extra blank line was corrected and documentation gates pass.
Repeat planted controls on the final typed nanosecond fixture; they retain
4/4/4/4/2 failures with exact helper restoration. This remains the standalone
repair source, before re-integration of the qualified guard predecessor.

The source assessment 8189581459 finds no implementation failure in the bounded
repair. Its remaining module-description improvement is adopted here: accepted
manifests are complete, while refused pruned listings have provisional
manifests. The Listing contract and recorded-child veto retain that
distinction. Re-integrate exact guard tip
9ce85503ab507fabb331b79209dcf6d77ab540f3, freshly verified against the remote
ref. Preserve both documentation histories and the new atime repair; fresh
integrated gates and native evidence follow.

The integrated source passes the complete local Python 3.14.10 suite: 2,920
tests, 697 optional skips and six snapshots, plus formatting, typechecking,
lint and dependency audit. Merge-concatenation whitespace was corrected and
final Markdown/spelling/Nixie gates pass. CodeScene has no introduced finding.
The Python source remains frozen for this qualification. New exact-head native
Cargo and ordinary required checks are still required before stack acceptance.

Integration gate discovery: the new hand-off test duplicated the existing
unsupported-child arrangement. Reuse policy survey found no shared fixture for
that exact shape. Extract its private directory/write/old-atime arrangement
into relisting_support.fingerprint_child, shared by the two test modules; keep
their verdict and traversal assertions independent. The directory is explicitly
private (0700). This bounded fixture extraction fits the 160-line test
allowance; it introduces no product abstraction or generic framework. The two
exact new/modified test modules and existing support module are the fixture
helper's only intended consumers. All prior failed gate logs remain.

EP-M4 integrated local qualification now passes all seven gates on Python
3.14.10: 2,984 tests, 697 optional skips and six snapshots. The directed suite
passes 95 cases; the final shared-fixture hand-off/differential subset passes
38 cases, including six normal hand-off partitions. Four actual faults fail
2/4/4/2 intended assertions: universal refusal, verdict bypass, unsupported
child enumeration and no actual removal. Positive runs before/after and exact
helper restoration are recorded in guard-review-dec29/pr121-handoff-controls/
final-fixture/receipt.json. Earlier duplicate-setup lint failures are retained;
the private shared fixture and actual wrapped directory-call observations
remove that duplication without suppression. New exact-head hosted/native
qualification and whole-master assessment remain pending. No installed-wheel,
managed concurrency or universal race-freedom claim follows.

### Whole-plan assessment: independent confinement oracle

Assessment 8192128686 of rc-121-whole-master-1 finds no confirmed production
defect, but INV-confined is not fully verified. The generated property derives
removed files from the remover's completed list and records only unlink
basenames. It cannot independently detect an unlisted same-basename file
removed through the wrong parent. Directed replacement tests do not discharge
that generated obligation. Whole-plan clearance remains pending.

Repair the existing generated property with private unlisted sentinels created
after the checked listing, including same-basename siblings inside the unit,
outside the unit and outside the target but inside the disposable fixture root.
Snapshot their identities and bytes independently; intentional intruders change
listed members only and are accounted for separately. Observe actual unlink
parent descriptors with fstat plus final names, checked against the original
allowed parent identities. Compare actual remaining listed paths with reported
completion separately. Do not derive confinement from completed. Preserve A3's
original-directory-handle race limit; no universal pathname race freedom is
claimed. Keep a real positive removal and all existing generated
rewrite/replacement/hard-link schedules.

Seed an actual wrong-parent same-basename unlink in the disposable fixture. The
parent-identity and sentinel checks must reject it for their intended reasons,
independently of completed-list accounting; repeat positive/restored controls
and preserve exact helper bytes. Requalify the complete candidate. No
production policy or API change is authorized by this repair.

The prior 160-net-test-line allowance covered the normal hand-off controls but
missed this independent oracle obligation. Revisit decomposition rather than
weakening it: keep the correction in the existing 159-line generated-property
module, with one narrowly scoped observation fixture and one explicit positive
regression. Survey found before_call observes positional names only, so it
cannot provide the required parent-descriptor evidence; reuse the actual
system-call adapter seam and retain that helper elsewhere. Document any private
observation helper's scope in the developer guide. Estimate 95 additional test
lines on top of the current roughly 95 net test-fixture lines; revise the own
qualification allowance to 210 net test lines, zero configuration, four net
source-docstring lines and 80 non-plan prose lines. No new module or generic
framework. This is a concrete verification repair to the whole accepted plan,
not a reduction of its obligations.

Revision 2026-12-29: record the independent confinement-oracle gap and bounded
repair before implementation. The preceding exact e07 qualification remains
valid for its own source; it does not prove the missing oracle.

Oracle implementation discovery: deriving the missing-file set in input order
is not evidence of unlink order. Hypothesis shrank this test-oracle mistake to
[(0, fingerprint), (1, output)] with no intruder. Preserve it as the named
fingerprint-first-input positive regression. Derive actual removal order from
observed unlink calls filtered by independent final path absence, and compare
that set to reported completion separately. No production defect was found.

The repaired generated suite now includes explicit reached rewrite, replace and
hard-link intruders plus two input-order positives. Four actual faults each
fail one intended assertion: wrong-parent same-basename unlink, that same fault
with parent checking disabled (independent sentinels catch it), false
completion and universal refusal. Positives pass before/after each and all
source/test bytes restore. Receipts: guard-review-dec29/pr121-confinement-
controls/receipt.json. Full final gates and candidate reassessment remain open.

The independent-oracle repair passes all seven local gates on Python 3.14.10:
2,989 tests, 697 optional skips and six snapshots. CodeScene reports no
introduced finding. The final frozen/slotted observation fixture repeats all
four seeded controls, each with one intended assertion failure and restored
positive runs; final hashes match the qualified test bytes. Final receipt:
guard-review-dec29/pr121-confinement-controls/final-slots/receipt.json.

The generated module is 253 lines; its own repair adds 94 net lines, keeping
the complete integration qualification test delta below 210. Production source
is unchanged from e07. Existing contract-search and native receipts retain that
exact source boundary. Publish the repair milestone, inspect the new
candidate's actual hosted checks and native rows, then request a renewed
whole-master assessment. The assessment and review remain open; no whole-plan
clearance, command integration or roadmap completion is inferred.
