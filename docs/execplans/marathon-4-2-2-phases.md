# Attribute fresh process checks by phase (4.2.2 M1c)

## Purpose and conformance basis

Qualify the observer needed to distinguish ordinary inventory from required
live deletion checks. A process that appears after planning must protect its
target at the next guarded group attempt. A test must fail if it substitutes
the opening process snapshot for that fresh check. The result is a bounded
source-level witness, not native Cargo or concurrent-host qualification.

This implements the phase attribution and stale-process negative control in
roadmap 4.2.2 and the M1 section of
[the qualification programme](../design/concurrent-cargo-qualification-programme.md).
Preserve ADR 001 A1–A3, ADR 002 and design §§11–12. No separate terms of
reference exists. The immediate predecessor is #139, branch
`marathon-4-2-2-effects`, initially `866d19f6`. Carry its stable documentation
checkpoint before the implementation milestone. Original histories stay intact.
The contained-writer producer and native admission route are independent work.

## Progress

- [x] Reconcile the existing inventory, process, attempt and effect observers.
- [x] Commit and publish this planning checkpoint; obtain a design challenge.
- [x] M1c. Implement scoped observation and meaningful failure controls.
- [x] Run ordered gates; publish the implementation milestone after final
      checks.
- [ ] Reconcile exact candidate assessments, required checks and formal review.

## Context and architectural fit

In the ordinary whole-only path `Planner.snapshot` obtains activity. In the
combined path `PreviewPlanner.snapshot` deliberately walks no targets; its later
`_examine` performs ordinary inventory. Wrap both inventory import sites
before callables are captured. The `GroupExecution` dispatcher constructs
`AttemptPorts` and calls `run_batch`. The batch invokes `attempt_group`. Under
a real profile guard, `_checked` consults `checks.detector_factory()` before
relisting and removal. The default factory takes a new
`ProcActiveBuildDetector.snapshot` for each check. An explicitly injected
detector is intentionally fixed; do not change that public testing contract or
mistake it for the default production path.

A process snapshot lists its process root directly, then reads entries through
`ProcReader`. Counting reader calls alone misses process-table enumeration. The
existing `Tally` distinguishes planning and deletion globally. The
`listing_probe` separately observes the two inventory import sites and actual
planning listings. Reuse those observers and `sweep_events.place`; do not
replace their historical definitions or call them generally phase-isolated.

Use the existing `matrix_attempts.adapt` for constructed ports,
`relisting_support` for both Cargo grammars, `proc_support` for a disposable
process table and the existing real remover, lease registry and profile guard.
Add a test-local observation helper only for scoped phase attribution. Its
reuse policy is qualification tests, never production decisions or telemetry.
Document that boundary in the developers' guide. Avoid duplicating the existing
physical survivor and completed-effect oracles.

CodeGraph MCP was used against #139 for this reconciliation. Its Python
common-method caller matching is heuristic, and custom-database source
extraction returned no source. Exact named source was read to verify the
factory and batch boundaries. The `codegraph-mcp` skill is unavailable; local
CodeGraph MCP and explicit source inspection are the fallback. User
instructions suspend agent launches and Daybreak/security connectors. A
separate hosted plan challenge is required; no independent agent review is
claimed.

## Proof sketch and invariants

One ordinary inventory is distinct from any guarded revalidation. Attribute
calls by their enclosing phase and full target identity; group attribution also
includes profile, layout and hash. Equal hashes in different targets or
grammars must remain separate. An observer must delegate once, retain return
objects and exception identity, and restore every temporary adapter on exit. It
must never traverse a target merely to count a production traversal.

A fresh process-table scan observes the owned synthetic process that appears
between two attempts. Its target must remain physically unchanged and receive
an active-build preservation record. An equally old independent group must
actually be removed first. A cached-opening-snapshot mutation must violate
those assertions. This is correspondence to the shipped attempt and detector
code on one directed schedule. Synthetic process files are not actual Cargo or
OS process-lifetime evidence. No universal filesystem-race proof is claimed.

Observed call totals must distinguish factory invocation, actual process-root
listing and per-entry reads. Zero reads of an empty process table is valid;
zero enumeration when claiming a fresh default snapshot is not. Keep an
unattributed bucket and fail the qualification on relevant unplaced events.
Bound observation state and reject overflow rather than silently truncate it.

## Implementation milestone and acceptance

First write failing tests for lost phase/target attribution, leaked adapters
and stale snapshots. Use disposable fixture trees with both layouts, the same
hash in two targets and an independent removal positive control. Restore the
production path and require all controls to pass. Use scoped monkeypatches;
audit hooks, where required, run only in short-lived child processes because
Python cannot remove them. Preserve original exceptions during interruption.

Wrap the existing ordinary inventory entrypoints and the actual batch attempt
boundary. Observe the detector factory through an owned `ProcReader`, recording
real process-root enumeration independently of entry-read counts. Do not infer
work from a factory counter. Keep whole-target checks separate if exercised;
otherwise explicitly report that phase unqualified. Do not expand this slice
into a general profiler or optimize fresh checks away.

Direct a process-table change after the first completed group. Assert exact
full-key outcomes, physical deletion of the positive control, protected member
identity/content and independent reacquisition of released guards. Exercise
cancellation to verify scoped restoration and original exception identity.
Plant cached snapshot reuse through the actual factory path, and demonstrate
that the normal acceptance assertion fails. A manually incremented counter or
an isolated assertion unrelated to the remover is not a negative control.

Use pytest and existing Hypothesis strategies only where they improve an
invariant over order or identity; do not duplicate the broad generated suites.
Record source/runtime pins, focused commands, failed controls, successful
controls, counts and limits in a bounded receipt. Native process races,
Buildlimits host admission, throughput and installed-wheel runs remain open in
the programme, without transferring older receipts to this candidate.

From the worktree run focused tests, then `make fmt`, `make check-fmt`,
`make typecheck`, `make lint`, `make test PYTEST_XDIST_WORKERS=2`, `make audit`,
`make markdownlint` and `make nixie`, in that order. Check staged CodeScene and
`git diff --check`. A missing gate is blocked. Keep each code file below 400
lines. Commit planning before implementation, push every checkpoint, and use
the checkpoint CI marker only until the complete milestone passes all gates.

## Resources, recovery and handoff

Use the leased `evidence/observer-phases-dec28` sidecar for comparison
captures, logs and review receipts. Renew its expiry while active. Normal build
output stays in this worktree. Use two Python test workers, no native Cargo,
manager units, host pool/device changes or production target trees in this
slice. Keep fixtures small; source-level process entries use ordinary temporary
files. Close owned descriptors and restore wrappers even when checks fail.
Preserve ambiguous evidence for inspection; expiry never authorizes another
owner's cleanup. Record exact base/head, plan blob, tests, PR, review state and
next eligible work in the marathon ledger after each checkpoint. Do not mark
roadmap 4.2.2 complete on this observer slice.

## Revision 2: reconcile the plan challenge

Response `8154285838` requires seven concrete observation boundaries before
implementation. Retain each as acceptance rather than inferring it from a
factory counter. Use a short-lived child with three named owned roots: target
fixtures, synthetic process files and private state/registry. Bound it to 30
seconds, 20,000 retained events and 4,096 characters per placed path. Overflow
fails; timeout is inconclusive and blocks qualification. Reject relevant
unplaced target/process events. Reuse `sweep_events.place` for descriptor paths.

Patch `ProcActiveBuildDetector.snapshot` before creating the run or opening
inspection, forwarding to its original method with explicit owned `proc_root`
and `ProcReader`. Set `active_build_detector=None`, `detector_factory=None` and
`activity_getter=None`; the unmodified factory selector must choose this
snapshot method. Test the selector separately for its documented fixed and
explicit-factory precedence. The adapter changes the data source, not the
selector. Independently audit process-root listings in the child and count
per-entry reads through the supplied reader. A listing is intent; count
successful detector returns separately and retain uncertainty explicitly.

Patch the imported `group_batch.attempt_group` call site to establish each full
group context. Include target/profile/layout/hash collisions in observer
identity controls, even where the mutation witness uses two equal hashes in one
grammar. Do not invent group checks for stopped suffixes. Whole checks not
exercised by this slice are explicitly unqualified. Keep their bucket separate.
Observe relevant ordinary inventory and group work, without adding another
planning traversal.

Run equivalent fresh fixtures with observation enabled and with a no-op
observer. Compare an independent target-listing series and physical outcomes;
this detects observer-induced extra work. Separately drop an observation and
require the attribution assertion to fail. Retain the predecessor's no-op
remover witness and the existing extra-inventory control as separate evidence.

For freshness, keep usage at a constant normal-mode value that cannot stop
normal reclamation at a pressure recovery boundary. Require the first group
completed and its physical names absent before creating the process files. The
second group must be eligible in an otherwise equivalent no-process run. Then
require a fresh enumeration plus entry reads, an active-build outcome and
unchanged members. Reusing the opening snapshot on a fresh fixture must fail
the same physical-protection assertion. Test observer and attempt cancellation
separately, preserving exception objects, restoring adapters and independently
reacquiring the owned profile guards and outer leases. No independent native or
OS-process witness is inferred from this schedule.

## Implementation observations

The probe must run inside a bounded pytest child because the reused physical
helpers import behavioural scenarios that require pytest's configuration
context. Its parent still imposes a 30-second timeout and requires exactly one
JSON receipt. All permanent hooks terminate with that child. Seventeen focused
tests pass, including two actual cached-result failures, two dropped-record
failures, equal listing series on fresh quiet fixtures, both eligible controls,
four cancellation cases, default factory precedence, sixteen key variants and
budget/unplaced refusal. These are source-level schedules only.

A narrow duplication exception names the two fixture files whose three-line age
stamping matches. Their target construction ports differ; sharing a partial CLI
laboratory or adding another port only to avoid those lines would obscure the
fixtures. The CLI's function-key attempt was refused; its file-key attempt
reported success without a tracked configuration change. The explicit narrow
entry was then added to the existing configuration and the actual gate passed.
No thresholds, other exceptions or production files changed.

The predecessor's completeness and proof assessments found observer robustness
gaps after this branch was cut. Its repair remains an explicit prerequisite
before this slice's final integration and readiness. Keep this candidate's own
focused results distinct from that repair and repeat full gates after the
stable predecessor is carried.

The first full xdist run exposed inherited `PYTEST_ADDOPTS`: the nested pytest
selected the parent's disposable temporary root and invalidated that run's
fixtures. None of that run's partial passes qualifies this slice. A named
regression uses a separately owned sentinel directory; it fails before the
repair. The child now filters inherited pytest controls and explicitly selects
a fresh private sibling base, refusing an existing name. All 18 focused cases
pass, including unchanged sentinel identity and bytes. Repeat the full gates on
this corrected isolation boundary before committing the source checkpoint.

All eight ordered local gates pass for the corrected source: 3,883 tests, 810
explicit optional/native skips and eleven snapshots. The
[receipt](../design/process-phase-observer-2026-12-28.json) retains fourteen
bounded source rows, source digests and the child-isolation failure control.
Publish this validated source checkpoint with its marker. The final milestone
still requires carrying the predecessor repair, repeating integration gates and
obtaining exact-candidate assessments; the PR remains draft.

Carry predecessor `c87db38e` after its repaired source gates pass. Preserve
both index entries, both developer-guide additions and all three narrow
duplication exceptions. Reuse its full typed `key_of` identity in the phase
observer rather than inventing another tuple boundary. Repeat the bounded rows
and full source gates on this exact joined candidate. Its runtime remains the
combined source from this stack, distinct from the independently repaired
custody producer.

The joined source passed all eight gates with 3,901 tests, 810 explicit skips
and eleven snapshots. Subsequent inspection found that the independent audit
series had aggregate counts but lacked the plan's phase placement. Add bounded
independent audit counters keyed by phase and full group identity, covering
opening process enumeration, each group process enumeration, inventory target
listings and group target listings. A dropped phase-audit control must fail the
attribution assertion even while aggregate listings and physical protection
remain correct. All 20 focused cases and lint pass after this strengthening;
these are preliminary results until the stable predecessor repair is carried
and the final source gates run. No production predicate changes.

The stable predecessor repair is now `1d079f0d`, including its independent
profile-release checks. Preserve the resolved candidate as a leased patch and
Git tree before replacing the pending merge with that exact parent. Apply its
five-file delta to the preserved candidate without rewriting published history.
Sixteen bounded replay rows retain the new dropped phase-audit control. Repeat
focused and all ordered gates on this final parent join.

The final parent join passed all eight ordered local gates: 3,903 tests, 810
explicit optional/native skips and eleven snapshots. All sixteen replay rows,
twenty focused cases and four source digests are retained in the receipt. Only
this progress and gate receipt update follow the source run; repeat formatting,
Markdown/spelling and Nixie, and verify the source digests before publishing
the M1c milestone. Exact-candidate completeness, proof and hosted checks remain
outstanding. The whole 4.2.2 programme remains open.

## Revision 3: strengthen independent controls and bounded histories

Completeness response `8156924045` and pre-merge summary `8154210313` identify
missing M1c evidence. Quiet mode currently shares observation wrappers with the
measured mode. Give its synthetic process source a separate direct snapshot
adapter, bypassing inventory, attempt and entry-observation wrappers while
retaining the independent audit hook. Plant one observer-only extra walk; the
independent listing comparison must reject it. Preserve fresh detector
selection and the no-process physical positive control.

Report actual outcomes and phase counts keyed by the complete normalized
target/profile/layout/hash identity, and assert exact correspondence to the two
expected fixture groups. Report factory calls separately from underlying scans,
process-root listings and entry reads. Stamp both groups equally old and assert
their planned last-use evidence matches. The no-process control must check
every known output and metadata name absent for both groups.

Record guard-release checks only after actual independent probes return, in
finally paths; do not emit an unconditional success literal. Give each dropped
observation control its specific attribution failure message. Expand the two
short module docstrings to explain child execution, callers and evidence limits.

The existing inherited-temp negative control removed both the environment
filter and explicit private basetemp and failed against that original defect.
Do not pass dangerous inherited options through merely to satisfy a suggested
repair. Instead report the child's actual effective basetemp and inherited
pytest controls. Require the selected private base and absence of those
controls; independently deleting either isolation measure must fail the named
regression. Retain unchanged parent-sentinel identity and bytes.

Add generated nested phase histories, including raised bodies, with an
independent expected placement/restoration history. Generate event counts and
path lengths across their explicit bounds, requiring refusal before publishing
partial attributed counts. Keep the complete sixteen-key table, direct real
removal controls and bounded child ownership. Document the generated domains in
the central verification inventory. These are test-helper invariants, not
native process or filesystem-race proofs.

Commit this planning checkpoint before implementation. Obtain any remaining
substantive proof response, reconcile valid findings, carry #139's stable
repair once, repeat focused rows and all ordered gates, then publish and renew
both exact-candidate assessments. No production behaviour or observer
measurement from another candidate is transferred.

The repair's 29 focused cases pass. Parallel expected counts now use one
explicit field table while retaining independent physical messages and full-key
checks. The duplication gate also matches only the two-line empty-input return
between the recursive test history and production diagnostic writer. The
function-key exception did not match the scanner's block attribution; the
considered two-file exception records this exact idiom and avoids coupling test
recursion to production output. No threshold is changed. The central inventory
adds three bounded bookkeeping properties, distinct from real child evidence.

Both substantive responses are now reconciled: `8156924045` completeness and
`8157004983` proof. Independent quiet input, explicit full keys/factory counts,
known first/last member absence, equal ages and specific cached failure causes
are implemented. Release checks execute in finally and record each verified
target. The nested-temp test asserts the child's effective base and absent
inherited options without passing dangerous options through. Its fallback root
is separately owned so a removed private-base control cannot clean a shared
pytest root. Both short module docstrings now explain their callers.

All six directed mutations fail: removed environment filtering, removed private
basetemp, a wrapper-only extra walk, missing phase restoration, missing event
bound and missing path bound. Their exact messages and log digests are
retained; all source bytes are restored. The three generated properties
exercise bounded bookkeeping and do not replace the actual child audit/removal
controls.

Carry the stable predecessor `0a8e3a95` once. Preserve the staged repair tree
and patch before the no-commit merge, apply its exact delta, retain both guide
sections and union the property rows to 117. The joined focused lane passes 29
observer cases and the inventory check. Eighteen normalized replay rows pass in
both layouts, including independent extra-walk rejection and known second-group
absence. The private reader factory and keyed expected-count helper address
code-health findings without changing measured operations. Repeat the complete
ordered gates on this exact joined source before the R1 milestone. Runtime
remains `c3e80c3d`; the independently repaired combined producer has its own
distinct qualification boundary.

The repaired source at parent `0a8e3a95` passes all eight ordered gates: 3,918
tests, 810 explicit optional/native skips and eleven snapshots. The 30-case
focused log contains 29 observer cases plus the inventory check; 18 replay rows
and six planted defects retain their separate boundaries. Five recorded source
digests match the gated tree. Only progress and receipt metadata change
afterwards; repeat documentation gates before publication.

Publish this validated R1 source as a checkpoint. New M1b assessment findings
still require additional upstream control robustness, without an observed
runtime or phase-observer defect. Hold final parent integration and readiness
until that repair settles; do not repeatedly move this branch while it is
active. The final integration milestone must repeat applicable gates and
exact-candidate assessments. The wider roadmap remains open.

The final parent carry adopts `c5e600d4` after its current completeness
`8159125081` and proof `8159169810` assessments found no substantive defect.
Reconciliation `8159213155` explicitly resolves the three saved testing
findings on that candidate. The parent's older summary badge still needs
refreshing before merge; no override is used. The parent is ready for its
separate formal review. This one forward merge preserves all R5 source controls
and the phase repair, without changing runtime or the 117-property inventory.
Repeat the combined focused lane and all ordered gates before the integration
milestone. Keep the larger concurrency programme open and renew this branch's
assessments after publication on its actual parent/head.

The final parent join passes 76 combined focused cases (29 phase,46 parent
effect and one inventory check) and all eight ordered gates: 3,926 tests,810
explicit optional/native skips and eleven snapshots. Five phase source digests
match the gated tree. The prior 18 replay rows and six directed mutants retain
their recorded scope; parent R5 changes no phase implementation or runtime.
Update only progress and receipt metadata after that run, repeat documentation
gates, publish this final integration milestone and obtain fresh exact-head
completeness and proof assessments. The broader roadmap task remains open.

## Revision 4: reject incomplete quiet-comparison evidence

Completeness `8160070035` and proof `8160118461` accept the earlier repairs but
identify one remaining acceptance gap. The hook records unplaced events outside
the listing counts. The separate quiet comparator must therefore reject an
unplaced event in either report before comparing its series. The historical
replay rows contain no such event; preserve that boundary instead of
invalidating or overstating their observations.

Add one matching-count control per comparison side, first failing against the
current comparator and then passing with the refusal. Keep the actual quiet and
measured positive fixtures, physical controls and all existing guards. Plant
removal of the new refusals and require both controls to fail. Restore exact
source, repeat focused and ordered gates, bind the receipt to the gated source
and renew current assessments after publication. This is test-only
qualification repair; no production predicate, process policy or runtime moves.
Commit this addressed planning checkpoint before implementing the repair.

The first ordered repair run reached the strict duplication gate, which found
the same completeness assertion in full attribution and the new comparator.
Reuse one private `_placed` guard for those three report checks. Its scope is
this observer's audit completeness invariant, not a new general validation
port. Keep side-specific refusal messages and both negative controls. Repeat
the complete gates after this small evidence-validation factoring.

Both new controls first fail against the incomplete comparator. The repaired
comparator and shared completeness guard pass all eight ordered gates: 3,928
tests, 810 explicit optional/native skips and eleven snapshots. The strict
duplication gate also recognized repeated calls to the extracted guard; group
the two parallel comparison checks in one explicit loop, without an exception
or threshold change. All seven planted defects then fail their named controls
against the exact gated source, which is restored byte for byte afterwards. The
restored focused lane passes 31 observer cases and the inventory check. Five
source digests match the gated tree. Only progress and receipt data change
afterwards; repeat documentation gates and publish the repair milestone. The
eighteen earlier replay rows remain historical and contain no unplaced events.
Renew the affected exact-head assessments after hosted checks pass.

## EP-P5. Bind the prediction to surviving targets

Review 8214133837 on #145 identified a timing gap in the 4.2.2 comparator. The
parent previously sampled identity only after the child exited. A changed
identity can make an additional listing look necessary. Retain the independent
per-root prediction and bracket the ordinary observed and quiet runs with
samples of the same two owned directories. Hold each directory open between
samples so inode reuse cannot turn a replacement into a match. Compare live
names with the held objects and compare generation-bearing identity, including
stable unavailability. Any missing name, replacement or changed availability
invalidates the observation. Capture the pre-run prediction in the receipt and
require the independent parent lookup to agree. Leave the quiet sweep
unwrapped. These endpoints cannot exclude transient changes within the run.

- [x] EP-P5. Reuse the phase observer for this test-only check. Keep all
  directory handles outside production and release them on failure. Require
  replacement and availability drift to fail even with matching counts. Replay
  the offsetting and common additional walk controls and both layouts with and
  without generation support. Run the seven ordered gates, assess the resulting
  hosted revision and keep #145 separate until the join. Discard a failed
  observation and repeat on fresh owned fixtures.

### EP-P5 receipt

The [eight endpoint rows](../design/process-phase-endpoints-2026-12-30.json)
answer review 8214631350 for f167c208. Each sample starts with the named device
and inode. A generation-bearing result appends the identity device, inode,
generation and handle type. The mounted ext4 filesystem reports the family name
ext2/ext3 through stat. Both mounts use relatime. The observed and quiet
children agreed within each layout on each filesystem. Their temporary trees
were removed. These counts describe the private fixture only.

To repeat, run the two layout cases of
`tests/test_phase_observer.py::test_observation_adds_no_target_listing` with a
fresh private pytest base on each filesystem. Retain the samples and target
listing counts from the child reports after the physical, attribution and
independent budget assertions. Adding a walk of the first target before the
sweep in both children failed both layouts between passing controls. All seven
local gates passed. The hosted CI and Act jobs passed on the recorded source
revision. Later documentation cannot change that subject.
