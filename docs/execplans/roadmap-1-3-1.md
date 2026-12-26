# 1.3.1 Inventory the properties and qualify a verification runner

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: IN PROGRESS (approved by the desk on 2026-12-25, with conditions)

Branch: `roadmap-1-3-1`, stacked on `roadmap-1-2-2`. Its exclusive boundary is
`f68e5e9`: every commit after it belongs to this task. The trials and the
inventory were made at `a83bf20`.

Roadmap item: `1.3.1` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` decides what to delete with a few small pure functions: which
retention mode a filesystem is in, how old a target must be, and whether a
filesystem has recovered. Hypothesis properties sample some of them. Roadmap
step 1.3 adds symbolic search with CrossHair, a tool that runs Python with
symbolic values and asks the Z3 solver for inputs that break a stated contract.

After this task a maintainer can run `make verify-contracts` and read, for each
contract, one of: confirmed over all paths, refuted with a concrete input, or
not verified. The command fails when a contract it requires is not confirmed,
when a target is silently skipped, and when the tool itself crashes. A written
inventory states what each existing property asserts and what it leaves
uncovered. The cleaner's behaviour does not change.

### The answer to the feasibility question

CrossHair does work on Python 3.14 with this code. `crosshair-tool` 0.0.118 with
`z3-solver` 5.5.0.0 on CPython 3.14.10 confirmed contracts over all six
predicates that design section 9.1 names, and refuted deliberately false ones.
It is safe to use only behind a runner that does not trust its exit status,
because the trials found several ways for an unverified run to look like
success, or for a tool failure to look like a counterexample.
`Surprises & discoveries` lists them, and `If CrossHair stops working` says
what to do if it regresses.

## Constraints

- No change under `rust_cleanup/`. Contracts live in harness modules that call
  the production functions.
- No new runtime dependency. Development dependencies are limited to
  `crosshair-tool==0.0.118`, `z3-solver==5.5.0.0`, `cuprum>=0.1.0,<0.2`, and
  `cmd-mox>=0.2.0,<0.3`, plus the packages they bring in.
- `scripts/verify_contracts.py` follows `docs/scripting-standards.md`:
  Cyclopts, cuprum, `pathlib`, and `cmd-mox` in its tests.
- pytest never collects or runs a harness, and the new tests pass inside the
  copy mutmut makes.
- `make test` does not run a symbolic search. Hypothesis properties stay in
  ordinary pytest.
- A timeout, an inconclusive result, a skipped target, or a tool crash is never
  counted or printed as verification.
- No new or strengthened property over production behaviour; that is 1.3.3 to
  1.3.5. No new contract beyond those needed to qualify the six targets; the
  fuller contracts are 1.3.2.
- CrossHair runs in CI only on manual dispatch; no schedule and no
  pull-request trigger. Actions are pinned by SHA.
- Gates run one at a time and no Makefile limit is raised to pass them.
- The repository is public: no host names, user names, or home paths.

## Tolerances (exception triggers)

Count against the stack boundary with
`git diff --numstat f68e5e9...HEAD -- . ':(exclude)docs/execplans/'`. Net lines
are additions minus deletions. `uv.lock` is generated and is checked by package
name instead.

- Files: more than 16, stop and escalate.
- Production code under `rust_cleanup/`: any change, stop and escalate.
- Runner code under `scripts/`: more than 540 net lines (raised from 300; D8,
  D10).
- The workflow and its contract test: 40 lines beyond the limits below.
- Harness modules under `tests/contracts/`: more than 350 net lines (raised
  from 220; D11, D14).
- Test code elsewhere under `tests/`: more than 500 net lines (raised from
  350; D14).
- Configuration (`pyproject.toml`, `Makefile`): more than 45 net lines.
- Lock file: any new package beyond `cattrs`, `crosshair-tool`, `lsprotocol`,
  `mypy-extensions`, `pygls`, `typeshed-client`, `typing-inspect`, `z3-solver`,
  `cuprum`, `cmd-mox`, and `pywin32` (Windows only, from `cmd-mox`), stop and
  escalate.
- Documentation: more than 260 net lines.
- Dependencies or interfaces beyond those above, stop and escalate.
- Search: if a required contract is not confirmed in five consecutive runs at
  the stated budget, do not raise the budget past 120 CPU seconds; restate the
  contract as in `EP-M2`, or escalate.
- Iterations: three failed attempts at the same gate, stop and escalate.
- Time: more than four hours on one milestone, stop and record why.

Survey behind the figures: `rust_cleanup/pressure.py` is 144 lines and the six
targets total about 80 lines of code; repository modules are capped at 400
lines. Earlier plans raised test-code budgets (1.2.1: 700 to 900) and
production budgets (1.1.2: 300 to 450), in both cases because verification grew
under review, so the runner and its tests carry about 30% contingency.

## Risks

- Risk: a CrossHair or Z3 upgrade changes verdicts or breaks on a new CPython.
  Severity: medium. Likelihood: medium. Mitigation: exact pins, negative
  controls in every run, and the fallback below.
- Risk: verdicts differ between identical runs, or between machines, because
  budgets are CPU seconds. Severity: high. Likelihood: high (seen in the
  trials). Mitigation: qualify each contract over five runs with margin, and
  never treat "not confirmed" as a pass.
- Risk: a contract is confirmed over a domain narrower than production uses.
  Severity: medium. Likelihood: medium. Mitigation: each contract records its
  preconditions, and the inventory records what they exclude.
- Risk: the runner's parsing drifts from CrossHair's message format. Severity:
  medium. Likelihood: low. Mitigation: an unrecognized line is an error, and
  the negative controls must be reported as refuted.
- Risk: the development group grows by eight packages, which `make audit` then
  covers. Severity: low. Likelihood: certain. Mitigation: `pip-audit` reported
  no known vulnerability for them on 2026-12-25.
- Risk: a hung solver never returns, because CrossHair's budgets count CPU
  seconds. Severity: high. Likelihood: low. Mitigation: the runner sets a
  wall-clock limit for each module and for the whole run, and reports a run
  that reaches either as not verified.
- Risk: the branch below in the stack, pull request 88, changes under review.
  Severity: low. Likelihood: medium. Mitigation: this task takes its `cuprum`
  and `cmd-mox` pins, its `conftest.py` line, and its `tests/checked_run.py`,
  and is replayed onto its new head from the boundary above.

## Progress

- [x] (2026-12-25) Reconnaissance, CrossHair trials, property inventory, draft.
- [x] (2026-12-25) Plan approved by the desk; `origin/main` `07d81e9` merged.
- [x] (2026-12-25) `EP-M1` pinned tooling and a runner that cannot pass
  vacuously.
- [x] (2026-12-26) `EP-M2` qualified contracts for the six targets, with
  budgets.
- [ ] `EP-M3` inventory document, guides, design section 9.1, roadmap checkbox.

## Surprises & discoveries

All from trials on 2026-12-25 with the versions above, against `a83bf20`.

- Observation: a contract written on a production function is silently ignored.
  `--list_targets` reports `not checked (no conditions)`, and `check` exits 0.
  Evidence: a `post:` line added to a copy of `exit_watermark` was skipped;
  moving the `CleanupConfig` import out of `if typ.TYPE_CHECKING:` in that copy
  made it `checked`. A two-line harness with the same kind of annotation
  behaved the same way. Impact: harness modules import every annotated type at
  run time, and the runner compares `--list_targets` with its manifest.
- Observation: exit status 0 covers "Not confirmed", "Unable to meet
  precondition", and "Targets found, but contain no checkable functions".
  Without `--report_all`, an inconclusive run prints nothing at all. Impact:
  the runner requires an explicit "Confirmed over all paths" line per
  postcondition.
- Observation: exit status 1 means a counterexample, but also an internal
  CrossHair crash (`CrossHairInternal: Attempted to assert a concrete boolean`)
  and an exception raised by the harness itself. Impact: the runner classifies
  output, not status.
- Observation: the crash happens while CrossHair builds a symbolic `Mode`
  argument, beside a `float` usage and symbolic thresholds. Evidence: three of
  three runs of a harness with `previous: Mode, usage: float` and four integer
  thresholds crashed at 60 CPU seconds; the same table written as three
  functions, one per concrete previous mode, ran five times without a crash. A
  small program using only an enum and a float did not reproduce it. Impact:
  contracts enumerate `Mode` concretely.
- Observation: identical commands give different verdicts. Evidence: the two
  `initial_mode` postconditions were "Confirmed over all paths" in one run and
  "Not confirmed" in the next at 20 CPU seconds. Impact: qualification needs
  repeated runs.
- Observation: `initial_mode(float("nan"), DEFAULT_CONFIG)` returns `NORMAL`.
  CrossHair found this when a contract did not exclude NaN. Impact: usage
  contracts state a finite range. Production computes usage from integer block
  counts, so this is a domain statement, not a defect report.
- Observation: design section 9.1 lists four properties; there are 43 `@given`
  functions and no state machine. Impact: the section is updated in `EP-M3`.

- Observation: `_classify` and `_explicit_root` in `rust_cleanup/roots.py`
  handle a `RuntimeError` for symlink loops that Python 3.14 does not raise.
  Evidence: on 3.14.10, `resolve(strict=False)` returns the looping path and
  `stat` then raises `OSError` (`ELOOP`), which another branch handles. Impact:
  the behaviour is right, the branch and docstrings are stale, and seven
  surviving mutants sit in it. This task changes no production code.

- Observation: a claim confirmed alone may not be confirmed when its module is
  searched in one process. Evidence: `below_entry_from_normal` confirmed five
  times of five on its own and none of five in whole runs; one of those runs,
  233 s against about 110 s, lost two more claims. With one process per target,
  five whole runs of five confirmed all 18 required claims in 47 to 57 s at
  load 36 to 59 on 32 cores. Impact: D15. That CrossHair's choice of float
  model carries between claims is the likely cause and is not proven.
- Observation: a `crosshair` that could not be started ended the runner in a
  traceback with exit status 1, which means "counterexample". It is found by a
  test now and exits 2.
- Observation: CrossHair reports "Unable to meet precondition" at the line of
  the precondition, not of the postcondition. Evidence: the first real run
  exited 2 on the control with an unsatisfiable precondition, because the
  runner knew only postcondition lines. Impact: an unmet report at a
  precondition line now applies to every claim of that function. It is the one
  way the parser was widened, and only for that verdict.
  `test_an_unmet_precondition_is_read_at_its_own_line` covers the reading, and
  `test_a_required_claim_left_unreached_fails` that a required claim so
  reported still fails. Real runs after the change: a planted fault in
  `exit_watermark` exited 1 with `Mode.NORMAL`; an annotation moved under
  `TYPE_CHECKING` exited 2 naming the skipped target; a contradictory
  precondition on a required claim exited 2.
- Observation: `requires-python = ">=3.14"` lets `uv` build the development
  environment on CPython 3.15.2 on this machine, while CI uses 3.14. CrossHair
  runs on both, with different verdicts: at 60 CPU seconds the trial that left
  "critical at entry" unconfirmed from the pressure mode on 3.14 confirmed it
  on 3.15 and left the same claim from the normal mode unconfirmed. Impact: the
  make target builds a 3.14 environment of its own, and this branch's gates run
  with `UV_PYTHON=3.14`. The repository default is left to separate work.

### Trial results

Table: CrossHair trial results, one harness per claim.

| Target and claim                                             | Verdict                                    | Time observed |
| ------------------------------------------------------------ | ------------------------------------------ | ------------- |
| `initial_mode`: critical and normal thresholds are inclusive | Confirmed at 20 and 60 s; not at 5 s       | 15 s          |
| `transition_mode` from each mode: critical at entry          | Confirmed from normal and critical only    | about 90 s    |
| `transition_mode` from each mode: exactly when normal        | Confirmed from all three                   | (same run)    |
| `mode_cutoff`: positive for positive settings                | Confirmed                                  | not timed     |
| `exit_watermark`: absent exactly in normal mode              | Confirmed, symbolic mode and configuration | not timed     |
| `is_eligible`: unknown and equal age are kept                | Confirmed                                  | not timed     |
| `is_eligible`: the empty-target sentinel `-inf` is eligible  | Confirmed, three runs                      | 5 s           |
| `is_recovered`: real `FilesystemPlan`, concrete diagnostics  | Confirmed, three runs                      | 5 s           |
| Negative control: `usage == 80` is not normal                | Refuted with `80`                          | not timed     |
| Seeded fault: `>` for `>=`, and the critical hold removed    | Refuted, two counterexamples               | not timed     |
| `diffbehavior`, `<` against `<=`                             | Difference found at `(0.0, 0.0)`           | not timed     |
| `diffbehavior`, two equivalent forms                         | "No differences found (20 iterations)"     | not timed     |

"Not confirmed": `transition_mode` from the pressure mode, "critical at entry",
at 60 CPU seconds in five of five runs. A fully symbolic `CleanupConfig` with a
`float` usage was not confirmed at 30 s and crashed at 90 s. A symbolic
`FilesystemPlan` was not confirmed at 20 s.

## Decision log

- D1. Decision: PEP 316 docstring contracts in harness modules under
  `tests/contracts/`, run with `--analysis_kind=PEP316`. Rationale: no
  production change and no runtime dependency. `assert` mode is rejected
  because it would mix contracts into production code, and because production
  annotations make CrossHair skip those functions. `icontract` and `deal` add a
  dependency for the same result. Date/Author: 2026-12-25, planner.
- D2. Decision: a runner, `scripts/verify_contracts.py`, owns the manifest,
  budgets, and verdicts. Rationale: CrossHair's status codes cannot carry them.
- D3. Decision: add both pins to the `dev` dependency group. Rationale: one
  lock and one audit. A separate group would leave `make audit` blind to it.
- D4. Decision: build `CleanupConfig` from symbolic integers inside each
  harness, and pass `Mode` concretely. Rationale: the crash and the
  inconclusive results above.
- D5. Decision: do not adopt `hypothesis-crosshair`. Rationale: it is the same
  engine, so it is no fallback, and it would put symbolic search inside pytest.
- D3 and the dependency cost were accepted at approval. Date/Author:
  2026-12-25, desk.
- D6. Decision: a manual-dispatch workflow,
  `.github/workflows/verify-contracts.yml`, with no schedule and no
  pull-request trigger. It replaces the draft's "no CI job". Rationale: without
  an entry in CI the runner decays unnoticed and a bumped pin goes untested.
  The developers' guide states the rule: run it before merging a change to the
  six predicates, the harnesses, or either pin. Date/Author: 2026-12-25, desk.
- D7. Decision: the runner carries a `uv` script block, as the scripting
  standards require, and a test keeps its pins equal to `pyproject.toml`.
  `make verify-contracts` runs it in the locked project environment. Its tests
  live in `tests/`, not `scripts/tests/`, because pytest collects only `tests/`
  here. Date/Author: 2026-12-25, implementer.

- D8. Decision: the runner is two modules, `scripts/verify_contracts.py`
  (command line and execution) and `scripts/contract_report.py` (reading and
  verdicts), with a 450-line limit. Rationale: one module reached 417 lines,
  over both the 300-line tolerance and the 400-line module cap, mostly in
  required docstrings. The file limit stays 16, not counting `uv.lock`.
  Date/Author: 2026-12-25, desk.
- D9. Decision: harness modules are exempt from the Ruff type-checking-import
  and argument-count rules, from Pylint's argument-count rules, and from
  Vulture. Rationale: moving an import under `TYPE_CHECKING` makes CrossHair
  skip the function, each symbolic input is its own parameter, and CrossHair,
  not Python, calls a harness. Date/Author: 2026-12-25, implementer.

- D8 update: the two modules came to 489 lines once they passed lint, over the
  450 just approved. Work stopped for a ruling. Date/Author: 2026-12-25,
  implementer.

- D10. Decision: the `scripts/` limit is 540 net lines. Rationale: 450 rested
  on an estimate made before lint added required docstrings and helpers, and
  `EP-M2` adds manifest entries. If `EP-M2` would pass 540, stop and say what
  could be removed. Date/Author: 2026-12-25, desk.

- D11. Decision: the `tests/contracts/` limit is 320 net lines, with every
  claim kept and one claim to a function. Rationale: splitting claims until
  CrossHair confirmed them outgrew 220. The initial critical threshold was
  split at its watermark in the same pass, and a separate `entry_from_critical`
  claim was dropped as strictly implied by `critical_is_held`, which states it
  over a larger domain. Date/Author: 2026-12-25, desk (the limit) and
  implementer (the dropped claim).
- D12. Decision: replay this branch onto `roadmap-1-2-2` at `f68e5e9` as one
  layer of a linear pull request stack, dropping the merge of `origin/main`.
  `uv.lock` was taken from that branch and locked again with the two new pins.
  Old head `890ec38`; `git range-diff` showed only the two manifests and
  context changed. Date/Author: 2026-12-25, desk.
- D13. Decision: `tests/checked_run.py` gains `run_within`, which returns how a
  command ended, and both `run_checked` and the contract runner use it.
  Rationale: the runner must read output after a non-zero exit, which
  `run_checked` turns into an exception, and its own deadline code could wait
  for ever on a pipe held by a grandchild. Date/Author: 2026-12-25, implementer.

- D14. Decision: the `tests/contracts/` limit is 350 net lines and the limit
  for other test code is 500. Rationale: `initial_normal_threshold` did not
  confirm in 60 CPU seconds (five of five runs) or 120 (three of three), so it
  is split at `pe` into two claims, both kept, because without the lower one
  nothing states `NORMAL` for `initial_mode`. The other test code stood at 417
  lines before the inventory test, and the tests that would have to go (hung
  solver, spent run limit, pin drift) are what stops the runner passing without
  evidence. Date/Author: 2026-12-25, desk.

- D15. Decision: the runner searches each target in a CrossHair process of its
  own, listing targets once per module. Rationale: the whole-module results
  above; qualification holds only under the conditions it was measured in. No
  budget was raised and no claim changed. Date/Author: 2026-12-26, implementer.

### Qualification record

Every required claim was confirmed five times of five at 60 CPU seconds, alone
on 2026-12-25 and 2026-12-26 (load 10 to 98 on 32 cores; 0.4 to 6.5 CPU seconds
each), and then in five whole runs. No claim passed narrowly: the largest used
about a ninth of its budget. The hosted workflow has not yet been run.

Table: seeded faults, each refuted with exit status 1.

| Fault (`>=` or `<` weakened) | Refuted claim                                   | Counterexample    |
| ---------------------------- | ----------------------------------------------- | ----------------- |
| critical entry, `>=` to `>`  | critical at watermark, and entry from two modes | usage equal to ce |
| pressure entry, `>=` to `>`  | `initial_is_not_normal_at_watermark`            | usage 1.0, pe 1   |
| eligibility, `<` to `<=`     | `eligibility_of_special_ages`, equal age        | `(0.0, 0.0)`      |
| recovery, `<` to `<=`        | `recovery_needs_a_reading`                      | usage 0, mark 0   |

The claims that confirm only when split, with their unsplit results, are listed
in the developers' guide. The unsplit result for entry into critical at the
start was measured in a whole-module run, before D15.

## Outcomes & retrospective

Not started.

## Context and orientation

The six targets and their callers' meaning:

- `rust_cleanup/pressure.py`: `initial_mode(usage, config)`,
  `transition_mode(previous, usage, config)`, `mode_cutoff(mode, config)`,
  `exit_watermark(mode, config)`.
- `rust_cleanup/reclaim.py`: `is_eligible(candidate, cutoff_time)`, strict
  `last_activity < cutoff_time`; `None` is never eligible.
- `rust_cleanup/plans.py`: `is_recovered(plan)`, false when usage could not be
  measured, else `usage_after < watermark`.

`rust_cleanup/config.py` holds `CleanupConfig`, `RetentionPolicy`, and
`PressurePolicy`. Tests use pytest with xdist and a 30-second timeout.
`hypothesis` is `>=6.0,<7` in the `dev` group. `pyproject.toml` sets
`[tool.mutmut] also_copy`, and `tests/test_mutation_workflow.py` fails if a
test names a repository path the list omits. Skills used for this plan:
`execplans`, `python-verification`, `hypothesis`, `crosshair`.

## Conformance basis

- `docs/roadmap.md` task 1.3.1 and `docs/design-doc.md` section 9.1, at
  `a83bf20`. There is no separate terms of reference.
- `REQ-inventory`: every `@given` property is mapped to its assertion and
  uncovered domain.
- `REQ-pin`: compatible CrossHair tooling is pinned for Python 3.14.
- `REQ-syntax`: a contract syntax and real function targets are chosen.
- `REQ-budget`: per-path and per-condition budgets and unsupported cases are
  recorded.
- `REQ-separate`: symbolic runs are separately reproducible.
- `REQ-honest`: neither a timeout nor an unanalysed target counts.

Trace: `REQ-pin`, `REQ-separate`, `REQ-honest` to `EP-M1`; `REQ-syntax`,
`REQ-budget` to `EP-M2`; `REQ-inventory` to `EP-M3`.

## Verification plan

### Abstract model

A run is a set of declared postconditions. Each ends in exactly one of
`confirmed`, `refuted`, `not-confirmed`, `precondition-unmet`, `skipped`, or
`tool-error`. The run succeeds only when every required postcondition is
`confirmed` and every negative control is `refuted`.

### Invariants and lemmas

- `INV-no-vacuous-pass`: success implies that each declared target was listed
  as checked and each of its postconditions was reported confirmed.
- `INV-unknown-fails`: any output line the runner does not recognize, any
  traceback, and any missing report make the run fail.
- `INV-controls`: a run in which a negative control is not refuted fails.
- `INV-inventory-complete`: the inventory has one row for each `@given`
  function in `tests/`, and no row for a function that does not exist.
- `L-harness-reaches-production`: each contract calls the production function
  imported from `rust_cleanup`; no model or copy.

### Axioms (trusted, not verified here)

- `AXIOM-crosshair`: "Confirmed over all paths" means no counterexample exists
  within the preconditions under CrossHair's model of CPython and Z3's theory
  of numbers. Floats are modelled, not IEEE-exact in every case; this is not a
  proof.
- `AXIOM-format`: the message shapes observed in 0.0.118 hold while the pin
  does.

### Methods per obligation

- `INV-no-vacuous-pass` and `INV-unknown-fails`. Method: parameterized pytest
  over recorded CrossHair outputs, one per verdict, plus one Hypothesis
  property that any report set missing a declared postcondition fails. Oracle:
  the table of verdicts above, written by hand. Non-vacuity: the all-confirmed
  case succeeds; removing one line, or adding an unknown one, fails. Artefact:
  `tests/test_verify_contracts.py`.
- `INV-controls`. Method: `tests/contracts/controls.py` holds the
  `usage == 80` contract and one unsatisfiable precondition; every real run
  must report the first refuted and the second unmet. Negative control: mark
  the control as confirmed in a recorded output and see the run fail.
- `L-harness-reaches-production`. Method: for each harness, the seeded fault of
  `EP-M2`: copy `rust_cleanup/` to a temporary directory, plant one fault, run
  with that directory first on `PYTHONPATH`, and see the contract refuted. The
  copy is never committed.
- `INV-inventory-complete`. Method: a pytest that walks `tests/` with `ast` and
  compares the names with the inventory table. Red: a table with one row
  removed.

No formal proof is needed: the predicates are small comparisons, and the risk
this task addresses is a tool that reports nothing, not an unproved algorithm.

### Suggested BDD features (proposed)

The repository's behaviour does not change, so these are acceptance cases for
the runner, exercised by `tests/test_verify_contracts.py`:

```gherkin
Feature: Symbolic verification runner
  Scenario: A silently skipped target fails the run
    Given a declared target that CrossHair lists as not checked
    When the contracts are verified
    Then the run fails and names the target
  Scenario: An inconclusive result is not a pass
    Given a required postcondition reported "Not confirmed"
    When the contracts are verified
    Then the run fails and prints "not verified"
```

## Plan of work

### `EP-M1` pinned tooling and a runner that cannot pass vacuously

Add the two pins to `[dependency-groups] dev` and run `uv lock`; confirm the
package list in `Tolerances`. Write `tests/test_verify_contracts.py` first,
with recorded outputs, and see it fail on the missing module. Then write
`scripts/verify_contracts.py`:

- a manifest of harness modules, their targets, the number of postconditions
  each declares, and whether each is required;
- a first pass, `crosshair check --list_targets --json`, compared exactly with
  the manifest;
- a second pass, `crosshair check --report_all --analysis_kind=PEP316` per
  module, with the budgets passed on the command line;
- classification of every output line, matched to the `post:` line numbers read
  from the harness source;
- a wall-clock limit of 600 s for each module and 1,500 s for the whole run;
  reaching either stops the child process and counts as not verified;
- exit 0 for success, 1 for a refutation, 2 for anything unverified or broken;
- a summary that prints the versions, budgets, and one verdict per contract.

Add `tests/contracts/controls.py`, one harness for `exit_watermark`, and a
`verify-contracts` Makefile target that runs the script through
`$(UV_GATE) run`. Keep CrossHair out of `make all` and `make test`. Commands
run through a cuprum catalogue that names only `crosshair`, and the tests
replace it with `cmd-mox`. Add `.github/workflows/verify-contracts.yml` (manual
dispatch, `make verify-contracts`) and a test of its triggers and pins. A test
also asserts that no file under `tests/contracts/` matches pytest's collection
patterns.

### `EP-M2` qualified contracts for the six targets

Add `tests/contracts/pressure.py` and `tests/contracts/retention.py`. Start
from the trial shapes:

```python
def from_critical(usage: float, pe: int, px: int, ce: int, cx: int) -> Mode:
    """Check that critical mode is not left early.

    pre: 0 <= px < pe <= cx < ce <= 100
    pre: 0.0 <= usage <= 100.0
    post: usage < cx or __return__ is Mode.CRITICAL
    """
    return transition_mode(Mode.CRITICAL, usage, _config(pe, px, ce, cx))
```

Budgets: `--per_condition_timeout=60` (CPU seconds), `--per_path_timeout` left
at CrossHair's square-root default, about 7.7 s. Qualify each postcondition
with five consecutive runs. For the one that the trials could not confirm
("critical at entry" from the pressure mode), try in order: a single claim per
function; an extra precondition splitting the usage range at `ce`; a budget of
120. If it is still not confirmed, list it in the manifest as not required,
print it as not verified, and name the Hypothesis or example test that samples
it. A not-required contract that is refuted still fails the run.

For each harness run the seeded fault and record the counterexample. Record in
`docs/developers-guide.md` the versions, budgets, run time, preconditions, and
the unsupported cases: symbolic `Mode` arguments beside floats, symbolic whole
configurations and plans, NaN, filesystem, `/proc`, locks, subprocesses, and
the whole sweep.

### `EP-M3` inventory and documentation

Move both appendices into `docs/verification-inventory.md`, add its
completeness test, link it from `docs/contents.md`, update design section 9.1
(counts, table, and what CrossHair now covers), add `tests/contracts` and the
make target to the developers' guide and `docs/repository-layout.md` if it
lists such paths, and tick roadmap 1.3.1.

## If CrossHair stops working

This covers a failed install, a crash, or a required contract that stops being
confirmed, on this or a later interpreter.

1. Do not widen a budget past 120 s, unpin, or drop the contract. Keep the run
   failing until one of the next steps is recorded.
2. Try the newest `crosshair-tool`, and rerun all contracts and controls.
3. Replace the affected contract by an exhaustive boundary check in ordinary
   pytest: every ordering of the thresholds over the integers 0 to 100 that the
   predicate distinguishes, with usage at each threshold and at
   `math.nextafter` on both sides. The targets only compare numbers, so these
   are the cases that can differ. It is bounded evidence over integer
   thresholds, deterministic, and needs no new tool.
4. Mark the contract "not verified by symbolic search" in the manifest and the
   guide, and ask whether 1.3.2 may proceed on the boundary check. Roadmap
   1.3.2 asks for CrossHair searches, so that is the approver's decision.

## Milestones and plateaus

- `EP-M1`: tooling pinned; the runner, controls, and one harness pass; all
  gates pass. Check: no production change, no runtime dependency. Recovery:
  revert the commit. Remaining: five targets, inventory. Compatibility: none.
- `EP-M2`: six targets with recorded verdicts. Check: every required contract
  confirmed five times; trace links current. Recovery: revert. Remaining:
  documents. Compatibility: none.
- `EP-M3`: documents and inventory guard; roadmap ticked. Compatibility: none.

## Concrete steps

Working directory: the repository root.

```plaintext
Red:   uv run pytest tests/test_verify_contracts.py  -> missing module
Green: uv run pytest tests/test_verify_contracts.py  -> all pass
Run:   make verify-contracts                          -> exit 0, one verdict
                                                         per contract
Gates: make fmt check-fmt lint typecheck test markdownlint nixie audit
```

Run the gates one at a time, in that order.

## Validation and acceptance

- `make verify-contracts` exits 0 and prints a verdict for every contract.
- Planting `>` for `>=` in a copy of `transition_mode` makes it exit 1 with a
  counterexample.
- Removing a runtime import from a harness makes it exit 2, naming the skipped
  target.
- `make test` passes without starting CrossHair.
- The inventory test fails if a property is added without a row.

## Idempotence and recovery

Every command can be repeated. CrossHair writes nothing into the tree; the
seeded-fault copies go in a temporary directory.

## Artefacts and notes

The trial harnesses were kept in the repository's scratch sidecar and expire;
the claims above and the shape in `EP-M2` are enough to rebuild them. One
command shape was used throughout:

```plaintext
PYTHONPATH=<checkout>:<harness dir> crosshair check <module> \
    --analysis_kind=PEP316 --report_all --per_condition_timeout=60
```

## Interfaces and dependencies

- `scripts/verify_contracts.py`: `python scripts/verify_contracts.py`
  `[--module NAME]`; exit 0, 1, or 2 as above.
- `make verify-contracts`.
- Development group: `crosshair-tool==0.0.118` (MIT), `z3-solver==5.5.0.0`,
  `cuprum>=0.1.0,<0.2`, `cmd-mox>=0.2.0,<0.3`. Both publish CPython 3.14 wheels
  for Linux; CrossHair also publishes them for macOS and Windows.

## Appendix: property inventory at `a83bf20`

There are 43 `@given` functions and no `RuleBasedStateMachine`. "Uncovered"
means outside what the property generates; named tests may cover some of it.

Table: Existing properties, their assertions, and uncovered domains. Test files
are under `tests/` and are named without the `test_` prefix and `.py` suffix.

| File and property                                                           | Asserts                                                              | Uncovered                                                                |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `config_and_pressure`: `transition_mode_always_produces_a_valid_mode`       | Every result is a mode with a positive cutoff, over usage sequences  | Which mode; custom thresholds; usage outside 0 to 100                    |
| `scan_roots`: `selection_is_ordered_deduplicated_and_containment_free`      | No duplicate or nested roots; exactly the outermost set              | Three fixed shapes; order unasserted; links; explicit roots; lazy `home` |
| `state`: `state_round_trip_preserves_every_generated_identity`              | Each saved identity keeps its mode; an unsaved one has none          | Malformed or partly invalid documents; odd path characters; empty map    |
| `pressure_cleanup`: `oldest_first_order_is_monotonic...`                    | Deletion order follows activity time                                 | Ties; unknown activity; input order; several filesystems; other modes    |
| `unresolved_pressure_state`: `a_sweep_saves_its_mode_unless...`             | Deletions, unresolved flag, and saved mode follow the rereads        | Non-critical starts; custom thresholds; more than four targets; dry run  |
| `fallback_rule`: `acceptance_matches_the_documented_predicate`              | Accepts exactly on the predicate; reason is a known token            | Families only as prefixes; reason order when several vetoes hold         |
| `provenance_properties`: `revalidation_reports_the_first_differing_fact`    | Reason and match flag follow scripted facts                          | One record; scripted resolve and identity; several mismatches at once    |
| `mount_table`: `every_escaped_mount_point_is_read_back`                     | Parsed set equals the generated mount points                         | More than six lines; fields other than the mount point                   |
| `mount_table`: `containment_is_by_whole_path_components`                    | Containment equals component-prefix test                             | Root `/`; several points at once; the empty set                          |
| `mount_table`: `a_cut_off_table_never_passes_as_whole`                      | A cut inside a line returns `None`                                   | Cuts at line ends assert nothing                                         |
| `mount_table`: `arbitrary_bytes_never_raise`                                | Result is `None` or absolute points                                  | Over 200 bytes; near-valid lines are unlikely                            |
| `lease_inspection_properties`: `where_the_bytes_are_split_never_changes...` | Parsed inodes do not depend on chunking                              | Malformed lines; over 40 entries                                         |
| `lease_inspection_properties`: `the_answer_is_exactly_what...delivered`     | Union of inodes over all passes                                      | Failing passes                                                           |
| `lease_inspection_properties`: `the_answer_is_none_exactly_when...`         | `None` exactly when some pass fails                                  | The content of a successful answer                                       |
| `lease_inspection_properties`: `a_table_that_shrinks_after...`              | A shrinking table loses and invents nothing                          | Growth; change within one read                                           |
| `lease_identity`: `lease_units_cover_every_ancestor...`                     | Targets and ancestors, once each, byte order, input-order free       | Links; odd names; paths that exist                                       |
| `lease_identity`: `reclaim_unit_is_the_outermost_generated_marker`          | Result is the outermost shaped ancestor                              | Ancestors above the temporary root; links; unreadable directories        |
| `lease_registry_properties`: `generated_acquisitions_match...`              | Lock table agrees with a holder model                                | One unit; no other processes; over 12 operations                         |
| `lease_unleased_properties`: `a_start_holds_shared_locks_or_nothing`        | Busy keeps nothing; acquired holds every tree shared                 | Waiting on an exclusive holder; races; descriptor limits                 |
| `cargo_command`: `the_parser_agrees_with_the_reference`                     | Subcommand and `-C` readings match a reference, or both refuse       | Long options; over four words; `--`                                      |
| `cargo_config_option_properties`: `the_highest_source_wins...`              | Target directory precedence; `--config` never narrows the lease      | Build directory separately; several configuration files; relative forms  |
| `cli_arguments`: `a_percentage_is_accepted_exactly_when...`                 | The option accepts what `int` accepts                                | Range and cross-option checks; other options                             |
| `path_matching`: `ownership_matches_the_replaced_rule`                      | Detector answers as the earlier rule did                             | An oracle of equivalence, not of correctness; fixed tree                 |
| `proc_exit`: `one_thread_that_may_still_run_keeps_it_uncertain`             | Uncertain unless every other thread has ended                        | Leader variation; unreadable records; over five threads                  |
| `proc_exit_races`: `a_departure_never_hides_a_thread...`                    | Verdict follows what was seen ending                                 | Arrivals; reused IDs; departures at other instants                       |
| `proc_exit_retry_properties`: `without_memory_only_the_threads_decide`      | `ENDED` exactly when every thread has, whatever `cwd` reads          | Unreadable records; races; memory present; over six threads              |
| `proc_exit_retry_properties`: `retries_only_drop_processes_and_stop...`     | Fixed pauses, subset and order kept, report counts, no early give-up | A raising look; over six processes; real time                            |
| `combined_properties`: `lock_shortfall_over_generated_profiles`             | Missing outranks unlisted; conditional locks change nothing          | Lock sets other than those the strategy draws                            |
| `combined_properties`: `eligibility_boundary_and_monotonicity`              | Age at the limit is eligible; a newer use never helps                | Several evidence pairs; non-finite times; future times                   |
| `combined_properties`: `last_use_is_the_latest_of_all_the_evidence`         | `last_used` is the maximum                                           | No evidence; non-integer times                                           |
| `combined_properties`: `plan_never_holds_a_group_under_a_whole_target`      | Construction fails exactly on nesting                                | Several filesystems; names beyond `a`, `ab`, `b`                         |
| `combined_properties`: `counts_are_derived_from_dispositions`               | Counts equal a direct tally                                          | Duplicate identities; over eight records                                 |
| `harness_removal_properties`: `removal_keeps_its_invariants`                | Changed files survive; outputs first; shared fingerprints refused    | Two intruders; change inside a group's window                            |
| `removal_properties`: `only_a_complete_marker_under_the_prefix_is_ours`     | Holding exactly on prefix and marker bytes                           | Links; unreadable markers                                                |
| `removal_properties`: `a_removal_stopped_anywhere_can_be_finished`          | Entries whole or absent; syncs precede deletion; rerun finishes      | Two stops; real power loss                                               |
| `removal_properties`: `making_room_leaves_any_generated_output_whole`       | `OUT_DIR` unchanged, fingerprint removed                             | Links; files other than the generated ones                               |
| `removal_properties`: `the_leftover_sweep_takes_only_what_is_recognized`    | Unmarked kept; mounts keep all; recognized leftovers finished        | Concurrent change; several scan roots                                    |
| `statsd_endpoint`: `any_valid_port_and_colon_free_host_constructs`          | Values are stored unchanged                                          | Hosts with colons; control characters                                    |
| `statsd_endpoint`: `any_port_outside_the_range_is_rejected`                 | Raises `ValueError`                                                  | Non-integer ports                                                        |
| `statsd_endpoint`: `a_bare_host_round_trips_through_the_parser`             | `collector:<port>` parses back                                       | Other hosts; bracketed addresses; malformed text                         |
| `statsd_lines`: `render_never_emits_a_negative_or_oversized_counter`        | A counter is written exactly when in range                           | The `deleted` field only                                                 |
| `statsd_lines`: `render_never_emits_a_non_finite_timer`                     | A timer is written exactly when finite and in range                  | Non-float values                                                         |
| `statsd_lines`: `an_out_of_vocabulary_label_is_always_replaced_by_unset`    | Unknown `outcome` and `mode` become the sentinel                     | `dry_run`; empty or non-string labels                                    |

No existing property searches custom thresholds, asserts the hysteresis table,
or reaches `exit_watermark`, `is_eligible` with `None` or `-inf`, or
`is_recovered` directly. Those are the gaps 1.3.2 and 1.3.3 work on.

## Appendix: what mutation testing says about the inventory

A sample of 223 mutants of `roots.py` and `statsd_lines.py` (mutmut 3.10.0,
whole test suite, 2026-12-25) left 25 survivors. A survivor is a changed
program that no selected test rejected. Each was classified by reading the
change; the cases marked as trialled were also run.

Table: Surviving mutants by cause. Numbers are mutmut's mutant numbers.

| Survivors                                               | Count | Class                 | Reason                                                                     |
| ------------------------------------------------------- | ----- | --------------------- | -------------------------------------------------------------------------- |
| `_resolve` 1                                            | 1     | Equivalent            | `strict=None` behaves as `strict=False`                                    |
| `_format_number` 8, 9, 13, 18, 19                       | 5     | Equivalent            | `repr` of a float has no `E` or `X` and always has a point or exponent     |
| `_label_value` 11, 13                                   | 2     | Equivalent            | The default vocabulary is unreachable: only `outcome` and `mode` get there |
| `_classify` 15 to 21                                    | 7     | Unreachable on 3.14   | All in the `RuntimeError` branch (trialled: no such exception)             |
| `_candidate_roots` 3, 6, 16; `select_scan_roots` 15, 18 | 5     | Equivalent to callers | They change `builtin` on nested skips; only absent roots consult it        |
| `_field_line` 1 (`or` to `and`)                         | 1     | Gap                   | No test sends a numeric field outside the vocabulary                       |
| `_bounded_number` 9 (`<=` to `<`)                       | 1     | Gap                   | No test sends exactly `10**12`                                             |
| `_format_number` 3, 10                                  | 2     | Gap                   | No test checks the written text of a float with over six decimals          |
| `_candidate_roots` 9                                    | 1     | Gap                   | No test selects default roots with `home` as a function, as the CLI does   |

So 5 survivors are gaps, 13 are equivalent (5 of them only as far as current
callers go: `SkippedRoot.builtin` is a documented attribute that a direct
assertion would pin), and 7 are in code that cannot run.

For the properties:

- `render_never_emits_a_negative_or_oversized_counter` draws `st.integers()`,
  which is unlikely to hit the bound. Add `@example(10**12)` and
  `@example(10**12 + 1)`.
- `render_never_emits_a_non_finite_timer` asserts that a line is written, not
  what it says. Assert that the written number reads back as the input.
- No property varies the field name, so nothing states that an unknown numeric
  field is dropped. This is the most serious gap: that rule stops a forged
  record widening the series. It belongs to 1.3.4.
- The `home` gap is in no property's domain; an example test is enough.

## Revision note

- 2026-12-25: first draft, after CrossHair trials and the property inventory.
- 2026-12-25: added the surviving-mutant classification and the unreachable
  symlink-loop branch. Milestones and tolerances are unchanged.
- 2026-12-25: approved with five conditions: pins in `dev`; a manual-dispatch
  workflow; the scripting standards; `main` at `07d81e9`; wall-clock limits.
  Tolerances rose to 16 files, 40 lines, and three lock packages.
- 2026-12-25: `EP-M1` done. The runner is two modules with a 450-line limit
  (D8); harness lint exemptions recorded (D9).
