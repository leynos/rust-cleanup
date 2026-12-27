# 1.3.5 Generate histories of the whole-target sweep

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE (approved at `19c04f5`, before the replays)

Branch: `roadmap-1-3-5`, created from `roadmap-1-3-3` at `8dc42fb`, replayed
onto `4709722` and `fefbda5`, and then onto `roadmap-1-3-4` at `4678347`. On
2026-12-27 it was replayed with the stack onto main; the head of the replayed
`roadmap-1-3-4` is now the comparison base, and commit names below are those of
before that replay. History stays linear: nothing is merged into it.

Roadmap item: `1.3.5` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` deletes whole Cargo build directories ("targets"). It first
plans, per filesystem, which targets are old enough and unprotected, then
reclaims them oldest first, checking each again just before deleting it.
Between those two moments a build can start, a lock can be taken or a file can
be written. A deletion can fail, and a reading of disk usage can fail. Between
one sweep and the next, only the saved pressure mode carries over.

After this task `make test` generates such histories and runs the real planner
and reclaimer through them, against ports held in memory. A maintainer who
weakens a protection, the stop at recovery, or what a sweep saves, sees a test
fail with a short history. The cleaner's behaviour does not change.

A _port_ is an interface the sweep calls instead of touching the machine
itself, such as "is this lock held?". A _state machine_ test is one where
Hypothesis, a library that generates inputs and shrinks a failing one, chooses
a sequence of actions and checks rules after each.

## Constraints

- Tests and documentation only. Nothing under `rust_cleanup/` changes.
- A property that finds a real defect keeps the shrunk history as a named
  failing test; work on that point stops and it is reported before any
  production change.
- The planner and reclaimer are the production ones. Their constructors are
  called only in `tests/planner_doubles.py`, so that roadmap 2.1.1 changes one
  support module and no test of this task.
- No filesystem, subprocess or clock use inside a generated history.
- No new dependency. Modules stay at 400 lines or fewer, functions take at most
  four arguments, and Ruff suppressions use `# ruff: ignore[...]`.
- Do not touch `tests/contracts/`, `scripts/`, workflows or tool pins, or the
  test modules of task 1.3.4.
- The repository is public: no host names, user names or home paths.

## Tolerances (exception triggers)

The comparison base is the tip of the layer this branch is replayed onto,
`origin/roadmap-1-3-4` (at first `8dc42fb`). Count with
`git diff --numstat <base>..HEAD -- . ':(exclude)docs/execplans/'`; lines are
additions minus deletions.

- Test code: more than 1,650 net lines (raised from 1,300; D7, D10, D12,
  D13, D15).
- Files: more than 11, or 12 with `pressure_strategies.py` (D14).
- Documentation: more than 40 net lines.
- Production code or lock file: any change. Configuration: more than 4 lines,
  all in `[tool.vulture]` (D10).
- Attempts: three failed attempts at one gate.
- Run time: a new test that typically takes more than 5 seconds on a loaded
  machine, or ever more than 10 (D13).

Count before committing each milestone. If the lines so far plus the estimate
for what remains exceed the limit, stop before writing more.

Estimate, from the sizes task 1.3.3 actually reached (141 to 240 lines a
module, a quarter of them docstrings); it had estimated 600 lines and wrote
1,125:

| File under `tests/`             | What it holds                              | Net lines | Milestone |
| ------------------------------- | ------------------------------------------ | --------- | --------- |
| `planner_doubles.py` (extended) | a `Host` of port answers, dry-run switch   | 70        | `EP-M1`   |
| `history_world.py`              | the facts, the ports, checks at deletion   | 240       | `EP-M1`   |
| `history_rules.py`              | the reference rules from the design        | 190       | `EP-M1`   |
| `history_strategies.py`         | facts, interruptions and readings          | 100       | `EP-M1`   |
| `test_sweep_interruptions.py`   | one-sweep property and its named histories | 180       | `EP-M1`   |
| `test_sweep_histories.py`       | the state machine and its coverage floor   | 250       | `EP-M2`   |
| Total                           |                                            | 1,030     |           |

The limit leaves a quarter above the estimate for review. `EP-M1` should end
near 780 lines.

## Risks

- Risk: the reference rules become a second copy of the reclaimer and share its
  mistakes. Severity: high. Likelihood: medium. Mitigation: the safety checks
  at the moment of deletion do not use the rules at all, and the rules are
  written from the design and users' guide, over facts, with their own spelling
  of each reason token.
- Risk: an interruption lands on a target the sweep was never going to delete,
  so the post-planning checks are rarely reached. Severity: high. Likelihood:
  high if drawn blindly. Mitigation: interruptions name a position in the plan,
  not a target, and are applied after planning.
- Risk: most generated targets are protected at planning and nothing is
  deleted. Severity: medium. Likelihood: high. Mitigation: facts default to
  unremarkable and a history begins with targets just past a cutoff on both
  filesystems.
- Risk: the coverage floor fails by chance. Severity: medium. Likelihood: low.
  Mitigation: record which classes each of at least 200 rounds misses and set
  the round limit so the bound on a run missing any of them is below one in a
  million.
- Risk: task 2.1.1 changes `Planner`. Severity: low. Likelihood: certain.
  Mitigation: see `Overlap with roadmap 2.1.1`.

## Progress

- [x] (2026-12-25) Reconnaissance and draft plan.
- [x] (2026-12-26) Plan approved by the desk; branch replayed onto `4709722`.
- [x] (2026-12-26) `EP-M1` world, reference rules and the one-sweep property.
  All 19 planted faults failed the property with an assertion, five runs out of
  five, with no `@example`; the unfaulted copy passed first in the same run. A
  planted violation failed in the first round; an unreachable class was
  reported after all eight. 1,219 net test lines. All eight gates passed (1,993
  tests, 513 skipped, four workers). Because lint and type fixes followed the
  five-run pass, all 19 were run once more on the final code, and all failed
  with an assertion.
- [x] (2026-12-26) `EP-M2` state machine over several sweeps. All seven planted
  faults (the four of the pass and the three of the saved mode) failed it with
  an assertion, five runs out of five, after the unfaulted copy passed. 1,442
  net test lines, 2 of configuration, 5 of documentation. A failing history
  prints as its configuration and the rules called, with each sweep's script. A
  type fix followed the five-run pass; all seven were run once more on the
  final code and failed with an assertion.
- [x] (2026-12-26) The desk accepted `EP-M1` and asked for more in the floor.
  Both properties now demand a dry run that planned a removal, and the machine
  also demands four classes that need several sweeps: a mode held from earlier
  readings that removes what this sweep alone would keep; a saved mode that
  outlives a failed reading and steers the next sweep; a target kept by one
  sweep and removed by a later one; and a replaced path removed as the new
  target. All are judged from the list of readings and the sweeps' records.
  Over 100 rounds each, the worst class was missed by 7 (one sweep) and 23
  (machine). Faults "a dry run deletes" and "a dry run saves its mode" were
  added to the one-sweep list; each failed it five times out of five. All 21
  one-sweep faults and, five times each, all seven machine faults failed on
  this code with an assertion. 1,479 net test lines.
- [x] (2026-12-26) Replayed onto `4678347`; `git range-diff` showed all five
  commits unchanged, and both new "Metrics export" bullets are kept.
- [x] (2026-12-26) `EP-M3` documentation: the design section 9 table, the
  developers' guide, the roadmap checkbox and the inventory rows below.
- [x] (2026-12-26) The desk accepted `EP-M2` and defined two machine classes:
  a target offered or protected in an earlier real sweep and removed later, and
  a failed reading followed by a sweep that used the mode saved before it. Both
  are counted from the sweeps' records. Over 100 rounds each the worst class
  was missed by 2 (one sweep) and 26 (machine).
- [x] (2026-12-26) Six findings of the plan assessment on the pull request,
  each confirmed against the code and fixed. The second judge now compares the
  one sequence of targets offered and of removals attempted. A protection
  arising after planning counts only when the interruption changed an
  unremarkable fact, and the two held-mode classes only when the held mode
  selected a target the reading alone would not. The first judge checks for a
  failed reading in every mode. Histories use a stopped clock and build their
  configurations without the loader's file read. The machine records an event
  for each class.
- [x] (2026-12-26) Measured again. One sweep: 203 rounds, 22 classes, worst
  missed by 15; bound 1.6e-7 at 8 rounds. Machine: 228 rounds, 28 classes,
  worst missed by 45; bound 4.5e-7 at 12 rounds. Each bound is the sum over the
  classes of `p**rounds`, where `p` is the class's one-sided Clopper-Pearson
  upper limit at a joint 95%. It assumes that rounds are independent draws with
  the same miss rates, and it covers the measured strategies and code only.
- [x] (2026-12-26) On the final code all 21 one-sweep and 7 machine faults
  failed with an assertion, one run each. The two faults from the assessment
  failed five runs out of five. A reversal of attempts narrow enough to have
  passed before is caught every time by a named history, and by random sweeps
  in two runs of five; an extra reread is caught by both properties.
- [x] (2026-12-26) The 2.1.1 check: only `tests/planner_doubles.py` had to
  change; see `Overlap with roadmap 2.1.1`.
- [x] (2026-12-26) A test holds that a second round draws afresh from the CI
  profile, and fails with `derandomize=False` removed. Under CI both properties
  print a `@reproduce_failure` line, and applying it repeated the failure of
  each. The 1.3.3 properties that use the moved drawing draw the same 2,000
  configurations in the same order as before, and all their planted faults
  failed them again, five runs out of five. 1,620 net test lines.
- [x] (2026-12-26) The second assessment on the pull request: the replaced-path
  class counted a target replaced before any sweep saw it. It now needs an
  earlier sweep to have seen the path with a lower inode, and the
  kept-then-removed class needs the same inode in both sweeps. The sweep kept
  critical by a saved mode must now have selected a target its reading alone
  would not. The machine runs up to 18 rounds (D15). Measured again over 216
  rounds, 28 classes: worst missed by 69; bound 1.6e-7.
- [x] (2026-12-26) On the final code all 21 one-sweep and 7 machine faults
  failed five runs out of five, each by a judge and none by a missing class.
  The two faults from the first assessment failed five out of five: the extra
  reread by both properties, the narrow reversal by its named history every
  time and by random sweeps in none of these five (two of five in an earlier
  set). 1,631 net test lines.
- [x] (2026-12-26) The third assessment on the pull request: the two targets of
  the named histories had one activity time, so their order was a tie broken by
  path; the second is now newer. The fault table gained the planner's and the
  reclaimer's faults of D4. The plan was read once against the code. Run times
  on the final code, five runs at a load of 33 to 50: one sweep 1.9 to 5.9
  seconds (median 2.3), machine 2.0 to 7.2 seconds (median 4.1). 1,640 net test
  lines.
- [x] (2026-12-27) Replayed onto main above the replayed 1.3.4 layer, and the
  leftover `deadline=None` setting removed. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` and `test`
  all pass, the tests on four workers (`PYTEST_XDIST_WORKERS=4`): 2,042 passed,
  513 skipped. Net test lines, from `git diff --numstat` against the 1.3.4
  layer: 1,639.

## Surprises & discoveries

- (2026-12-26) Under CI Hypothesis loads its `ci` profile, which sets
  `derandomize`, so every round of the floor loops was the same draw. The extra
  rounds did nothing there and no false-failure figure applied. Both floor
  checks now set `derandomize=False`.

- (2026-12-26) The tests as first published passed, five runs of five, with a
  fault that reverses a normal sweep of two targets whose older removal fails:
  deletions and failures were compared as two lists.

- (2026-12-25) When the first usage reading fails, the filesystem's diagnostics
  keep `exit_reached` true and set `recovery_unavailable`, so the sweep does
  not report unresolved pressure for it. Design section 8 says this path can
  return 0, so the rules expect it; it is not treated as a defect.

- (2026-12-26) Hypothesis examples within one run are correlated: a class
  reached by 9% of examples was missed by 3 runs of 40, far more often than
  independent draws would allow. A single run of any practical size cannot
  promise the floor.

- (2026-12-26) The first machine never reached two of the new classes often
  enough: its targets were all far older than every cutoff, so a mode held from
  earlier readings removed nothing extra (missed by 20 rounds of 20). Targets
  are now added just past a cutoff, and replacement and unreadable activity are
  drawn more often.

- (2026-12-26) At a load average of about 33 the machine test took between 1.4
  and 5.4 seconds over six runs, because the number of rounds needed varies.
  One run in six was over the 5-second line under `Tolerances`. Halving the
  examples of a round would only add rounds, so it was left and reported; see
  D13.

- (2026-12-26) At a load average of about 90, one fault run failed on
  Hypothesis's `too_slow` health check after a single input took 135 seconds to
  generate; a repeat passed through normally in 16 seconds. It is taken as a
  host stall. No health check is suppressed.

## Decision log

- D1 (2026-12-25): two layers, as the roadmap asks. A plain `@given` property
  covers one sweep with interruptions, which needs no history. The state
  machine covers only what depends on history: the saved mode, targets left by
  a failure or protection and met again, protections that are later lifted, and
  a dry run followed by a real sweep.
- D2 (2026-12-25): drive `Planner` and `Reclaimer` directly, not
  `cleanup_scan_roots`. The roadmap names those methods, and the sweep's state
  saving synchronizes files, which made a property of task 1.3.3 hit the test
  timeout. The harness repeats the orchestrator's order (snapshot every
  filesystem, then plan and reclaim each in `filesystem_sort_key` order), and
  that order itself stays unchecked here.
- D3 (2026-12-25): interruptions happen only after planning and after each
  deletion attempt. The design claims nothing about a change between two checks
  of one candidate, so there is nothing to assert there.

- D4 (2026-12-26): approval conditions. A class counts towards the floor only
  when the sweep's own record shows that it happened. The module states how
  class frequencies were measured and the chance of a false failure. Both
  judges compare against the world's own facts and the targets as discovered,
  never against values the planner or reclaimer handed back. Two faults are
  added: the planner alters a candidate's activity, and the reclaimer reports a
  deletion it did not make. A failing history must print readably, and one
  shrunk failure is shown to the desk. The 2.1.1 check in `EP-M3` waits until
  the desk says which branch lands first.

- D5 (2026-12-26): the one-sweep property runs rounds of 200 examples until
  every class has been reached, up to 8 rounds, in place of one larger example
  count. Rounds are independent, so the false-failure chance is the chance that
  one class is missed by all eight. Over 100 runs of 200 the worst class was
  missed 3 times; even at three times that rate the chance is below one in a
  million. A passing run normally takes one round.

- D6 (2026-12-26): test-line tolerance reached before `EP-M1` was committed.
  1,338 net lines against 1,300 with both modules written and formatted; the
  lint fixes still owed (no `assert` in support modules, one complexity and one
  local-variable limit) are expected to bring it to about 1,380. Work stopped;
  awaiting the desk.

- D7 (2026-12-26): the desk raised the test limit to 1,450 and dropped
  nothing. Conditions: the rounds serve class coverage only; the world module
  is split by responsibility (`history_facts.py` holds the plain data,
  `history_world.py` the ports and the first judge), a twelfth file being
  allowed; the judges return described differences and the tests assert them;
  each fault run uses a new directory and confirms the unfaulted copy first;
  nothing is killed by pattern.
- D8 (2026-12-26): `EP-M1` and `EP-M2` are committed separately. The machine
  module is the only file `EP-M2` adds, so `EP-M1` needs no invented state.
- D9 (2026-12-26): production receives a copy of each candidate list, and
  neither judge reads those lists: they read the facts as the sweep started and
  the ports' own record, which production is never given.

- D15 (2026-12-26): the stronger kept-critical class is taken, since the bound
  stays under one in a million with 18 rounds. At 12 it was 3e-5. A round stops
  the loop once the floor is complete, usually after two or three, so the limit
  costs nothing on a passing run. The desk raised the test limit to 1,650.

- D13 (2026-12-26): after the plan assessment the desk raised the test limit
  to 1,620 and accepted 10 seconds under load for a new test.
- D14 (2026-12-26): building configurations in memory copied the drawing in
  `pressure_strategies.py`, which the duplication gate rejects. That drawing is
  now one strategy, `thresholds`, used by both. It makes a twelfth file, which
  the desk granted.

- D12 (2026-12-26): this layer lands below 2.1.1, so the check against 2.1.1
  belongs there. The desk raised the test limit to 1,520.

- D11 (2026-12-26): the machine runs up to twelve rounds, in place of eight,
  because its floor grew. At 26 misses in 100, twelve misses of one class have
  a chance below one in ten million.

- D10 (2026-12-26): Vulture reports the machine's rule methods as unused. The
  desk approved `ignore_decorators` in `[tool.vulture]`, in place of four names
  that would have hidden any helper so named. With the pinned Vulture 2.16 it
  matches `@rule` and `@initialize` with their arguments, and an undecorated
  unused method in the same class is still reported. The test limit may reach
  1,480 if needed.

## Outcomes & retrospective

One property searches single sweeps whose facts change between planning and
removal, and one state machine searches histories of sweeps. No production
defect was found. Against the constraints at the end: 1,639 net test lines of
1,650, 2 lines of configuration of 4, 12 files, documentation within 40 lines,
and no change under `rust_cleanup/`.

The estimate of 1,030 test lines was low by nearly half; the two judges and the
coverage floor took most of the difference. A floor of classes that span sweeps
is only as good as the generator: the first machine could not reach two of them
at all, which counting showed and a passing run had not.

What neither covers: changes between two checks of one target, every real
operating-system race, real lock, lease and mount behaviour, discovery, the
state file and the orchestrator's ordering.

Row for the inventory that roadmap 1.3.1 adds in
`docs/verification-inventory.md`. Its completeness test reads every `@given`
function, nested ones included, so this row is required once 1.3.1 is below.
The state machine is not a `@given` function, and a table row for it would fail
that test: describe it in prose, and change the inventory's statement that
there is no `RuleBasedStateMachine`.

| File and property                                         | Asserts                                                                                                        | Uncovered                                                                      |
| --------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| `sweep_interruptions`: `each_sweep_satisfies_both_judges` | Removals are allowed at their instant; the outcome matches the design; each target ends in exactly one account | Changes between two checks of one target; real races, locks, leases and mounts |

Prose for the machine: `test_sweep_histories.py` holds one
`RuleBasedStateMachine`, which applies the same two judges to every sweep of a
history, including the saved mode carried between sweeps. It leaves uncovered
what the row above does, and the loading and saving of the state file.

## Context and orientation

- `rust_cleanup/planning.py`: `Planner.snapshot` builds candidates from
  resolved targets; `Planner.plan` picks the mode and keeps a candidate only if
  its activity is known and old enough and no build, lock or lease protects it.
- `rust_cleanup/reclamation.py`: `Reclaimer.reclaim` takes each planned
  candidate's lease, runs the checks in `rust_cleanup/deletion_checks.py`,
  deletes, rereads usage, and stops once a reading is strictly below the
  watermark or a reading fails. `record_outcome` reports recovery and
  `persist_mode` saves the mode unless this is a dry run or usage failed.
- `tests/planner_doubles.py` builds both over in-memory ports with fixed,
  unremarkable answers. `tests/pressure_strategies.py` draws valid
  configurations, readings beside each watermark and ages beside each cutoff,
  and states the hysteresis rule over a whole history (`latched_mode`).

## Conformance basis

- `docs/roadmap.md` task 1.3.5 and `docs/design-doc.md` sections 5, 6, 8, 9.1
  and 12, at `8dc42fb`.
- `REQ-generated`: generated changes in build, lock and activity evidence,
  usage and dry-run selection.
- `REQ-protect`: protected targets are preserved.
- `REQ-recover`: the pass stops after observed recovery.
- `REQ-isolate`: filesystem outcomes stay isolated.
- `REQ-shape`: simple sequences first, a state machine only for
  history-dependent gaps; real planner and reclaimer; recording ports.
- `REQ-honest`: shrunk regressions are kept, and modelled interleavings are
  distinguished from operating-system races.

Trace: `REQ-generated`, `REQ-protect`, `REQ-recover` to `EP-M1` and `EP-M2`
(`INV-safe`, `INV-complete`); `REQ-isolate` to both (`INV-isolate`);
`REQ-shape` to D1 and D2; `REQ-honest` to `INV-complete` and `EP-M3`.

## Verification plan

### What is modelled

The _world_ is plain data with no production logic:

- two filesystems, each with the readings its next sweep will see;
- up to four targets on each, a target having an age (or unknown activity),
  and these facts: build (free, active, uncertain), Cargo lock (free, held,
  unknown), lease (free, busy, unknown), replaced path, lost Cargo evidence,
  scope (inside, link, outside), mount (none, present, unknown), and whether
  its deletion fails;
- the clock, and the mode each filesystem should have saved, kept as the list
  of first readings of the sweeps that were allowed to save.

The ports read the world, so a change to the world is what the sweep sees next.

State machine rules:

1. `set_up`: draw a valid configuration and put two or three targets
   just past a cutoff on each filesystem.
2. `add_target`: up to the limit of four.
3. `change_fact`: change one fact of one target, or lift all that protect it.
4. `pass_time`: advance the clock past or short of a cutoff.
5. `sweep`: draw whether it is a dry run, each filesystem's first reading
   (which may fail) and later readings (which may fail), and two to six
   interruptions, each a fact change at a position in a plan, applied after
   planning or after the deletion attempt before that position. Before drawing
   them the rule tops each filesystem up to two unprotected targets, where
   there is room, so that a sweep has work.

Bounds: 2 filesystems, 4 targets each, 20 steps a history, 50 histories a round
and up to 18 rounds, two to six interruptions a sweep, readings from 0 to 100
or failed. The one-sweep property uses the same world and `sweep`, with two to
four targets on each filesystem, their facts drawn at once, 200 examples a
round and up to 8 rounds.

### How the model stays independent

Two separate judges are used.

The first judge looks only at the world at the instant a port is called, and
uses no reference walk. The recording deleter puts a violation on the record,
which the test asserts is empty, unless: the sweep is not a dry run; the lease
is held by the sweep; the target has no protective fact; its activity is what
planning saw and is older than the cutoff; and no reading taken for this
filesystem in this sweep has failed or been strictly below the watermark. The
lease port records that every lease taken is released.

The second judge, `history_rules.py`, predicts the whole outcome from design
sections 5, 6, 8 and 12 and the users' guide: the mode (by `latched_mode` over
the saving sweeps' first readings), the plan and its order, each preserved
target's reason as a literal string, deletions, failures, unprocessed targets,
the recovery verdict and the saved mode. It imports no production function and
no production reason constant.

### Invariants

- `INV-safe`: every deletion satisfies the first judge.
- `INV-complete`: each filesystem's outcome equals the second judge's, so
  nothing eligible is silently kept.
- `INV-account`: in every sweep each target of a filesystem ends in exactly one
  of preserved with one reason, deleted, failed, unprocessed, or planned by a
  dry run.
- `INV-state`: after a sweep the saved mode of each filesystem is the model's;
  a dry run, a failed first reading and a failed reread change none.
- `INV-isolate`: interruptions, failures and readings aimed at one filesystem
  do not alter the other's outcome. This follows from `INV-complete`, whose
  rules take one filesystem at a time.

`INV-account` is checked by `history_rules._account` from the sweep's own
records and the ports' calls, without the prediction, so it holds even if the
prediction is wrong.

Methods: `INV-safe`, `INV-complete`, `INV-account` and `INV-state` by the
one-sweep property in `tests/test_sweep_interruptions.py` and by the machine in
`tests/test_sweep_histories.py`.

### Proof that histories are not empty

By construction: a history starts with targets just past a cutoff on both
filesystems, facts start unremarkable, and interruptions name positions in an
existing plan.

By a floor that can fail: the machine test counts classes across all its
histories and asserts after the run that each occurred. A run that never
reached a class fails, whatever else passed. `hypothesis.event` records the
same labels for the statistics. The classes are:

- a deletion; a stop at recovery with candidates left;
- each reason for which planning keeps a target;
- each protective fact arising after planning (build, lock, lease, activity,
  replaced path, evidence, scope, mount);
- a failed deletion followed by another attempt, and one after which recovery
  was observed;
- a failed reread; a failed first reading; a dry run that planned a removal;
- two filesystems ending one sweep differently.

The machine adds six that no single sweep can show. Each needs the thing named
from an earlier sweep:

- a dry run followed by a real sweep;
- a saved mode that alone kept a later sweep critical, and made it select a
  target its own reading would not;
- a mode held from earlier readings that removed such a target;
- a failed reading, then a sweep that used the mode saved before it to select
  such a target;
- a target kept by a real sweep and removed by a later one, at the same path and
  inode;
- a path an earlier sweep saw, replaced and then removed as the new target. A
  dry run counts as having seen it, since it examines the target as a real
  sweep does; nothing about a path is carried between sweeps either way.

The one-sweep property asserts the same floor for the classes that need no
history.

### Planted faults

Each is planted in a copy of the tree under the scratch directory, run five
times, and must be caught five times; an unfaulted copy must pass. All but the
reversed-attempts fault are found by the generated properties alone, with no
named history. A survivor means the generator is strengthened or the gap is
reported, not that the fault is dropped from the list.

| Planted fault                                                | Caught by     |
| ------------------------------------------------------------ | ------------- |
| the pass goes on after recovery                              | both          |
| a failed deletion is not followed by a reread                | both          |
| a failed deletion ends the pass                              | both          |
| a failed reread does not stop the pass                       | both          |
| each of the seven pre-deletion checks removed, one at a time | single sweeps |
| an unknown lease is treated as acquired                      | single sweeps |
| the lease is released before the deletion                    | single sweeps |
| planning ignores the lock probe; planning ignores builds     | single sweeps |
| an unmeasurable filesystem's candidates are planned          | single sweeps |
| the planner alters a candidate's activity, two ways          | single sweeps |
| the reclaimer reports a removal it did not make              | single sweeps |
| a dry run deletes                                            | single sweeps |
| a dry run saves its mode                                     | both          |
| a failed reread still saves the mode                         | histories     |
| the saved mode is ignored on the next sweep                  | histories     |
| attempts reversed when the older of two removals fails       | a fixed sweep |
| an extra reread that fails in normal mode                    | both          |

"Single sweeps" is the one-sweep property and "histories" the machine: 21
faults are planted against the first and 7 against the second. The last two
rows came from the first assessment and are counted apart from those. An extra
reread that fails in normal mode is caught by both properties. Attempts
reversed when the older of two removals fails is narrow: a named history
catches it, random sweeps only sometimes.

Each named history was also run alone, five times, against the fault its name
is about: the build check removed (`late-build`), a failure ending the pass
(`failed-removal`), a failed reread not stopping it (`failed-reread`), the pass
going on after recovery (`recovery`), the reversed attempts
(`normal-older-fails`) and the extra normal-mode reread (`normal-no-reread`).
Each failed five times out of five, after the unfaulted copy passed.

### Gaps of task 1.3.3 this closes, and those it leaves

Closed: failed and unmeasurable readings over sequences; failed deletions; dry
runs; builds, locks, leases, activity, identity, evidence, scope and mounts
changing after planning.

Left: changes between two checks of one candidate, and every real
operating-system race; real lock, lease and mount behaviour; fractional
timestamps and measuring activity from a tree (2.1.1 covers the latter);
discovery, scan roots that are unreadable or loop, leftovers of stopped
removals, receipts and telemetry content, saving and loading the state file,
concurrent sweeps, and the orchestrator's own ordering.

### Axioms (trusted, not verified here)

- Hypothesis runs rules as documented and `run_state_machine_as_test` returns
  after all histories.
- The in-memory ports honour the protocols in `rust_cleanup/reclaim.py`.

## Run time under load

Every history is in memory, with no per-example deadline. Task 1.3.3's
in-memory properties took under 1 second each on a quiet machine and under 2
seconds at a load of about 30 on 32 processors, for up to 300 examples of up to
four sweeps. Each round of the machine here has 50 histories of 20 steps. Each
new test must take typically under 5 seconds and never over 10, measured with
`--durations` at a load of at least 30. Both generated tests carry a 300-second
timeout mark in place of the suite's 30 seconds; the load observed while
planning reached 63. No health check is suppressed; if one trips, the generator
is made cheaper.

## Plan of work

`EP-M1`: extend `tests/planner_doubles.py` with a `Host` value holding the port
answers (its defaults are today's) and a dry-run switch; add the world, rules,
strategies and `tests/test_sweep_interruptions.py`. Plant the one-sweep faults.
The existing 1.3.3 tests must pass unchanged.

`EP-M2`: add `tests/test_sweep_histories.py`. Measure class frequencies, set
the example count, plant the remaining faults.

`EP-M3`: the design section 9 table (one row added, two updated), a paragraph
in the developers' guide, the roadmap checkbox, the inventory rows and every
gate.

Production code is not changed, so there is no failing-first stage in the usual
sense: the red step for each property is its planted fault. Each milestone ends
in one commit with focused tests and gates passing; recovery is to discard the
uncommitted files.

## Concrete steps

```bash
UV_PYTHON=3.14 uv run pytest tests/test_sweep_interruptions.py tests/test_sweep_histories.py \
  --durations=5 --hypothesis-show-statistics
```

Gates, one after another through the shared gate queue: `make fmt`, `check-fmt`,
`lint`, `typecheck`, `markdownlint`, `nixie`, `audit`, and `test` with
`PYTEST_XDIST_WORKERS=4`.

## Validation and acceptance

`make test` passes with the two new modules. Each planted fault is caught as
above. Every class meets its floor.
`git diff --name-only <base>..HEAD -- rust_cleanup` is empty.

## Dependencies on other tasks

From 1.3.3 (below this branch): `tests/planner_doubles.py` and
`tests/pressure_strategies.py`.

From 1.3.4: no code and no fixture. Its properties cover configuration, state
decoding and telemetry, which no history here touches, and its one production
change is in the StatsD renderer. The roadmap orders it first; this plan only
needs that order when the branch is replayed, and may be implemented before
1.3.4 finishes. From 1.3.2: nothing.

If task 1.3.1's `docs/verification-inventory.md` is below this branch at
replay, add the row and the prose under `Outcomes & retrospective`.

## Overlap with roadmap 2.1.1

Task 2.1.1 lands above this one and changes `Planner`'s constructor there: it
takes an `inventory_getter`. `tests/planner_doubles.py` is the one place to
follow, since the tests of this task build the planner nowhere else.

Checked on 2026-12-26 by merging 2.1.1 at `255c763` into a local, unpushed copy
of this branch at `d2f609e`. Only `tests/planner_doubles.py` conflicted. The
resolution imports `inventory_getter` from `rust_cleanup.activity`, and
`MemorySweep.planner` passes
`inventory_getter=inventory_getter(self.host.activity_getter or _nothing_found)`
in place of `activity_getter=self.host.activity_getter or _nothing_found`.
There, the two history modules and the pressure, planning and isolation
properties passed (62 tests), as did type checking and lint. A removed build
check and a dry run that deletes each still failed the one-sweep property with
an assertion, five runs out of five.

## Idempotence and recovery

Every command can be repeated. Fault copies live in scratch and expire.

## Interfaces and dependencies

No new production interface or dependency. `Host` in `tests/planner_doubles.py`
is test support.

## Revision note

- 2026-12-25: first draft.
- 2026-12-26: brought into line with the code and the pull request's
  description after the third assessment.
- 2026-12-27: replayed with the stack onto main. The line count, gate run and
  timeout text brought up to date. No milestone changed.

## Addendum (2026-12-27)

A review found that `--hypothesis-seed` gave every round of both floor loops
the same draw, which `derandomize=False` does not prevent. Each round of a
seeded run now takes its own seed from the run's seed and its number
(`history_strategies.round_seeded`). Unseeded runs, CI's among them, are as
before, and the measured miss rates rest on unseeded rounds.

The desk granted 86 net test lines for this on 2026-12-27, against 60,
including a test that a seed reaches each round of a state machine.
