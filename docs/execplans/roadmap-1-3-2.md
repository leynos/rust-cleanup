# 1.3.2 Contracts and searches over the pure cleanup predicates

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: locally qualified on 28 December 2026. Hosted checks remain separate.

Branch: `roadmap-1-3-2`, stacked on `roadmap-1-3-1`. Its exclusive boundary is
the head of that layer. On 2026-12-27 the stack was replayed onto main (this
layer's boundary before was `214af2e`), and commit names below are those of
before that replay.

Roadmap item: `1.3.2` in `docs/roadmap.md`.

## Purpose / big picture

Roadmap task 1.3.1 gave the project `make verify-contracts`, which runs
CrossHair (a tool that executes Python with symbolic values and asks a solver
for inputs that break a stated claim) over claims written in harness modules
under `tests/contracts/`. It qualified the runner with enough claims to show
that each of six decision functions can be searched. After this task the claims
also cover what the roadmap asks for: the shipped default thresholds row by
row, both sides of the eligibility comparison, and special timestamps. A
maintainer who weakens any of these boundaries sees a named claim refuted with
a concrete input, and a named pytest example fails without running CrossHair.
The cleaner's behaviour does not change.

## Constraints

- No change under `rust_cleanup/`.
- Claims call the production functions; no copy or model of one.
- No new dependency. The pins from 1.3.1 stay.
- A claim is required only if it is confirmed at 60 CPU seconds at all 24
  environment sizes of the 1.3.1 plan (its D20). A budget is never raised to
  rescue one; it is split at a boundary, or recorded as inconclusive with a
  named generated test as its fallback.
- Do not edit `tests/test_config_and_pressure.py`,
  `tests/test_pressure_cleanup.py`, `tests/test_scan_roots.py`,
  `tests/test_state*.py`, or the statsd tests; other tasks own them.
- The repository is public: no host names, user names, or home paths.

## Tolerances (exception triggers)

Compare against `159ee3c20c3b57f8c4fa2969c2e101a09426f9b2`, the commit on main
that carries 1.3.1 (#105). Until 31 December the boundary was the 1.3.1 revision
`17430c53917e003c71f2b5603cdd9de1e01ca2d9`. The old 1.3.2 diff used 189 of 190
spread test lines, 293 of 295 test lines outside the harnesses, and 219 of 225
script lines. The lead approved 215 spread test lines within 325 test lines
outside the harnesses, and 245 script lines for the shared source reader and
failure controls. All other limits stand.

Count with
`git diff --numstat <boundary>…HEAD -- . ':(exclude)docs/execplans/'`, net
lines.

- Files: more than 17, stop (12 before D9) (raised from 8 by three new files;
  D6; and on 2026-12-26 from 11, for the shipped-claim tests, which the process
  test and the module docstrings a review asked for had touched).
- `tests/contracts/`: more than 280 net lines (raised from 180; D4, D5). The
  nearest history, 1.3.1, needed about 24 lines a claim, and this plan adds up
  to 16 claims in grouped shapes; it was twice raised (220 to 320 to 350), so
  the figure is stated with that in mind.
- Other tests: more than 340 net lines in all, of which the spread's tests no
  more than 250 (D6, D9 and the 28 December revision). Raised on 2026-12-26
  from 90, and 130 more for the spread's tests: first to 225 and 160 for the
  test that proves the `--claim` change, then by 25 for the tests of what the
  spread says and of `CLAIM`, then by 20 granted, and 17 more taken, for the
  test that starts the spread as a process. Module docstrings a review asked
  for then raised the limits to 295 and 190. The spread limit counts
  `tests/test_spread_contracts.py`. The process test shares a helper with the
  runner's test in `tests/test_verify_contracts_shipped.py` and counts in the
  total.
- `scripts/`: more than 325 net lines (245 before D9) (raised from 45, which
  allowed for manifest entries only; D6; and on 2026-12-26 by 25 for the
  spread's verdict line and versions, then by 20 for the shared reader on 28
  December).
- Documentation: more than 80 net lines.
- Configuration: more than 25 net lines (raised from 10; D6).
- A whole `make verify-contracts` run longer than 300 wall-clock seconds, stop.
- Three failed attempts at one gate, or a claim that shows the code disagreeing
  with the design, stop and report.

## Risks

- Risk: claims over the default configuration repeat what pytest examples
  already sample. Severity: low. Likelihood: certain. They differ in covering
  every finite usage in each range, not the sampled points.
- Risk: a claim is slower on the hosted runner than here. Severity: medium.
  Likelihood: low: the hosted workflow has passed once (see `Progress`).
  Limitation: one run, of `verify-contracts` only.
- Risk: 1.3.1 changes under review. Mitigation: replay from the boundary.

## Progress

- [x] 2026-12-28. Apply the split runner in `79f4d1db` to the 1.3.2
  candidate `d1371a4b`. The four broken-source controls failed before the
  repair. The focused spread and shipped-runner suites then passed 33 tests.
- [x] 2026-12-28. Repeat the spread on `02f47483`. All 31 targets qualified
  at all 24 sizes in 947 seconds. The slowest single search took 38.2 seconds.
  CodeScene scored all nine checked Python files 10.00.
- [x] 2026-12-28. Replay the five watermark faults and three age faults
  below in eight isolated source copies. For each, the named pytest example
  failed and the pinned launcher refuted the corresponding required claim.
- [x] 2026-12-28. After the D8 change, repeat the spread at all 24 sizes
  for all nine targets in the changed file. This partial run qualified all nine
  in 113 seconds. Repeat the eight fault checks and the local gates.
  Formatting, type checking, lint, audit, Markdown, spelling and Nixie passed.
  Two pytest workers passed 2,107 tests and skipped 542. The pinned verifier
  confirmed all 33 claims in 176 seconds, refuted the narrow control at 80 and
  reported the impossible precondition unmet.

- [x] (2026-12-26) Draft.
- [x] (2026-12-26) `EP-M1` default-threshold table claims: confirmed at all
  24 environment sizes, and in a clean whole run.
- [x] (2026-12-26) `EP-M2` eligibility and special-timestamp claims: confirmed
  at all 24 sizes; three seeded age comparisons each caught.
- [x] (2026-12-26) `EP-M3` named examples, domains, gaps with fallbacks, the
  `diffbehavior` procedure, and the roadmap checkbox.
- [x] (2026-12-26) Replayed onto the fixes to the runner (1.3.1 plan, D22). The
  spread takes `--claim` and reads no `INPUT_` variable. On the replayed code
  `make verify-contracts` confirmed 33 claims and `make spread-contracts` with
  one `CLAIM` qualified it at 24 sizes; CrossHair's environment and arguments
  are unchanged, so the whole spread was not repeated.
- [x] (2026-12-26) Replayed onto the second round of runner fixes (1.3.1
  plan, D23). `make verify-contracts` confirmed 33 claims, and one claim was
  spread again. What CrossHair is given is unchanged.
- [x] (2026-12-26) The spread takes `CLAIM` from Make's command line only,
  prints the versions, and ends on `qualified`, `REFUTED` or `NOT QUALIFIED`,
  with the count when narrowed. An exported `CLAIM` had narrowed it silently.
- [x] (2026-12-26) The spread is also started as a process, for a confirmed
  claim and a counterexample, as the runner is one layer below.
- [x] (2026-12-26) The whole `make spread-contracts` on the replayed code, at
  `4945bff`: all 31 claim functions qualified at all 24 sizes, four searches at
  a time, in 455 s at a load of 10 to 17, none taking more than 10.7 s. Python
  3.14.10, CrossHair 0.0.118, Z3 5.5.0.0; status 0, last line `qualified`. This
  includes the claims of roadmap 1.3.1.
- [x] (2026-12-27) Replayed onto main with the stack. The inventory holds
  main's three properties. Final gate run: `make fmt`, `check-fmt`, `lint`,
  `typecheck`, `markdownlint`, `nixie`, `audit` and `test` all pass, the tests
  on four workers (`PYTEST_XDIST_WORKERS=4`): 2,125 passed, 513 skipped.
- [x] (2026-12-31) The hosted "Verify contracts"
  [run 53024637710](https://github.com/leynos/rust-cleanup/actions/runs/53024637710)
  passed on `e0ff0d1e` with 33 confirmed claims.
- [x] (2026-12-31) Two review follow-ups to 1.3.1, after both layers landed,
  tests first: a missing CrossHair or Z3 distribution gives `NOT VERIFIED` (the
  spread: `NOT QUALIFIED`) and status 2, where the traceback's status 1 claimed
  a counterexample; and the fallback temporary directory comes through
  `crosshair_process.Launch`. A third suggestion, to move the command
  construction into `crosshair_process.py`, was not taken: it lives in
  `contract_search.py` by this task's design.

## Surprises & discoveries

- On 28 December the first spread qualified 15 of the 16 symbolic pressure
  targets in the proposed 1.3.1 harness `d04dd87e`. At six environment
  variables CrossHair left `initial_is_not_normal_at_watermark` unconfirmed.
  Under D9 in the 1.3.1 plan, the revised harness `d81216e4` checks that
  assertion up to critical entry. At and above critical entry, the existing
  critical-mode claim implies it. Both hashes identify file blobs.

- The environment a search is given can decide its verdict; see the 1.3.1
  plan. Repeated runs in one environment were therefore not evidence, and
  `EP-M1` and `EP-M2` were judged again by the spread: all 31 targets confirmed
  at all 24 sizes, none taking more than 10 seconds. The clean whole run
  confirmed 33 claims in 77 s at load 18.
- `make spread-contracts` gave the same result as the script used before it:
  31 targets qualified at 24 sizes, in 545 s at load 21.

Table: seeded faults, each run against a copy of the tree after a clean run;
each gave a counterexample naming the claim. The runner now takes that copy as
`--source`, and only the script, not Make, exits 1 for it.

| Fault                        | Claims refuted                                           | Example |
| ---------------------------- | -------------------------------------------------------- | ------- |
| pressure entry `>=` to `>`   | `entry_from_80_below_95`                                 | 80.0    |
| critical entry `>=` to `>`   | `entry_from_95`, `pressure_from_95`                      | 95.0    |
| pressure exit `<` to `<=`    | `pressure_from_75_below_95`, `critical_from_75_below_90` | 75.0    |
| critical exit `>=` to `>`    | `critical_from_90`                                       | 90.0    |
| default pressure exit 75, 74 | `pressure_below_75`, `critical_below_75`                 | 74.0    |

Table: each default watermark moved by one, each way, on the code at `4945bff`,
searching `default_table_contracts` with `--source` naming the altered copy.
All eight runs gave status 1 and `REFUTED`.

| Default moved      | Claims refuted                                           | Example |
| ------------------ | -------------------------------------------------------- | ------- |
| pressure entry, 79 | `entry_below_80`                                         | 79.0    |
| pressure entry, 81 | `entry_from_80_below_95`                                 | 80.0    |
| pressure exit, 74  | `pressure_below_75`, `critical_below_75`                 | 74.0    |
| pressure exit, 76  | `pressure_from_75_below_95`, `critical_from_75_below_90` | 75.0    |
| critical entry, 94 | `entry_from_80_below_95`, `pressure_from_75_below_95`    | 94.0    |
| critical entry, 96 | `entry_from_95`, `pressure_from_95`                      | 95.0    |
| critical exit, 89  | `critical_from_75_below_90`                              | 89.0    |
| critical exit, 91  | `critical_from_90`                                       | 90.0    |

Table: seeded faults in the age comparison, run the same way. "All five" are
the two below with the special-time claims and `eligibility_of_special_ages`.

| Fault                   | Claims refuted                                                                                                                | Example      |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------- | ------------ |
| `<` to `<=`             | `not_older_than_the_cutoff`, `endless_and_unordered_activity`, `endless_and_unordered_cutoffs`, `eligibility_of_special_ages` | `(0.0, 0.0)` |
| `<` to `>`              | all five, `older_than_the_cutoff` among them                                                                                  | `(0.0, 1.0)` |
| `a < b` to `not a >= b` | `endless_and_unordered_activity`, `endless_and_unordered_cutoffs`                                                             | `0.0`        |

## Decision log

- D7. On 28 December the spread adopted the source, process and report
  modules from 1.3.1. Read each selected harness once before scheduling work.
  Pass its line maps to each search. A missing, malformed or undecodable file,
  or a changed claim count, leaves the affected target unverified. A
  counterexample on a different target still takes precedence.

- D8. The sweep of the default table found three copies of the pair of
  production calls and no equivalent helper. Keep that pairing private to the
  table as `_entry_modes`. Each row supplies the shipped configuration, retains
  its own oracle and now gives a concrete example. The first draft hid the
  configuration inside the helper, triggering the trivial forwarding check
  (R9110). Comparing the syntax trees after expanding the helper found
  identical domains, postconditions and calls across all 15 targets in the
  default table and retention files. Recheck each with the pinned runner
  because the report line numbers moved.

- D1. Decision: the default table is a new harness,
  `tests/contracts/default_table_contracts.py`, one claim for each row of the
  table in design section 5. Rationale: the table is an oracle written
  independently of the code, and a row has one outcome, the shape that
  confirms. Date/Author: 2026-12-26, implementer.
- D2. Decision: regression examples go in a new file,
  `tests/test_contract_counterexamples.py`. Rationale: the existing modules
  belong to other tasks. Date/Author: 2026-12-26, implementer.

- D3. Decision: the approval conditions, all from the desk on 2026-12-26.
  Each "Absent or normal" row is claimed over both `initial_mode` and
  `transition_mode` from normal mode. Each claim states its outcome exactly
  (`is Mode.X`), with the table's numbers written out, never read from
  `DEFAULT_CONFIG`. A fault that moves one default watermark by one must be
  refuted. The guide says why production cannot produce a NaN usage and points
  to the line that computes it. A fallback for a gap names a generated test
  that exists and covers it. Seeded faults run through the whole command, and
  the counterexample names the intended claim.

- D4. Decision: the `tests/contracts/` limit is 240 net lines. Rationale: the
  nine default-table claims took 143, each function needing its own docstring,
  and the eligibility and special-time claims of `EP-M2` need about 60 more.
  The first estimate did not allow enough for docstrings. Date/Author:
  2026-12-26, desk. Later note: D5 raised it to 280.
- D5. Decision: claims are judged by the spread of environment sizes, not by
  five repeated runs, and the harness limit is 280 net lines. Date/Author:
  2026-12-26, desk.
- D6. Decision: the spread is in the repository as
  `scripts/spread_contracts.py` and `make spread-contracts`. Limits for it: 160
  script lines, 130 test lines, 200 script lines in all, and 25 of
  configuration, and three new files. It changes text in the developers' guide
  that 1.3.1 added, to be said in the pull request. Date/Author: 2026-12-26,
  desk.

- D9. Decision: on replaying this layer onto the reworked 1.3.1 runner. The
  manifest moves to `scripts/contract_manifest.py` and the search of a harness
  or claim, with `Limits` and `Outcome`, to `scripts/contract_search.py`, so
  that the runner and the spread are two command lines over them. The spread
  takes a `crosshair_process.Launch` as the runner does. Against the replayed
  1.3.1 layer this comes to 316 net lines under `scripts/` (245 allowed
  before), 17 files (12) and 248 lines of spread tests (215), within the other
  limits; the limits rise to 325, 17 and 250, and other tests to 340.
  Date/Author: 2026-12-31, implementer.

## Outcomes & retrospective

On 28 December, the full spread ran against the pressure file `d81216e4`,
retention file `7d354fa1` and default table `aeaef32e`. After R9110 prompted
the explicit configuration argument, the second run covered the entire revised
default table `79ef3e8e` with repeated `--claim` options. The other two files,
runner and budgets were unchanged. These are Git blob identifiers. The
interpreter was Python 3.14.10 with CrossHair 0.0.118 and Z3 5.5.0.0. These
results are bounded evidence about the named predicates.

The shipped thresholds are claimed row by row, age eligibility on both sides of
its comparison and at the special times, and the eight inputs that refuted the
seeded faults are kept as ordinary tests, five at the watermarks and three at
the age comparison. Each was seen to fail under its fault and pass without it.
`diffbehavior` cannot be run on the production functions directly, because
their annotated types are imported only for type checking; the guide gives the
wrapper it needs. Repeated runs in one environment had passed for evidence
until claims from 1.3.1 were seen to depend on the environment; claims are now
judged across 24 sizes, by a target this task added. On the head replayed above
the 1.3.5 layer, at `4945bff`, `make spread-contracts` qualified all 31 targets
at all 24 sizes, in 455 s at a load of 10 to 17.

## Context and orientation

The functions are in `rust_cleanup/pressure.py` (`initial_mode`,
`transition_mode`, `mode_cutoff`, `exit_watermark`), `rust_cleanup/reclaim.py`
(`is_eligible`), and `rust_cleanup/plans.py` (`is_recovered`). The default
configuration is `DEFAULT_CONFIG` in `rust_cleanup/config.py`: enter pressure
at 80, leave below 75; enter critical at 95, leave below 90. Planning computes
a cutoff time as "now minus the mode's age", and a target is eligible when its
last activity is strictly older.

`tests/contracts/` already holds claims for watermark inclusivity and recovery
over symbolic watermarks, for the cutoff and watermark lookups over symbolic
values, for unknown, equal, and empty-target (`-inf`) ages, and for recovery
including the failed-reading veto. Critical-mode retention, the mode cutoffs,
and usage-failure recovery are therefore already claimed; this task does not
restate them. Each claim is a function with `pre:` and `post:` docstring lines,
listed in `MANIFEST` in `scripts/contract_manifest.py`. CrossHair skips a
function whose annotations are imported only for type checking.

## Conformance basis

`docs/roadmap.md` task 1.3.2 and `docs/design-doc.md` sections 5, 6, and 9.1,
as they stood when the plan was drafted.

- `REQ-boundaries`: critical retention, entry and recovery boundaries, and
  mode cutoffs are searched (`EP-M1`, with 1.3.1's claims).
- `REQ-ages`: unknown and equal ages, and special timestamps (`EP-M2`).
- `REQ-domains`: validated input domains are documented (`EP-M3`).
- `REQ-regressions`: counterexamples are kept as named tests (`EP-M3`).
- `REQ-diff`: `diffbehavior` is the stated check for later pure refactors
  (`EP-M3`).
- `REQ-gaps`: unsupported searches name a generated-test fallback (`EP-M3`).

## Verification plan

The carry assumes a stable checkout while the tool runs. The selected target
must have the declared number of postconditions before a result can count. Run
`.venv/bin/pytest tests/test_spread_contracts.py` and require the four
broken-source cases to report a source or count error. A missing tool alone
cannot satisfy those assertions. Check every size with the command double and
run `make spread-contracts` for the real searches.

Invariants, each over finite usage from 0 to 100 and finite times unless stated:

- `INV-default-table`: with `DEFAULT_CONFIG`, `initial_mode` and
  `transition_mode` give the row of design section 5. Method: nine CrossHair
  claims. Non-vacuity: each precondition is a non-empty range; a seeded fault
  at 80, 75, 95, and 90 in turn refutes a named claim.
- `INV-older-only`: a known activity is eligible exactly when it is strictly
  below the cutoff. Method: two claims, one each side. Negative control: `<=`
  for `<` refutes the upper one; `>` for `<` refutes both.
- `INV-special-times`: activity `+inf` or NaN is never eligible, and nothing is
  eligible before a `-inf` or NaN cutoff. Method: claims with the value named
  in code and the other side symbolic.
- `INV-nan-usage`: NaN usage is outside every claim's domain. The behaviour
  today (`NORMAL` at entry, and `PRESSURE` from critical mode, a downgrade) is
  pinned by named examples as a record, not endorsed; production computes usage
  from integer block counts and cannot produce it.

For each previous mode the table's ranges meet and cover 0 to 100 with no gap
or overlap: absent or normal, [0, 80), [80, 95), [95, 100]; pressure, [0, 75),
[75, 95), [95, 100]; critical, [0, 75), [75, 90), [90, 100].

Axioms: those of 1.3.1, in particular that "Confirmed over all paths" is a
statement about CrossHair's model of floats, not a proof.

Regression examples: for each seeded fault's counterexample, one named pytest
case in the new file, seen to fail under the fault and pass without it.

Acceptance scenario (proposed; exercised by the runner and the new examples):

```gherkin
Feature: Boundary claims
  Scenario: A weakened default watermark is caught
    Given a copy of the package where pressure entry excludes its watermark
    When the contracts are verified against that copy
    Then a default-table claim is refuted with usage 80
```

## Plan of work

All three milestones are done. The text below is the plan as approved; D5 and
D6 record what later changed, and the guide gives `diffbehavior` a wrapper
module, not the production functions themselves.

`EP-M1`: add the default-table harness and its manifest entries; run each claim
at all 24 environment sizes; seed the four faults with `--source`. End state:
`make verify-contracts` confirms every required claim.

`EP-M2`: add the eligibility halves and special-time claims to
`retention_contracts.py`, qualified and faulted the same way.

`EP-M3`: add the named examples; in `docs/developers-guide.md` record domains,
special timestamps, gaps with fallbacks, and the command
`crosshair diffbehavior --per_condition_timeout=60 old.function new.function`
for comparing a refactored pure function with a copy of the old one, noting
that "no differences found" is bounded evidence; tick 1.3.2.

Every milestone ends with the repository gates, run one at a time:
`make fmt check-fmt lint typecheck test markdownlint nixie audit`, then
`make verify-contracts`.

Revision note, 28 December 2026. Reopened the plan for the changed source
reader on 1.3.1. The same budgets for the searches and the same negative
controls apply after integration.

### Review reconciliation on 28 December

The original boundary `02f47483` predates the 1.3.1 target-listing repair. It
charges that predecessor to this task, giving 13 files, 355 other test lines
and 266 script lines. Use the actual immediate predecessor above. The same
command then reports 12 files, 208 contract lines, 301 other test lines (211 in
the spread tests) and 242 script lines. No tolerance changed.

The guide had attributed `pe <= cx` to configuration validation. With pressure
(80, 75) and critical entry 95, the production loader accepted critical exits
70, 79, 80 and 90. The symbolic predicate admitted only 80 and 90 of those. At
72 after critical mode the first stayed critical and the rest returned to
normal. The generated histories already include the low-exit case. Keep the
search bounds explicit and unchanged.

After joining the 1.3.1 receipt, the unchanged runner completed
`make verify-contracts` in 109.40 wall-clock seconds, below 300. It confirmed
33 required clauses and gave the two expected control results. The 545-second
spread was a separate command. The corrected guide adds 66 net lines against
this boundary, within the documentation limit.

On 31 December, on main with #105, `make verify-contracts` confirmed the same
33 clauses in at most 104 wall-clock seconds, and `make spread-contracts`
qualified every required claim.
