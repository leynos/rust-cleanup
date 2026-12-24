# 1.1.2 Finalize the combined-cleanup contracts

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE

Branch: `roadmap-1-1-2`

Roadmap item: `1.1.2` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` deletes whole stale Cargo target directories. The accepted
[ADR 001](../adr-001-combined-target-and-artefact-cleanup.md) adds pruning of
old Cargo groups inside targets that survive. A *group* is one build unit's
fingerprint directory and outputs, identified by a 16-digit hash. Later roadmap
tasks will build the inventory, planner, guard, mutation, and reporting code.
This task fixes, once, the values those parts exchange, so that each is defined
in one place and a test fails when the examples, the sample policy, or the
design disagree with it.

After this change a maintainer can read two Python modules, one for the types
and rules and one for the fixed vocabularies (D10), and one JSON file for
worked cases. No command behaves differently: nothing is deleted, no option or
setting is accepted, and no output changes.

## Constraints

- No deletion code, traversal, lock acquisition, planner, command-line option,
  or configuration loading. The only behaviour added is validation inside the
  new types and three pure functions (last use, eligibility, lock files).
- Existing interfaces keep their meaning: `CleanupOutcome`, its two-value
  unpacking, `ActivityGetter`, `parse_duration`, and `CleanupConfig`.
- ADR 001 gains only its status line and an Amendments section; the accepted
  body wording stays (D17). Rename no heading in design §11.
- Do not edit the users' guide; nothing is implemented for users.
- Python 3.14, standard library only; no file over 400 lines.
- Settled and not reopened: ages are whole days, default 2; scan roots alone
  decide what is cleaned, and users decide where to run the command; settings
  live in the XDG configuration directory; the command line uses Cyclopts.
- The text is public: no host details and no private repository links.

## Tolerances (exception triggers)

Counted against `origin/main` at `32d8518` with `git diff --numstat`, excluding
this file.

- Files: more than 11.
- Production code: more than 450 net lines (raised from 300; see D10, D15, D17,
  and D20).
- Test code: more than 400 net lines.
- Declarative data (JSON and TOML): more than 180 net lines.
- Other documentation: more than 80 net lines.
- A new dependency, a change to an existing public interface, or a need to edit
  an existing production module: stop and report.
- A gate still failing after three attempts: stop and report.

An earlier plan for 1.1.1 grew to thousands of lines of gate machinery and was
narrowed. Its lesson applies here: check what the success criterion names, and
build no checker for later tasks.

## Risks

- Risk: the dead-code gate reports types that no production code uses yet.
  Severity: low. Likelihood: medium. Mitigation: tests use every symbol; if
  Skylos still reports one, add a documented whitelist entry that names the
  roadmap task that will consume it.
- Risk: later tasks find a field missing. Severity: low. Likelihood: high.
  Mitigation: fields cover only what design §11.4–11.8 names; a later task may
  add a field with its first consumer.
- Risk: the batch bounds are chosen without measurements. Severity: medium.
  Likelihood: medium. Mitigation: roadmap 4.2.2 measures them; see D4.

## Progress

- [x] (2026-12-24) Orientation and first draft.
- [x] (2026-12-24) Plan approved with changes; batch bounds measured.
- [x] (2026-12-24) `EP-M1` and `EP-M2`: contracts, cases, tests, ADR
  amendments, design, roadmap, and developer documentation. Committed together,
  because the amendments changed both at once.
- [x] (2026-12-24) Closed the gaps from assessment
  `rust-cleanup-1-1-2-execplan-1` (D15, D16).
- [x] (2026-12-24) One repair round for assessment
  `rust-cleanup-1-1-2-execplan-2` and the pre-merge checks (D17).

## Surprises & discoveries

- Observation: one slot of the group cap is used by every group taken,
  including one that cannot succeed (ADR 001, "Composition with build-tree
  leases"; design §11.6). Evidence: issue
  [#80](https://github.com/leynos/rust-cleanup/issues/80) reports 72 of 320
  profiles without `.cargo-artifact-lock`. Impact: if such a profile is
  `unsupported`, its never-deletable, oldest groups can fill every batch of its
  reclaim unit on every run, so nothing else in the unit is reclaimed. See D5.
- Observation: a missing `.cargo-artifact-lock` is normal. With Cargo 1.100.1
  and 1.98.0-nightly, `check` and `clippy` never create it; `build`, `test`, and
  `doc` do. Holding `.cargo-lock` or `.cargo-build-lock` blocked both `check`
  and `build`; holding `.cargo-artifact-lock` blocked only `build`. Evidence:
  the lock measurements posted on issue #80. A later survey still found 53 of
  266 profiles without the file. Impact: D11.
- Observation: the age rule reads access times only, so a unit rewritten in
  place could look old. Whether that happens with real Cargo is not known.
  Impact: D12.
- Observation: on a synthetic tree of units with five fingerprint files and two
  outputs, taking and releasing three locks and removing one unit ran at about
  2,100 units a second (about 10,000 in 5 seconds). Adding the existing process
  inspection for each unit gave 389 units in 5 seconds. Member revalidation was
  only a `stat` of each file. Impact: D4.
- Observation: issue #80 asks that a dry run report a profile it cannot handle
  with a reason, while design §11.8 lists only lease, whole-target veto, and
  cap as preview preservation. Impact: D3 gives preview a reason for it; D5
  gives the planner the means.
- Observation: the case `cancelled-group` expects partial work from a cancelled
  group, while design §11.6 checks cancellation only between groups and lets a
  started attempt finish. Impact: D7.
- Observation: Cyclopts automatic `--no-` negation is switched off on the
  command-line branch (its ADR 005), while design §11.3 requires
  `--no-artefacts`. Impact: not a conflict; roadmap 2.2.1 must declare both
  switches explicitly and keep "not given" distinct from false.
- Observation: `[tool.mutmut]` copies only listed paths. Impact: the new test
  reads `docs/design`, so that path joins `also_copy` in `pyproject.toml`.

- Observation: the production-code tolerance of 300 net lines is exceeded: the
  module is 378 lines. The repository's lint requires `Raises` and `Returns`
  sections even on short functions, and the approved changes added reasons and
  records. Tests (350), data (113), documentation (47), and files (10) are
  within their limits. Impact: implementation stopped before commit; raising
  the limit to 400 is recommended.
- Observation: the dead-code gate reported `GroupCounts.from_dispositions`, and
  the duplication gate matched the module's import block with four others.
  Impact: one documented exception each, as the first risk expected.
- Observation: a seeded fault (`>` for `>=` in the age rule) failed three age
  cases but not the property test, whose generator rarely hit equality. Impact:
  the generator now draws ages within two seconds of the limit. The tests were
  written before the module, but no failing run without it was recorded.

## Decision log

The desk approved the plan with changes on 2026-12-24. These entries record the
decisions taken.

- D1. One Python module, `rust_cleanup/artefact_contracts.py`, is the single
  representation of names, fields, defaults, and bounds. The JSON file holds
  examples, the TOML file shows user syntax, and design §11 explains. Rejected:
  a schema inside the JSON, which later code would have to copy into Python.
- D2. Ages are held as whole days (`stale_after_days`), so a sub-day limit
  cannot be represented. Parsing the `d` unit stays in roadmap 2.2.1.
- D3. A preview and a real run share one record. Each group has exactly one
  disposition (`planned`, `completed`, `failed`, or `preserved` with a reason),
  and all counters are derived from those records, so they cannot disagree.
- D4. Batch bounds: 512 groups and 5 seconds, fixed constants, not settings.
  The time limit is what protects a waiting build; the count makes the cap
  known when planning. 512 is near the 389 units measured with process
  inspection per group, so either limit can apply first, and it lets a unit
  with several hundred old groups clear in one or two runs. Rejected: 64, which
  would take weeks on a daily schedule, and configurable bounds.
- D5. A profile that is visibly missing a required lock contributes no groups
  to the batch sequence; its groups are preserved with `guard-lock-missing`,
  and an unlisted lock name likewise gives `guard-lock-unlisted`. Such groups
  are never eligible, so they use no slot and ADR 001 is not amended. The guard
  still decides at mutation time.
- D6. Superseded by D11: certification stays with roadmap 1.2.1, but A1 is now
  part of ADR 001.
- D7. Rename `lease_state` to `guard_result`, and the outcome to
  `release-guard-and-report-partial-work-without-rollback`, because ADR 001
  keeps "lease" for the build-tree lease. "Partial work" means groups and
  members already removed in the run; cancellation never abandons an attempt.
  The case is renamed `cancelled-batch` to say so.
- D8. Superseded by D12.
- D9. Everything ADR 001 preserves has a reason code, and an inventory lists
  preserved entries and profiles with theirs, so nothing skipped looks clean.
  An empty fingerprint directory is `fingerprint-unknown`.

- D10. Raise the production-code limit to 400 net lines, because the extra
  reasons and records came from review, and split the fixed vocabularies and
  lock-set rule into `artefact_vocabulary.py` so later fields have room. The
  split divided cleanly. Approved by the desk under delegated authority,
  2026-12-24. The file limit of 11 is passed (12) by this split and the ADR
  edit.
- D11. Amendment A1 (required and conditional guard locks) is approved and
  written into ADR 001. Approved by the desk under delegated authority,
  2026-12-24.
- D12. Amendment A2 (age from last use, including modification times) is
  approved and written into ADR 001. The field is `last_used`. Approved by the
  desk under delegated authority, 2026-12-24.
- D13. Keep 512 and 5 seconds. Measured with a script that built units of five
  fingerprint files and two outputs on a local filesystem, then, per unit, took
  three locks, stat-ed and removed the files, and released: 6,000 units in 2.8
  seconds (about 0.5 ms each). With the existing process inspection per unit:
  389 units in 5 seconds (about 13 ms each). Inspection takes nearly all of the
  time, so the two bounds are close and either can apply. Roadmap 4.2.2 lists
  it as the thing to improve; each group keeps a fresh inspection.
- D14. Documentation is about 90 net lines against 80, because ADR 001's
  amendments (39) were added after the limit was set. Raised here rather than
  cutting text.
- D15. `GroupCounts.from_dispositions` refuses two records for one group,
  identified by target, profile, layout, and hash, so D3 is enforced where the
  counters are derived. The production limit is 420 net lines for this check.
  Approved by the desk under delegated authority, 2026-12-24.
- D16. The tests are split: `tests/test_combined_contracts.py` holds the cases
  and drift checks, `tests/test_combined_properties.py` the generated-input
  rules. Case keys are now required per section, with the optional ones listed
  per case; reason codes are compared in both directions against the two lists
  in design §11 that define them; preview reasons are a named list. A preview
  case for `guard-lock-unlisted` was missing and is added. The stronger tests
  take test code to 549 net lines against 400, and the files to 13 against 11.
  Both come from the assessed gaps; neither limit is otherwise changed.
  Accepted by the desk, 2026-12-24.
- D17. Repair round, decided by the desk under delegated authority,
  2026-12-24. ADR 001's accepted body wording is restored, and A1, A2, and the
  note each name the section they supersede. The contracts no longer import
  `activity.py`: `TargetInventory.newest_mtime` replaces the inspection field,
  and `activity.partial_inventory` replaces the class method, carrying no value
  from an uncertain inspection. This edits an existing production module, which
  the tolerance reserves for a decision; the production limit is 440 net lines.
  Case sections must be non-empty, the time model's keys and comparisons are
  checked against both strategies at the boundary, and tests that only compare
  case data with itself are named so. The policy and design drift checks move to
  `tests/test_combined_design.py`, keeping each file under 400 lines.
- D18. `FilesystemIdentity` stays in the contracts: it comes from the pure
  domain module `pressure.py`, which other domain modules already use.
- D19. `Member` keeps `device` and `inode`: they are the identity evidence that
  revalidation needs before removing anything.
- D20. From assessment `rust-cleanup-1-1-2-execplan-3` and its checks, decided
  by the desk, 2026-12-24. `ArtefactPolicy` raises `ValueError`, as the other
  records do, so the contracts import nothing from `config.py`; roadmap 2.2.1
  reports it as a `ConfigError` naming the setting. `ArtefactGroup` refuses a
  manifest that is not in strict path order, because revalidation compares
  manifests. Canonical paths, and which directory times to pass, stay the
  caller's duty and are documented so. The production limit is 450 net lines.
- D21. From the formal review of 2026-12-24, decided by the desk. A group no
  longer stores a last-used time that could disagree with its evidence: it holds
  `UseEvidence`, which computes it, and the age rule takes that record.
  `own_directory_mtimes` names what D20 left to a comment. Nothing used the old
  form, so no caller changes. Paths stay as they are (D18, D19).

## Comparison with an interim script

Issue #80 describes an interim script that fills the gap meanwhile. Its second
version (v2, not part of this repository) is the baseline here. The first
version also removed units with unknown entries or an empty fingerprint
directory; any totals from that version describe it, not v2. No figures exist
for space freed by the script, wrong removals, or rebuild cost.

| Behaviour                   | Script v2                              | Contract                              | Why                                             |
| --------------------------- | -------------------------------------- | ------------------------------------- | ----------------------------------------------- |
| Age limit                   | 1 day                                  | whole days, default 2; 1 allowed      | settled decision                                |
| Age boundary                | strictly older                         | age equal to the limit is eligible    | existing design, matches cargo-sweep            |
| Age evidence                | file atime and mtime, directory mtimes | the same (A2)                         | keeps more; covers rewritten groups             |
| No or empty fingerprint     | keep                                   | keep, `fingerprint-unknown`           | agreed                                          |
| Unknown entry in a unit     | keep                                   | keep, with a reason                   | agreed                                          |
| Mixed old and new layout    | skips the profile                      | groups each layout                    | grammar separates them                          |
| Custom profile under triple | missed (`debug`, `release` only)       | any profile name                      | ADR 001 scope                                   |
| Discovery                   | one fixed checkout layout              | configured scan roots                 | settled decision                                |
| Required locks              | two, third if present                  | the same (A1)                         | 1.2.1 has to certify it                         |
| Lock holding                | once per profile                       | per group, inside a build-tree lease  | waiting builds are not held for a whole profile |
| Process and mount checks    | none                                   | process inspection, atime class       | unlisted writers; disabled atime hides reuse    |
| Revalidation                | none                                   | manifest rechecked before removal     | changes between plan and removal                |
| Removal                     | whole unit at once                     | `out`, `run`, then `fingerprint`      | a failure leaves the evidence                   |
| Links                       | not followed                           | not followed, plus device confinement | agreed, and stricter                            |

## Outcomes & retrospective

The contracts, cases, amendments, and documentation are in place, and nothing
the command does has changed. After D20, production code is 445 net lines,
tests 739, documentation about 120, and the files 15, all but production over
the limits above (D14, D16, D17); data is unchanged. The desk accepted these
overruns on 2026-12-24. No failing test run was recorded before the module
existed; the seeded faults under the verification plan are the evidence that
the tests can fail. Lock certification (1.2.1) and the behaviour of last-use
times on common filesystems (1.2.2) remain open.

## Context and orientation

- `docs/design-doc.md` §11 is the accepted, unimplemented design. §11.3 sets the
  age rules, §11.4 names the boundaries, §11.5 the order, §11.6 the guard,
  §11.7 access-time classes, §11.8 reporting, and §11.9 says which cases are
  stale.
- Before this task, `docs/design/combined-sweep-cases.json` (`schema_version` 1)
  held `ttl_cases`, `age_cases`, `name_cases`, `plan_cases`, `pressure_cases`,
  and `concurrency_cases`, and no test read it. It is now version 2, and the
  contract tests read it.
- `docs/design/artefact-policy-proposal.toml` shows the proposed settings, which
  the current release rejects.
- `rust_cleanup/activity.py` defines `ActivityInspection`, the existing
  whole-target activity result. `rust_cleanup/pressure.py` defines
  `FilesystemIdentity` and `Mode`. `rust_cleanup/config.py` holds policies in
  seconds. `activity.py` gains `partial_inventory` (D17); the others are
  imported, not edited.

## Conformance basis

Inspected at `32d8518`: ADR 001 (accepted 2026-12-16), design §11, roadmap
1.1.2 and the tasks that require it (1.2.1, 1.2.2, 2.1.1, 2.2.1).

| Requirement        | Representation                                                         | Evidence  |
| ------------------ | ---------------------------------------------------------------------- | --------- |
| Whole-day limits   | `ArtefactPolicy`; `limit_cases`; TOML file                             | INV-LIMIT |
| Age equality       | `UseEvidence`, `is_artefact_eligible`; `age_cases`                     | INV-AGE   |
| Invalidated parent | `OperationPlan` refuses a group under a whole target                   | INV-PLAN  |
| Legacy adapters    | `activity.partial_inventory` yields no groups                          | INV-LEG   |
| Separate counters  | `GroupDisposition` records and derived `GroupCounts`                   | INV-COUNT |
| Guard and reasons  | `GuardResult`, `AtimeClass`, `PreservationReason`; `concurrency_cases` | INV-VOCAB |
| Lock sets          | `LockSet`, `lock_file_shortfall`; `lock_cases`                         | INV-LOCK  |
| Bounds and preview | `BATCH_MAX_GROUPS`, `BATCH_MAX_HOLD_SECONDS`; `preview_cases`          | INV-VOCAB |

### The contracts

All are frozen dataclasses or string enums. The records are in
`rust_cleanup/artefact_contracts.py`; `GuardResult`, `LockSet`, `AtimeClass`,
`PreservationReason`, and the group layouts and states are in
`rust_cleanup/artefact_vocabulary.py` (D10).

| Contract                                | Content                                                                                                                                                     |
| --------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ArtefactPolicy`                        | `enabled` (true), `stale_after_days` (2, positive integer)                                                                                                  |
| `ArtefactGroup`                         | target, relative profile, hash, layout (`legacy`, `per-unit`), `UseEvidence`, output members, fingerprint members, manifest                                 |
| `Member`                                | relative path, device, inode, logical size, modification time in nanoseconds; a manifest lists members in strict path order, directory descendants included |
| `TargetInventory`, `PreservedEntry`     | target, newest modification time or unknown, groups, preserved entries and profiles (relative path and reason), and why partial evidence is unavailable     |
| `WholeTargetOperation`, `OperationPlan` | one filesystem's whole-target operations in existing order, then groups in unit-batched order                                                               |
| `GuardResult`                           | `acquired`, `busy`, `unsupported`, `unknown`                                                                                                                |
| `LockSet`                               | required and conditional lock names; disjoint, required not empty. No certified set is defined here; roadmap 1.2.1 records it                               |
| `AtimeClass`                            | `disabled`, `coalesced`, `strict`, `unavailable`                                                                                                            |
| `PreservationReason`                    | the fixed codes listed below                                                                                                                                |
| `GroupDisposition`, `GroupCounts`       | state, reason, completed member paths, estimated logical bytes; counts of `planned`, `completed`, `failed`, `preserved`, member paths, retained targets     |

The preservation reason codes are:

- ownership and order: `active-build`, `lease-held`, `lease-unknown`,
  `whole-target-in-unit`, `batch-group-cap`, `batch-hold-time`, `cancelled`;
- guard: `guard-busy`, `guard-lock-missing`, `guard-lock-unlisted`,
  `guard-unknown`;
- access time: `atime-disabled`, `atime-mount-unmatched`,
  `atime-sources-disagree`, `atime-unreadable`, `atime-evidence-read-refused`;
- evidence: `fingerprint-unknown`, `revalidation-changed`,
  `inventory-unavailable`;
- preserved by ADR 001: `orphan-entry`, `unrecognized-name`,
  `ambiguous-build-entry`, `unrecognized-unit-entry`, `unsupported-layout`,
  `nested-target-root`, `member-link`, `member-other-device`.

They are for human and library output. Structured events keep bounded counters
and never carry a mount path.

## Verification plan

The test files are `tests/test_combined_contracts.py` (worked cases),
`tests/test_combined_design.py` (drift of the policy file and design), and
`tests/test_combined_properties.py` (rules over generated inputs).
Parameterized tests cover the finite cases; Hypothesis covers the age boundary,
last use, lock files, containment, and the counters. No model check or proof is
warranted: there is no protocol or concurrency here yet.

- INV-LIMIT: a limit is a positive whole number of days, 2 by default, and does
  not depend on mode or mode TTL. `limit_cases` replace all five `ttl_cases`:
  the default in each mode, a customized mode TTL, command line over file, and
  rejection of zero and of `48h`. The policy test checks the default and which
  counts of days exist. A separate test only checks the precedence and unit
  rows for consistency; they are vectors that roadmap 2.2.1 must satisfy.
- INV-AGE: last use follows A2; age is `max(0, now - last_used)`, and a group
  is eligible exactly when age is at least the limit; no fingerprint child
  means unknown. `age_cases` give access and modification times, including a
  recent modification with an old access and a recent `out` directory.
  Hypothesis checks that more evidence never dates a group earlier and compares
  the boundary with integer arithmetic.
- INV-LOCK: `lock_file_shortfall` reports `guard-lock-missing` when a required
  name is absent, `guard-lock-unlisted` when a `.cargo*lock` name outside the
  set is present, and nothing otherwise; an absent conditional lock is nothing.
  It never reports the guard as acquired. `lock_cases` state their own lock
  set, so none is presented as certified. Hypothesis checks over generated
  profiles that a missing lock outranks an unlisted one, that only
  `.cargo*lock` names can be unlisted, and that a conditional lock changes
  nothing.
- INV-PLAN: an `OperationPlan` cannot hold a group whose target equals or lies
  inside a whole-target operation. Hypothesis generates both nested and
  disjoint paths. Each `plan_cases` row's expected counts must make a plan, and
  one with a whole operation refuses a group below it. An invalidated whole
  operation expects no operation, so only the case data is checked there: not
  falling back to groups is the planner's rule.
- INV-LEG: an inventory built from a legacy activity result has no groups and
  says `inventory-unavailable`; an uncertain result carries no modification
  time; groups and an unavailable reason cannot coexist.
- INV-COUNT: each group has one disposition; preserved states require a reason
  and others forbid it; a failed group never counts as completed. Counts equal
  an independent tally over generated dispositions.
- INV-VOCAB: the JSON file has exactly the known sections and keys; every token
  in it is an enum member; every section has a case; every guard result and
  every preview reason appears in one; the time model's two comparisons match
  the code at the boundary. `preview_cases` (lease held, lease unknown,
  whole-target veto, cap, lock shortfalls) are only checked as data against the
  module's bounds until roadmap 2.1 renders previews. The TOML file parses, its
  commented default equals the module's default, its artefact table matches the
  snippet in design §11.3, and `load_config` still rejects it.

Non-vacuity: before the module exists the tests fail to import. Each invariant
has a rejected input (a sub-day case, a nested group, a preserved group without
a reason, an unknown JSON token). Temporarily changing `>=` to `>` in the age
function must fail `at-cutoff`; record that run and revert.

Each seeded change below was made alone, both test files were run (62 tests),
and the file was restored (2026-12-24).

| Seeded change                        | Failing test                                                 |
| ------------------------------------ | ------------------------------------------------------------ |
| Age rounded to whole seconds         | `test_eligibility_boundary_and_monotonicity`                 |
| Fifth directory time ignored         | `test_last_use_is_the_latest_of_all_the_evidence`            |
| String-prefix containment            | `test_plan_never_holds_a_group_under_a_whole_target`         |
| Duplicate-group check removed        | `test_counts_refuse_two_records_for_one_group` (both states) |
| `expected_hash` removed from a case  | `test_case_file_has_exactly_the_known_sections_and_keys`     |
| `batch-hold-time` removed from enum  | `test_design_defines_the_same_preservation_reasons`          |
| Only `lease-unknown` preview removed | `test_preview_cases_cover_every_preview_reason`              |

For D17, each change below was made alone, the three test files were run (86
tests), and the file was restored (2026-12-24).

| Seeded change                               | Failing test                                              |
| ------------------------------------------- | --------------------------------------------------------- |
| `name_cases` emptied                        | `test_case_file_has_exactly_the_known_sections_and_keys`  |
| A time-model key removed                    | the same, and `test_time_model_comparisons_*`             |
| Either worded comparison changed            | the same two, at the boundary                             |
| `is_artefact_eligible` uses `>`             | `test_time_model_comparisons_*[at]`, among others         |
| `is_eligible` uses `<=`                     | `test_time_model_comparisons_*[at]`                       |
| Nested group accepted by a plan             | `test_plan_cases_describe_plans_that_can_be_built`        |
| Whole-target case expects a group           | the same, and `test_plan_case_data_*`                     |
| Invalidated case expects groups             | `test_plan_case_data_*`                                   |
| Preview case plans 511                      | `test_preview_case_data_is_consistent_with_the_bounds`    |
| Default becomes 3 days                      | `test_policy_decides_*` and `test_limit_case_data_*`      |
| Policy accepts zero days                    | `test_policy_decides_*[zero-rejected]`                    |
| Case ignores the command line               | `test_limit_case_data_*[command-line-over-file]`          |
| Uncertain value carried over                | `test_partial_inventory_*[uncertain-with-a-value]`        |
| Unavailable reason dropped                  | `test_partial_inventory_*`                                |
| Groups accepted without evidence            | `test_inventory_without_evidence_takes_no_groups`         |
| Unlisted outranks missing                   | `test_lock_shortfall_over_generated_profiles`             |
| `.cargo` prefix or `lock` suffix unrequired | `test_lock_shortfall_over_generated_profiles`             |
| Conditional lock counted as unlisted        | the same, and `test_lock_cases[conditional-lock-present]` |
| Design states another group bound           | `test_design_states_the_batch_bounds`                     |

The `name_cases` and `pressure_cases` stand unchanged; 2.1.2 and 4.1.1 check
their behaviour. Here they are only checked for shape.

## Plan of work

### `EP-M1` contracts, cases, and tests

Write `tests/test_combined_contracts.py` first and see it fail. Add
`rust_cleanup/artefact_contracts.py`. Update the JSON file to `schema_version`
2: replace `ttl_cases` with `limit_cases`, rewrite the sub-day `age_cases` with
`limit_days`, add a `guard_result` `unknown` concurrency case, apply D7, and add
`preview_cases`. Amend only comments in the TOML file if needed. Add
`docs/design` to `tool.mutmut.also_copy`.

### `EP-M2` documentation

- Design §11: point §11.4 at the module; state the bounds and the measured
  lock result, apply A1 and A2 (§§11.2–11.9), the reason codes (§11.7), and the
  record shape (§11.8); add D5's sentence to §11.5; replace the old names in
  §11.6; replace §11.9's stale-case paragraph.
- Roadmap: tick 1.1.2; extend 1.2.1's success criterion as in D6, and 1.2.2's
  with: is there a case where a unit just written has only old access times,
  compared with also counting modification times?
- `docs/developers-guide.md` and `docs/repository-layout.md`: name the module
  and say it is not yet used by the command.

## Milestones and plateaus

- `EP-M1`: the module, data, and tests agree; all code gates pass. Design prose
  still uses old names, which the case file no longer does. Recovery: revert
  the commit. Compatibility decision: none; the case file has no consumer.
- `EP-M2`: documents agree with the data; Markdown gates
  pass; roadmap ticked. Compatibility decision: none.

Left for later: 1.2.1 certifies lock sets; 1.2.2 the upstream corpus and atime
behaviour; 2.1.1 produces inventories and the legacy activity projection; 2.1.2
extracts groups; 2.2.1 parses `d` and loads the settings; 2.2.2 plans and
renders previews; phases 3 and 4 acquire, delete, emit events, and measure.

## Concrete steps

From the repository root, one at a time, never in parallel:

```bash
make check-fmt
make lint
make typecheck
make audit
make test PYTEST_XDIST_WORKERS=4
make markdownlint
make nixie
```

Each runs through the shared gate-slot wrapper, which limits concurrent gates.
Expected: all pass. The new test fails before `EP-M1` with a missing module.
Commit each milestone; `EP-M1` ends with `[skip ci]`, `EP-M2` does not.

## Validation and acceptance

`make test` passes with the three new test files, and
`git diff origin/main --stat -- rust_cleanup` shows two new modules (D10) and
the addition to `activity.py` (D17). Running the command behaves as before.
Changing a reason code, a case key, or the default in only one place makes a
test fail.

## Idempotence and recovery

All steps are repeatable edits and read-only checks.

## Artefacts and notes

None yet.

## Interfaces and dependencies

`rust_cleanup/artefact_contracts.py` imports only `collections`, `dataclasses`,
`itertools`, `typing`, and `rust_cleanup.artefact_vocabulary`, plus
`collections.abc`, `pathlib`, and `rust_cleanup.pressure` for type checking.
`artefact_vocabulary.py` imports only `dataclasses` and `enum`. `activity.py`
imports both and adds `partial_inventory`. Together the modules export the
types above plus:

```python
class UseEvidence:
    fingerprint_times: tuple[tuple[float, float], ...] = ()
    own_directory_mtimes: tuple[float, ...] = ()
    @property
    def last_used(self) -> float | None: ...
def is_artefact_eligible(
    use: UseEvidence, now: float, policy: ArtefactPolicy
) -> bool | None: ...
def lock_file_shortfall(
    present: frozenset[str], locks: LockSet
) -> PreservationReason | None: ...
```

`None` means unknown, which a caller preserves. No dependency is added.

## Revision note

- 2026-12-24: first draft.
- 2026-12-24: added the lock and age amendments, the comparison with the interim
  script, `LockSet`, and `lock_cases`, after new lock measurements. D6 now
  settles the lock question instead of handing it on; roadmap 1.2.1 keeps the
  untested cases.
- 2026-12-24: approved with changes. Bounds are 512 groups and 5 seconds after
  measurement; the age rule stays ADR 001's and the age amendment is dropped;
  the lock amendment is a proposal for 1.2.1; more preservation reasons.
- 2026-12-24: the desk approved A1 and A2 and the 400-line limit under
  delegated authority; vocabularies split into their own module. Where earlier
  notes say the age amendment was dropped or the lock one only proposed, D11
  and D12 replace them.
