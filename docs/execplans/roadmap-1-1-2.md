# 1.1.2 Finalize the combined-cleanup contracts

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: BLOCKED (implemented; the production-code tolerance needs a decision)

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

After this change a maintainer can read one Python module for the types and
fixed vocabularies, and one JSON file for worked cases. No command behaves
differently: nothing is deleted, no option or setting is accepted, and no
output changes.

## Constraints

- No deletion code, traversal, lock acquisition, planner, command-line option,
  or configuration loading. The only behaviour added is validation inside the
  new types and two pure functions (eligibility and lock files).
- Existing interfaces keep their meaning: `CleanupOutcome`, its two-value
  unpacking, `ActivityGetter`, `parse_duration`, and `CleanupConfig`.
- Do not edit ADR 001 or rename a heading in design §11.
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
- Production code: more than 300 net lines.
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
- [ ] `EP-M1` contract module, cases, policy file, and tests: written and
  gated, not committed (see the tolerance entry below).
- [ ] `EP-M2` design, roadmap, and developer documentation: written, to be
  committed after `EP-M1`.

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
  266 profiles without the file. Impact: D6.
- Observation: the age rule reads access times only, so a unit rewritten in
  place could look old. Whether that happens with real Cargo is not known.
  Impact: roadmap 1.2.2 gains the question (D8).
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

These are proposals until the plan is approved.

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
- D6. Certifying lock sets stays with roadmap 1.2.1, which receives a measured
  result and a proposed ADR 001 amendment to confirm or reject (below). The
  contracts here assume neither answer: `LockSet` can express both.
- D7. Rename `lease_state` to `guard_result`, and the outcome to
  `release-guard-and-report-partial-work-without-rollback`, because ADR 001
  keeps "lease" for the build-tree lease. "Partial work" means groups and
  members already removed in the run; cancellation never abandons an attempt.
  The case is renamed `cancelled-batch` to say so.
- D8. Keep ADR 001's age rule, the newest access time of the fingerprint
  children. The field is `newest_use`, so a later change of source needs no
  rename. Rejected for now: also counting modification times, which only keeps
  more; roadmap 1.2.2 decides it on evidence.
- D9. Everything ADR 001 preserves has a reason code, and an inventory lists
  preserved entries and profiles with theirs, so nothing skipped looks clean.
  An empty fingerprint directory is `fingerprint-unknown`.

## Proposed amendment for roadmap 1.2.1

This task does not amend ADR 001. It records, in design §11.6 and in 1.2.1's
success criterion, the following proposal to confirm or reject:

> The exclusion set has required locks, which every admitted writer takes
> (`.cargo-lock` and `.cargo-build-lock`), and conditional locks
> (`.cargo-artifact-lock`), taken when present. A conditional lock may be
> absent only because the required ones already exclude every admitted writer.
> An unlisted lock name still gives `unsupported`.

The measured result behind it: with Cargo 1.100.1 and 1.98.0-nightly, `check`
and `clippy` never create `.cargo-artifact-lock`, while `build`, `test`, and
`doc` do; holding `.cargo-lock` or `.cargo-build-lock` blocked both `check` and
`build`, and holding `.cargo-artifact-lock` blocked only `build`. 1.2.1 must
also test a conditional lock file that appears while the required ones are
held, other commands and versions, `--target`, and a separate
`build.build-dir`. Until then ADR 001's cumulative rule stands.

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
| Age evidence                | file atime and mtime, directory mtimes | newest fingerprint atime              | ADR 001; 1.2.2 tests whether mtime is needed    |
| No or empty fingerprint     | keep                                   | keep, `fingerprint-unknown`           | agreed                                          |
| Unknown entry in a unit     | keep                                   | keep, with a reason                   | agreed                                          |
| Mixed old and new layout    | skips the profile                      | groups each layout                    | grammar separates them                          |
| Custom profile under triple | missed (`debug`, `release` only)       | any profile name                      | ADR 001 scope                                   |
| Discovery                   | one fixed checkout layout              | configured scan roots                 | settled decision                                |
| Required locks              | two, third if present                  | ADR 001 set; two-plus-one proposed    | 1.2.1 has to certify it                         |
| Lock holding                | once per profile                       | per group, inside a build-tree lease  | waiting builds are not held for a whole profile |
| Process and mount checks    | none                                   | process inspection, atime class       | unlisted writers; disabled atime hides reuse    |
| Revalidation                | none                                   | manifest rechecked before removal     | changes between plan and removal                |
| Removal                     | whole unit at once                     | `out`, `run`, then `fingerprint`      | a failure leaves the evidence                   |
| Links                       | not followed                           | not followed, plus device confinement | agreed, and stricter                            |

## Outcomes & retrospective

Not started.

## Context and orientation

- `docs/design-doc.md` §11 is the accepted, unimplemented design. §11.3 sets the
  age rules, §11.4 names the boundaries, §11.5 the order, §11.6 the guard,
  §11.7 access-time classes, §11.8 reporting, and §11.9 says which cases are
  stale.
- `docs/design/combined-sweep-cases.json` (`schema_version` 1) holds
  `ttl_cases`, `age_cases`, `name_cases`, `plan_cases`, `pressure_cases`, and
  `concurrency_cases`. No test reads it today.
- `docs/design/artefact-policy-proposal.toml` shows the proposed settings, which
  the current release rejects.
- `rust_cleanup/activity.py` defines `ActivityInspection`, the existing
  whole-target activity result. `rust_cleanup/pressure.py` defines
  `FilesystemIdentity` and `Mode`. `rust_cleanup/config.py` holds policies in
  seconds. All are imported, none edited.

## Conformance basis

Inspected at `32d8518`: ADR 001 (accepted 2026-12-16), design §11, roadmap
1.1.2 and the tasks that require it (1.2.1, 1.2.2, 2.1.1, 2.2.1).

| Requirement        | Representation                                                         | Evidence  |
| ------------------ | ---------------------------------------------------------------------- | --------- |
| Whole-day limits   | `ArtefactPolicy`; `limit_cases`; TOML file                             | INV-LIMIT |
| Age equality       | `is_artefact_eligible` over `newest_use`; `age_cases`                  | INV-AGE   |
| Invalidated parent | `OperationPlan` refuses a group under a whole target                   | INV-PLAN  |
| Legacy adapters    | `TargetInventory.from_activity` yields no groups                       | INV-LEG   |
| Separate counters  | `GroupDisposition` records and derived `GroupCounts`                   | INV-COUNT |
| Guard and reasons  | `GuardResult`, `AtimeClass`, `PreservationReason`; `concurrency_cases` | INV-VOCAB |
| Lock sets          | `LockSet`, `lock_file_shortfall`; `lock_cases`                         | INV-LOCK  |
| Bounds and preview | `BATCH_MAX_GROUPS`, `BATCH_MAX_HOLD_SECONDS`; `preview_cases`          | INV-VOCAB |

### The contracts

All are frozen dataclasses or string enums in
`rust_cleanup/artefact_contracts.py`.

| Contract                                | Content                                                                                                                                                 |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ArtefactPolicy`                        | `enabled` (true), `stale_after_days` (2, positive integer)                                                                                              |
| `ArtefactGroup`                         | target, relative profile, hash, layout (`legacy`, `per-unit`), `newest_use`, output members, fingerprint members, manifest                              |
| `Member`                                | relative path, device, inode, logical size, modification time in nanoseconds; a manifest is a sorted tuple of members including directory descendants   |
| `TargetInventory`, `PreservedEntry`     | target, `ActivityInspection`, groups, preserved entries and profiles (relative path and reason), and why partial evidence is unavailable                |
| `WholeTargetOperation`, `OperationPlan` | one filesystem's whole-target operations in existing order, then groups in unit-batched order                                                           |
| `GuardResult`                           | `acquired`, `busy`, `unsupported`, `unknown`                                                                                                            |
| `LockSet`                               | required and conditional lock names; disjoint, required not empty. No certified set is defined here; roadmap 1.2.1 records it                           |
| `AtimeClass`                            | `disabled`, `coalesced`, `strict`, `unavailable`                                                                                                        |
| `PreservationReason`                    | the fixed codes listed below                                                                                                                            |
| `GroupDisposition`, `GroupCounts`       | state, reason, completed member paths, estimated logical bytes; counts of `planned`, `completed`, `failed`, `preserved`, member paths, retained targets |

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

The test file is `tests/test_combined_contracts.py`. Parameterized tests cover
the finite cases; Hypothesis covers the two claims over ranges. No model check
or proof is warranted: there is no protocol or concurrency here yet.

- INV-LIMIT: a limit is a positive whole number of days, 2 by default, and does
  not depend on mode or mode TTL. `limit_cases` replace all five `ttl_cases`:
  the default in each mode, a customized mode TTL, command line over file, and
  rejection of zero and of `48h`. The test checks the policy type and default;
  the precedence rows are vectors that roadmap 2.2.1 must satisfy.
- INV-AGE: age is `max(0, now - newest_use)`, and a group is eligible exactly
  when age is at least the limit; no value means unknown. All sub-day
  `age_cases` are rewritten in days; `explicit-seven-days` keeps its result.
  Hypothesis compares the function with integer arithmetic around the boundary
  and checks that a newer use never makes a group more eligible.
- INV-LOCK: `lock_file_shortfall` reports `guard-lock-missing` when a required
  name is absent, `guard-lock-unlisted` when a `.cargo*lock` name outside the
  set is present, and nothing otherwise; an absent conditional lock is nothing.
  It never reports the guard as acquired. `lock_cases` state their own lock
  set, so none is presented as certified.
- INV-PLAN: an `OperationPlan` cannot hold a group whose target equals or lies
  inside a whole-target operation. Hypothesis generates both nested and
  disjoint paths; every `plan_cases` row with a selected whole target expects
  no group.
- INV-LEG: an inventory built from a legacy activity result has no groups and
  says `inventory-unavailable`; groups and an unavailable reason cannot coexist.
- INV-COUNT: each group has one disposition; preserved states require a reason
  and others forbid it; a failed group never counts as completed. Counts equal
  an independent tally over generated dispositions.
- INV-VOCAB: the JSON file has exactly the known sections and keys; every token
  in it is an enum member; every guard result and every preview reason appears
  in a case; `preview_cases` (lease held, lease unknown, whole-target veto,
  cap, missing required lock) respect the module's bounds. The TOML file
  parses, its commented default equals the module's default, its artefact table
  matches the snippet in design §11.3, and `load_config` still rejects it.

Non-vacuity: before the module exists the tests fail to import. Each invariant
has a rejected input (a sub-day case, a nested group, a preserved group without
a reason, an unknown JSON token). Temporarily changing `>=` to `>` in the age
function must fail `at-cutoff`; record that run and revert.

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
  lock result with the proposed amendment (§11.6), the reason codes (§11.7),
  and the record shape (§11.8); add D5's sentence to §11.5; replace the old
  names in §11.6; replace §11.9's stale-case paragraph.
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

`make test` passes with `tests/test_combined_contracts.py`, and
`git diff origin/main --stat -- rust_cleanup` shows one new file. Running the
command behaves as before. Changing a reason code, a case key, or the default
in only one place makes a test fail.

## Idempotence and recovery

All steps are repeatable edits and read-only checks.

## Artefacts and notes

None yet.

## Interfaces and dependencies

`rust_cleanup/artefact_contracts.py` imports only `dataclasses`, `enum`,
`pathlib`, `rust_cleanup.activity`, and `rust_cleanup.pressure`. It exports the
types above plus:

```python
def is_artefact_eligible(
    newest_use: float | None, now: float, policy: ArtefactPolicy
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
