# Integrate whole-target and retained-target cleanup (3.2.1)

Status: in progress. Reviewed 28 December 2026 against #126.

## Purpose and observable result

`rust-cleanup` will use its existing invocation to perform whole-target cleanup
first and, in normal mode, prune eligible groups only from targets retained by
the fixed plan. A disposable mixed-age fixture will show one cold target
removed and only its old group removed from a recently used target. A busy
target and its contents will survive. A cold target whose whole-target removal
is invalidated will not receive a newly planned descendant group operation.

Roadmap item 3.2.1 is the scope. It depends on 3.1.2, which itself depends on
3.1.1. The current 3.1.2 candidate is the second layer at
`marathon-3-1-2-attempt` (#126, `f9a8a261`), based on published #121 head
`001a186e3d7bc88812c2cd6a5006d5185d408057`. Recheck live bases, heads, plan
reviews, required checks and branch ownership before adopting this plan or
creating a dependent branch. This plan does not claim those prerequisites have
merged or reached equilibrium.

## Context and orientation

The existing command is composed in `rust_cleanup/cli.py` and
`rust_cleanup/sweep.py`. The sweep discovers roots, makes a shared inventory,
constructs target and group candidates, plans by filesystem, and passes the
plan to `rust_cleanup/reclamation.py`. Whole-target deletion and its
pre-deletion checks already live on this path.
`rust_cleanup/artefact_preview.py` and adjacent artefact modules supply the
accepted group selection and disjoint preview. `rust_cleanup/group_attempt.py`
attempts one planned group. `rust_cleanup/group_removal.py` removes only
checked members while the caller holds the profile guard. The group attempt
returns an outcome and a stop scope. Neither new module is called by the
shipped command in the current candidate.

Before coding, inspect complete implementations and callers in the chosen
predecessor worktree, especially `_CleanupSweep.execute`, per-filesystem
processing, `Reclaimer`, candidate and outcome types, guard ports, inventory
ownership, state persistence, and tests that assert two-value result unpacking.
Follow existing project conventions and module boundaries. Do not treat
`estimated_bytes` in a plan or attempt as bytes actually freed.

The design's group batch holds one outer build-tree lease per bounded unit
batch and one inner profile guard for each group. It limits a batch to 512
planned groups or five seconds, checked between groups. A started attempt runs
to completion or failure. Each group gets fresh process inspection and
relisting. Inspect existing leases and attempts before selecting any helper or
adding ports.

### Integration decisions

The guard tip has 399 lines in `sweep.py`, 382 in `reclamation.py` and 321 in
`artefact_preview.py`. The group budget is global. `PreviewPlanner.result` calls
`GroupBudget.finish` after all filesystem plans are collected. A later large
target can displace a group proposed earlier. Never delete while the budget can
still change. Retain candidate identities from `TargetCandidate.identity`, the
existing target-to-unit map and the one `Invocation`. Missing identity
preserves the target. Test two filesystems with a deliberately tiny budget and
compare preview with the actual attempted set.

Separate planning from execution in the combined path. Freeze all group choices
before any group removal. Preserve the original non-combined path's order of
usage reads, recovery and persistence. Use a filesystem plan to join retained
records to their original candidates, with no fresh inventory. Share the
construction of `DeletionChecks` in `Reclaimer` across both kinds of operation.
Keep the batch loop outside the 399-line sweep, in a module dedicated to
enforcing the unit lease. Acquire it using the planned unit, recheck that the
live mapping matches and refuse an uncertain mapping. Check every proposed
group belongs to that unit before dispatch. Never regroup a changed target into
another batch.

Pass the same invocation to `AttemptPorts`. Use its record callback to report
attempted outcomes, including partial progress on interruption. Release every
acquired lease in a finally block. Keep per-target and per-profile stops local
to their keys. Busy, failed, unknown and stopped entries consume their fixed
positions. For a slow first check, preserve all remaining groups once the time
bound is exhausted. Do not change ordering or retry to address possible
starvation. Report repeated starvation as a decision if no safe remedy
satisfies the existing order and time bound.

The policy default is already true for dry runs. For destructive development
runs require explicit `--artefacts` until 5.1.1, and keep `--no-artefacts`
authoritative. An age alone is not deletion consent. Before 4.1.1, only
normal-mode plans can dispatch partial mutations. Verify an ordinary invocation
without the switch leaves retained groups alone, even though the default
preview shows them. Require a truthful initial group outcome on mutation, never
the existing dry-run rendering. Leave richer member-level projection and event
snapshots to 3.2.2.

### Review controls

Use the filesystem and planned unit together for every batch and veto.
Invalidate a selected whole target after planning and put an old, eligible
retained sibling in that same unit. Neither may receive an attempt. A separate
unit must still lose its eligible group. Test the same unit on a different
filesystem independently.

Bind the actually acquired lease to the planned unit. A path resolved before
and after acquisition could report A even though acquisition held B. Inject
A/B/A, require a non-null acquired handle for A, release a mismatched handle
and attempt nothing. Recheck each mapping before dispatch.

Act on the stop scope returned by the attempt. Interleave repeats of the same
target and relative profile with another target bearing that profile name.
Prove a profile stop leaves that other target eligible, while a target stop
blocks all profiles of the affected target. At exactly five seconds start no
further group. Demonstrate that 512 busy slots exclude slot 513. A lock known
missing before planning takes no slot. A disappearance after planning does.

## Conformance basis

The roadmap item 3.2.1 and technical design §§11.4–11.9, especially §§11.5 and
11.6, govern this work. ADR 001 as amended A1–A6 governs selection, evidence
and guarded mutation. ADR 002 governs process-lifetime build-tree leases. ADRs
003–005 govern telemetry, conservative fallback evidence, and the Cyclopts CLI.
The current whole-target behaviour and backward-compatible target counts,
result unpacking and telemetry vocabulary remain binding.

Trace: fixed whole-target-first selection and descendant disjointness -> M1 ->
production sweep plan test and invalidated-target negative control. Group guard
and confined removal -> M2 -> command-path positive removal plus
busy/revalidation controls. Existing result and recovery semantics -> M2 ->
result compatibility tests and pressure-boundary assertions. Cargo validity ->
M3 -> disposable installed command and real Cargo rebuild receipts. This plan
adds no accepted architecture or product scope.

## Constraints

- Keep one invocation lock, one inventory, one command invocation, and the
  current Python 3.14 standard-library runtime boundary. Do not launch another
  cleaner or repeat the ordinary planning traversal.
- Select whole targets first. Do not plan any descendants of a selected whole
  target, including when that operation later fails, is replaced, or becomes
  invalid. Do not replan during mutation.
- Only retained targets can contribute groups. Keep unknown, active, leased,
  mounted, unsupported, foreign-device, ambiguous, link, split-directory, and
  other protected material under existing decisions.
- Acquire the outer build-tree lease non-blockingly once per bounded
  reclaim-unit batch, then the certified inner profile guard non-blockingly per
  group. Follow A1 and real exclusion evidence. Preserve active, queued or
  uncertain writers.
- Use the accepted `group_attempt` stop disposition. Respect any failure that
  stops the rest of the profile or target. A refused attempt is not a completed
  removal.
- Re-read filesystem usage after attempts that could have partially removed
  members. Use the existing recovery policy and measured usage only. Never
  derive freed bytes from estimates.
- Keep status 3 for unresolved pressure. Keep whole-target counts and two-value
  result unpacking compatible. Do not change default-on policy here.
- Preserve the stated limit for non-cooperating cleaners and processes. Do not
  claim universal race freedom.
- No destructive test may use a real agent build tree or managed host. No
  deployment, release publication or host pin change.

## Tolerances (exception triggers)

Compare the complete proposed branch to its immediate predecessor with
`git diff --numstat <base>…HEAD`, excluding `docs/execplans/` from all size
accounting. Classify changes by purpose. Initial budgets are churn, additions
plus deletions, independently enforced: production and test code 2,200 lines;
declarative configuration 100 lines; user and developer documentation 300
lines. ExecPlans do not count. Do not use spare capacity in one category to
excuse another category's excess. No generated exclusions are assumed.

The preceding attempt's test limit grew from 420 to 1,250 as the guard and
error cases expanded. The batch layer needs lease histories, directed stops,
corresponding production and CLI cases, and installed checks. Allocate 650
lines to orchestration and 1,350 to tests, with 200 contingency, for a revised
total of 2,200 lines of code churn. The 100 configuration lines include the
development-only pytest-bdd dependency and its lock entries. Count production,
scripts and tests as code, manifests and locks as configuration and other prose
as documentation. Use the immediate base SHA and stage new files before
counting. The repository's 400-line file limit applies to code files. If a
budget or file limit would be exceeded, stop and record the measured diff,
causes, options and consequences in the Decision log before changing scope. Do
not expand a budget during execution. There is no comparable completed 3.2.1
budget history yet. Record actual category counts and any prior comparable plan
history discovered at the survey.

Other exception triggers are any needed safety-policy change, additional
invocation or inventory traversal without an accepted rationale, new dependency
or public interface, unbounded batch, accounting that treats estimates as
measured, or any unsupported Cargo layout entering deletion. Stop and record
the alternatives and recommendation. The owner has authorized execution within
accepted decisions, but this plan cannot ratify a deviation from them.

## Risks

The current orchestration may not expose all data needed to acquire a unit
lease around a group batch without duplicating planning. Trace the data before
editing and use established ports. A whole-target removal may partially fail,
so the recovery reading must precede later mutation. Whole-target invalidation
may tempt a second descendant plan, which the fixed-plan invariant forbids.
Stop dispositions can be accidentally collapsed into a generic failure and
allow an unsafe later group. Tests that call only the remover will miss command
wiring. Low disk space can make success-oriented CLI tests report unresolved
pressure; use disposable trees on a suitable test filesystem and retain the
configured pressure thresholds. The 512-group/five-second policy can limit
throughput, which is measured later in 4.2.2 rather than “fixed” by weakening
protection here.

## Plan of work

### M1. Prove and implement fixed disjoint planning

Before production edits, add the smallest failing tests to the existing
production planner and sweep harness. Include a cold whole target with an old
child group, a recent retained target with old and new groups, and a
whole-target candidate invalidated after planning. The tests must fail because
current command execution does not integrate group mutation or because a
defective plan would include descendants. Show witnesses that satisfy every
precondition. Then connect the existing preview/group plan to the existing
normal sweep while preserving one inventory and fixed selection.

Acceptance: the plan contains no descendant group for a selected whole target.
If its operation is later invalidated, it still contains no such group. The
recently retained target has only the policy-eligible old group in its fixed
plan. Plan sorting and filesystem boundaries match the accepted design. The
same inventory is not reconstructed for the group stage.

Conformance check: inspect caller flow and graph impact to ensure all command
entry points still use the one orchestrator, and no new public API or external
dependency appears. A failing or unknown whole-target action cannot create a
fallback plan.

Recovery: revert the integration commit. Plans remain read-only until M2 is
complete; no intermediate command path may mutate group members.

### M2. Wire guarded group mutation into normal mode

Add red tests against the production sweep and command path before wiring each
planned retained-target group to the batch and group attempt. Exercise acquired
and refused outer lease, active/queued writer, missing/unknown inner guard,
process under target, changed lock identity, changed member identity,
unsupported or mounted profile, remover partial failure, cancellation, and a
target whose whole operation was invalidated. Existing ports and witness
harnesses should carry faults. Do not create a second cleaner or command. After
red evidence, implement the smallest composition, then refactor only with
focused tests rerun.

Acceptance: the mixed-age fixture actually removes a cold whole target and only
the old group in the recently used target. A positive group removal is
observed. Busy and uncertain units remain intact. Invalidated whole targets
never gain descendant attempts. Guard order, batch bounds, stop scopes,
cancellation release, revalidation and filesystem isolation hold. Reclamation
stops only under existing mode predicates and measured readings.

Non-vacuity: tests must prove groups were eligible and attempted in the
positive case, and show at least one protected group was present for every
protection assertion. Add seeded fault controls for dropping the descendant
veto, treating an unknown guard as acquired, continuing after a stop-scope
refusal, and crediting estimated bytes. Each must fail its intended test.

Conformance check: compare whole-target ordering, state transition/persistence,
failure behaviour, and result projections with their prior contract. Check an
invalidated whole-target operation has no group fallback in the actual
invocation, not just a pure helper.

Recovery: revert M2 and retain M1's coherent planning-only state. A partially
removed group must be reported through the attempt contract; do not try to roll
back removed members.

### M3. Establish command and Cargo acceptance

Build and install the candidate wheel into a clean disposable environment. Use
one disposable real Cargo per-unit tree as a smoke test. Reserve the complete
two-layout and toolchain matrix for 3.2.3. Build, check and test before
pruning, remove only permitted groups using the installed command, then run
build/check/test and a subsequent no-change build. Include a protected group as
a negative control. Record Cargo version, rustc/toolchain flags, tree layout,
filesystem/mount mode, commands, assertions, teardown and candidate wheel hash.
If native mount conditions are unavailable, record the untested class
explicitly rather than treating a fixture as qualification.

Acceptance: installed command returns expected status and target counts,
preserves protected material, and Cargo's permitted rebuild/check/test sequence
succeeds. The final no-change build produces no unexpected changes. Record
intentional differences from upstream, including conservative last-use evidence
and support for per-unit layout. Do not claim successful upstream comparison
for layouts upstream does not remove.

Conformance check: package and installed-command evidence are distinct from
source tests. No publication, systemd enablement or managed-host rollout is
included.

Recovery: keep receipts in leased scratch and disposable builds under their own
worktree with expiry. Recreate from recorded commands if a witness fails. Never
recover by using a live target tree.

## Verification plan

### V1. Scope confinement and whole-target/group disjointness

Invariant: for every fixed invocation plan, if target T has a whole-target
operation, no group under T appears in that plan, even after the operation is
invalidated. Lemma: planner classification chooses whole target before group
planning, and mutation cannot mutate the plan. Verify with production planner
and command-level examples plus a Hypothesis property over disjoint candidates
and invalidation histories. Use an independent oracle built from target
ancestry and intended selection policy. A positive witness must contain both a
whole target and descendant eligible group before applying the veto. Negative
control removes the veto and must fail. Finite generated histories do not prove
OS race freedom; this obligation concerns the plan's pure fixed scope.

### V2. Guarded group safety

Invariant: a member removal occurs only for a planned group on a retained
target while the required outer lease and inner guard are held, all
revalidation passes, and the attempt stop scope allows it. Lemma: attempt
outcomes and stop scope faithfully describe remover results and partial
members. Verify deterministic injected fault histories for
missing/unknown/replaced locks, changed identity, new build, mount and partial
failure, plus real Cargo and real process witnesses. The external assumptions
are the documented `flock`, `openat`/no-follow, stat and unlink semantics on
supported Linux filesystems. Directed process interleavings establish
representative behaviour, not universal race freedom. A seeded missing-guard
mutation and a continue-after-profile-stop mutation must be rejected.

### V3. Recovery accounting

Invariant: only measured filesystem usage can declare recovery; estimated group
size never becomes a freed-byte result. Any partial attempt that can alter disk
state triggers a fresh usage observation before the next recovery decision.
Verify with fault-injected readings and a positive real filesystem removal,
asserting the unlink and fresh reading separately. Open descriptors can leave
measured usage unchanged. Inject unchanged readings and require unresolved
pressure to remain visible. Use an independent recovery predicate oracle. A
planted estimate-crediting defect must fail. This does not prove exact
attribution of concurrent filesystem space changes.

### V4. Cargo recoverability

Invariant: after permitted removal, retained targets remain buildable for
supported certified layouts. Verify the installed candidate against disposable
real-Cargo trees and exact follow-up commands in M3. A positive prune must
occur, followed by successful build/check/test and no-change build. A protected
control must remain. Cargo and kernel behaviour are external interfaces
exercised directly. Results establish only recorded versions, filesystem and
workload configurations.

### Formal methods and axioms

No Verus proof is proposed. The critical boundary includes filesystem I/O,
locks and process scheduling, so a duplicate pure model would not prove the
shipped race behaviour. Pure planning and accounting relations are suited to
generated properties, named examples and injected transition histories. There
is no added non-trivial unbounded lemma that warrants a proof mirror.
Hypothesis is search evidence, not proof. No formal or finite test is described
as universal concurrency proof.

## Suggested BDD acceptance text

The guard stack lacks `pytest-bdd`. Reuse the development dependency and lock
entries qualified on #124, or use those from main if already integrated.
Proposed file: `tests/features/combined_reclamation.feature`, linked to M1–M3
and roadmap 3.2.1.

```gherkin
Feature: Prune old Cargo groups from retained targets
  Scenario: Whole target and retained target are handled together
    Given one cold target and one recent target with old and new groups
    When the operator runs normal cleanup
    Then the cold target is removed
    And only the old group is removed from the recent target
    And the recent target remains buildable

  Scenario: A busy target remains protected
    Given a target whose build lease is held
    When the operator runs normal cleanup
    Then the target and all of its groups remain intact

  Scenario: An invalidated whole target never receives a group fallback
    Given a whole-target operation that changes after planning
    When cleanup revalidates that operation
    Then no descendant group from that target is attempted
```

## Decision log

- 28 December 2026. Reviewers required the acquired unit check, interleaved
  stop tests and independent sibling veto control. An unlink need not release
  space immediately. Test it separately from measured recovery. Limit the
  installed smoke run to one layout until 3.2.3.

- 2026-12-28. Draft follows the accepted whole-target-first, fixed-plan and
  shared-recovery design. No new policy or architecture is proposed.
- 2026-12-28. Proof approach uses production-path tests, property tests, fault
  injection and real Cargo/process witnesses. A Verus mirror would not bridge
  to filesystem or scheduling behaviour and would duplicate the Python
  implementation.

## Progress

- [x] 2026-12-28. Reconciled roadmap 3.2.1 against design §§11.5–11.9 and the
  3.1.1/3.1.2 stack evidence.
- [x] M1 fixed disjoint planning. The two-filesystem control originally
  observed execution before the second walk. After freezing, the older group
  wins the only slot. All 39 focused selection tests passed.
- [x] M2 guarded normal-mode mutation. All six command scenarios passed.
  A shared lease held during inspection excludes the group from the plan. A
  writer that wins after planning instead yields a preserved disposition.
  Refusing a fingerprint unlink left its metadata and reported only the removed
  output. The changed whole candidate retained its unit veto. Removing that
  veto, bypassing unknown guard refusal and charging estimated bytes to
  measured usage each failed the corresponding control. Dropping the batch stop
  for a profile failed three scoped tests. The other batch mutations covered
  lease identity, target stop, deadline, lost usage and release. Pressure
  dispatch remains deferred to 4.1.1.
- [x] M3 installed command and real-Cargo acceptance on 28 December 2026.
  The rebuild layer in #129 changes no runtime files.

### M3 receipt on ibara

Built a wheel from `5111372fc66433b8fc66326fb822c308cee25771` with
`uv build --wheel` and installed into a new CPython 3.14 environment. Wheel
SHA-256 was `1aac6603b104184b59c1e5ca45bbe2f04c4899428dd911f9c192381d2940e6c0`.
The harness compared installed Python sources to the archive. XFS mount 978
used relatime. A plain read moved the control's access time. The disposable
configuration set pressure entry to 99% and critical entry to 100% on this
97.61% used filesystem. Both decision events confirmed normal mode.

With Cargo 1.100.1 (`3acc79c0c`) and rustc 1.100.1 (`20ddd0171`), run
`cargo build`, `cargo check` and `cargo test` with
`--offline -j1 --message-format=json` on an isolated library and binary
workspace. Establish an ordinary fresh build before cleanup. Age the owned
directories and fingerprint evidence in `debug/build/smoke/7430c36cca1b0d88` by
five days. Leave the library units recent. Use isolated XDG directories and the
explicit fixture root on every invocation of the installed command.

The verbose dry run with `--artefacts` planned one group. That preview and
`--no-artefacts` left the file inventory and fingerprint times unchanged. The
real `--artefacts` run removed exactly seven files and their owned directories.
All 106 other files remained, including the final executable. No whole target
was counted as deleted. An ordinary build rebuilt the binary unit. Check and
test passed. Both compiler artefacts were fresh on the last build and the
binary printed 42. Cargo rewrote `debug/smoke.d` with identical contents on
both the pre-clean and post-clean fresh builds. An initial assertion against
all metadata changes caught this bookkeeping. The paired control now requires
the same paths and unchanged dep-info digest.

The final fixture reported 24,702,976 allocated bytes at the recorded pre-clean
snapshot. The exercise took 3.471 seconds, with maximum child resident size
120,856 KiB. The harness removed its verified disposable tree. This one
installed per-unit example leaves the two-layout matrix to 3.2.3 and the native
mount matrix to the host lanes.

## Surprises & discoveries

- The current 3.1.2 candidate is not yet wired into the command. Its accepted
  group attempt carries explicit stop scope and records partial removal
  outcomes. Integration must preserve those distinctions.
- The batch policy is 512 groups and five seconds, checked between attempts. A
  begun attempt is allowed to finish. Scale evidence belongs to 4.2.2.
- Start on #126 for orchestration work. Merge the remaining 3.1.2 evidence
  layers and recheck the integrated candidate before proposing this layer
  against the last of them.

## Outcomes & retrospective

Pending implementation and acceptance evidence.

### Decision still needed on a repeated slow first check

Take two eligible groups in one unit. Suppose the older group always needs six
seconds for its guarded listing. The 3.1.2 check preserves it before unlinking
and stops its profile. The five-second batch limit also withholds the suffix.
With identical evidence the next invocation repeats that result. The fixed
order in design §11.5 and the one-batch rule in §11.6 preclude a second attempt
or advancing the younger group ahead of the older one.

Keep the existing veto and measure this history in 4.2.2. If it occurs,
consider an amendment allowing the cleaner to skip a previously timed-out
manifest for one invocation. Such a hint could only preserve a group. It would
need bounded persistent state, identity and expiry rules and a preview of the
same skipped position. Rotating batches instead would alter the oldest-first
order even without a timeout. Increasing the time bound increases blocking for
every waiting writer and cannot ensure progress. None of these changes is
authorized here. The roadmap item remains open for this limit. Pressure and
reporting can use the existing stop outcome.
