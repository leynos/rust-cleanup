# 1.3.1 Inventory the properties and qualify a verification runner

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: locally qualified on 28 December 2026. Previously complete (approved by
the desk on 2026-12-25, with conditions; reopened and completed on 2026-12-26).
The hosted workflow first ran on 31 December 2026 and passed (the 1.3.2 plan
records the run).

Branch: `roadmap-1-3-1`, stacked on `roadmap-1-3-5`. Its exclusive boundary is
the head of that layer: every commit after it belongs to this task. On
2026-12-27 the stack was replayed onto main (this layer's boundary before was
`4da6d7b`), and commit names below are those of before that replay. The trials
were made at `a83bf20`; the inventory was brought up to date on 2026-12-26 with
the rows of 1.3.3, 1.3.4 and 1.3.5.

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

On 28 December the review repair revises the limits below to 680 runner lines,
1,075 test lines outside the harness and 290 documentation lines. The replay
used 590, 990 and 245 respectively. The additional scope covers one source read
per harness, malformed input and process exit tests, and contract author
guidance. The first extraction produced 691 script lines and left source
loading and command execution mixed with verdict handling. Separating those two
responsibilities into their own modules also leaves room for the next layer's
spread checks. The revised limits are 750 script lines and 22 files, including
the two new modules. The malformed listing review added 40 lines to the test
allowance, to 1,115, for process controls and the shared script launcher
brought forward from 1.3.2. Other limits stand.

Count against the stack boundary with
`git diff --numstat d7dfb257...HEAD -- . ':(exclude)docs/execplans/'`, where
`d7dfb257` is the commit of main the branch now sits on. Earlier records name
the boundary they were counted from. Net lines are additions minus deletions.
`uv.lock` is generated and is checked by package name instead.

- Files: more than 28, not counting `uv.lock`, stop and escalate (raised from
  16; D17, D20, D24).
- Production code under `rust_cleanup/`: any change, stop and escalate.
- Runner code under `scripts/`: more than 1,150 net lines (raised from 300; D8,
  D10, D17, D22, D24).
- The workflow and its contract test: 40 lines beyond the limits below.
- Harness modules under `tests/contracts/`: more than 410 net lines (raised
  from 220; D11, D14, D20).
- Test code elsewhere under `tests/`: more than 1,200 net lines (raised from
  350; D14, D17, D20, D22, D24, and on 2026-12-26 by D23 and then, for the
  tests that start the script as a process, to 980, and for the module
  docstrings a review asked for, to 1,000).
- Configuration (`pyproject.toml`, `Makefile`): more than 45 net lines.
- Lock file: any new package beyond `cattrs`, `crosshair-tool`, `lsprotocol`,
  `mypy-extensions`, `pygls`, `typeshed-client`, `typing-inspect`, `z3-solver`,
  `cuprum`, `cmd-mox`, and `pywin32` (Windows only, from `cmd-mox`), stop and
  escalate.
- Documentation: more than 330 net lines (raised from 290; D24).
- Dependencies or interfaces beyond those above, stop and escalate.
- Search: if a required contract is not confirmed in five consecutive runs at
  the stated budget, do not raise the budget past 120 CPU seconds; restate the
  contract as in `EP-M2`, or escalate. Replaced on 2026-12-26 by D20 and D21: a
  claim is judged across 24 environment sizes, not by repeated runs.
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
  never treat "not confirmed" as a pass. Since 2026-12-26 a claim is qualified
  across environment sizes instead (D20).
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
  and is replayed onto its new head from the boundary above. Closed on
  2026-12-26: the branch is now stacked on the roadmap 1.3.5 layer.

## Progress

- [x] 2026-12-28. Resolve review findings on harness input, Pylint scope
  and author guidance. Test unreadable and malformed sources before fixing the
  runner. Require status 2 and an explicit unverified verdict.

- [x] (2026-12-25) Reconnaissance, CrossHair trials, property inventory, draft.
- [x] (2026-12-25) Plan approved by the desk; `origin/main` `07d81e9` merged.
- [x] (2026-12-25) `EP-M1` pinned tooling and a runner that cannot pass
  vacuously.
- [x] (2026-12-26) `EP-M2` qualified contracts for the six targets, with
  budgets.
- [x] (2026-12-26) `EP-M3` inventory document, guides, design section 9.1,
  roadmap checkbox. `docs/repository-layout.md` was first left alone for the
  16-file limit, and gained a sentence on `tests/contracts/` under D17.
- [x] (2026-12-26) Reopened: a fixed environment for CrossHair (D19),
  qualification across 24 environment sizes (D20), and three claims split (D21).
- [x] (2026-12-26) Replayed onto the roadmap 1.3.5 layer and the inventory
  brought up to date.
- [x] (2026-12-26) The five findings on pull request 105 addressed (D22). After
  the change `make verify-contracts` confirmed all 20 required claims. One
  fault per harness module was replanted in a copy of the tree: a control that
  could no longer be refuted gave exit 2, `<=` for `<` at the pressure exit
  threshold and in the age cut each gave exit 1. The environment and
  CrossHair's arguments are unchanged, so the 24-size spread was not repeated.
- [x] (2026-12-26) The second assessment of pull request 105 addressed (D23).
  On the code after it, `make verify-contracts` confirmed all 20 required
  claims. The acceptance criteria's own faults were run in a copy of the tree:
  each of the two `>=` in `transition_mode` made `>` gave status 1 and a last
  standard-output line beginning `REFUTED`; removing the runtime import of
  `Mode` from the pressure harness gave status 2, a last line beginning
  `NOT VERIFIED`, and the skipped targets by name. Each run was narrowed with
  `--module pressure_contracts`, so the line also says that it was partial.
- [x] (2026-12-26) Tests added for the command as a process: its real exit
  status and last standard-output line for each verdict and for an unknown
  `--module`, and `make -n` showing that nothing from the environment reaches
  its command line. With the status dropped at the script's exit, the three
  cases that expect a non-zero status failed.
- [x] (2026-12-27) Replayed onto main with the stack. Main's three properties
  are listed in the inventory, so it now covers 64. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` and `test`
  all pass, the tests on four workers (`PYTEST_XDIST_WORKERS=4`): 2,105 passed,
  513 skipped.
- [x] (2026-12-31) Repaired one escape from the verdict contract: a report
  line with a NUL in its path, or a line number too long for Python to read,
  ended the runner with a traceback. Both now end in `NOT VERIFIED` and status
  2; the tests failed first.
- [x] (2026-12-31) Rebased onto main and listed its new generated property in
  the inventory; with two more from a later rebase it covers 67. Separated the
  runner's dependencies and rendering (D24); the hang tests run on a fake clock.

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

Real CrossHair 0.0.118 runs, recorded on 2026-12-26 before the report reader
was tightened: confirmed, unmet precondition and "Not confirmed" each exit 0, a
counterexample exits 1, and all four are silent on standard error, as is
`--list_targets`. A target that does not exist exits 1 with no report and a
traceback on standard error.

Checking all 61 inventory rows against their generators and assertions found 12
with a false or overstated cell. The completeness test compares names only.

CrossHair 0.0.118 names the harness in a report by the absolute path it
imported it from, keeping a symbolic link in that path.

Before D23, `--source` naming a directory with no `rust_cleanup` still ended
`verified`: the editable install in the runner's environment supplied the
package from this checkout.

## Decision log

- 2026-12-28. Read each harness once and share the parsed line maps between
  listing, reporting and diagnosis. Previously a missing file, syntax error or
  invalid UTF-8 could escape as a runner crash and resemble a refutation. All
  six direct and subprocess regressions failed before this change. Carry the
  new parser interface into the spread runner on the next layer.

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
  context changed. Date/Author: 2026-12-25, desk. Later note, 2026-12-26: the
  branch was replayed again, onto the roadmap 1.3.5 layer.
- D13. (Superseded in part by D24.) Decision: `tests/checked_run.py` gains
  `run_within`, which returns how a command ended, and both `run_checked` and
  the contract runner use it. Rationale: the runner must read output after a
  non-zero exit, which `run_checked` turns into an exception, and its own
  deadline code could wait for ever on a pipe held by a grandchild.
  Date/Author: 2026-12-25, implementer.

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

- D16. Decision: a target whose search fails is named and the others are still
  searched; a counterexample for a required claim gives status 1 even when
  something else went unverified; a process is heard only about its own target.
  Rationale: review showed that one failing target discarded its module's
  reports, counterexamples included. Date/Author: 2026-12-26, desk.

- D17. Decision: 18 files, 580 lines under `scripts/`, and 700 lines of tests
  outside `tests/contracts/`. Rationale: the runner fix and its tests, a module
  of their own under the 400-line cap, and the repository-layout sentence.
  Date/Author: 2026-12-26, desk.
- D18. Decision: the runner passes `--per_path_timeout=30`, as a margin and
  not a fix. A person may rerun a run that exits 2 on an idle machine; the
  runner never retries. Date/Author: 2026-12-26, desk. Later note, 2026-12-26:
  D19 to D21 replace the advice to rerun; the developers' guide asks for no
  retries.
- D19. Decision: the runner starts CrossHair with `env -i` and a fixed set of
  variables. Rationale: one checkout then gives one answer. Date/Author:
  2026-12-26, desk. Later note, same day: the rationale claimed too much. The
  names are fixed, the values of `PATH`, `HOME` and `TMPDIR` are not, and the
  cause of the dependence is unknown (D22).
- D20. Decision: a claim qualifies when it confirms at all of 24 environment
  sizes; this replaces five repeated runs. Harnesses may be 410 lines. The
  sizes were first twenty, all even; 67, 79, 83 and 87 were added before the
  result was judged, so that parity or alignment could not hide. Date/Author:
  2026-12-26, desk. Granted the same day: 760 lines of other tests and 21 files.
- D21. Decision: a claim that fails the spread is split into parts that cover
  exactly the same inputs; one still failing after a second split stops being
  required, with a generated property as fallback. Date/Author: 2026-12-26,
  desk.
- D22. Decision: after the assessment of pull request 105. The runner takes no
  option from `INPUT_` variables and marks a narrowed run as partial; a process
  that writes to standard error, or whose status disagrees with its report,
  verifies nothing; the three statuses are the script's, and
  `make verify-contracts` tells a refutation apart only by the verdict line,
  the last line of the script's standard output, which Make's own error follows
  on standard error; no verdict line means not verified; the repeatability
  claim is cut to what was seen. 60 more lines of scripts and 90 of tests.
  Date/Author: 2026-12-26, desk.
- D23. Decision: after the second assessment. A report counts only if it names
  the harness file; a run with no harness, no target or no `rust_cleanup` in
  `--source` verifies nothing; CrossHair is taken from beside the interpreter.
  What the runner still takes on trust is listed under "Verification plan". 30
  more lines of scripts and 70 of tests. Date/Author: 2026-12-26, desk.

### Correction, 2026-12-26: the solver's limit is wall-clock

Statements above that the budgets count CPU seconds are incomplete. CrossHair's
condition and path deadlines do, but it gives Z3 a wall-clock limit for each
query of half the per-path timeout, about 3.9 seconds by default. A later whole
run left three claims not confirmed at load about 110 on 32 cores, each of
which then confirmed ten times of ten alone at load 70 to 112. Without `-v`,
alternating the default with `--per_path_timeout=30` gave 30 confirmed of 30 at
load 19 to 30.

- The solver's clock is neither shown to cause the failure described below nor
  excluded as a part of it. Every unconfirmed result seen with `-v` came with
  Z3 returning "unknown: timeout", but `-v` itself changes the queries.
- Not shown: that 30 helps under heavy load, since no comparison was made
  there.
- Against: with `-v` on, which itself changes the queries, one query of
  `below_entry_from_normal` ran past 15 seconds at load 23. That claim is the
  weak one.

### 2026-12-26: the outcome depends on the process environment

With `--per_path_timeout=30`, `initial_is_not_critical_below`,
`below_entry_from_normal` and `normal_again_from_critical` were not confirmed
together in eight whole runs on the 1.3.2 branch, and were confirmed at other
times from the same committed tree. The environment, `argv` and working
directory of a failing CrossHair process were copied from `/proc` and replayed
by hand for `below_entry_from_normal`:

```text
.tools/verify-venv/bin/python .tools/verify-venv/bin/crosshair check \
  --report_all --per_condition_timeout=60 --per_path_timeout=30 \
  --analysis_kind=PEP316 pressure_contracts.below_entry_from_normal
```

Table: outcome by number of environment variables, nothing else changed.

| Variables                      | Outcome                |
| ------------------------------ | ---------------------- |
| 73, 74, 75, 76, 77             | confirmed, 4 to 6 s    |
| 67, 79, 82, 83, 84, 87, 91, 99 | not confirmed, 60 s up |

Removing different unrelated variables had the same effect. The length of
values and disabling address space layout randomization did not change the
outcome. The inference, not yet shown, is that CrossHair's search order depends
on the Python heap layout. Earlier "alone" runs used the calling shell's
environment with `PYTHONPATH` set, not the environment `make` gives the runner.

The cause is not known, and neither machine load nor the path limit is ruled
out. Failures at loads of 13 to 40 and passes at 57 to 110 show only that a
heavy load was not needed for the failure, and failures with a path limit of 30
do not exclude the per-query timeout; the developer guide records both as open.
In the hand replay, neither the length of environment values nor the way the
runner starts the process changed the outcome. Unshown hypothesis: CrossHair
names some solver terms after object addresses, so whatever moves the heap
steers the search; the three claims flipping together would follow. Reporting
this upstream is the user's decision.

Repeated runs in one environment are one sample. See D19 to D21.

### Spread, fault and coverage record

The spread searches each required claim with 6, 10, 14 and so on to 82
environment variables, and with 67, 79, 83 and 87 (24 sizes; 6 is what the
runner gives), stopping at the first failure. Unsplit, 13 of 16 pressure and
retention targets passed; `initial_is_not_critical_below` and
`below_entry_from_normal` failed at 46 and `normal_again_from_critical` at 6.
On 26 December, after the split, all 18 targets (20 claims) with separate
watermark arguments confirmed at all 24 sizes, none taking more than 14
seconds. The 28 December revision below records the later paired inputs.

Table: the split claims. Each keeps `0 <= px < pe <= cx < ce <= 100`, and the
parts of a row meet and do not overlap.

| Old claim and domain                              | Parts                                                                                                       |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| start: `0 <= usage < ce`, not critical            | `initial_is_normal_below` (`usage < pe`, normal); `initial_is_not_critical_between` (`pe <= usage < ce`)    |
| from normal: `0 <= usage < ce`, not critical      | `below_both_from_normal` (`usage < pe`); `between_entries_from_normal` (`pe <= usage < ce`)                 |
| from critical: all usage, normal iff `usage < px` | `below_exit_from_critical` (`usage < px`, normal); `from_exit_up_from_critical` (`px <= usage <= 100`, not) |

Table: one planted fault per new part, each through `make verify-contracts`.

| Fault                                   | Claims refuted                                                   |
| --------------------------------------- | ---------------------------------------------------------------- |
| from normal, critical below `pe`        | `below_both_from_normal`                                         |
| from normal, critical from `pe` to `ce` | `between_entries_from_normal`                                    |
| start, critical from `pe` to `ce`       | `initial_is_not_critical_between`, `between_entries_from_normal` |
| from critical, pressure below `px`      | `below_exit_from_critical`                                       |
| from critical, normal from `px` up      | `from_exit_up_from_critical`                                     |

The third fault cannot be caught by one claim alone: normal mode takes its next
mode from `initial_mode`.

### Whole runs, shared process and one process per target

The five whole runs that searched each module in one process all exited 2:
115.8, 113.5, 114.5, 232.7 and 106.6 wall-clock seconds, each leaving
`below_entry_from_normal` not confirmed, and the fourth also
`initial_is_critical_at_watermark` and `normal_again_from_critical`. With one
process per target, five whole runs exited 0 in 53.3, 47.4, 57.1, 56.6 and 54.2
seconds, and one more after D16 in 58.3. A run with a seeded fault took 110
seconds. The limits (600 seconds a module, 1,500 the run, 40 minutes the
workflow job) leave room for the worst seen, 233 seconds.

That one claim's search affects the next one's in a shared process is a
hypothesis. The new runs support it without proving it. A check on 2026-12-26
did not reproduce the failure: `below_entry_from_normal` confirmed three times
of three both alone (3 to 4 seconds) and named after its seven neighbours in
one process. Those eight shared claims took 82 to 140 seconds, several times
their sum alone, so sharing does change the search.

### Qualification record

Every required claim was confirmed five times of five at 60 CPU seconds, alone
on 2026-12-25 and 2026-12-26 (load 10 to 98 on 32 cores; 0.4 to 6.5 CPU seconds
each), and then in five whole runs. No claim passed narrowly: the largest used
about a ninth of its budget. The hosted workflow has not yet been run. Later
note, 2026-12-26: these runs shared one environment, so they were one sample;
the spread above replaces them.

Table: seeded faults, each refuted with exit status 1.

| Fault (`>=` or `<` weakened) | Refuted claim                                   | Counterexample    |
| ---------------------------- | ----------------------------------------------- | ----------------- |
| critical entry, `>=` to `>`  | critical at watermark, and entry from two modes | usage equal to ce |
| pressure entry, `>=` to `>`  | `initial_is_not_normal_at_watermark`            | usage 1.0, pe 1   |
| eligibility, `<` to `<=`     | `eligibility_of_special_ages`, equal age        | `(0.0, 0.0)`      |
| recovery, `<` to `<=`        | `recovery_needs_a_reading`                      | usage 0, mark 0   |

The pressure-entry fault was also run through `make verify-contracts`, after a
clean run confirmed the claim: the runner exited 1 with a counterexample naming
`initial_is_not_normal_at_watermark`. In that run
`initial_is_not_critical_below`, which the fault does not affect, was not
confirmed, so an unconfirmed claim beside a counterexample is not evidence
about the fault.

The claim now split as `initial_is_not_critical_between` was then
`initial_is_not_critical_below`. The claims first split at a watermark were
entry into critical over every usage, not confirmed within 60 CPU seconds;
"usage below `ce`, or critical" from pressure mode, likewise; and "normal
exactly when usage is below `pe`" at the start, not confirmed within 120. The
unsplit result for entry into critical at the start was measured in a
whole-module run, before D15.

- D24. Decision: after the architecture assessment of pull request 105. The
  deadline runner moves to `scripts/process_run.py`, so that no script imports
  from `tests/`. What a launch takes from its surroundings (the CrossHair
  directory, the variable names and their values, the clock and the process
  runner) is one frozen `crosshair_process.Launch`, so tests pass their own
  instead of patching module variables. `contract_report.judge` decides and
  `render` words. The parser keeps its one `Path.resolve` call, now named in
  its docstring, because a report through a link must count. Against
  `c97a21e5`, the branch comes to 1,129 net lines under `scripts/` (750 allowed
  before), 1,170 of test code outside the harness (1,115), 307 of documentation
  (290) and 27 files (22); the move of the deadline runner, the required split
  and their tests account for it. The limits rise to 1,150, 1,200, 330 and 28.
  Date/Author: 2026-12-31, implementer, carrying out the desk's instruction to
  action every item of the assessment.

## Outcomes & retrospective

The original 26 December harnesses confirmed 20 required claims over six
production predicates at all 24 sizes. The 28 December harnesses use a
different input representation. Their own `make verify-contracts` run checks
one environment, with two negative controls. The separate 1.3.2 spread included
the revised pressure file but used an extended retention file. A separate D20
replay below qualified both current files at all 24 sizes. The inventory covers
all 67 generated properties and the one state machine, and a test keeps the
properties complete. No production code changed and no production defect was
found. The hosted workflow first ran on 31 December 2026, once it was on the
default branch, and passed (the 1.3.2 plan records the run).

Limits were raised on the way: the runner from 300 to 580 lines, harnesses from
220 to 410, other tests from 350 to 760, and files from 16 to 21, each because
verification grew and the estimates left too little for docstrings and lint.
Three lessons apply to later tasks. Repeated runs in one environment are one
sample: qualify a claim across environments. Qualify a claim under the
conditions the runner will use: claims confirmed alone failed in a shared
process. And read a gate's exit status, not a log's tail: one commit went in
failing lint.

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

For the review repair, require both the direct call and the installed
interpreter running the script to return 2 when a harness disappears, contains
invalid UTF-8 or has a syntax error. All six tests previously failed. Check
that the runner reads each source once. This binds the line maps to one parse,
but assumes a stable checkout while CrossHair runs. Run the three
`test_verify_contracts*.py` modules and `make verify-contracts` to check the
controls still fail for the intended reasons.

### Abstract model

A run is a set of declared postconditions. Each ends in exactly one of
`confirmed`, `refuted`, `not-confirmed`, `precondition-unmet`, `skipped`, or
`tool-error`. The run succeeds only when every required postcondition is
`confirmed` and each control produces its expected result, one `refuted` and one
`precondition-unmet`.

### Invariants and lemmas

- `INV-no-vacuous-pass`: success implies that each declared target was listed
  as checked and each required postcondition was reported confirmed.
- `INV-unknown-fails`: any output line the runner does not recognize, any
  traceback, and any missing report make the run fail.
- `INV-controls`: the false claim must be refuted and the impossible
  precondition reported unmet.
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

### What stands between "CrossHair started" and "verified"

Table: each fact a success rests on, what refuses the bad case, and the test
that shows it (`INV-no-vacuous-pass`).

| Fact                                                            | Refused by                                              | Shown by                                                                                                  |
| --------------------------------------------------------------- | ------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| CrossHair is the one installed with the runner                  | `Launch.scripts`, read by `_launch_parameters`          | `test_only_the_interpreters_own_crosshair_is_run`                                                         |
| Tool versions are the pinned ones                               | `uv sync --locked` under Make, pins in the script block | `test_the_script_block_pins_what_the_project_pins`; a run by hand in another environment only prints them |
| There is a harness, and a target in each                        | guard in `verify`                                       | `test_a_run_with_nothing_of_its_own_to_search_is_not_verified`                                            |
| `rust_cleanup` comes from `--source`, not the installed package | guard in `verify`; `--source` leads `PYTHONPATH`        | the same test; `test_each_target_is_searched_on_its_own_with_the_path_limit`                              |
| The file reported on is the harness whose lines were read       | path check in `_read_line`                              | `test_one_report_from_the_harness_itself_is_believed`, `test_a_report_through_a_link_is_the_same_file`    |
| The report is about the function asked for                      | `read_report` accepts its claim lines only              | `test_a_process_is_heard_only_about_its_own_target`                                                       |
| CrossHair analyses exactly the declared targets                 | `check_targets`                                         | `test_a_skipped_target_fails_and_is_named`                                                                |
| The harness has as many claims as declared                      | `check_targets`                                         | `test_a_claim_count_that_drifts_from_the_harness_fails`                                                   |
| Each claim is reported once, in known words                     | `read_report`, `status_of`                              | `test_any_other_report_fails` (no report, unknown message), the "twice" case above                        |
| The process ended as its report says, and silently              | `read_report`                                           | `test_a_report_must_agree_with_how_the_process_ended`, `test_a_tool_failure_is_not_a_counterexample`      |
| The search finished in time, or started at all                  | `_launch_parameters`, `run_crosshair`                   | `test_a_hung_search_stops_at_the_wall_clock_limit`, `test_a_search_that_cannot_start_is_not_verified`     |
| Every harness file is in `MANIFEST`, controls included          | a test, not the runner                                  | `test_every_shipped_claim_is_declared`                                                                    |
| A narrowed run is not read as a whole one                       | the "partial run" label                                 | `test_the_command_takes_no_option_from_the_environment`                                                   |

Taken on trust, with nothing to refuse the bad case:

- The text of a claim. `MANIFEST` declares how many each function has, and the
  harness file is the only statement of what they say, so a weakened claim or a
  narrowed precondition is for review to catch.
- A claim marked `OPTIONAL` may stay unconfirmed. `MANIFEST` has none.
- With `--source` naming another tree, the verdict does not say which tree.
- The harness file does not change while the run reads and searches it.

### Methods per obligation

- `INV-no-vacuous-pass` and `INV-unknown-fails`. Method: parameterized pytest
  over recorded CrossHair outputs, one per verdict, plus one Hypothesis
  property that any report set missing a declared postcondition fails. Oracle:
  the table of verdicts above, written by hand. Non-vacuity: the all-confirmed
  case succeeds; removing one line, or adding an unknown one, fails. Artefact:
  `tests/test_verify_contracts.py`.
- `INV-controls`. Method: `tests/contracts/control_contracts.py` holds the
  `usage == 80` contract (`narrow_counterexample`) and one unsatisfiable
  precondition (`unsatisfiable_precondition`); every real run must report the
  first refuted and the second unmet. Negative control: mark the control as
  confirmed in a recorded output and see the run fail.
- `L-harness-reaches-production`. Method: for each harness, the seeded fault of
  `EP-M2`: copy `rust_cleanup/` to a temporary directory, plant one fault, run
  with that directory as the runner's `--source`, and see the contract refuted.
  The copy is never committed.
- `INV-inventory-complete`. Method: a pytest that walks `tests/` with `ast` and
  compares the names with the inventory table. Red: a table with one row
  removed. Artefact: `tests/test_verify_contracts_shipped.py`.
- Added on 2026-12-26: a failing target hides no other, each target has its own
  process, and no caller's variable reaches a search except `PATH`, `HOME` and
  `TMPDIR`. Artefact: `tests/test_verify_contracts_isolation.py`.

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

All three milestones are done. The text below is the plan as approved, with
file names corrected; D15, D19, D20 and D21 record what later changed.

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
run through a cuprum catalogue, and the tests replace `crosshair` with
`cmd-mox`. Since D19 the catalogue names only `env`, which starts CrossHair. Add
`.github/workflows/verify-contracts.yml` (manual dispatch,
`make verify-contracts`) and a test of its triggers and pins. A test also
asserts that no file under `tests/contracts/` matches pytest's collection
patterns.

### `EP-M2` qualified contracts for the six targets

Add `tests/contracts/pressure_contracts.py` and
`tests/contracts/retention_contracts.py`. Start from the trial shapes:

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
at CrossHair's square-root default, about 7.7 s (30 since D18). Qualify each
postcondition with five consecutive runs. For the one that the trials could not
confirm ("critical at entry" from the pressure mode), try in order: a single
claim per function; an extra precondition splitting the usage range at `ce`; a
budget of
120. If it is still not confirmed, list it in the manifest as not required,
print it as not verified, and name the Hypothesis or example test that samples
it. A not-required contract that is refuted still fails the run. As built,
every claim is required.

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

Since D21, a claim that stops being confirmed is first split into parts that
cover the same inputs.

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

- `make verify-contracts` passes and prints a verdict for every contract.
- Planting `>` for `>=` in a copy of `transition_mode` makes the script exit 1
  with a counterexample and a last line of `REFUTED`.
- Removing a runtime import from a harness makes the script exit 2, naming the
  skipped target.
- `make test` passes without starting CrossHair.
- The inventory test fails if a property is added without a row.

Revised on 2026-12-26 (D22): these asked Make for the script's statuses, but
Make exits 2 whenever the recipe fails. Faults run earlier through
`make verify-contracts` with `INPUT_SOURCE` are now run with `--source`.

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
  `[--module NAME] [--source DIR] [--module-limit S] [--run-limit S]`; exit 0,
  1, or 2 as above.
- `make verify-contracts`.
- Development group: `crosshair-tool==0.0.118` (MIT), `z3-solver==5.5.0.0`,
  `cuprum>=0.1.0,<0.2`, `cmd-mox>=0.2.0,<0.3`. Both publish CPython 3.14 wheels
  for Linux; CrossHair also publishes them for macOS and Windows.

## Appendices

The property inventory and the classification of surviving mutants moved to
`docs/verification-inventory.md` in `EP-M3`.

## Revision note

- 2026-12-25: first draft, after CrossHair trials and the property inventory.
- 2026-12-25: added the surviving-mutant classification and the unreachable
  symlink-loop branch. Milestones and tolerances are unchanged.
- 2026-12-25: approved with five conditions: pins in `dev`; a manual-dispatch
  workflow; the scripting standards; `main` at `07d81e9`; wall-clock limits.
  Tolerances rose to 16 files, 40 lines, and three lock packages.
- 2026-12-25: `EP-M1` done. The runner is two modules with a 450-line limit
  (D8); harness lint exemptions recorded (D9).
- 2026-12-26: replayed onto `roadmap-1-2-2`; `EP-M2` and `EP-M3` done. One
  CrossHair process per target (D15); limits raised (D14).
- 2026-12-26: reopened for D19 to D21, replayed onto the roadmap 1.3.5 layer,
  and read against the final code.
- 2026-12-27: replayed with the stack onto main; the gate run is under
  `Progress`. No milestone changed.

Revision note, 28 December 2026. The first review repair limited Pylint
exceptions to the fifteen declarations that exceeded four arguments. The D9
revision below removes those exceptions.

D9 update, 28 December 2026. Use a fixed pair of symbolic integers per mode.
Projecting the pairs back to their four positions and expanding `_ordered`
preserved all sixteen pressure targets, preconditions, postconditions and
return expressions in the first prototype. Its ten seeded faults were refuted.
Qualification on the pinned interpreter subsequently left the initial pressure
entry claim unconfirmed, both directly and at six environment variables. Retain
the upper interval through the stronger `initial_is_critical_at_watermark`
claim, which requires critical mode from critical entry through 100 inclusive.
Check the lower interval from pressure entry up to but excluding critical entry
separately. Their union covers the former interval without a gap. Remove the
argument-count exceptions and retain runtime imports. No production predicate
changed.

The split passed `make verify-contracts` and the ten seeded faults on the
pinned interpreter. The ordinary suite passed 2,083 tests and skipped 542
opt-in cases. The initial receipt covered all 24 sizes for the revised pressure
entry search alone. The later 1.3.2 receipt at `936a83ff` includes all sixteen
pressure targets with the same paired harness blob `d81216e4`. That spread used
retention blob `7d354fa1` from 1.3.2. It does not qualify every file in this
revision across all sizes. Fixed variable names do not fix their values or
guarantee reproducible solver outcomes.

### Concrete witnesses and limits of the revised searches

On Python 3.14, concrete calls exercised at least one satisfying input for each
of the 18 required targets. For each call the harness preconditions held and
its postconditions were checked against the returned value. The following
inputs exercise all 20 clauses.

- With pressure entry and exit `(80, 75)` and critical `(95, 90)`, use each
  of 74, 75, 80, 90 and 95 where the claim admits it. This reaches all 14 mode
  claims. From critical, 74 returns normal, 75 and 80 return pressure, and 90
  and 95 return critical. From normal, 74 returns normal and 80 returns
  pressure. The two below-critical transition clauses from normal only exclude
  critical. They cannot by themselves detect a swap of the other two modes.
- In normal, pressure and critical order, ages `(3, 2, 1)` return 3, 2 and 1
  respectively. The same watermarks as above give exits `None`, 75 and 90.
- At cutoff zero, unknown activity and zero are kept. Negative infinity is
  eligible. These are selected age cases, not a general ordering proof.
- A successful usage reading of 74 recovers below 75. Equality, failure at
  74 and a missing watermark at 74 each prevent recovery.

A witness for one input establishes reachability for that case. It says nothing
about every permitted configuration. For example, when the pressure exit is
zero the interval of non-negative usages below it is empty. The bounded
searches rely on CrossHair's float model and cover neither filesystem races nor
the sweep as a whole.

### Malformed target listings

The process regression on `02f47483` reproduced exit 1 with a traceback for a
null name and exit 0 with a string `"false"` or integer 1 for `checked`. Reject
malformed entries even if marked unchecked. The process must name the
unreadable listing, exit 2 and print `NOT VERIFIED`. The same launcher checks
all three normal verdicts and the command-line option error.

The runner had no entry parser, so keep that check private to the listing
reader. Separating it also keeps the JSON envelope check independent of the two
field checks. The first full suite encountered one unrelated host process
inspection failure in the CLI deletion control. Repeating the same suite
without edits passed 2,096 tests with 542 skipped.

The final parser passed the same full suite, plus 17 focused cases on Python
3.14.10. Formatting, type checking, lint, audit, Markdown, spelling and Nixie
passed. CodeScene found no new issues against `8710b3cb`. The pinned verifier
confirmed 20 claims in 85 seconds, refuted the narrow control at 80 and
reported the impossible precondition unmet. The harness files did not change
during this repair.

### D20 replay against the revised 1.3.1 manifest

The 28 December review correctly distinguished a single verification run from
the spread required by D20. The subsequent replay qualified all 18 required
targets at all 24 sizes, 432 target searches in total. Each search required
every postcondition for its target. These searches include 48 on the two
retention targets. No target was skipped, unanalysed or refuted. The exit
status was zero. This does not strengthen any clause or remove the domain
limits in the concrete witnesses above.

Use separate clean checkouts of the following revisions.

- Subject `f694ff027624a78ad7bf165b5f42df99ce04bc74` supplied the production
  code, manifest, working directory and contracts. Pressure blob
  `d81216e4cc16ea6915eb16c0ce6dd8fec887d0b3` and retention blob
  `c003e62d3b428c77d9ab15ca330002a50fb60f76` identify the searched files.
- Tooling `5c94c08b73a6b0aa11d1fd638bc4e5fd2d5f86f9` supplied only the
  spread runner and its supporting scripts. Its extended manifest was replaced
  in the measurement process. No tool was added to the subject.

After preparing the subject with `make verify-contracts`, run this from its
root with `TOOLS` pointing at the tooling checkout. The driver ran with CPython
3.14.10, CrossHair 0.0.118 and Z3 5.5.0.0. Run it in a fresh process so the
temporary module bindings end with the measurement.

```sh
.tools/verify-venv/bin/python - "$TOOLS" <<'PYTHON'
import runpy
import sys
from pathlib import Path

root = Path.cwd().resolve()
sys.path[:0] = [str(Path(sys.argv[1]).resolve()), str(root)]
from scripts import spread_contracts, verify_contracts

subject = runpy.run_path(str(root / "scripts/verify_contracts.py"))
assert subject["ROOT"] == root
verify_contracts.ROOT = root
verify_contracts.HARNESSES = subject["HARNESSES"]
verify_contracts.MANIFEST = subject["MANIFEST"]
assert all(item.path.is_relative_to(root) for item in verify_contracts.MANIFEST)
raise SystemExit(spread_contracts.run())
PYTHON
```

The runner used four workers and the D20 sizes from 6 to 82 in steps of four
plus 67, 79, 83 and 87. The slowest observed search took 14.8 seconds for
`critical_is_held`. The maxima for `eligibility_of_special_ages` and
`recovery_needs_a_reading` were 4.9 and 2.3 seconds. The two intentionally
unsuccessful controls belong to the separate single-environment run.

Revision note, 31 December 2026. Roadmap 1.3.2 read the observations about the
environment the same way as the findings above: the cause is not known, and
they rule out neither machine load nor the path limit. A limit of 30 was not
compared with the default under a heavy load. The findings themselves are
unchanged by 1.3.2.
