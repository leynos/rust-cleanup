# Stop whole and partial cleanup at one measured watermark (4.1.1)

Reviewed 28 December 2026 against the integrated 3.2.2 source at
`ff42ec2cc422fff38b5530a4cc354ea803aa75bc` on `marathon-3-2-2`. This branch
targets that predecessor until it merges. Keep the base, head, PR and receipts
in the execution ledger. Reconcile later changes before qualifying the stack.
Planning controls and prototypes in leased scratch do not establish candidate
acceptance.

## Purpose and evaluation

An operator running `rust-cleanup --artefacts` under pressure can reclaim old
groups in a retained target when eligible whole targets did not restore enough
space. As soon as measured usage recovers, all remaining operations on that
filesystem stop. A partial failure can already have freed space. A failed
reread instead stops further mutation there, leaves pressure unresolved and
returns status 3 unless a higher-priority error applies. In either case, show
what actually completed and why later groups survived.

Exercise only disposable trees in tests. Use an injected sequence of usage
readings and the production sweep, so no host needs to be filled. A successful
witness shows which files went, which remained, which guards were acquired and
when each usage reading happened. A final zero deletion count alone cannot
distinguish recovery from an ineligible fixture.

## Conformance basis

Roadmap 4.1.1, R7, requires 3.2.2. It does not depend on the separate 3.2.3
package witness. Preserve R1–R6 and R8–R9. Read `docs/design-doc.md` §§5,
11.3–11.9 and 12.1–12.5, ADR 001 including A1–A3, ADR 002, ADR 003 for
telemetry, ADRs 004 and 005 for existing boundaries, and
`docs/design/combined-sweep-cases.json` schema 2, especially `pressure_cases`.
The user assignment, numbered roadmap and accepted decisions supply scope.
There is no additional terms-of-reference revision for this task.

Surveyed `marathon-3-2-1` at `a5a63069f62f3f84e5aa6a411de63e2593152115` plus
staged changes with `git diff --cached | sha256sum` equal to
`ccfeb07c638ec76eacfef587d0d6e96951147ab0453de4ea8412cd312acbff8e`. The draft
for 3.2.2 proposed an initial count, outside-mode count, terminal records,
planning histograms and bounded inventory and deletion spans. Reconcile those
names and stage boundaries against the actual predecessor. Record any required
migration of its normal-only tests and documentation.

## Context and existing interfaces

- `rust_cleanup/sweep.py` freezes all combined plans before mutation and
  processes filesystems in deterministic order. Within each plan,
  `_CleanupSweep._process_filesystem` calls `Reclaimer.reclaim`, then
  `GroupExecution.reclaim_groups`, then records receipts, reports recovery and
  persists the selected mode. Keep recovery reporting after both strategies.
- `rust_cleanup/artefact_preview.py` holds the fixed, unit-batched group
  positions. A reclaim unit is the tree protected by one build-tree lease on
  one filesystem plan. No position belongs to a unit selected for whole cleanup
  in that plan. Selection and its run-wide cap are already settled.
- `rust_cleanup/plans.py` owns `FilesystemPlan` and `is_recovered`. A plan
  carries the selected mode, exit watermark, last valid usage observation and a
  sticky `usage_failed` flag. `rust_cleanup/usage.py` supplies `refresh_usage`.
  It does nothing without a watermark. An adapter raises `OSError` to report
  unknown usage. The last good reading cannot clear a subsequent failure.
- `rust_cleanup/reclamation.py` already checks for failure or recovery before
  each whole target and rereads after successful or failed recursive removal.
  Its outcome and persistence methods own the one final decision. Preserve
  whole-target order, receipts, lease checks, initial measurement and status.
- `rust_cleanup/group_execution.py` currently declines non-normal plans. Its
  callback appends a record then requests a refresh only for completed or
  failed groups. Those calls have no effect in normal mode. Merely removing the
  mode check would allow work after recovery and miss zero-progress removal
  attempts.
- `rust_cleanup/group_batch.py` checks `should_stop` before a lease and
  between attempts. A true answer presently maps to `inventory-unavailable`.
  This would misreport measured recovery. Its `_Stops` stores target and
  profile vetoes and may repeat an earlier reason without another attempt.
  `_claim` releases the lease before `run_batch` records a withheld suffix.
- `rust_cleanup/group_attempt.py` calls `AttemptPorts.remove` only after
  guard and revalidation. Its single record callback runs after the inner guard
  exits, normally still inside the outer lease. A refusal before any confirmed
  unlink can be preserved even after entering removal. A partial result is
  failed and lists only confirmed members. Never infer that a mutation was
  attempted from a copied reason.

## Constraints and non-goals

Keep one command, invocation lock, planning inventory, group budget and
per-filesystem policy. No second traversal, re-planning, retry, independent
recovery loop, threshold change, downgrade during a sweep or forecast of bytes
freed. Retain the Python 3.14 runtime boundary, existing entry point and
packaging. No new runtime dependency. Keep target counters and unpacking,
status precedence, state version and receipt meanings. Never include paths,
free text or dynamic reason keys in events. No second storage or journal.

Keep the real-run opt-in from 3.2.1. A default preview can list eligible
positions without predicting measured stops. Never enable mutation through a
duration alone or bypass `--no-artefacts`. Group age stays independent of
whole-target inactivity. No lease shortcuts in critical mode. Preserve the
outer non-blocking batch lease, one inner guard per attempted group, fresh
process inspections, held-descriptor checks, certified order and hard-link
handling. No lock removal, quarantine, unsupported layouts, build-script run
units or wider candidate scope. No rollout, publication, live service action or
destructive test against an agent tree.

Task 4.1.2 carries full multi-filesystem, persistence and TTL qualification.
Include isolation and persistence controls here because violating them would
make even this milestone unsafe. Leave combinatorial and concurrency
qualification to 4.2.1 and 4.2.2, and default-on operation to 5.1.1.

## Verification plan and proof sketch

A position is a slot in the fixed operation order. On one filesystem write that
order as the existing whole sequence followed by the fixed group sequence. The
state before a position is the original mode, its exit watermark, the most
recent valid usage and whether measurement has failed. Normal mode has no
watermark. The following reasoning starts after a valid initial measurement.

1. **Shared stop invariant, M1 and M2.** Proceed only while usage is known
   and `is_recovered(plan)` is false. For a watermark W, a reading strictly
   less than W recovers. Equality remains actionable. After every possible
   mutation the next decision sees one fresh reading or failure. Induct on
   positions. Initially both stages reference the same plan. A pure refusal
   leaves the observation unchanged. A mutation replaces it once or sets
   failure. Failure or recovery prevents the next dispatch and therefore any
   further refresh in that plan. No quantity derived from sizes participates.
   Verify via finite JSON examples and generated histories with independent
   expected prefixes.
2. **Guard and accounting invariant, M1.** A group removal call can be
   reached only via the original attempt under both guards. A skipped slot,
   busy guard, stopped follower or planning refusal does not call removal.
   After removal starts, even a failed first unlink requires one refresh.
   Recording an attempted result once before measurement preserves its
   confirmed prefix. Suffix preservation must never refresh usage, consume
   another lease or retry. Count each fixed identity once on ordinary return.
   On interruption assert only observed progress. Verify call order, real
   locked files, fault injection and negative controls.
3. **Terminal outcome invariant, M2.** For an opt-in run in every measured
   mode, initial group positions equal completed plus failed plus preserved
   execution records. Add the disjoint planning-preserved counts only to the
   overall preservation total. A failed group can contribute completed member
   paths and zero completed groups. A recovered filesystem can have failed
   operations. Status 3 follows unresolved measured pressure, including loss of
   the reread, independently of those counts. Verify actual files, human
   summaries, bounded events and the unchanged target tuple.
4. **Isolation and persistence, M2.** Each decision reads and updates only
   its original plan. A failed reread causes no selected-mode write for that
   filesystem, while a measurable plan persists the original selected mode even
   after recovery. Another filesystem continues. Initial unmeasurability has no
   measured pressure baseline. Preserve the existing `recovery_unavailable`
   behaviour, no mutation, no mode write and no newly invented status 3. Verify
   using separate scripted streams and real temporary state.

Assume valid configuration, one fixed clock observation, a synchronous
invocation, the existing usage port contract, and the already certified
identity, inventory and exclusion boundaries. A usage measurement is a
point-in-time reading. It may rise after an unlink or reflect another writer.
No reading proves how many bytes this invocation released. The tests cannot
prove race freedom or cover hard process death. Use the existing qualified
CrossHair path for `is_recovered` and the transition predicates. No new pure
policy or duplicate Verus implementation is needed. A timeout establishes
nothing about correctness.

## Review clarifications

The integrated layer uses `freeze_groups`, `execute_groups` and
`GroupExecution.reclaim_groups`. Keep the existing one-span boundary through a
stage that is withheld before leasing. Explicitly test that a failed finish
sink cannot replace the original interruption. Limit warning deferral changes
to group work. Preserve the existing whole lease path.

Use an isolated real LeaseRegistry for positive group attempts. The default
test lease double lacks the unit needed for the exclusive-lease check. Pair a
first-unlink error with a lock change to force a copied reason. Without
evidence change, an independent follower can proceed. Compare one group
exhausted at [82, 75] with two positions and a final reading of 74. Use
distinct logical mount points on the real fixture device, with both initial
readings before mutation. Record physical-device limits honestly.

Fourteen preliminary fault histories reached preview and exposed missing
dispatch on the normal-only predecessor. Removing just the mode restriction
still failed thirteen. The remaining case stopped at exhaustion after an
equality control. Repeat against this exact base. Preserve the distinction
between an initial read failure and a failed reread after mutation.

## M1. Integrate the measured stop at the existing dispatch points

First add focused tests in `tests/test_group_batch.py` and
`tests/test_group_recovery.py`. Use `tests/attempt_world.py`, existing
`AttemptPorts`, scoped fake clocks and a strict usage iterator which fails on
extra reads. Use a real plan plus the real execution dispatcher. A critical
reading of 97 followed by 89 with two eligible groups must remove exactly one,
leave the other intact and show the preserved suffix. On the predecessor both
groups survive. Assert eligibility first. Also seed a version that drops only
the normal-mode check. It must fail by continuing after recovery. Capture the
actual failures, remove any temporary strict expected-failure marks and rerun.

Implement the smallest integrated change.

1. In the original execution path pass the same mutable filesystem plan to
   both stages. Reuse `is_recovered` and `refresh_usage`. Change the private
   batch stop callback to return a reason or no stop. Check for measurement
   failure first, then recovery. Check before every acquisition and every
   position. Preserve all later positions on the same filesystem without taking
   another lease or querying an identity. Keep the cap, elapsed-time check and
   narrower target and profile stops. Release the current lease before
   producing the remaining suffix.
2. Reuse the two existing target decision spellings `recovery-watermark` and
   `usage-unavailable` for preserved execution positions, adding the two
   bounded members to `PreservationReason` if still absent. They describe a
   filesystem stop only. Keep the event vocabulary unchanged. Update design
   §11.8, `rust_cleanup/render_artefacts.py` phrases, the exhaustive placement
   test in `tests/test_group_attempt.py`, `tests/test_combined_design.py`
   checks and affected contract cases together. Neither reason is returned by
   revalidation in production. Keep existing target receipt constants.
3. Distinguish entering `AttemptPorts.remove` from a refusal. Prefer a
   per-plan wrapper around the existing injected remover that records entry
   before delegating. Reset the evidence on consumption by the existing record
   callback. Never branch on `reason` to identify an attempt. Do not replace
   the genuine removal adapter with a test-only path. Append the disposition
   once, then call `refresh_usage` once if removal began, including a caught
   failure or known interrupted prefix. Never refresh twice from both the
   callback and the return value. A failure before calling the remover needs no
   reading. A missing record during exceptional unwinding must stop further
   dispatch and must not invent an outcome.
4. The profile guard has exited when recording starts. The usage reading
   must finish before the next group and its time counts toward the outer hold.
   Save any bounded warning for emission outside the outer lease. Preserve the
   original exception on unwind. Ensure no event, formatting or additional
   process inspection for reporting is performed under a guard. Test a refresh
   crossing five seconds, recovery on that same reading and a lost reading. No
   later lease may be acquired on a filesystem stop. A time limit alone is
   local to the current batch.
5. Reconcile 3.2.2 reporting in the same functional milestone. The normal-only
   restriction is gone for opted-in runs. All frozen positions now contribute
   to the initial count. Preserve any existing outside-mode field at zero for
   compatibility. Include pre-stage stops in execution preservation and surface
   the reason. For a reached stage with positions all suppressed before its
   first lease, use one bounded summary with the existing skipped outcome for
   recovery or failed outcome for unavailable usage. Never claim a deletion
   attempt. If the predecessor defines the span as mutation only, adjust its
   documented boundary explicitly and test cardinality. A stage that actually
   removed a group before losing the reading keeps that member count. Preserve
   the independent final recovery event, even on failure. Disabled and dry
   paths still emit no new operations.

Keep policy in the execution adapter and batch code. Existing whole-target
control needs no new scheduler. If helper extraction is necessary, first search
for equivalent ports, record intent and reuse in the developers' guide, and use
a separate atomic refactor checkpoint. Test the old and new paths for identical
normal and disabled outcomes.

## M2. Exercise the command, adversarial histories and state

Run the five `pressure_cases` through real combined cleanup. Reuse the JSON
loader in `tests/test_combined_contracts.py` or its collected data and the
fixtures from `tests/test_combined_reclamation.py` and
`tests/test_artefact_preview.py`. Keep the literal expectation independent of
production. An XDG-isolated home, private lease registry, private state,
inactive detector, disposable targets, fixed time, and scripted usage getter
avoid host inputs. Use the real guard and filesystem for positive controls.
Ensure a retained target has a genuinely current member even at the critical
two-minute cutoff. Pin timestamps to the fixture clock. No mutation is allowed
outside the asserted test root.

| Case                      | Readings   | Required observation                                                                    |
| ------------------------- | ---------- | --------------------------------------------------------------------------------------- |
| whole-deletion-recovers   | 82, 74     | Whole target gone, no group lease or unlink, status 0                                   |
| artefact-batch-recovers   | 97, 94, 89 | Two group attempts, no third attempt in this or the next unit                           |
| equality-does-not-recover | 82, 75     | Later eligible work proceeds, status 3 if work exhausts at equality                     |
| partial-failure-reread    | 82, 74     | Output gone, metadata present, one failed group, no next attempt, status 0 with warning |
| reread-fails              | 82, error  | No next attempt, unchanged persisted mode, unresolved status 3                          |

Add `tests/features/combined_recovery.feature` and
`tests/test_combined_recovery.py` using pytest-bdd and explicit `--artefacts`.
Use the CLI entry point with injected ports as in 3.2.1. The original
`Site.command` assumes status 0. Reuse the environment without silencing the
status 3 assertion. Keep preview and actual usage scripts separate. These
scenarios discharge R7 and R8.

```gherkin
Feature: Measured recovery for combined cleanup
  Scenario: A whole deletion recovers the filesystem
    Given an eligible whole target and an eligible group in a separate unit
    When the whole deletion takes measured usage from 82 to 74 percent
    Then no group lease is acquired and all retained members survive

  Scenario: Equality still requires safe work
    Given two guarded groups in a recent target and a third in another unit
    When group removals take measured usage from 97 to 90 to 89 percent
    Then exactly two groups are removed and the last unit is never leased

  Scenario: A partial failure loses its usage reading
    Given an eligible group and a later eligible group in a different profile
    When the output unlink succeeds but the metadata unlink and reread fail
    Then only the confirmed output is counted and cleanup returns status 3
```

For the partial failure, inject an error only on a known fingerprint unlink
through the held descriptor as in 3.2.1. A same-profile follower alone is a
vacuous recovery witness because the attempt itself can stop its profile. Use
another safe profile in the same unit and another unit. Repeat with the first
reading still above the watermark to prove that independent work can proceed.
Also fail the very first unlink, copy the resulting reason to a withheld
follower, and require one reread for the removal call and none for the
follower. A refused guard, busy lease or invalidated whole operation never
earns a recovery credit. Include whole-target partial failure and failed reread
before groups. Keep the wider whole-unit veto in every case.

Use Hypothesis in `tests/test_group_recovery.py` or a sibling module. Generate
zero to eight positions, a mix of whole and grouped operations in fixed order,
two units and multiple profiles, pressure and critical thresholds, equality,
adjacent valid readings, rises, unknown measurements, failures, refusals and
late successes. Derive the expected prefix by finding the first unavailable or
strictly sub-threshold observation among removal entries. Compare actual call
order, reads, terminal records, guard releases and untouched suffixes. Relabel
logical sizes without changing readings and require the same decisions.
Preserve shrunk examples by name. Reuse the existing whole-target histories in
`tests/test_sweep_histories.py` as regression controls. Do not reproduce the
production scheduler as an oracle.

Use two independent filesystem identities with disjoint scripted observations.
After recovery or failure on A, B must still run and persist its own original
mode. Keep a real positive group removal on B and an unchanged sibling after
the stop on A. A simulated identity is a policy test only. A native storage
claim requires separate evidence. Capture the selection and execution counts,
state payload, status and event cardinality. Keep current CLI snapshots focused
on stable summary fragments and assert semantics independently.

## Commands, validation and recovery

Start at the linked worktree root. Use the repository environment from
`make build`, its managed Python and isolated relatime basetemp. Run focused
tests before and after the corresponding code. Capture outputs and command
statuses separately in the leased evidence directory. Do not accept a missing
test, unexpected skip or import failure as a red or green result.

```sh
git status --short --branch
git rev-parse HEAD
make build
.venv/bin/pytest -q tests/test_group_batch.py tests/test_group_recovery.py tests/test_group_attempt.py
.venv/bin/pytest -q tests/test_combined_recovery.py tests/test_combined_reclamation.py tests/test_combined_contracts.py
.venv/bin/pytest -q tests/test_combined_design.py tests/test_artefact_preview_output.py
.venv/bin/pytest -q tests/test_unresolved_pressure_state.py
.venv/bin/pytest -q tests/test_pressure_cleanup.py tests/test_sweep_histories.py tests/test_sweep_reporting.py
```

Seed one defect at a time on disposable copies. Flip strict comparison to
inclusive, skip the partial reread, consume one on a pure refusal, separate the
two strategy budgets, skip the pre-lease stop, mislabel a recovered suffix as
inventory failure, count a partial as complete and persist a failed
measurement. Require the corresponding control to fail for the intended reason
and restore the clean implementation before the gates.

Update design §§5, 11.5 and 11.8, users' guide examples, developers' guide,
repository layout if modules move, verification inventory and release notes.
Link the actual tests and evidence. Run the milestone gates sequentially.

```sh
make fmt
git diff --check
make check-fmt
make typecheck
make lint
make test PYTEST_XDIST_WORKERS=2
make audit
make markdownlint
make nixie
```

Review formatter changes. Run `cs check` on changed Python files, CodeScene
delta against the exact predecessor, and applicable mutation, package, Act and
host-only lanes. Run `make verify-contracts` for the qualified predicates.
Check the current spread qualification if any predicate or harness changes.
Require actual execution and record each skip, CPU budget or missing platform
as a specific evidence boundary. Use managed build admission for any external
Cargo witness and keep worktree build products local. Never manufacture disk
pressure or use production service units.

## Tolerances and risks

Keep Python modules under the repository's 400-line maximum. The surveyed
sweep, preview and observability modules are near that boundary. Aim for one
small production change in execution and batching, with separate readable test
files for the command and generated histories. Review scope if the
implementation requires a new public API, state schema, execution dependency,
another traversal or a guard-protocol change. No such change is intended.
Review hold-time observations and do not trade away fresh checks for speed. Do
not invent new policy if a predecessor differs. Record the discrepancy,
reconcile safe work and escalate only genuine owner decisions.

For an interrupted implementation restore the last sound checkpoint in the
owned worktree. Recreate fixtures under fresh leased paths. Leave real
partially removed sets for the documented ordinary Cargo rebuild procedure.
Never replay a deletion to reconstruct progress. To disable the combined path
use `--no-artefacts` or `[cleanup.artefacts] enabled = false`. This leaves
whole-target cleanup active. No rollback can restore deleted outputs. A gate
failure blocks publication of that milestone. Keep the red witness and continue
independent eligible work.

## Progress

- [x] 2026-12-28. Surveyed staged 3.2.1 and the 3.2.2 draft, recovery cases,
  existing predicates, attempt recorder and batch stop boundary.
- [x] Reconciled the 3.2.2 head and revised the plan after review.
- [x] M1. Capture red and green dispatch, reread and release evidence.
- [x] M2. Verify the five cases, real command, generated histories and state.
- [ ] Record complete gates, reviews, stack references and handoff to 4.1.2.

## Surprises and discoveries

The current normal-mode callback can appear to refresh usage, but its plan has
no watermark. A preservation reason alone cannot identify a remover call. A
recovery test with only same-profile siblings can pass despite a missing reread
because profile failure itself withholds them.

## Decision log

Reuse the existing shared plan and policy. Preserve stopped fixed positions
with the two existing target decision spellings. Carry the fact of removal
entry separately from its outcome. Preserve the initial-unavailable versus
failed-reread distinction required by the existing tests. These changes add no
new eligibility or unratified eviction policy.

## Outcomes and retrospective

Fourteen fault histories and nine command and generated tests failed on the
exact predecessor above. Restoring just pressure dispatch left eight of those
nine failing. The integrated focused suite passed 140 tests with four
snapshots. The command cases cover the five reference histories and distinguish
a failed group with a recovered filesystem from unresolved pressure. Usage
comes from a finite script on disposable real files. Two logical mounts on one
device test isolation of plans. They do not establish physical mount support.

The batch checks the filesystem stop before the local time or count cap. The
record callback consumes evidence of entering removal exactly once. The clock
includes measurement after profile release and before outer release. Warnings
follow outer release. A secondary reporting failure during cancellation cannot
displace the original exception.

Keep 4.1.2 as the next independent check of age and persistence. Installed
rebuilds are a separate 3.2.3 qualification. The functional checkpoint
`56fe9b9ee5b2601df9ed4bf53884aad24d845ccb` passed all eight ordinary local
gates. The test job passed 3241 cases, skipped 772 and checked nine snapshots.
The nine clock, warning and cancellation controls passed. Separate interpreter
runs detected all eight seeded changes above. A contradictory completed record
raised at construction. The remaining seven changes failed the corresponding
assertions. A second series caught five injected timing, warning and exception
delivery faults. No defect was seeded into a live cleanup command.

The updated reporting base in #131 is
`6616b6212eb60e8ca1b8e017ca2cede91bdae25f`. It changes verification and
documentation only. The integrated run also set `WITH_ACT=1`. The Makefile
supplies `RUN_ACT_VALIDATION` but no tracked Python file reads it. That run
establishes no additional container execution. Hosted review remains pending.
Two test methods exceeded the complexity budget. The follow-up separates checks
of observed files and delivered warnings without changing removal or fault
injection.
