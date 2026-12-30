# Carry qualified attempts into the normal sweep

Roadmap 3.2.1. Adopt the original [normal-mode plan](marathon-3-2-1.md) and
04f0d607249573b5fe8c75d9ed05d357350b16c9 without rewriting the stopped worktree
or its history. This plan supplements the original milestones. PR130 targets
PR129. Require a source-qualified recovery revision with executed real Cargo
rows. The standing owner authorization covers review and execution, excluding a
change to oldest-first order or the lease limits. Design sections 9.1 and 11
and ADR001 as amended and ADR002 govern.

## Proof sketch and scope

The frozen selection partitions the original group positions by filesystem and
reclaim unit. The unit-batched order keeps each unit contiguous. Removing a
whole candidate from the execution prefix cannot add a position to this
partition. Its unit remains vetoed even after a failed deletion. On normal
return every remaining position records an outcome. On an exception this claim
covers only the visited prefix. Each attempted removal requires one exclusive
unit lease and an acquired profile guard. Profile and target stops are keyed
independently. Every failed attempt may have mutated the filesystem, even if
its confirmed prefix is empty. Usage refresh must depend on state. Keep the
original exception and release both guards. A change to the current reclaim
unit or to required evidence must preserve the affected material.

An unchanged slow first group can exhaust the same time bound repeatedly.
Reproduce this on two consecutive sweeps using a deterministic clock, prove the
suffix stays intact and document the consequences. This is a known unmet
progress requirement. Retain both the veto and the fixed order. Measure real
incidence in 4.2.2. The original plan records alternatives. No skipping hint,
second batch or rollback change is authorized. Keep the roadmap open while this
question remains. Continue independent accounting and pressure work with the
conservative outcome.

## Milestones

- [ ] EP-N1. Review the original plan and code against PR129, including
  updated interruption semantics. Verify published head and exact parent,
  challenge this plan, then merge once. Carry the original configuration,
  invocation lock and dormant-by-default command boundary. No unrelated
  refactoring or new dependency.
- [ ] EP-N2. Reproduce a zero-confirmed post-unlink interruption through the
  composed group path. Confirm disk changes separately, usage refresh, original
  exception and release. Exercise the repeated deadline and a faster successful
  control. Recheck both layouts, mixed-age and busy units, invalidated whole
  selection, sibling veto, two filesystems, global cap, no additional
  inventory, no opt-in, preview and two-value results. Plant ignored
  failed-state, lost veto, skipped guard, extra batch and ignored stop faults
  on private copies with passing controls on each side. Keep partial pressure
  and richer reporting in PR132 and PR131.
- [ ] EP-N3. Verify installed wheel provenance, command behaviour, real Cargo
  and rebuild against this exact source with existing admitted disposable
  fixtures. Keep prior M3 evidence revision-specific. No live account, service,
  managed root or existing target tree is a fixture. Use only isolated Podman
  for account and service acceptance. Stop the affected lane on missing
  admission, uncertain custody, no capacity or incomplete teardown. Preserve
  the original checkpoint and the evidence of what ran.

The original 2200 code, 100 configuration and 300 prose churn ceilings still
apply to this PR. Recount against the actual predecessor. Start with the
existing batch and combined tests, syscall hook and usage port. No additional
production abstraction is planned. Run make fmt and make check-fmt, typecheck,
lint, test with two workers under the marathon lock, audit, markdownlint and
nixie. Check staged CodeScene findings and exact hosted CI, Act and applicable
native results. Reconcile independent review and preserve required checks
before requesting a merge. A source pass cannot establish deployment, pressure,
progress for an overlong listing or default-on readiness.

## Review 8207161467

EP-N1 remains open until a qualified PR129 source includes PR127 b9862927 and
PR126 e33dc3b6. Do not run pre-integration process witnesses against the
stopped source. Verify guards, relisting, witness lifetime, shared hooks,
branch-only changes and dependency diffs after the single merge. Require fresh
native and installed receipts. Earlier M3 covered only its old source.

Design section 11.5 requires a usage observation after an attempted group
mutation. The current usage port skips plans without a recovery watermark. For
the opt-in group path invoke the same measured refresh for COMPLETED and FAILED
even in normal mode, without changing whole-only reads or adding a normal
recovery threshold. No byte estimate is credited. An unavailable reading stops
later positions on that filesystem, withholds mode persistence and remains
visible. Compare a pressure-mode control separately in PR132. Verify the
normal-only semantics against sections 6 and 11 before execution. Check an
empty confirmed prefix after an interrupted first unlink and a failure before
mutation. Test an unreadable refresh and outer release failure while unwinding.
Preserve primary failure identity where possible and report concurrent cleanup
errors without losing the primary. Do not promise a terminal record for the
unvisited suffix when an exception escapes.

Check real inner and outer release at remover entry, after unlink and rmdir and
during inner release. Combine active, queued and post-planning writers with the
original lost-lock Cargo witness in admitted disposable fixtures. Only
cooperating writers are covered by the exclusion guarantee. Compare ordering,
state, usage timing and result unpacking with the whole-only path. Use
independent parent and unit membership expectations for an eligible descendant,
invalidated whole target, retained sibling, independent unit and second
filesystem. Check the global budget before execution and forbid refilling a
failed position. Preserve the original generated obligations.

Bring the two-sweep directed timing experiment forward into EP-N2. This does
not depend on completing 4.2.2 or change priority. The repeated six-second case
demonstrates a genuine progress limit even if representative scale measurements
find no such case. Under ADR001 and design section 11.6 an observed shortfall
needs an amendment for a policy change. Recommend a bounded one-invocation
preservation hint only after ratification. Keep the existing order, one-batch
limit and roadmap status until then.

## Review 8207252870

During EP-N2 align Figure 2 with section 11.5. Observe the getter itself for
completed and failed mutations, including an empty confirmed prefix. A refusal
before entering the remover requires no refresh. Failure to measure stops only
that filesystem and suppresses its mode write. Verify a visible warning,
another filesystem's progress and unchanged normal status without inventing
unresolved pressure. Leave the whole-only path unchanged. Normal mode has no
recovery watermark.

Exercise primary interruption at remover entry, unlink, directory removal and
inner release, alongside failing refresh and outer release. Assert identity and
visible secondary failures where the runtime permits them. The two-sweep slow
case must preserve both same-profile groups on each invocation. Contrast with a
fast control. Record this as an outstanding progress decision. No predecessor
qualification is inferred from the failed 52661840041 run.

## Directed progress result

With two eligible groups in one target and profile, the first revalidation
advanced a deterministic clock six seconds. Both attempts to sweep the
remaining positions checked only the oldest group and preserved both with
BATCH_HOLD_TIME. Each released the outer lease once. A one-second check let
both groups complete in the first sweep, leaving no second lease. This is a
controlled batch result. It establishes neither frequency nor a host timing.

Retaining oldest-first ordering unchanged preserves the current bounds but
cannot satisfy the progress requirement on this trace. Extending the lease or
immediately retrying would increase writer contention and violate the current
bounds. Recommend a separately ratified one-invocation preservation rule for
the unchanged overrun group. That would require bounded state, expiration,
fresh selection and guard checks for younger units, and evidence that stale
hints only preserve material. Do not implement it without an owner decision.

## Adopt review 8207838414 and shared callback from PR132

The actual remover can return a preservation reason after first-call refusal.
Supersede the earlier state-only proxy. Adopt the entry tracker, delayed
warning and charged measurement timing from PR132 at 44129e24 into this normal
layer. The getter is called once per entry, after profile release and before
outer lease release, even after a first-call refusal. No copied reason or
pre-entry refusal consumes an observation. Whole-only reads remain unchanged.
An unreadable observation prevents another mutation or mode write on this
filesystem. Check a second filesystem independently. Exercise these controls on
private fixtures before integration, then repeat them after adopting the
qualified prefix. Leave the real Cargo and command receipts pending.

Review 8207788043 also found three inherited Cargo workflow omissions. Include
the active build, running program and process reader modules in the native
trigger with this command integration. No job or concurrency change. The
pre-integration full suite failed two inherited unsupported-directory cases
already corrected in the incoming stack. A tracemalloc property failed once and
could not reproduce in Hypothesis or a separate run. Keep the failed receipt
and rerun all gates after the forward merge.

## Follow-up to review 8208361777

The original EP-N2 receipt distinguishes a failed measurement or outer lease
release during cancellation from a primary interruption at inner release. It
does not combine a primary remover interruption with a secondary inner release
failure. Retain the delivered primary instance and reason across that boundary
too. With no prior exception a release failure must still propagate. Do not
infer release after a second asynchronous interrupt. Preserve the original
guard's entry and exit protocol and limit any adapter to attempt unwinding. Use
the existing note convention. Add a red control after actual inner release,
including the first unlink on either side of the syscall, and check the disk
prefix, confirmed prefix, both releases and getter count.

Before advancing again, exercise generated production selection through
invalidation with an independent ancestry and unit oracle. Reconcile queued
writer and lost-lock controls with the original plan. Use private disposable
trees only. Rerun all seven gates and the installed smoke on the revised
source. Keep the previous receipts separate, and leave the progress decision
open. Forward this repair to PR131 after qualification.

## EP-N4. Protect cancellation and execute the global cap

Review 8215851068 identified the remaining receipt boundary. The stopped prefix
must still be offered exactly once. If reclamation raises, preserve that
exception object even if writing the receipt fails. With no primary failure the
receipt error must propagate, including when the caller is handling another
error. Reuse group_attempt.preserve_primary. Never infer the primary from an
ambient exception. No change to normal receipt content, the whole-target policy
or the slow-group decision is authorized.

- [ ] Combine injected receipt failure and actual removal interruption at
  each edge in the existing measurement test. Preserve exception identity,
  failure notes, disk prefix, lock release and readings. Require an isolated
  receipt failure to escape unchanged. Establish failure before repair.
- [ ] Run a preview and real normal sweep with one shared group slot across
  two synthetic filesystem identities. Use the actual per-target tree,
  registry, inventory and removal path. Check the younger displaced file, older
  winning file and its fingerprint against the preview. Record actual attempts
  so a failed attempt on a protected target cannot pass silently.
- [ ] Repeat CodeScene and ordered gates. Reconcile earlier receipts at
  34861c37 separately. Hold the installed repeat on insufficient capacity and
  leave starvation unresolved. Forward the correction to PR131 after review. Do
  not conflate the small cap with its 512-position reporting boundary.

Review 8215980362 adds an ambient-exception control in both modes and requires
the receipt call itself to be the failing operation. Establish both groups'
eligibility before imposing the cap. Use different mount roots with the actual
device number. Refuse the frozen winner after selection as a separate case,
ensuring no refill. Reuse the existing sweep and fixtures.

The original receipt boundary replaced all six interruptions with the secondary
error. The two isolated failures propagated. After the correction all 42
interruption and receipt tests passed. Both uncapped groups qualified. The
older one alone reached dispatch when capped. With its required lock withdrawn
at dispatch it was preserved and the younger one was never tried. The two local
helpers in test_fixed_selection compare actual dispatch with the preview and
check the fixture's exact contents. Existing preview helpers create those
groups without observing mutation. The new assertions stay local to this budget
test.

## Decision log for EP-N5. Reconcile size and the final warning

Review 8216579753 identified another exception boundary outside receipt
recording. It also prompted a full recount at 64f6a9c6 against f446057a. The
totals excluding ExecPlans are 2,126 additions and 189 deletions of code, 92
configuration lines including the lock and workflow, and 140 lines of
documentation. Directed interruption, lost lock and full-capacity tests took
code 115 lines beyond the 2,200 ceiling. Removing them loses distinct controls.
Expanding the ceiling is excluded. Extract the existing unit batch, guard
handling and tests in marathon-321-unit-dispatch on PR129. Review 8216742927
supports this separation with independent release and direct cap controls. It
costs one more review but moves 674 lines intact. Keep the command-side
contracts and all caller tests here. Verify common ancestry and recount against
that predecessor before publishing the repair. Do not rewrite either branch.

- [ ] Preserve the primary across unread warnings using the same explicit
  local exception as receipt handling. A callback failure alone must propagate,
  even inside an unrelated caller exception. Exercise cancellation and warning
  failure together with a populated unread collector and the existing real
  sweep. Check the exact note and original exception object.
- [ ] Assert the receipt sees the observed before and after usage, filesystem,
  unchanged whole counts and exact secondary note. Check both modes with and
  without an ambient caller exception. Require omission of the warning
  protection to fail the combined case. Check the joined code blobs, full
  gates, CodeScene and hosted checks before promotion. The earlier installed
  receipt remains historical pending a new admitted run.

### EP-N5 verification extension after review 8217782717

Keep the fixed two-mount examples. Add two generated real-tree checks beside
them. Reuse the existing synthetic identities, frozen sweep, state store, lease
registry and group builder. Each example owns its temporary root.

- [ ] With distinct use times the oldest k eligible groups form a unique set.
  Permuting offers cannot change that set, even if a newer group enters first.
  Generate one to four mounts and one to three debug or release groups per
  mount. Establish eligibility uncapped, then reverse the offers and check both
  previews, actual attempts and disk contents against independent ages. Do not
  assert a global execution order. Omit displacement in a private copy and
  require a later older winner to be missed.
- [ ] A failed reading disables only that filesystem. Lose its first, second
  or third post-entry reading. Include another unit on that mount and at least
  one later mount. Count initial and later readings, observe both lease levels
  at failure and check the prefix, untouched suffix, warning, saved modes and
  independent progress. Omit the stop in a private copy and require a later
  operation to be detected.
- [ ] Adopt the qualified PR155 revision including EP-U3. Repeat both
  properties, named regressions, interruption cases, inventory, CodeScene, diff
  counts and seven gates after the join. Keep the original branch and receipt
  if an invariant fails. Retarget only after the integrated push.

EP-N2 and EP-N4 have the directed evidence above. Progress after a slow first
group remains unresolved. The installed EP-N3 receipt at 34861c37 is
historical. EP-N3 stays open pending capacity and an installed repeat. EP-N4
also awaits the joined gates and onward integration into PR131. Neither these
synthetic identities nor generated timings certify native mounts. Leave 3.2.1
unchecked.

### EP-N5 integration evidence

Against PR155 e58161ed065b65a01b15556ef9513bbcd7ae0850 the dispatcher, attempt
and both batch test files match exactly. The joined diff now has 1,518
additions and 186 deletions of code (1,704 total), 92 configuration and 141
documentation lines outside plans. Count the 92 generated functions from the
table. Preserve both the predecessor's busy-profile property and the caller's
whole-veto property.

All six warning combinations reproduced a replaced interruption before repair.
All 44 reporting and interruption cases then passed, including the eight
no-primary combinations, the exact secondary notes and the interrupted 10 to 9
usage transition. Reuse the existing preservation context at the last callback.
The warning still propagates when there is no local error.

### EP-N5 target-stop join

The counts and equality at e58161ed describe the first rehearsal only. Adopt
PR155 at 2b8d18a18350125e3d399bece870fb95c4fd404a. Keep the repair for a
changed target behind an existing profile stop. The dispatcher, lease protocol
and direct controls match the new predecessor. The joined diff outside plans
has 1,878 code lines, 94 configuration lines and 166 prose lines. The inventory
now lists 94 generated properties. All 97 focused cases passed after
integration, including the generated sweeps, interruption, behavioural cases
and inventory comparison.

Refusing all later offers once the cap was reached failed the reversed-order
check. Continuing after a failed usage sample failed the prefix check. Each
passed before and after the isolated change. Preserve the observation in the
record callback. It runs after the inner guard releases but before the outer
lease releases or another attempt starts. Moving it to the end of dispatch
would permit a second mutation before knowing whether usage was measurable.

The first joined lint pass detected a duplicate lease assertion. Share that
check only between the two refresh tests. Separate fixture creation from
permutation and use explicit unit positions for the expected prefix. These
local test helpers replace nested logic flagged by CodeScene. The updated code
count is 1,895 lines. The duplication gate passed. CodeScene retains the sweep
and interruption module mean complexity warnings. The earlier 97-case receipt
predates the test refactor.

### EP-N6. Permute the same candidate records

At cbe729a4 the post-refactor focused run passed 97 tests. The seven local
gates passed with 3,472 tests, 748 skips and six snapshots. Hosted CI
52736717529 and Cargo witnesses 52736717523 passed their applicable jobs. The
integrated dispatcher at 2b8d18a1 remains the runtime source. Recheck the later
PR155 changes once its recording tests settle.

Review 8218861051 distinguishes remapping a fixture to another mount from
permuting identical offers. Keep the generated sweep, disk and no-refill checks
unchanged. Use the existing budget property fixture. A unique age fixes each
winner independently of ordering. With ample bytes the count cap alone
truncates that order. All permutations must preserve those identities and
charge each omission to the original target.

- [ ] Feed the same three target inventories in all six permutations for
  every count cap including zero and an extra slot. Generate distinct ages.
  Derive winners by numeric age without using the production ordering helper.
  Check per-target loss counts and retained records. Keep changes within 45
  test lines plus one inventory row.
- [ ] Make acceptance depend on the first offer in a private copy. Require
  the permutation control to fail between passes. Repeat selection, refresh,
  interruption and inventory checks, CodeScene and seven gates. Keep the
  existing installed receipt historical. Do not change the lease duration,
  oldest-first policy, telemetry or synchronous refresh. Revert the control if
  it cannot distinguish the same records in different orders.

The six-permutation control passed and failed on first-offer admission.
Restoration passed. The focused suite passed 75 cases before the forward join
and 114 with the dispatcher cases at 86f37bcb. Both dispatcher files match that
predecessor. The integration keeps 95 generated properties. The installed
witness remains blocked by the host capacity floor.

The earlier join was a rehearsal. Its pending test invocation was stopped
before execution when the inventory row lacked an explicit coverage limit. Do
not count that gate. Restore the same permutation test, supply the missing
limit and integrate PR155 at f44fa3e3. Only the predecessor's test, plan, guide
and inventory changed relative to the rehearsal. All 127 focused cases passed
with 96 generated properties. The dispatcher and its two test modules match
PR155. Repeat the ordered gates on this join.

### EP-N7. Expose the measurement boundary in the normal caller

The Unit Architecture reviews of PR130 and PR132 identify a hidden failure
path. Publishing a disposition currently also samples usage. The earlier
decision to keep that work in the recorder protects ordering, but the recorder
need not own it. Retain its timing by wrapping the individual attempt,
including its exceptional exit, inside the held batch. Moving the sample
outside the batch would permit an additional mutation.

The invariant is one sample for each actual call of the remover, including a
refusal or interruption before the first unlink. A lookup that fails before
invocation consumes no sample. A copied disposition never calls the remover.
The profile guard must have closed when sampling begins. The unit lease must
remain held. A failed reading stops later attempts on that filesystem,
including the next unit. It cannot consume another filesystem's budget. Never
let a secondary failure replace a cancellation. Retain the ordered exception
notes and the warning flush after outer release.

- [ ] EP-N7a. Reuse AttemptPorts and the existing batch options. Provide an
  explicit per-attempt operation with the ordinary attempt as default. Pass the
  normal caller's measured operation and its named stop query to the batch.
  Keep record delivery append-only. Track entry per attempt at the actual call.
  Return the existing usage result from the refresh step and make the
  unavailable transition explicit. Preserve whole-only cost and refusal order.
  Limit the change to the normal caller, usage and dispatch boundaries and
  their focused tests.
- [ ] EP-N7b. Supply only the usage getter, lease guard, check factory,
  clock and warning port from the sweep. Return filesystem results, preview and
  group records from target processing. Keep the whole path sequential. Pass
  the executor explicitly on the mutation path. Avoid optional state on the
  sweep. Use an internal construction seam for tests, retaining actual attempt
  and guard code. Do not add command options or a public bypass. Document scope
  and reuse in the developer guide.
- [ ] Check actual removal entry, no sample on refusal, exact guard order,
  failed read across units, independent filesystems, warning failures and
  cancellation. Repeat the lost-reading and first-offer controls. Omit the
  sample on exceptional exit and require the interruption suite to detect it
  between passes. Run the selection, refresh, batching, inventory and telemetry
  suites and all seven gates. Inspect CodeScene against PR155. Recount the
  2,200-line allowance after each step. Split if needed and retain the earlier
  qualified caller on failure. Carry the exact semantics through PR131 and
  PR132, including the distinction between pre-existing recovery and recovery
  during dispatch. No new eviction policy follows.
