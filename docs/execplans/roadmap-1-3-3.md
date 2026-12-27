# 1.3.3 Strengthen the selection and pressure properties

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE

Branch: `roadmap-1-3-3`, created from `f68e5e9`. It is one layer of a stack of
pull requests, so its history stays linear and nothing is merged into it. On
2026-12-27 it was replayed onto main, after the layer below (roadmap 1.2.2) was
squashed there, with `f68e5e9` as the excluded boundary. Commit names below
that describe earlier work are those of before the replay.

## Purpose / big picture

`rust-cleanup` deletes Cargo build directories ("targets"). Which ones it
deletes depends on a few decisions: the retention mode of each filesystem
(`normal`, `pressure` or `critical`), which targets are old enough for that
mode, the order they are offered in, when deletion stops, and which directories
("scan roots") are walked at all. Hypothesis, a Python library that generates
inputs and shrinks a failing one to a small case, already samples some of
these. After this task the ordinary test run (`make test`) also checks them
against rules taken from the design document, over configurations and inputs
the current properties never draw. The cleaner's behaviour does not change.

## Constraints

- Tests and documentation only. Nothing under `rust_cleanup/` changes.
- If a property finds a real defect, keep the shrunk case as a named failing
  test, stop work on that point, and report before changing production code.
- Do not touch `tests/contracts/`, `scripts/`, workflows, or tool pins (task
  1.3.1 and 1.3.2 own them), nor the configuration, state-decoding or telemetry
  tests (task 1.3.4 owns them).
- No new dependency. Modules stay at 400 lines or fewer, functions take at most
  four arguments, and Ruff suppressions use `# ruff: ignore[...]`.
- Keep the named example tests. A property is removed only when a new one
  states everything it stated, with one approved exception (D10): the history
  property that replaces `test_transition_mode_always_produces_a_valid_mode`
  draws at most 20 readings, whereas the removed property had no cap.
- The repository is public: no host names, user names or home paths.

## Tolerances (exception triggers)

Count with
`git diff --numstat origin/main...HEAD -- . ':(exclude)docs/execplans/'`. Net
lines are additions minus deletions.

- Files: more than 11, stop and escalate.
- Production code, configuration or lock file: any change, stop and escalate.
- Test code: more than 1,230 net lines (raised from 750; D6, D8 and D11).
- Documentation: more than 60 net lines.
- Attempts: three failed attempts at one gate, stop and escalate.
- Run time: if the new properties add more than 20 seconds of CPU time to the
  suite, or one example approaches the 30-second test timeout, reduce the
  example count and record it; if that loses a required input class, escalate.

The survey behind the test figure: the files concerned hold 263, 331 and 312
lines, and the existing filesystem property in
`tests/test_unresolved_pressure_state.py` takes about 100 lines with its
oracle. Four or five properties, their strategies and in-memory adapters come
to about 600, with a quarter spare.

## Risks

- Risk: an oracle repeats the production code and so shares its mistakes.
  Severity: high. Likelihood: medium. Mitigation: state each rule over the
  whole history or as a relation between two runs, as below, and plant faults.
- Risk: a generator rarely draws the boundary that matters. Severity: high.
  Likelihood: medium. Mitigation: draw usage from the thresholds and their
  floating-point neighbours, draw activity times around the cutoff, pin each
  witness with `@example`, and record class counts.
- Risk: task 1.3.1 adds a test that every `@given` function has a row in its
  inventory. That branch lies below this one in the stack. Severity: medium.
  Likelihood: high. Mitigation: the rows to add are listed under
  `Outcomes & retrospective`, to be applied when this branch is replayed.
- Risk: documentation hunks conflict with tasks 1.3.1 and 1.3.4. Severity: low.
  Likelihood: medium. Mitigation: keep them to the design section 9 table, one
  developers' guide paragraph and the roadmap checkbox; leave section 9.1 to
  1.3.1.

## Progress

- [x] (2026-12-25) Reconnaissance and draft plan.
- [x] (2026-12-25) Plan approved by the desk at `b64a29d`.
- [x] (2026-12-25) `EP-M1` pressure semantics properties. All eight planted
  faults for `INV-latch` and `INV-recover` were caught in five runs out of five
  with the `@example` cases removed; the unfaulted copy passed. No survivor.
- [x] (2026-12-25) `EP-M2` ordering, eligibility and isolation properties. All
  five planted faults were caught in five runs out of five without `@example`;
  the unfaulted copies passed.
- [x] (2026-12-25) `EP-M3` scan-root properties. Each of the four planted
  faults was caught in five runs out of five without `@example` by at least one
  of the two properties. The order property does not catch a containment check
  that looks only at the parent; the absorption property does. The absorption
  property does not catch sorting or text-prefix containment.
- [x] (2026-12-25) `EP-M4` documentation, roadmap checkbox, full gates.
  Conformance check: every requirement in `Conformance basis` has its property;
  nothing under `rust_cleanup/` changed; no dependency or interface was added.
- [x] (2026-12-26) Acceptance gaps closed (D11) and all fault groups run again.
  The order property now also catches the parent-only containment check that it
  missed at `EP-M3`; the absorption property still misses sorting, text-prefix
  containment and a false duplicate, all of which the order property catches.

## Surprises & discoveries

- The duplication gate reports an import list that matches one in
  `rust_cleanup/planning.py`. The test imports the `pressure` module instead;
  no exception was added.
- Sweep examples synchronize state and provenance files to disk. At 60 examples
  the isolation property took 45 seconds on a slow, loaded disk and hit the
  30-second test timeout.

## Decision log

- D1 (2026-12-25): new properties go in new modules.
  `tests/test_config_and_pressure.py` is shared with task 1.3.4 and the other
  two files have under 100 lines of room. The one existing test removed is
  `test_transition_mode_always_produces_a_valid_mode`, whose claims the new
  history property includes for histories of up to 20 readings, not longer ones
  (D7, D10).
- D2 (2026-12-25): pressure and ordering properties drive the real `Planner`
  and `Reclaimer` through in-memory adapters. They need no files, so they can
  afford many examples. Isolation goes through `cleanup_scan_roots` with real
  directories, because grouping by filesystem lives in the sweep.
- D3 (2026-12-25): configurations are built with `load_config` from
  command-line override values, so the production validator decides that each
  one is valid. No TOML file is written.

- D4 (2026-12-25): approval conditions. Each planted fault is also run with
  the `@example` cases removed, and survivors are recorded. The solo and joint
  sweeps of `INV-isolate` load separately built state stores, and at least one
  class interleaves the filesystems in discovery order. The team lead is told
  of any input the removed property drew and no new one draws. A real defect
  stops work on that point.

- D5 (2026-12-25): the isolation property runs 30 examples and discards
  receipts, which this property does not read (superseded by D11). It then
  takes about 3 seconds and still reaches every class.

- D6 (2026-12-25): tolerance reached. Test code is 1117 net lines against a
  limit of 750. It passed the limit at the end of `EP-M2` (about 930), which
  was not noticed until the count before `EP-M4`. Of the 1131 lines in the six
  new modules, 281 are non-blank docstring lines, 184 are blank and 666 are
  other lines. The survey allowed for four or five properties of about 100
  lines; there are seven, the repository's lint requires a structured docstring
  on each helper, and the isolation and scan-root properties need their own
  on-disk arrangements. Production code, files (10 of 11) and documentation (9
  of 60 lines) are within limits. Options: accept the figure (preferred, since
  every property has a planted fault it alone or with its partner catches); or
  cut a property, which drops part of `REQ-order` or `REQ-roots`.

- D7 (2026-12-25): review fixes from the desk on `EP-M1`, about ten lines.
  Histories in `INV-latch` are capped at 20 readings, so longer ones are no
  longer drawn (the removed property had no cap). The `too_slow` health-check
  suppression is removed; the two pressure properties took under 2 seconds each
  on a loaded machine. All eight pressure faults were run again and caught five
  times out of five without `@example`.

- D8 (2026-12-25): the desk accepted D6 and raised the test limit to 1,170 net
  lines.
- D9 (2026-12-25): the desk asked for a reason and measured time beside the
  `too_slow` suppression. The suppression was removed instead: the property
  passes without it and took 1.6 seconds on a loaded machine.

- D10 (2026-12-25): the desk approved the exception to the removal constraint.
  The 20-reading cap keeps each history short enough to shrink and to run 300
  times; the mode depends only on the latest entry and release since then, so
  longer histories add no new transition.
- D11 (2026-12-25): acceptance gaps raised on the pull request. Each fault was
  first run against the properties as they were, and passed: a planner that
  alters activities and sorts by the altered values; a selector that reports a
  disjoint root as a duplicate; protection reasons and receipt modes carried
  over from another filesystem. The properties now compare each planned
  candidate with its snapshot, account for every declared directory with
  multiplicity, and compare reasons and receipts between joint and solo sweeps.
  Each fault is then caught five times out of five without `@example`. The two
  planning properties and the absorption property gain `@example` witnesses,
  which alone catch the six boundary faults tried. The test limit is 1,230 net
  lines. Device numbers stay shared: target resolution preserves a target whose
  filesystem device differs from that of its inode, so distinct numbers would
  also require faking inode identity.
- D12 (2026-12-26): the snapshots were read from a list the planner could
  alter. A planner that reversed the activities of its input in place passed
  the eligibility property five times out of five. The planner now receives a
  copy, and the same fault is caught five times out of five without `@example`.

## Outcomes & retrospective

Seven properties in four modules now check the pressure policy, plan order,
filesystem isolation and scan-root selection against rules stated apart from
the code. Every planted fault is caught from fresh data by its property or, for
scan roots, by one of the pair. No production defect was found.

Test code came to 1,191 net lines, about 1,120 of them before the review of the
pull request, against an estimate of 600. The estimate allowed for fewer
properties and too little for docstrings and arrangements, and the count was
not taken at each milestone, so the limit was passed unnoticed. Count before
committing each milestone.

For task 1.3.1's `docs/verification-inventory.md`, when this branch is replayed
above it: remove the row for `config_and_pressure`:
`transition_mode_always_produces_a_valid_mode` and add these.

Table: Inventory rows for the properties added here.

| File and property                                                                          | Asserts                                                                                    | Uncovered                                                                    |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `pressure_properties`: `each_reading_selects_the_latched_mode`                             | Mode, cutoff and watermark follow the whole history of readings, over generated thresholds | Over 20 readings; saved state; unmeasurable readings; usage outside 0 to 100 |
| `pressure_properties`: `sweeps_stop_only_below_the_watermark_and_keep_the_selected_mode`   | Deletion stops strictly below the watermark; the selected mode is saved                    | Failed readings or deletions; dry runs; changes after planning; order        |
| `planning_properties`: `a_plan_holds_exactly_the_stale_targets_in_a_total_order`           | Exactly the stale targets, oldest first then by path; unknown activity counted             | Locks, leases, builds; measuring activity; fractional timestamps             |
| `planning_properties`: `the_order_targets_arrive_in_does_not_change_the_plan`              | Any permutation gives the same plan and reasons                                            | Order of filesystems or of discovery across roots                            |
| `sweep_isolation_properties`: `a_filesystem_is_decided_as_if_it_were_swept_alone`          | Mode, deletions and saved mode equal those of a solo sweep                                 | Real mounts; unidentified or unmeasurable filesystems; concurrent sweeps     |
| `scan_root_properties`: `selection_accounts_for_every_declaration_in_first_declared_order` | First-declared order, idempotence, every declaration a root or one skip                    | Missing or unreadable roots; link loops; default roots                       |
| `scan_root_properties`: `repeats_and_descendants_declared_later_change_no_root`            | Later repeats and descendants change no root                                               | Additions outside the declared trees; changes during selection               |

## Context and orientation

`rust_cleanup/pressure.py` holds `initial_mode` (no saved mode),
`transition_mode` (saved mode and new reading), `mode_cutoff` and
`exit_watermark`. A configuration has, for `pressure` and `critical`, an entry
percentage, an exit percentage (the "watermark" below which deletion stops) and
a cutoff in seconds. `rust_cleanup/config_loading.py` accepts integer
percentages with each exit below its own entry and the critical entry above the
pressure entry. The critical exit may lie below the pressure exit.

`rust_cleanup/planning.py` (`Planner.plan`) selects the mode, filters protected
and recent targets and sorts the rest by `candidate_order`: activity time, then
path text. `rust_cleanup/reclamation.py` (`Reclaimer.reclaim`) deletes in that
order, reads usage again after each deletion, and stops when `is_recovered` (in
`rust_cleanup/plans.py`) sees a reading strictly below the watermark.
`rust_cleanup/sweep.py` groups targets by filesystem and calls both for each
one. `rust_cleanup/roots.py` (`select_scan_roots`) makes the chosen roots
canonical and drops repeats and roots inside other roots.

The existing properties are inventoried in the plan for task 1.3.1. The ones
this task extends draw usage under the default configuration and assert only
that the mode exists; draw three fixed path shapes and assert the outermost set
without its order; and draw distinct activity times on one filesystem.

## Conformance basis

- `docs/roadmap.md` task 1.3.3 and `docs/design-doc.md` sections 5, 6 and 9.1,
  at `f68e5e9`.
- `REQ-custom`: valid custom threshold configurations and observation
  sequences check non-premature critical recovery and strict boundaries.
- `REQ-order`: ties, unknown activity, input permutations and several
  filesystems; assert deterministic ties, eligibility and isolation.
- `REQ-roots`: deeper canonical trees, idempotence and first-declared survivor
  order, without repeating the outermost-set property.

Trace: `REQ-custom` to `EP-M1` (`INV-latch`, `INV-recover`); `REQ-order` to
`EP-M2` (`INV-eligible`, `INV-permute`, `INV-isolate`); `REQ-roots` to `EP-M3`
(`INV-roots`).

## Verification plan

### Invariants

`CE`, `CX`, `PE` and `PX` are the critical and pressure entry and exit
percentages; `u1..un` are successive readings from a filesystem with no saved
mode. All properties use Hypothesis.

- `INV-latch` (`tests/test_pressure_properties.py`). After reading `n`, the
  mode is critical exactly when some reading `uk >= CE` has every later reading
  `>= CX`. Otherwise it is pressure exactly when some `uk >= PE` has every
  later reading `>= PX`. Otherwise it is normal. This reads the whole history
  instead of folding a transition table. The cutoff and watermark for the mode
  are the values configured for it. Does not cover: saving and loading state,
  unmeasurable readings, or readings outside 0 to 100.
- `INV-recover` (same module). Over a sequence of sweeps sharing one state
  store, each with a first reading and a reading after each deletion: each
  sweep's mode follows `INV-latch` over the first readings only, because the
  selected mode, not a lower later one, is saved. In normal mode every eligible
  target is deleted. Otherwise the sweep deletes up to and including the first
  target after which a reading is strictly below that mode's exit percentage,
  and reports recovery exactly when there is such a reading. So a critical
  filesystem is never released at a reading equal to or above `CX`. Does not
  cover: failed readings, failed deletions, dry runs, or changes to locks,
  builds or activity between planning and deletion (task 1.3.5).
- `INV-eligible` (`tests/test_planning_properties.py`). A target is planned
  exactly when its activity is known and its age exceeds the selected cutoff;
  an age equal to the cutoff is kept. The plan increases strictly in (activity,
  path text), so ties are fixed by path, and each unknown activity is counted.
  Does not cover: locks, leases, builds, measuring activity from a tree, or
  fractional timestamps.
- `INV-permute` (same module). Planning any permutation of the same targets
  gives the same plan and the same counts. Does not cover: the order of
  filesystems or of discovery across roots.
- `INV-isolate` (`tests/test_sweep_isolation_properties.py`). For two or three
  filesystems with their own readings and saved modes, each one's selected
  mode, deletions and saved mode in the joint sweep equal those of a sweep over
  its targets alone. Does not cover: real mount points, a filesystem that
  cannot be identified or measured, or concurrent sweeps.
- `INV-roots` (`tests/test_scan_root_properties.py`). Over real directory trees
  up to four deep, with names that are prefixes of one another and symbolic
  link aliases: selecting the selected roots again changes nothing and skips
  nothing; survivors keep the order in which they were first declared; adding
  repeats or descendants after the declarations changes no root; every
  declaration is either a root or one skip, and each `nested` skip has a
  survivor above it. It does not recompute the outermost set, which the
  existing property asserts. Does not cover: missing or unreadable roots, link
  loops, the built-in defaults, or trees changing during selection.

### Axioms (trusted, not verified here)

- Python's `Path.resolve`, `is_relative_to` and tuple ordering behave as
  documented; the temporary filesystem supports symbolic links.
- `StateStore.set_mode` followed by `mode_for` returns the mode; saving and
  loading are covered by `tests/test_state.py`.
- The in-memory adapters honour the port protocols in `reclaim.py`.

### Non-vacuity and planted faults

Each property records `hypothesis.event` labels for its classes (a tie, an
unknown activity, an age at the cutoff, a mid-list recovery, `CX < PX`, two
filesystems in different modes, a root nested three deep) and is run once with
`--hypothesis-show-statistics`. A class that never appears fails the milestone.

Faults are planted in a copy of the tree under the scratch directory, never in
a tracked file, and the new tests run with that copy first on `PYTHONPATH`. The
log shows the path `rust_cleanup` was imported from. An unfaulted copy must
pass.

| Property       | Planted fault (each on its own)                                                             |
| -------------- | ------------------------------------------------------------------------------------------- |
| `INV-latch`    | `>=` becomes `>` at critical exit; `<` becomes `<=` at pressure exit; critical hold removed |
| `INV-recover`  | `is_recovered` uses `<=`; the lower mode is saved after recovery; wrong cutoff for a mode   |
| `INV-eligible` | `is_eligible` uses `<=`; unknown activity treated as very old                               |
| `INV-permute`  | the path tie-break removed                                                                  |
| `INV-isolate`  | the first filesystem's reading reused for the others; the state key loses the mount point   |
| `INV-roots`    | survivors sorted; containment by text prefix; only the parent checked; last repeat kept     |

No formal proof or CrossHair run is planned: task 1.3.2 owns symbolic search.

## Plan of work

Each milestone is test-only, so there is no production change to drive it red.
The red step is the planted fault: each property must fail against its faulted
copy and pass against the real code.

`EP-M1` adds `tests/pressure_strategies.py` (valid configurations, usage drawn
at and beside each threshold) and `tests/planner_doubles.py` (build the real
`Planner` and `Reclaimer` over in-memory adapters, reusing `InactiveBuilds`,
`granted_leases` and `RecordingDeleter`), then
`tests/test_pressure_properties.py`, and removes the subsumed test.

`EP-M2` adds `tests/test_planning_properties.py` and
`tests/test_sweep_isolation_properties.py`.

`EP-M3` adds `tests/test_scan_root_properties.py`.

`EP-M4` updates the three rows of the design section 9 table (mode transitions,
selection, a new ordering and isolation row), documents the two shared test
modules in `docs/developers-guide.md`, ticks 1.3.3 in `docs/roadmap.md`, and
runs every gate.

Each of `EP-M1` to `EP-M3` ends in one commit with its focused tests passing,
planted faults recorded and gates run; recovery is to discard the uncommitted
files.

## Concrete steps

Focused run, from the repository root:

```bash
UV_PYTHON=3.14 uv run pytest tests/test_pressure_properties.py --hypothesis-show-statistics
```

Gates, one after another in this order, each through the shared gate queue:
`make fmt`, `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit`,
and `test` with `PYTEST_XDIST_WORKERS=4`.

## Validation and acceptance

`make test` passes and includes the four new modules. For each row of the fault
table the named property fails with a shrunk case. Every class label appears in
the statistics. `git diff --name-only origin/main...HEAD -- rust_cleanup` is
empty.

## Idempotence and recovery

The tests create only temporary directories. The fault copies live in scratch,
can be rebuilt at any time, and expire with the scratch task.

## Interfaces and dependencies

No new interface or dependency. `tests/pressure_strategies.py` and
`tests/planner_doubles.py` are test support that task 1.3.5 may reuse.

The rows for the task 1.3.1 inventory are under `Outcomes & retrospective`.

## Revision note

- 2026-12-25: first draft.
- 2026-12-25: implemented; test limit raised, inventory rows added.
