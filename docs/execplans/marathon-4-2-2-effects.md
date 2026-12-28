# Observe confirmed reclamation effects (4.2.2 M1b)

## Purpose and scope

Extend the host-free observation milestone of roadmap 4.2.2 after
[the preceding observer plan](marathon-4-2-2.md) and #138 at `8d773db6`. The
historical baseline's first-removal time is an audit event before a system
call. A failed unlink can emit that event without reclaiming anything. Preserve
that series, but distinguish the first confirmed file unlink, delivered
completed group and completed whole-target operation. Do not infer measured
freed bytes from any of these observations.

This branch adds test-only observation and its negative controls. It changes no
production predicate, lease, guard, deletion order, pressure state or
telemetry. Installed and managed-host concurrency remain later milestones. The
selected predecessor contains the held-handle remover and the root/custody
join. Its installed qualification is continuing separately.

## Progress and dependencies

- [x] Reconcile the existing Tally, matrix observers and held-handle remover.
- [x] Commit planning checkpoint `a92e1441` after documentation gates.
- [x] M1b. Implement and qualify confirmed-effect observation.
- [x] Raise dependent draft #139 at `063acf18`.
- [x] R1. Complete reviewer-driven observer repair and its ordered gates.
- [ ] Reconcile the integrated head's checks, assessments and formal review.

On 28 December, carry the predecessor's counter repair after its two bounded
assessments cleared. The ordinary wrapper now sees the planted repeated walk;
its shared assertion rejects a stuck counter for both layout fixtures. Keep the
completed-effect observer unchanged and repeat the full integrated gates. This
carry changes no cleanup runtime and does not complete roadmap 4.2.2.

The earlier independent M2 observer review required these distinctions and
warned against counting a terminal record or audit intent as actual work.
Follow that recommendation without transferring prototype timings to this
candidate. New agent launches remain suspended under the user's instruction to
avoid the unsupported Daybreak warning. Keep any additional independent review
outstanding; do not claim one occurred.

## Proof sketch and acceptance

An audit event precedes the operation and is only intent. Confirmation requires
a successful return from the actual member-removal boundary and absence of its
name through the same held parent descriptor. Observe with no link following;
unknown evidence never supplies confirmation. The product's original handles,
checks and exceptions remain authoritative. Keep uncertain observations out of
positive timings and fail the qualification row afterwards.

Identify a group by its complete target, profile, layout and hash. Never join
identical hashes from different targets or grammars. A completed group requires
its delivered disposition and the matching independently confirmed member
sequence; a failed or preserved group cannot satisfy it. The ordinary fixture
must also assert its physical remaining tree. Whole completion needs the real
deleter's success and the expected target-name absence. Holdings and measured
usage remain separate observations. Confirmation is local evidence at the
observation boundary, not universal filesystem race freedom.

Acceptance covers both layouts, a successful control, failure before the first
unlink, failure after partial work, cancellation, and a no-op remover. A no-op
cannot acquire a positive confirmation by returning normally. Keep the original
exception identity, completed-prefix semantics and lock release checks. Show
that terminal-only and audit-only controls fail their own assertions. Use
controlled clocks for ordering; real performance measurements belong to M2.
Bound retained observer data by the row's predeclared physical-entry budget.

## Implementation and reuse

Reuse tests/sweep_events.py for the historical audit series and placement of
file-descriptor-relative events. Reuse the actual group_removal boundary,
attempt_support, relisting_support and the independent filesystem complement
assertions. Inventory instrumentation remains in the existing listing probe.
The repository has no helper that times successful member removal separately
from audit intent. Any new helper is private to tests, wraps existing ports and
must be documented in the developer guide and repository layout. Do not add a
parallel cleaner, runtime abstraction or proof-only copy of the remover.

Keep every test tree private and disposable. The ordinary suite stays
host-free, with no Cargo, user-manager commands or live agent target trees. Run
one focused lane first, then all required gates in order with two pytest
workers. Record negative controls, skipped native lanes and failures truthfully.

## Commands and recovery

Use an owned session basetemp and leased scratch logs. Run focused pytest
cases, then make check-fmt, make typecheck, make lint, make test, make audit,
make markdownlint and make nixie, with formatting applied before those gates.
Check CodeScene on the staged diff. Keep code files below 400 lines. Push each
checkpoint with the required CI marker; only the completed M1b milestone omits
it. The PR targets #138 until it merges and includes this plan and its exact
source-bound evidence.

Restore test-only wrappers with their owning context on every exit. Close only
owned handles. Preserve a failed fixture or uncertainty rather than claiming
teardown. Release and independently reacquire fixture guards and leases before
retirement. Never clean another worktree or an unrelated scratch area.

## Implementation observations

The focused observer suite passed 12 cases, including a generated failure
position for each layout. It uses the actual member-removal boundary, checks
the expected inode before the call and absence through the held parent after
normal return, and compares delivered completion with the independently
confirmed sequence. False normal returns, terminal-only records, prior absence
and replacement fail their own consistency controls. No-op removal preserves
the original physical tree. Every actual attempt runs under an acquired outer
lease, then independently reacquires both profile guards and the tree lease.

The first fault fixture counted registry publication unlinks before the group.
Move its fault adapter inside the acquired lease and restoring local patch
context. The next run correctly showed that a failure before any member is
removed yields a preserved disposition, while a partial removal yields a failed
one. Assert these existing semantics rather than changing production.
Cancellation keeps the original exception and the confirmed physical prefix.
The property inventory now records its bounded generated domain explicitly.

The functional checkpoint `a6e64566` passed all eight gates with 3,863 tests
and eleven snapshots. The final independent complement check also requires all
surviving entries to retain their original type, inode and bytes. Two planted
controls changed a surviving profile lock's bytes or replaced its inode after
an otherwise completed removal. Both were red against the prior name-only
oracle. The strengthened complement check passes all 14 focused cases and
rejects both changes. It adds no production mutation or timing claim. Carry #138
`0e2653d6` and repeat the final gates before completing M1b. The complete
later work remains in
[the concurrency programme](../design/concurrent-cargo-qualification-programme.md).

The integrated source gates passed 3,865 tests and eleven snapshots. A
duplicate blank line stopped the Markdown gate; the documentation-only repair
passed formatting, Markdown/spelling and Nixie. Repeat the complete ordered
gate run on this final recorded plan before the milestone push.

## Revision 2: repair observer qualification findings

Completeness response `8154369600` identifies four genuine gaps before this
slice can qualify. Completion must require the original group's full expected
member count, not any matching non-empty prefix; every delivered terminal
record must be accounted once, including failed/preserved records, and a second
delivery must invalidate the receipt. Keep expected counts captured at
observation entry, independently checked against the handwritten fixture order
and physical complement. Test a failed prefix followed by forged completion, an
otherwise complete duplicate, and each full identity component against a
genuine confirmed prefix.

Bind each fixture's explicit observation budget to its declared physical entry
count. Test group-budget refusal before an attempt and member-budget exhaustion
after actual removals: uncertain observations block publication but never
change the production result. Add a child-only audit test using the historical
Tally. A real failing unlink must emit audit intent while supplying no
confirmed removal; an injected Python failure before os.unlink is insufficient.
Use an owned directory with os.unlink for that kernel refusal, and retain a
separate actual file-unlink positive control. Hold the real outer lease for the
whole-target deletion control and independently reacquire it afterwards.

Implement these repairs under the existing test-only architecture, preserving
production runtime and original cancellation identity. Run the defective
prefix/duplicate/identity controls first, then the repaired focused suite and
all eight ordered gates before the milestone push. Renew exact-head
completeness and proof assessments afterwards. This repair does not complete
the wider programme or transfer old installed/native evidence.

Proof response `8154491515` additionally requires cancellation after a removal
has acted and unavailable confirmation metadata. The observer now retains
uncertainty on those boundaries without replacing the original exception. For
these qualification rows a complete expected entry count is required; a
legitimate production completion that retains a non-empty owned directory may
therefore have an inconclusive observation. This conservative publication rule
does not change production completion semantics or directory removal.

The repaired focused suite passes 32 cases. The original observer fails eight
expanded regression controls and passes seven others; the current observer was
restored exactly afterwards. The later terminal-storage budget control is
additional. The [receipt](../design/confirmed-effect-observer-2026-12-28.json)
binds the frozen source files and bounded controls. Repeat all eight gates
before publishing the repair milestone.

R1 passed all eight ordered local gates: 3,883 tests, 810 explicit optional or
native skips and eleven snapshots. The audit positive control explicitly
selects the handwritten first output, keeping fingerprint metadata untouched.
Only this progress and gate receipt change after the complete source run;
repeat documentation gates and verify source identity before the milestone
push. Exact-head completeness, proof and formal review remain outstanding.

## Revision 3: independently verify fixture guard release

Completeness response `8155882356` and proof response `8155922331` accept the
bounded R1 repairs but identify two missing independent release checks. The
audit child and the prior-absence/replacement fixture must reacquire the outer
lease and each profile lock after their original contexts exit. Put these
checks in finally paths so an assertion or cancellation cannot skip them.
Retain the original real kernel-refusal and replacement controls. This adds no
production behaviour or broader concurrency claim.

The repaired focused suite passes all 32 cases. The ordered source gates pass
3,883 tests with 810 explicit optional or native skips and eleven snapshots. A
local editing mistake replaced this plan with test-source text before the
Markdown gate; that gate rejected it. Restore the committed plan and append
this revision, retaining the rejected text in leased evidence. Repeat the
ordered gates on the restored candidate before publishing the R2 milestone.

R2 passed all eight ordered local gates on the restored candidate: 3,883 tests,
810 explicit optional/native skips and eleven snapshots. Its five recorded
source digests match the completed source run. Repeat documentation gates on
this progress and receipt update, then publish and renew the two exact-head
assessments. The whole concurrency roadmap remains open.

## Revision 4: challenge remaining observer guards and histories

The refreshed pre-merge summary `8150458228` accepts the main repairs but
identifies missing controls for false whole-deletion results and no-follow
member observations. Add an absent-target false-result case and link
substitution controls. Demonstrate each relevant deleted guard or follow-link
mutation fails, then restore the exact source. Use owned links and referents
only; preserve original payload identity and independently released guards.

Add generated terminal-delivery histories over bounded keys and storage limits,
checking uniqueness, overflow and publication refusal against an independent
set/history oracle. Generate confirmation prefix lengths over the existing
handwritten member order, requiring full cardinality and sequence before
completion. Retain the complete fixed identity table and real syscall controls.
Document domains in the verification inventory. These are bounded test-helper
properties, not universal filesystem or native Cargo proofs.

Expand four module docstrings to describe their role and relationships,
including why audit hooks live in disposable children. Change no runtime,
thresholds or observer acceptance rule. Commit this plan before implementing;
run focused controls and all ordered gates, then renew affected assessments.
The current assessment conversations remain pending until substantive replies;
do not duplicate them or request formal review while draft.

R3 passes all 37 focused cases, including the two generated properties. Six
planted observer defects each fail a targeted control: a removed false-result
guard, pre-call and post-call link following, missing duplicate refusal,
missing terminal bound and missing full-cardinality requirement. Restore exact
observer bytes afterwards. The post-call control uses a dangling owned link; a
link with an existing referent cannot distinguish the two metadata probes.

The duplication gate identified repeated direct-fixture admission. The shared
`held_first_output` helper now composes the established lease, profile guard,
listing and independently checked retirement for both substitution boundaries.
No existing helper supplied that complete fixture scope. Its documented reuse
is confined to these tests. Module docstrings explain their callers and roles.
The focused suite passes after this refactor; repeat the complete ordered gates
before publishing R3. Runtime and observer rules remain unchanged.

R3 source gates pass with 3,888 tests, 810 explicit skips and eleven snapshots.
Markdown rejected a blank that split the property inventory table; removing
that blank restored the table. Formatting, Markdown/spelling and Nixie pass on
the documentation-only correction. Source identity matches the pinned gated Git
tree. A receipt assertion then caught one digest captured before formatting;
the shell incorrectly continued to publish the source commit `c07c338c` before
that receipt update. Correct the digest and gate receipt here, retaining the
source and original logs unchanged. This is a documentation repair, not a new
source run. Repeat documentation gates and renew both assessments only on the
corrected published candidate.

## Revision 5: close the whole-fixture recovery boundary

Proof response `8157494526` accepts the bounded correspondence controls but
identifies two remaining plan obligations. Put the whole-target positive
fixture's independent lease reacquisition in finally, and exercise interruption
from the observation clock after actual deletion. Require the original
exception object, no positive timing and successful independent reacquisition.
Keep the ordinary positive control. Name the audit child file and shared
held-first-output fixture in both developer and repository-layout guidance. No
production code or observer rule changes.

Commit this reviewed repair checkpoint before implementation. Repeat focused
controls and all source/documentation gates, then renew affected exact-head
assessments after publication. Do not duplicate the pending completeness reply;
preserve each response for its actual candidate. Formal review stays separate.

R4 passes all 38 focused cases and all eight ordered source gates: 3,889 tests,
810 explicit optional/native skips and eleven snapshots. Moving the independent
whole-lease probe out of finally makes the interrupted control fail; exact test
bytes were restored. Original exception identity, actual deletion and no
positive interrupted timing are asserted. The repository layout and developer
guide name both shared fixtures. Seven source digests match the gated tree.
Only progress and receipt data change after the source run; repeat
documentation gates, publish this milestone and renew both exact-head
assessments. No cleanup runtime, native or installed boundary changed.

## Revision 6: bind refusal evidence and distinguish the remaining guards

Completeness `8158154657` and proof `8158254569` accept the R4 repairs but
identify three further control gaps. Capture the actual kernel refusal's errno,
audit event and zero-confirmation snapshot in the audit child. Emit that
checked evidence and a positive flag set only after the real unlink. A skipped
refusal call must fail the ordinary parent regression; literal success flags
cannot establish this witness.

After genuine complete confirmation, deliver a same-length reordered record and
require refusal in both layouts. Add duplicate and nested group-context
controls with distinct keys, preserving the outer attribution after refusal.
Exercise a real known-output unlink under the existing guards followed by
member observation without an active group; it must remain uncertain and supply
no completion. Also pin the invalid-budget constructor boundary and
whole-target unavailable metadata, completing the adjacent guard sweep without
adding production behaviour or broader proof claims.

Retain the existing generated histories, physical prefix and survivor oracles.
Plant the skipped-refusal, lost sequence and context-guard defects, restore
exact source and repeat focused plus all ordered gates. Record the observed
refusal snapshot and bounded domains in the receipt. Publish only a validated
repair; then renew both exact-head assessments. Hold dependent restacking until
this testing repair settles. Formal review remains a separate later stage.

R5 passes all 46 focused cases and all eight ordered gates: 3,897 tests, 810
explicit optional/native skips and eleven snapshots. Five planted defects fail
their named controls: skipped kernel refusal, lost full-length sequence,
duplicate and nested contexts, and member attribution without an active group.
Exact source bytes were restored before qualification. The refusal receipt now
contains actual errno, audit seconds, zero confirmations and
surviving-directory evidence; the positive flag follows the real unlink.
Initial type checking caught the audit clock's floating-point seconds type and
misleading nanosecond label; both were corrected before the complete passing
run. Initial lint style findings were corrected without suppressions. Seven
source hashes match the gated tree, including formatting applied by that run.
Only this progress entry and the gate receipt change afterwards; repeat
documentation gates before publishing and renew both exact-head assessments on
the published repair. Runtime, native and installed boundaries remain unchanged.
