# Reconcile the current custody producer (#70/#114/#125)

## Purpose and accepted scope

Carry the current #114 producer into the existing repair PR #125 while
preserving both published histories. The owner authorized takeover of the
stopped work and open stack. Original #114 is not rewritten. This is an
integration and qualification checkpoint for the existing neutral v1 handoff,
not a new protocol, plugin or mandatory cleaner dependency.

The repair branch starts at `75a2165fc0a916d7ee47e3e3ab4ba3c4744be956`, whose
producer predecessor is historical `5591bd3a`. The current source to adopt is
`e66fd3910074bc60c924b91fbb99b1c890362c27`, through the independently qualified
oracle refactor #140 at `c60cb371`. A fresh fetch confirms the producer head
before planning. Its arm receipt, owned-descriptor cleanup, aggregate fence
cleanup and process diagnostic changes must be reconciled with the repair. The
later combined engine has separate integration and live-name guard checks;
carry this repair bottom-up there after its own gates pass.

## Progress

- [x] Compare the historical/current producers, repair and combined integration.
- [x] Commit planning checkpoint `de5c2115` after documentation gates.
- [x] M1. Forward-merge, retain the stronger scope witness and qualify source.
- [x] M2. Historical matched checkout and installed-wheel companion pair at
  producer `16ffbd08`, including both-owner loss and verified retirement.
- [x] M1r. Repair reviewer-identified failure paths and repeat source gates.
- [x] M2r. Repeat both checkout and installed cases at the repaired runtime,
  retaining detailed source observations and verified retirement.
- Follow-on: carry bottom-up and repeat matched installed acceptance in the
  combined successor; this is outside the present PR implementation scope.

M1 and M2 were the original independently reviewable milestones. M1r and M2r
qualify the reviewer-driven repair before this PR can complete. The follow-on
is an integration obligation on the combined successor, not an assertion that
this whole-target source contains the later combined cleaner. Keep its exact
source and wheel receipts distinct. Native Cargo and phase 4.2.2 remain
separate gates.

## Design challenge and reconciliation

The earlier independent custody comparison reviewed current #114 at `0d2f7a81`
and identified concrete integration risks: descriptor identity deduplication,
rollback of inheritance flags, held-lock/live-name corroboration and weakening
of the original scope-events identity assertion. The later current head adds
process-port diagnostic routing and documentation. Recheck the delta, preserve
the stronger assertion and do not transfer older qualification blindly.

Use the existing custody, lease, refusal and command boundaries. Adopt the
current arm-receipt adapter in its documented scope rather than duplicate it.
Attempt cleanup of every owned received descriptor or fence even when an
individual close/unlink fails, then report the specified failure. Diagnostic
failure must not strand acquired resources or hide the established refusal.
Retain unknown scope evidence and fail closed before writer start.

The user requested avoiding the unsupported Daybreak warning. Further agent
launches and bundled connectors remain suspended. Keep any new independent
review pending; prior review applies only to the described integration risks.
Candidate assessment and formal review use the authorized Git/SSH workflow.

## Proof sketch and invariants

An intact accepted arm transfers one live, read-only original scope-events
handle. Rejection attempts every owned close; successful cleanup retains no
received rights, while a failed close is reported without claiming release.
Persistent links cover the exact owned lease inodes before armed
acknowledgement. Scope uncertainty cannot remove those links. Normal completion
requires actual scope emptiness; owner loss does not establish writer exit.
Retain the original held descriptor and compare device/inode, rather than
accepting a path suffix that could name a different scope.

Strict inheritance selects one descriptor per lock identity and attempts to
restore every prior flag on failure. A refused restoration is not a restored
flag; preparation still refuses the handoff. Legacy inheritance retains its
documented sequence. Check duplicate identities, repeated descriptor numbers,
different devices and partial setup failure. A missing/uncertain live registry
name never becomes a positive lease or guard. The combined successor must
retain its stronger held inode/live-name check independently of this merge.

Keep current whole-target semantics, exception identity, telemetry and refusal
vocabulary. Generated tests inherited from the current producer are evaluated
in their actual domain. They cannot certify native filesystem races, the
installed wheel or the consumer's historical producer assertion. Do not change
that historical assertion to manufacture agreement.

## Implementation and acceptance

Use a no-commit forward merge of the frozen current #114 into this owned repair
worktree. Inspect every conflict and the complete runtime delta before
committing. Retain the current stronger scope-inode witness in the merged
companion test. Reconcile generated-property inventory rows with the actual
collected source, preserving distinct existing properties. Document any new
abstraction's reuse rationale at its existing architectural home.

Run focused arm, scope, fence, custody, inheritance, refusal, launcher and
receipt tests. Exercise malformed/truncated packets, descriptor-close failures,
partial flag rollback, duplicate identities, missing acknowledgement, fork and
logging failures, and owned-fence cleanup errors. Use actual descriptor and
flock controls where the tests promise them. Require a positive writer-start
control as well as refusals. Preserve shrunk counterexamples as named tests.

Before the M1 milestone commit run formatting, check-fmt, typecheck, lint,
pytest with two workers, audit, markdownlint/spelling and Nixie in order. Check
CodeScene on the staged diff. Required checks that do not execute remain
blocked. No native Cargo or user-manager lane runs implicitly in ordinary
pytest.

## Recovery and successor obligations

### Current producer companion acceptance

Plan revision 2 retains the original PR's installed companion acceptance.
Earlier installed pairs are historical receipts, not acceptance for this
materially refreshed producer. Before this PR can complete, repeat both
contained-writer cases against pinned consumer `41cce933`, first from the
checkout and then from the installed wheel. Record exact source/runtime/wheel
identities, original scope descriptor identity, actual writer exit, persistent
fence refusal, independent cold control removal and subsequent recovery.

Use only owned disposable user units and Python writers. Reuse the qualified
manager-environment retirement query and case-owned cleaner runtime from the
earlier companion harness; keep their negative controls. Verify each worker,
runtime and unit retires. Preserve failures and do not report the outer wheel
stage removed unless it actually is. The consumer's upstream historical
producer assertion remains unchanged; its old five-case receipt cannot be
relabeled as current. Combined-Cargo acceptance remains a successor obligation.

Use leased scratch for logs and recovery patches. Keep build/tool output in
this worktree. Restore test adapters in their owning context and close only
owned descriptors. Retain ambiguous fixture state for verified recovery. Do not
remove other worktrees or their scratch.

Push each checkpoint immediately with its required marker. The completed M1
commit runs CI. PR #125 targets immediate predecessor #140, which retains
original #114 as its own parent. No competing PR or history rewrite is needed.
Recheck exact bases/heads, assessments and required checks before readiness or
merge. In the combined successor rerun the current matrix, named sole-veto
controls, packaged identity/corpus, real Cargo and the matched source/wheel
systemd pair. Preserve publication and deployment as separate owner-controlled
boundaries.

## Reconciliation and named regression

The repair's runtime was byte-identical to historical `5591bd3a`. Twenty-one
conflicted files were unchanged from that historical source and could adopt the
current producer exactly. A semantic three-way merge retained the owned
developer guidance. The two real SCM_RIGHTS controls were kept and routed to
the current custody_arm receiver. The companion witness retains its original
held scope-events inode, pidfd exit barrier, physical control deletion and
verified link recovery. Its existing exclusive FENCED refusal covers the newer
producer's corresponding assertion without replacing the stronger witness. The
first focused reconciliation passed 122 cases.

A named four-case regression then exposed repeated descriptor numbers: both
strict cases cleared the selected right's inheritable flag, while both legacy
cases passed. The same lease may legitimately appear twice in a batch. Strict
preparation now skips numbers already inspected in that batch using its
existing rollback map; distinct aliases still undergo inode deduplication.
Legacy keeps its documented sequence. The existing generated descriptor
property repeats the complete input and requires unchanged selection and one
inheritable right per identity. The named regression is the minimal one-lease
counterexample. All 126 focused cases passed after the repair.

This whole-target branch predates the central verification inventory. Its
combined successor must reconcile these additional property rows with that
inventory when carrying the current producer. No new proof or native Cargo
qualification is claimed from these source tests.

### Qualified oracle predecessor, 28 December 2026

The first integrated gate attempt stopped at five inherited CodeScene findings
before the ordinary gates ran. Separate PR #140 factors those independent
oracles, preserves the original assertions and strategy bounds, and records a
bounded original/refactored comparison. Its six affected code files score 10.0;
all eight gates passed with 2,135 tests, 544 explicit skips and five snapshots.
These are predecessor results, not this custody candidate's results.

Preserve the complete resolved index as tree `cd59f98b` and a recovery patch
before updating the pending merge parent to #140. Reapply the reviewed producer
resolution and #140's exact delta. The resulting diff against #140 contains
only this custody repair and its guidance. No original branch was rewritten.
Repeat the full gates on this integrated source before committing M1, then
requalify the combined successor separately.

On 28 December 2026 the integrated M1 source passed all eight local gates in
order: formatting, check-fmt, typecheck, lint, tests, audit, Markdown/spelling
and Nixie. There were 2,141 passing tests, 544 explicit optional/native skips
and five passing snapshots. Staged CodeScene was clear. The skipped host and
native lanes remain unqualified; this result does not certify the installed
wheel or the combined successor. Candidate-bound assessments, hosted checks and
formal review remain outstanding.

### Current companion result, 28 December 2026

At `16ffbd08`, runtime `2902974c`, both checkout and installed-wheel scenarios
passed against consumer `41cce933`. The original scope witness remains blob
`18c033e7`. The [receipt](../design/current-producer-custody-2026-12-28.md)
records the wheel, helper/reference pins, specific wrong-pin refusals, original
descriptor/writer observations, real reclamation and verified retirement. Four
case trees, their external runtimes and twelve owned unit names retired; the
temporary stage was removed after preserving the exact wheel artefact. No
native Cargo or host-device admission is claimed.

Adopt #140 through `da451948` before the final integrated gates. It adds model
boundary tests, bounded structural-value evidence and module documentation. The
producer runtime and paired witness are unchanged. Keep the installed receipt
bound to its actual source rather than relabelling it with the later
documentation/integration commit.

The integrated source then passed all eight local gates on 28 December: 2,148
tests, 544 explicit optional/native skips and five snapshots. The producer
runtime remains `2902974c` and the paired witness remains `18c033e7`. Only this
recorded progress changes after that source run; its documentation gates must
pass before the M2 milestone push. Hosted checks and candidate-bound review
remain separate outstanding obligations.

## Revision 3: reconcile current-producer assessment findings

Responses `8154543778` and `8154601539` identify remaining M1 failures and M2
receipt detail. Make reporter `OSError` non-fatal throughout custody lifecycle
and fence cleanup, including armed, scope-empty and fence-error reporting.
Preserve original fence and validation exceptions when diagnostics or cleanup
also fail. Attempt every owned received-right close, retaining the primary
validation exception and bounded cleanup-failure context. No failed close
establishes that a descriptor actually closed. A cleanup-only failure still
propagates. Unknown scope state continues to preserve all fences.

Exercise equal inode numbers with different device numbers through the strict
selector's injected metadata boundary, without claiming a native cross-device
mount witness. Add restoration-failure controls: rollback attempts every flag
but cannot guarantee restoration when the kernel refuses it. Narrow that
unconditional proof wording in the plan and API documentation. Keep refusal
semantics and legacy descriptor ordering.

The current source/wheel acceptance receipt remains historical after this
runtime repair. Repeat its two checkout and two installed cases at the repaired
runtime, preserving source/wheel/consumer identity controls and teardown. Make
the checkout's original scope identity, fence, protected writer, actual cold
control deletion and verified recovery observations inspectable in the durable
receipt. Reuse the paired witness and harness; do not relabel the older JSON
case-completion summary as these missing details. Keep the consumer's
historical producer assertion unchanged. Run all ordered gates and renew
completeness, proof and original-issue assessments for the final candidate.
Continue independent observer work while this qualification runs.

M1r passed all eight ordered gates on 28 December: 2,157 tests, 544 explicit
optional/native skips and five snapshots. Six named failure controls failed
against the previous runtime and pass after repair. The existing focused
custody suite passed 53 cases; the descriptor/failure selection passed 21. The
device-number case injects metadata and does not claim a native mount witness.
The source witness remains blob `18c033e7`; M2r remains open until this new
runtime passes the checkout and wheel lanes. Only progress and user guidance
changed after the complete source gates; repeat documentation gates and verify
the source tree unchanged before publishing M1r.

M2r passed at source `528e9fb2`, runtime `e81018ff`, wheel `a381a17c` and
consumer `41cce933`. Both checkout and installed cases passed. The
[repaired receipt](../design/repaired-producer-custody-2026-12-28.md) retains
fourteen detailed source observations and the independently failing missing
scope-observation control. All case trees, external runtimes, twelve owned unit
names and the temporary wheel stage retired. The exact wheel remains under its
owning qualification worktree. The excluded default-interpreter collection
failure is recorded separately from the successful isolated Python 3.14
collection. Repeat the full integrated gates before the M2r push; renew all
three exact-candidate assessments afterwards.

The complete M2r candidate passed all eight ordered local gates: 2,157 tests,
544 explicit optional/native skips and five snapshots. Runtime `e81018ff` and
witness `18c033e7` remain unchanged from the qualified source. Publish this
receipt milestone and renew completeness, proof and original-issue assessments
for its exact base/head. Publication and deployment remain outside this
qualification.

## Revision 4: close failure-history property and documentation gaps

The refreshed pre-merge checks on `270f89fd` identify three genuine gaps in
this repair's verification and documentation. The readable real-descriptor
regression must require the bounded cleanup-failure note, so deleting the note
cannot leave it green. Add a generated property for ordered owned descriptor
lists of length zero through eight and arbitrary close-failure subsets. Require
one attempt per descriptor, the original first cleanup exception or no error,
and the original primary validation exception with bounded cleanup context. Use
an injected close boundary, distinct from the retained real-descriptor
regression, and record its generated domain here for the combined successor's
inventory. Show a deleted-note mutation fails before restoring the exact
runtime source.

Correct the developer guide's older unconditional rollback sentence and state
how repeated descriptor numbers and distinct aliases are handled. The runtime
and installed witness remain unchanged; retain the current qualified receipt
and its original source/runtime pins. Commit this planning checkpoint before
implementation, then run all ordered gates for the test/documentation repair.
Renew affected exact-candidate assessments after publication; do not duplicate
the three currently pending assessment requests.

The new generated-domain rows are
`test_custody_close_properties::test_close_history_attempts_every_right_and_retains_first_failure`
and
`test_custody_close_properties::test_validation_history_retains_primary_and_bounded_cleanup_context`.
Each generates zero through eight distinct synthetic owned rights and
arbitrary Boolean close-failure subsets. The ordered mock call history and
original exception identities are independent expected outcomes. No native
descriptor closure is inferred from this injected boundary; the existing
real-descriptor regression remains. The central inventory does not exist on
this earlier whole-target branch; reconcile both rows when carrying into the
combined successor, as required above.

Responses `8156539616`, `8156595682` and `8156658850` find no confirmed runtime
defect but require accurate receipt provenance. The adaptation block now
distinguishes predecessor subject pins from current pins and the changed
observation worker from the unchanged qualification lifecycle helper. Label
checkout exclusive calls as preflight probes released before the sweep, not
direct evidence of its separate acquisition. Retain raw events and log digests.
The original witness still asserts physical deletion; production requires its
own held lease. These documentation corrections add no new runtime claim.

All eight ordered local gates pass for the generated-history repair: 2,159
tests, 544 explicit optional/native skips and five snapshots. The deleted-note
control fails both the readable real-descriptor regression and generated
validation property; its minimal failure history is one refused close. Exact
runtime source was restored afterwards. Repeat documentation gates on these
receipt/progress corrections and verify unchanged runtime and witness before
publishing and renewing all three assessments.

## Restack on the published predecessor

The net change of this slice was carried onto #140, above #114 as published.
The plan and receipts above name earlier revisions that the published branches
no longer contain; their results belong to those revisions only. Published #114
had reorganized descriptor preparation, so the repeated-descriptor repair was
ported into the new structure and the new tests failed before it. Host names
were removed from the receipts and the developers' guide.

The three runtime repairs have since moved into #114, one commit each, with
their tests and guide text. This slice now carries only coverage tests, the
installed custody trial and its records. It was replayed onto #114 at 86f78d31
and compared with a three-way merge of its previous head; the only differences
are the resolutions of three files that both sides changed.

## Decision log

1 January 2027: the companion consumer pin moves from `41cce933` to `728bef8d`.
The consumer's pull request, Buildlimits #168, has superseded `41cce933`, and
the companion trials at this head already use `728bef8d`. The lead of this work
approved the change. Wherever this plan requires acceptance against `41cce933`
for the current runtime, read `728bef8d`; receipts made at the earlier pin keep
it.

## Revision 5: answer the assessment at ad418580

The assessment found no runtime defect and asked for four things. The checkout
and installed-wheel cases were repeated for the current runtime and passed; the
[repaired receipt](../design/repaired-producer-custody-2026-12-28.md)
has a dated section. The strict-handoff property now checks the inheritable
flags after each preparation, and failed against a planted fault that only the
first call showed. The rejected-right close test now covers a failed first
close as well as a failed second one. The eight ordered gates run on the final
head, and their results are reported with the pull request.

## Revision 6: qualify the combined runtime

Main gained #163 after the Revision 5 run, so the merged runtime was not the
qualified one. The branch was rebased onto `1100c337` with unchanged patches,
and the two checkout and two installed cases passed again from source
`08d14da9` (runtime tree `d95dc2cf`, wheel SHA256 `3a7fb347`…). The
[repaired receipt](../design/repaired-producer-custody-2026-12-28.md) has the
full values. After that source commit only documentation and the hang guards in
the custody tests change. The first full suite run on the rebased head failed
because a 5-second wait for the fork-failure report expired on a slow disk; the
waits of that kind now share the 20-second bound. The runtime, the wheel and
the companion trial are unchanged.

## Outcome

2 January 2027: #125 merged into main as `f318508e`, after #114 and #140. M1,
M2, M1r and M2r and Revisions 3 to 6 are complete, so wherever the text above
speaks of a push, a gate or an assessment still to come, it is history. The
merged tree equals the last qualified head, `98f83a3a`.

Still open, and outside this plan: carrying these checks into the combined
successor and repeating matched installed acceptance there; native Cargo, host
compiler-pool admission, detached or shared-cache work, wider mixed versions,
many-agent scale and scheduled-cleaner acceptance. The companion consumer's
pull request, Buildlimits #168, had not merged at this date.
