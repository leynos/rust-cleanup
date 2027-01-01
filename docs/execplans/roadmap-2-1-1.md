# 2.1.1 Add the reusable target inventory

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE (approved 2026-12-25; replayed above 1.3.2)

Branch: `roadmap-2-1-1`, a layer of a stack: `roadmap-1-2-2`, then tasks 1.3.1
to 1.3.4, then this task.

Roadmap item: `2.1.1` in `docs/roadmap.md`.

`EP-M1` is tests only and is built on `f68e5e9`, the tip of the 1.2.2 layer.
`EP-M2` waits until the ordering and isolation properties of 1.3.3 (its
`EP-M2`) are accepted. The finished branch is `roadmap-2-1-1-r1`, replayed
above 1.3.2 (`0152338`), and published as `roadmap-2-1-1`. On 2026-12-27 the
stack was replayed onto main, and commit names below are those of before that
replay. Since 2026-12-31 the boundary is main at
`8e21d97be3b533f369033dd2d341a19b4a74fa5a`, which carries 1.3.2 (#106).

## Purpose / big picture

`rust-cleanup` deletes whole Cargo build directories ("targets") that have not
been written for long enough. To decide, it walks each target once and takes
the newest file modification time (`mtime`), ignoring Cargo's cache marker
`CACHEDIR.TAG`. Call that value the target's *activity*.

A later task (2.1.2) will also remove old *groups* (the files of one compiled
item) from targets that stay in use. It needs to see the files in each target,
with their identities and access times (`atime`). Walking every target a second
time would double the cost of planning on a host that is already short of space
and busy.

After this task, planning walks each target once through an *inventory*: a walk
that yields the activity as before and can hand every entry it sees to a
collector. Task 2.1.2 supplies the collector. No decision, report, or output of
the command changes. A maintainer can see this by running `make test`, where
new tests compare the new planning with a frozen copy of today's walk and count
the directory listings.

"Once" is about planning, not admission: a target admitted through the
partial-output fallback is also surveyed by discovery, which lists it again, as
before (design §11.4).

This is the first production change of the combined-cleanup feature.

## Constraints

- Every whole-target decision is unchanged: which targets are protected and why,
  which are planned, their order, and the counts.
- Planning lists each directory of an accepted target exactly as often as today:
  once for activity.
- The deletion pass reads activity again, as today. It compares the two values
  for equality, so both reads must give the identical number for an unchanged
  target.
- A caller's injected `activity_getter` keeps working. No second walk of the
  host is made behind it (design §11.4).
- The inventory opens no path of a target's build output. (Reworded 2026-12-26;
  this first said that no file content is opened, which was too broad.) The one
  thing it reads, as the walk before it did, is rust-cleanup's own holding
  marker, `.rust-cleanup-holding`, and only in a directory whose name starts
  with `.rust-cleanup-removing-`, to tell whether the directory is held
  content. No Cargo file is opened. A valid holding directory is not offered to
  the collector; a half-marked one is entered, so its marker is offered after
  that read. A read leaves an access time as it was or sets it to the moment of
  the read, never earlier. So a past one can only move forward, and one dated
  in the future becomes the present: the file then counts as used just now, not
  as long unused. The same holds for an output file that someone has
  hard-linked to a marker, because the two share an inode; nothing else in the
  build output has its access time renewed.
- No new dependency, no new command-line option, no change to a persisted
  format, and no change to reporting.
- `rust_cleanup/sweep.py` is at the 400-line module limit and must not grow.
- Branch history stays linear. Nothing is pushed by the implementer.
- The repository is public: no host names, user names, or home paths.

## Tolerances (exception triggers)

The comparison base is main at `8e21d97be3b533f369033dd2d341a19b4a74fa5a`,
which carries 1.3.2 (at first the task 1.3.3 layer). Limits are net lines
(`git diff --numstat`, additions minus deletions), excluding this file.

| Category      | Paths                            | Limit |
| ------------- | -------------------------------- | ----- |
| Production    | `rust_cleanup/`                  | 180   |
| Test code     | `tests/`                         | 1,220 |
| Documentation | `docs/`, `README.md`             | 60    |
| Configuration | `Makefile`, `pyproject.toml`, CI | 3     |
| Files         | all counted paths                | 21    |

D6, D7, D13, D16 and D17 set the limits. The first estimate was about 70 net
production lines and 350 test lines; the limits leave about a third for review.
Earlier tasks in this repository overran test limits repeatedly (1.1.2, 1.2.1,
and 1.2.2, the last from 1,800 to 2,600 lines), mostly from checks that review
asked for, so the test limit is the generous one. Also stop and report when:

On 2026-12-26 the tests of the first review round took the test code from 1,009
to 1,101 lines, taken under the desk's standing rule that review work may pass
a test limit by up to a fifth. The second round's two tests took it to 1,162
and the third's case to 1,165 under the same rule; production is then 172 of
180, and 174 with the module headers of D16, which also sets 21 files.

- any existing test needs a changed assertion;
- the new and frozen walks disagree on any tree for a reason other than the
  stated race (see `INV-projection`);
- the listing count differs from the base on any tree;
- the default baseline workload's peak resident memory or total time is worse
  by more than a quarter in three repeats out of three, against the base
  measured on the same machine in the same session;
- a gate fails after three attempts.

## Risks

- Risk: the new walk differs on an unusual tree (symbolic links, holding
  directories, unreadable or vanishing entries), and a target is deleted that
  today would be kept. Severity: high. Likelihood: low. Mitigation: one
  traversal, a differential property against the frozen old walk over generated
  trees that contain each of those cases, and planted faults.
- Risk: the planning and deletion reads differ by rounding or by which call
  read the time, so every target is kept as "changed". Severity: medium.
  Likelihood: low. Mitigation: `INV-revalidate`, a real deletion in the test.
- Risk: the collector interface does not give 2.1.2 what it needs, and the walk
  is reopened later. Severity: medium. Likelihood: medium. Mitigation:
  `INV-reusable` rebuilds the pinned corpus selections from collected entries
  alone.
- Risk: layers below change `Planner`'s constructor users (task 1.3.3 adds
  `tests/planner_doubles.py`), so a rebase conflicts. Severity: low.
  Likelihood: high. Mitigation: the change is one keyword argument; fix it in
  the rebase.

## What this needs from 1.3.2 and 1.3.3

None of these layers checks how activity is *measured* from a tree: the 1.3.3
plan says so for its eligibility property. This task proves that itself. What
it needs from below is a guard on the decisions made *from* the measured value,
so that a slip in the planner's wiring shows.

From 1.3.2 (contracts), only those on `rust_cleanup/reclaim.py::is_eligible`:

- unknown activity is never eligible;
- an age equal to the cutoff is kept;
- the empty-target value, negative infinity, is eligible.

The contracts on the pressure predicates are not needed: this task does not
touch them.

From 1.3.3 (properties), its milestone for ordering and isolation (its
`EP-M2`), with the in-memory planner in `tests/planner_doubles.py`:

- `INV-eligible`: a target is planned exactly when its activity is known and old
  enough; ties are fixed by path; unknown activity is counted;
- `INV-permute`: the order targets are found in does not change the plan;
- `INV-isolate`: one filesystem's targets do not affect another's.

Its pressure (`INV-latch`, `INV-recover`) and scan-root (`INV-roots`)
properties are not needed. Nothing from 1.3.4 or 1.3.5 is needed. The roadmap
orders 2.1.1 after 1.3.2 and 1.3.3 only.

Note for ordering the layers: `INV-eligible` and `INV-permute` build candidates
directly and do not pass through `Planner.snapshot`, which is the method this
task changes. `INV-decisions` below covers that method.

## Progress

- [x] (2026-12-25) Plan drafted.
- [x] (2026-12-25) Plan approved, with P1 to P5 and the conditions below.
- [x] (2026-12-25) `EP-M1` frozen walk, differential property, and listing count
  on the base. Random trees alone (200 examples, no named ones) found each of
  the six walk faults in five runs of five: following directory links, not
  following file links, counting the marker, counting directory times, entering
  holding directories, and treating an error as empty. The listing test rejects
  a second walk.
- [x] (2026-12-26) Branch replayed onto 1.3.3 at `fefbda5`; old head and
  boundary recorded.
- [x] (2026-12-26) `EP-M2` inventory walk and planner wiring. Random trees alone
  found eight walk and collector faults in five runs of five; examples reject
  six wiring and consumer faults.
- [x] (2026-12-26) `EP-M3` collector proof, measurement, documentation, roadmap
  checkbox. The corpus selections are rebuilt from one walk's entries with the
  tree removed; walks that hand over no directories, or that renew access times
  first, each fail seven of the twelve trees.
- [x] (2026-12-26) Branch replayed above 1.3.2 (`4945bff`); gates and planted
  faults run again, then moved onto `0152338`, which changes documents only.
  One conflict, in `tests/planner_doubles.py`: its sweep double now takes a
  host, and passes it through `inventory_getter`. The two properties of this
  task gained rows in `docs/verification-inventory.md`.
- [x] (2026-12-26) First review round: the access-time constraint reworded and
  tested (the collecting walk opens only holding markers); a falsey injected
  activity source now ignored by planning as by deletion; the collector's
  "once" and the opening summary qualified. Against `0152338`: production 169
  net lines, tests 1,101, documentation 29, 18 files.
- [x] (2026-12-26) Second review round: the access-time guarantee stated for a
  marker hard-linked to an output, with a test; the activity source chosen once
  for both passes; the files limit set to the 18 that D15 granted. Against
  `0152338`: production 171 net lines, tests 1,162, documentation 29, 18 files.
- [x] (2026-12-26) Third review round: the access-time guarantee corrected for a
  time in the future, which a read sets back to the present; the test covers
  that case and failed under the earlier wording. Production 172, tests 1,165.
- [x] (2026-12-26) Baseline repeated at `0152338` and `22d6419`, and the
  real-Cargo witnesses run in CI there. The repository layout, which still said
  that the command uses no contract record, corrected, and the two test helpers
  described in the developers' guide.
- [x] (2026-12-27) Replayed onto main with the stack. The leftover
  `deadline=None` settings are removed; line counts are unchanged. Final gate
  run: `make fmt`, `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`,
  `audit` and `test` all pass, the tests on four workers
  (`PYTEST_XDIST_WORKERS=4`): 2,159 passed, 513 skipped.

- [x] (2026-12-28) Replaced the planning probe's method assignment with
  the event port. Required an observed boundary in both dry runs. The focused
  suite passed 33 tests, including 200 generated trees and 30 generated sweep
  decisions. Each of the four changed test files scored 10.00 in the local
  CodeScene checks. With the event name changed to a missing name the
  observation failed. An extra listing in the default run failed the count
  before planning ended and left it unchanged after planning ended.
- [x] (2026-12-31) Only `None` selects a default port (D18): the activity
  source in `25ef0a33`, all three ports through `run.chosen` in `7ed48253`,
  with the sweep module kept within its line limit in `cc2b19cb`.
- [x] (2026-12-31) Two vacuous checks repaired after a review (D19), then a
  third (D20).

## Surprises & discoveries

- (2026-12-25) `rust_cleanup/artefact_contracts.py` already defines
  `TargetInventory`, and `rust_cleanup/activity.py::partial_inventory` already
  turns an adapter's answer into one. Neither is used by the command yet.
- (2026-12-25) A target admitted through the partial-output fallback is walked
  twice today: once by `rust_cleanup/fallback_survey.py` to judge it, and once
  for activity. A target recognized by its marker or layout is walked once,
  because discovery does not descend into what it accepts.

- (2026-12-25) The listing counts are higher than "twice": with an activity
  source that reads nothing, a dry run still lists most directories of a
  fallback-admitted target twice, and its top directory three times. The
  activity walk adds exactly one listing to each, and `INV-listings` pins both.

- (2026-12-26) The full local `cargo-witness` run for `EP-M1` did not pass: 461
  passed, 2 skipped, 2 failed. Both failures,
  `test_every_prefix_the_protocol_leaves_is_recovered[1.99.1-build]` and
  `[1.100.1-build]`, hit the 600-second test timeout inside their loop of real
  builds on a loaded machine; no assertion failed. It is not one of the commit
  gates, `EP-M1` changes nothing under `rust_cleanup/`, and CI runs the target
  per toolchain. The cause is load on the local machine: a later local rerun of
  the 1.99.1 case timed out again with a load average between 50 and 90, while
  CI passed both tests on the same code (run 51819196979 at `f68e5e9`),
  completing the whole 1.99.1 witness in 96 seconds and the 1.100.1 one in 115.
  The local run still counts as not passed.

## Decision log

P1 to P5 were approved on 2026-12-25. For P5, design §11.4 and the roadmap's
"one ordinary planning traversal" must both say that the fallback survey is
admission, so that nobody reads the claim as covering it (`EP-M3`).

Conditions of the approval:

- C1. An exception from a collector propagates. The walk calls the collector
  outside every `try` that handles `OSError`, so it never reads as unknown
  activity; a test uses a collector that raises `OSError`.
- C2. When activity becomes unknown partway, a caller can tell that the entries
  the collector was given are not the complete set. The docstring states it and
  `INV-collect` covers it.
- C3. The record says which planted faults random data alone finds, without the
  named examples. Following directory links, counting the marker, and treating
  an error as empty must be among them.
- C4. `make baseline` runs only in separate worktrees made with `git donkey`,
  base and head one after the other, never together. No tracked file is
  restored in the working checkout.

- P1. One traversal. The inventory walk lives in `rust_cleanup/activity.py`, and
  `inspect_activity` becomes that walk with no collector, so planning and the
  deletion pass cannot drift apart. The alternative, a second walk for the
  inventory beside the old one, keeps the old code untouched but leaves two
  definitions of activity.
- P2. 2.1.1 collects nothing in production. The walk offers each entry to an
  optional collector, and 2.1.2 supplies one, with its record types and memory
  bounds. The alternative is to record entries now. That reads and holds data
  nothing consumes, and it would fix a record shape before 2.1.2 has settled
  what it needs (change time and link count are not in
  `artefact_contracts.Member` today). With P2, the reuse claim is proved by test
  (`INV-reusable`), not asserted.
- P3. `Planner` takes `inventory_getter`, which returns a `TargetInventory`, in
  place of `activity_getter`. `Reclaimer` keeps `activity_getter`: the deletion
  pass wants one number and reads it afresh.
- P4. The frozen copy of today's walk stays in `tests/` until 2.1.2 is merged,
  as the reference for equivalence. It is test code, not a second production
  path.
- P5. The fallback survey is counted as part of admission (discovery), not as
  the planning traversal, and is left as it is. Folding it into the inventory
  would move an admission decision, with its own reads and safety rules, into
  this behaviour-preserving change. `INV-listings` includes a fallback-admitted
  target and requires its count to be what it is at the base. It was ruled that
  the claim does not cover the survey.

- D6 (2026-12-25). The test limit is raised from 500 to 900 net lines; the file
  limit stays at 11. The first estimate was low: the `EP-M1` files alone came
  to about 440 lines. The walk decides what is deleted, so the tests are kept
  rather than cut. Existing helpers are reused before new ones are written
  (`planner_doubles.py`, `deletion_support.py`, `sweep_events.py`,
  `upstream_corpus_support.py`). If the estimate below passes 900, work stops
  for a ruling.

  | Test file (`tests/`)                       | Estimate | Milestone     |
  | ------------------------------------------ | -------- | ------------- |
  | `legacy_activity.py` (deleted after 2.1.2) | 55       | `EP-M1`       |
  | `activity_trees.py`                        | 200      | `EP-M1`       |
  | `test_inventory_equivalence.py`            | 90       | `EP-M1`, `M2` |
  | `listing_probe.py`                         | 50       | `EP-M1`       |
  | `test_planning_listings.py`                | 80       | `EP-M1`       |
  | collector and adapter tests                | 130      | `EP-M2`       |
  | decision and revalidation tests            | 130      | `EP-M2`       |
  | reuse proof over the corpus                | 90       | `EP-M3`       |
  | changes to existing callers                | 15       | `EP-M2`       |
  | Total                                      | 840      |               |

- D7 (2026-12-25). The configuration limit is raised from 0 to 3 lines, for one
  duplication allow entry: `rust_cleanup/activity.py` with
  `tests/legacy_activity.py`, whose repetition is the point of the frozen walk.
  Removal step, after 2.1.2 is merged: delete `tests/legacy_activity.py`, the
  comparisons that use it, and the allow entry in `pyproject.toml` in one
  change, so that neither outlives the other. A second entry, for one shared
  `mkdir` line, was refused; `tests/activity_trees.py` was reshaped instead.

- D8 (2026-12-26). Without a collector the walk makes exactly the earlier
  calls: `Path.stat` for each file. The plan had it read `lstat` first and
  follow only links, but an existing test injects a failure into `Path.stat`,
  and leaving the calls alone is the stronger equivalence. A collector costs
  one extra `lstat` for each file, and one for the target and each directory in
  it, which 2.1.2 may remove.
- D9 (2026-12-26). The collector takes `os.stat_result | None`. `None` reports
  that something at that path could not be read; the entries are the complete
  set only if no such call is made (C2). It covers the case activity cannot
  signal: a directory whose own status cannot be read.
- D10 (2026-12-26). `INV-decisions` as planned could not catch its own planted
  faults: both dry runs pass through the same planner lines. Each plan is now
  also held against the drawn ages.
- D11 (2026-12-26). Three existing callers of `Planner` change one keyword
  (`planner_doubles.py`, `test_planning_queries.py`,
  `test_planning_leases.py`); no assertion changes.

- D12 (2026-12-26). After `EP-M2` the live walk and the frozen copy no longer
  match as duplicates, so the allow entry of D7 is removed and the branch
  changes no configuration. The removal step after 2.1.2 is then only the copy
  and the comparisons that use it.

- D13 (2026-12-26). Tolerances exceeded at the end of `EP-M2`, awaiting a
  ruling before `EP-M3`. Against `fefbda5`: production 166 net lines (limit
  150; 53 lines of code and 95 of docstring more than before); 13 files (limit
  11; three existing `Planner` callers were not counted, and `EP-M3` adds about
  four more); tests 866 net lines (limit 900), so the reuse proof takes them to
  about 960. Ruled the same day: 180 production lines, 1,000 test lines, and 17
  files, with nothing cut. This closes D13.

- D14 (2026-12-26). The frozen walk shares `entered_directories` and
  `CACHEDIR_TAG` with production. `rust_cleanup/holding.py` is therefore not to
  be changed in 2.1.1; a need to change it stops the work.

- D15 (2026-12-26). After the replay, against the 1.3.2 layer: production 166,
  tests 1,009 (limit 1,000), documentation 29 (limit 60), 18 files (limit 17).
  The read-through's named example adds the lines, and the eighteenth file is
  `docs/verification-inventory.md`, which a test now requires to list each
  property. Both limits granted by the desk on 2026-12-26: 1,009 test lines and
  18 files.

- D16 (2026-12-26). Three descriptions still said that the command uses none of
  the contract records: `docs/repository-layout.md` and the headers of
  `artefact_contracts.py` and `artefact_vocabulary.py`. Correcting them makes
  21 files. Granted by the desk on 2026-12-26, with the 1,165 test lines of the
  review rounds; the test of a link's own status, asked for by a pre-merge
  check the same day, makes them 1,190.

- D17 (2026-12-28). The test changes already used all 1,190 lines. The
  review allowance rose to 1,220 for the event sink, the boundary assertion and
  separate reporting of Hypothesis coverage. The tests now use 1,210 lines
  against `d1371a4b`. The planning probe reuses `RecordingSink` and stops
  counting at the first `filesystem_decision` start. Both targets share one
  synthetic filesystem, so this start follows their entire plan and precedes
  any reclamation.
- D18 (2026-12-31). Only `None` selects the default activity, usage, and
  identity sources, as `CleanupRun` documents, through `run.chosen`. The
  selection by truth came from the layer below; a review found that it
  discarded a falsey source. The command injects none, so its decisions do not
  change. Review work took production to 195 net lines (180), test code to
  1,266 (1,220) and files to 23 (21), each past its limit by less than a fifth;
  documentation is at 40 of 60. The lead accepted these figures. Date/Author:
  2026-12-31, implementer.
- D19 (2026-12-31). A review found two checks that could pass without checking
  anything. `INV-decisions` compared the order in `deleted_paths`, which a dry
  run leaves empty; it now requires `planned_deletions` to equal the whole
  order that the drawn ages give. The entries check of `INV-projection` was
  skipped whenever the walk reported something unread; a readable tree must now
  be reported complete. Planted faults, each rejected: eligible targets sorted
  newest first, or not sorted; a walk that always reports something unread, or
  never does. The production code needed no change. Date/Author: 2026-12-31,
  lead.

- D20 (2026-12-31). The next review found that `INV-decisions` checked only the
  filesystem records it was given, so a planner that returned none in both dry
  runs passed. The records must now be exactly the filesystems drawn, and each
  must count every target drawn on it. Planted faults, each rejected: no
  groups; only the first group; only the first target of each group. The count
  of entry kinds is 13, not 14 as first recorded: the empty tree is a named
  example, and a superuser draws 12, because no directory is unreadable to one.
  Date/Author: 2026-12-31, lead.

- D21 (2027-01-01). The layer landed with 25 files changed besides this plan,
  against the 23 of D18. The two more are the users' guide and the v0.1.0
  migration guide, which review asked for. Accepted. Date/Author: 2027-01-01,
  lead.

## Surprises after `EP-M2`

- (2026-12-26) One full `make test` run failed: a workload-baseline test hit the
  30-second timeout inside `os.mkdir` with a load average of 113. It passed
  alone in under two seconds, and in the next full run.

## Outcomes & retrospective

Planning now takes each target's activity from the inventory walk. No decision,
report, or output of the command changed; a library caller's falsey source is
now used (D18). The evidence is that a differential property against the frozen
walk, a listing count, and dry runs held against drawn ages all agree. A
collector is offered every entry, and nothing collects yet.

One `make baseline` on each side (three repeats each), in separate worktrees on
one machine under other work, on 2026-12-31. The base is `e0ff0d1`, whose tree
is that of main at `8e21d97`; the head is `0115aa0`, whose production code is
that of the finished branch. The sides ran twenty minutes apart: a first
attempt at the head recorded nothing, because the tool refuses uncommitted
changes.

| Figure (median of three)      | Base          | Head          |
| ----------------------------- | ------------- | ------------- |
| `planning_scans`, every run   | 1001          | 1001          |
| `process_scans`, every run    | 101           | 101           |
| Peak resident memory, KiB     | 34048         | 34304         |
| Total seconds                 | 16            | 17            |
| Total seconds, each run       | 10, 35, 16    | 17, 23, 10    |
| Seconds to first removal      | 0.9           | 1.4           |
| First removal, each run       | 0.9, 1.0, 0.9 | 1.4, 8.8, 0.7 |
| Load average, start to finish | 19.9 to 16.6  | 22.4 to 15.5  |

The times vary up to twelvefold between repeats of one revision, so no
difference in them is a finding. The claim rests on the equal counts, which do
not depend on load, and on memory, which is within 1%. No tolerance is met. Two
earlier pairs, `0152338` with `22d6419` and `fefbda5` with `c2226f8`, gave the
same counts, and equal or similar memory.

The faults planted before 2026-12-31 were not repeated after that day's changes
to `sweep.py` and `run.py` (D18), which concern how a port is chosen, once for
each sweep, and not the walk.

The real-Cargo witnesses passed in CI on `22d6419` for every pinned
toolchain.[^1]

[^1]: [Run 51932949247](https://github.com/leynos/rust-cleanup/actions/runs/51932949247).

Against `fefbda5` the finished change is 166 net production lines, 1,000 test
lines, 27 documentation lines, no configuration, and 17 files: within the
limits of D13, the test limit exactly.

Lessons: a differential test whose two sides share the code under change cannot
catch a fault planted there (D10), and test line estimates for work that
decides deletion were less than half of the outcome.

## Conformance basis

- `docs/roadmap.md` task 2.1.1 and `docs/design-doc.md` sections 6, 11.4, and
  11.7, at commit `f68e5e9`.
- ADR 001, `docs/adr-001-combined-target-and-artefact-cleanup.md`, at the same
  commit.
- Prerequisites: 1.1.2, 1.2.2, 1.3.2, and 1.3.3 are complete below this
  branch.

| Requirement (roadmap success text)                 | Milestone | Evidence         |
| -------------------------------------------------- | --------- | ---------------- |
| `REQ-marker`: marker exclusion keeps its behaviour | `EP-M2`   | `INV-projection` |
| `REQ-empty`: empty targets keep their behaviour    | `EP-M2`   | `INV-projection` |
| `REQ-errors`: errors keep their behaviour          | `EP-M2`   | `INV-projection` |
| `REQ-adapter`: injected adapters keep theirs       | `EP-M2`   | `INV-adapter`    |
| `REQ-one-walk`: one planning traversal per target  | `EP-M2`   | `INV-listings`   |
| `REQ-shared`: design §11.4, one inventory for both | `EP-M3`   | `INV-reusable`   |

Design §11.4 also gives the inventory the supported profiles and group
snapshots. Those arrive with 2.1.2, whose success criteria name them.

## Context and orientation

`rust_cleanup/activity.py::inspect_activity(directory)` is today's walk. It uses
`os.walk`, which does not enter symbolic links to directories. It skips
*holding directories* (a removal's temporary directory, recognized by
`rust_cleanup/holding.py::entered_directories`). For every other file name,
except `CACHEDIR.TAG` at any depth, it takes `stat().st_mtime`, which follows a
symbolic link to a file: a link to a newer file elsewhere counts, and a
dangling link makes the result unknown. Any listing or `stat` error makes the
result unknown. Directory times are not counted. An empty target gives negative
infinity.

`rust_cleanup/planning.py::Planner.snapshot` calls `activity_getter` once per
resolved target and builds a `TargetCandidate`. `rust_cleanup/sweep.py` chooses
`run.activity_getter or discovery.newest_mtime` and gives it to both the
planner and `rust_cleanup/reclamation.py::Reclaimer`, whose checks call
`rust_cleanup/reclaim.py::revalidation_failure`. That keeps a target whose
value differs from the planned one.

Root discovery lists directories too, to recognize targets. This task does not
change it.

`tests/upstream_corpus_support.py` holds a test-only grouping of units for the
pinned corpus `docs/design/upstream-corpus.json`. `tests/sweep_events.py`
counts a sweep's directory listings through Python audit events, which cannot
be removed once added, so counting runs in a child process.

## Plan of work

### `EP-M1` Freeze today's behaviour (tests only)

Add `tests/legacy_activity.py`: the body of `inspect_activity` at the base,
copied verbatim, with a comment naming the commit. Add
`tests/activity_trees.py`, a Hypothesis strategy that writes trees holding:
files with drawn times (ties and future times included), nested directories,
`CACHEDIR.TAG` at several depths, links to files inside and outside the tree,
dangling links, links to directories, a named pipe, holding directories with
and without a valid marker, and an unreadable directory (skipped when the tests
run as the superuser). Vanishing entries are injected by making `os.stat` and
`os.lstat` raise for a drawn path.

Add `tests/test_inventory_equivalence.py` comparing the frozen walk with
`inspect_activity`, and `tests/test_planning_listings.py`, which runs a dry-run
sweep in a child process with an audit hook, once with the default activity
source and once with a constant one, and requires the difference in listings to
be each directory of each accepted target exactly once.

Both pass on the base. To show that they can fail, plant each fault listed
below in a scratch copy and record the result. End state: the current behaviour
is pinned, and nothing in production has changed.

### `EP-M2` The inventory walk

In `rust_cleanup/activity.py`, add:

```python
type Collector = cabc.Callable[[Path, os.stat_result | None], None]


def inventory_target(
    directory: Path, collect: Collector | None = None
) -> TargetInventory:
    """Walk a target once, giving its activity and each entry to ``collect``."""
```

It returns `TargetInventory(directory, newest_mtime)`, with
`unavailable=PreservationReason.INVENTORY_UNAVAILABLE` and no groups, since
none are extracted yet. An uncertain walk gives `newest_mtime=None`.
`inspect_activity` returns the same walk's result as an `ActivityInspection`.

Activity is read by the same calls as before (D8). With a collector the walk
also reads each entry's own status with `lstat`, directories included. A call
with no status says that something could not be read (D9).

Add `inventory_getter(activity_getter)`: given `newest_mtime` it returns
`inventory_target` (as first planned, this was given `None`); otherwise a
function that builds `partial_inventory` from the adapter's answer and walks
nothing. Change `Planner` to take `inventory_getter` and use `newest_mtime`. In
`sweep.py`, build it from the source the sweep already chose,
`self.activity_getter`, so that it is chosen once for both passes; the deletion
pass is unchanged.

Red first: a test that `Planner.snapshot` accepts `inventory_getter`, and the
collector tests, fail before the change. The `EP-M1` tests must pass unchanged
after it. Add the decision comparison (`INV-decisions`) and the real-deletion
case (`INV-revalidate`).

### `EP-M3` Prove reuse, measure, document

Add to `tests/test_upstream_corpus.py`'s neighbourhood (a new module if it
would pass 400 lines) the `INV-reusable` test. Measure as below. Update design
§11.4 to say which part exists, the developers' guide, and the roadmap checkbox.

## Concrete steps

Run from the worktree root, one at a time:

```bash
make check-fmt && make lint && make typecheck && make audit && make test
make markdownlint && make nixie && make sweep-witness
RUST_CLEANUP_CARGO_WITNESS=required make cargo-witness
```

For the measurement, on a committed tree, at the base and again at the head, in
one session on one machine:

```bash
make baseline
```

It appends to `docs/design/cleanup-baseline.json`, so run it in two further
worktrees, one at the base and one at the head, one after the other (C4). Keep
the two records in the evidence directory: they are observations for the
review, not part of the change.

## Validation and acceptance

```gherkin
Feature: Planning walks each target once through an inventory

  Scenario: whole-target decisions are unchanged
    Given targets that are old, recent, empty, and unreadable
    When a dry run plans them
    Then the protected targets, their reasons, the planned order, and the
      counts equal those made from the frozen walk

  Scenario: an injected activity source is not walked behind
    Given an activity source that answers from memory
    When the sweep plans a target
    Then no directory of the target is listed

  Scenario: an unchanged target is still deleted
    Given an old target that nothing touches
    When the sweep runs
    Then it is deleted and not reported as changed
```

These are exercised by pytest; no BDD runner is added.

## Verification plan

### Invariants

- `INV-projection`. For every tree, `inventory_target(t).newest_mtime`,
  `inspect_activity(t)`, and the frozen walk agree, unknown included. Method:
  differential Hypothesis property over `tests/activity_trees.py`, with named
  examples for each entry kind. It can fail because the frozen copy does not
  share the new code. Planted faults: follow links to directories; do not
  follow links to files; count the marker; count directory times; enter holding
  directories; treat an error as empty. Each must be rejected. `event` labels
  are read by hand from `--hypothesis-show-statistics`, and nothing enforces
  them; the named examples are what guarantee each class. All 13 kinds were
  drawn in the run of 2026-12-31. Residual gap: a change made between the
  `lstat` and the `stat` of a link.
- `INV-listings`. Planning lists each directory of each accepted target once
  for activity, and no other directory because of this task. Method:
  audit-event counts in a child process, compared as multisets with the
  constant-source run and with the same test run at the base. Both probes must
  observe the planning boundary. Planted fault: a second walk; a walk with a
  collector that lists again. The baseline's `planning_scans` must be equal
  before and after on the same workload.
- `INV-decisions`. For targets on up to two filesystems, a dry run through the
  production default and one through the frozen walk as `activity_getter` give
  equal protections, reasons, planned order, and counts, in each mode. Method:
  Hypothesis over real trees with injected usage, clock, and build detector.
  Both runs share the planner, so each plan is also held against the drawn ages
  (D10). A named example has eligible, recent, unknown, and tied targets, so
  those cases are run whatever is drawn. Planted fault: the planner reads the
  walk's time of the wrong target, or drops unknown.
- `INV-adapter`. With an injected `activity_getter`, planning calls it once per
  target, lists nothing in the target, and supplies no groups. The source is
  chosen once for both passes, and only `None` selects the default (D18), so a
  falsey source, or one whose truth changes, serves both. Method: examples,
  sweeps with such sources, and the listing count.
- `INV-revalidate`. An unchanged old target is deleted, with production defaults
  for both reads. Method: one real sweep over a temporary target. Planted
  fault: the planning value is rounded.
- `INV-collect`. A collector is offered the status of every entry the walk
  reads, once each. A path can also bring a notice of an incomplete read, as a
  dangling link does: its `lstat` status is offered, and following it fails. A
  failure of the extra directory reads does not change the activity. Method:
  examples with injected failures.
- `INV-reusable`. For every corpus tree, the selections of design §11.2
  computed from collected entries alone equal the recorded ones, with no
  further listing or `stat` of the tree. Method: parameterized over the corpus;
  the helper is given no paths to the filesystem. Planted fault: the walk hands
  over no directories, or `atime` from after a read.

### Axioms (trusted, not verified here)

- For a file that is not a symbolic link, `lstat` and `stat` report the same
  times.
- `os.walk` and `os.stat_result` behave as documented; neither `lstat` nor
  listing a directory renews a regular file's `atime`.
- CPython raises an audit event for each directory listing.

No formal proof or symbolic search is planned. The obligations are about real
filesystem trees, which CrossHair cannot explore.

## Measurement

Three figures matter, each at the base and at the head:

1. Listings per target, exact, from `INV-listings`. This is the roadmap's
   "one ordinary planning traversal".
2. `planning_scans` and `process_scans` from `make baseline`, which must be
   equal.
3. Peak resident memory and time to first removal from `make baseline`. These
   vary with load, so they are reported with the load, and only the tolerance
   above stops work.

## Idempotence and recovery

Every step can be run again. The tests write only below temporary directories;
`make baseline` removes what it generates. Each milestone ends in one commit,
so a failed milestone is dropped by returning to the previous commit on a
scratch branch for comparison and re-doing it; history that has been shared is
not rewritten.

## Interfaces and dependencies

`rust_cleanup/activity.py`: `Collector`, `inventory_target`, `inventory_getter`.
`rust_cleanup/planning.py`: `Planner.inventory_getter` replaces
`Planner.activity_getter`. `CleanupRun` and the public package are unchanged.
No new dependency.

## Artefacts and notes

Evidence goes in the repository's scratch sidecar under
`evidence/roadmap-2-1-1/`: gate logs, planted-fault results, listing counts,
and the two baseline records.

Revision note, 28 December 2026. The planning measurement now uses the event
port. Its direct method replacement and type suppression are gone. Coverage
reporting moved out of the two generated checks, with the same assertions and
examples. After integrating `936a83ff` from 1.3.2 into `c57351b2`, the local
formatting, type, lint, audit, Markdown, spelling and Nixie checks passed. The
two-worker test suite passed 2,141 tests and skipped 542. The session test
directory was removed. The pinned verifier confirmed 33 claims in 128 seconds
and returned both expected negative controls. The missing event and extra
planning listing still failed their probes, while a listing after planning was
accepted. CodeScene gave the four repaired test files 10.00. The warnings in
`artefact_contracts.py` and `sweep.py` were identical on `936a83ff`. This
integration did not repeat the separate Cargo witnesses or workload comparison.
The receipts above identify the earlier revisions.
