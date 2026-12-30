# Attribute discovery and whole-target traversal costs (4.2.2 M1d)

Status: joined qualification recorded, review pending, revision 10,
30 December 2026.

## Purpose and conformance basis

Complete the remaining host-free phase accounting required by roadmap 4.2.2 and
M1 of docs/design/concurrent-cargo-qualification-programme.md. The existing
process-phase slice qualifies ordinary inventories and guarded group work but
explicitly leaves whole-target checks unqualified. Before comparing workload
costs, distinguish discovery, fallback surveys, provenance enrolment, ordinary
inventory, whole-target activity rechecks and group revalidation. A repeated
necessary safety check must not be presented as a redundant planning traversal.
This slice changes qualification helpers only, with no product optimization.

The immediate predecessor is PR143, branch marathon-4-2-2-phases at
f167c208ef8895c2bc1c5b6f6c6e933e04c57b14. Join 4e441f68 from the original merge
base 1331ac201c239bbeedcfb08705df060f300d0131. Preserve both developer guide
sections and spelling exceptions. Extend the parent's verification inventory
with the two traversal rows. Production and predecessor-owned tests must match
the parent. No installed or managed producer claim follows.

## Context and orientation

CodeGraph MCP was queried locally against the retained predecessor source map
for sweep_discovery.scan_roots, fallback_survey.survey and
DeletionChecks.protection. Cached graph source extraction returns null and some
inferred callers are inaccurate. Exact source inspection therefore corroborates
every boundary. The requested codegraph-mcp skill is missing; local MCP plus
named source reads remain the recorded fallback.

Sweep.execute delegates once to sweep_telemetry.scan_every_root, which calls
sweep_discovery.scan_roots. Each effective root delegates to
discovery.scan_target_dirs. Fallback survey is called through the checker made
by fallback_survey.checker_for. It can legitimately run during discovery,
Enrolment.enrol_targets and evidence revalidation. Enrolment is separate from
ordinary activity inventory and may verify a candidate twice. Whole removal
runs DeletionChecks.protection under its outer lease; its activity getter may
walk the target again. Group work uses group_batch.attempt_group.

Reuse tests/phase_observer.py for scoped contexts, both inventory import sites,
process enumeration, full group identity, bounded audit events and no-op mode.
Reuse sweep_events.place, the original real remover, sweep_support.inert_sweep,
fallback_support.partial_target, git_repo_support.init_repository,
relisting_support and existing physical survivor/released-guard oracles. Add a
test-local traversal observer composing or extending the existing observer for
the missing phases, never a production port or a second target walk. Its reuse
scope is qualification tests and later cost measurement only. Document that
scope in developers-guide and repository-layout, indexed by contents.

The predecessor phase module is under400lines. A separate coherent helper and
probe are preferable to making it exceed the repository limit. No generic
profiler, telemetry additions, native Cargo, SDK, host service or deployment
change belongs here. Existing phase results remain valid for their recorded
scope; do not rewrite historical receipts.

## Constraints

All fixture roots, synthetic process input and registry/state are private and
owned. Native build output is absent. Never scan home or agent trees. Bind
attribution to the full canonical target identity and retain complete group
keys across legacy and per-unit grammars. Observe original call sites before
run construction captures them. Delegate exactly once, preserve returned
objects and exception identity, and restore adapters after success, exception
or cancellation. Unknown or unplaced relevant audit events block acceptance.

Keep normal usage constant below pressure entry so it cannot truncate the
positive controls. A separate pressure replay is outside this slice. Successful
whole and group removal must be checked physically, not inferred from audit
intent or a fabricated counter. Every whole-selected unit has no partial
operation, including after invalidation. Do not relax a guard to improve cost.

## Verification plan

Obligation V1 is attribution without extra work. In a bounded child, wrap
aggregate discovery, each root scan, enrolment, fallback survey and whole
protection. Reuse the current inventory/group/process contexts; a whole
activity inventory must retain its enclosing whole phase rather than become
ordinary inventory. Count call attempts and successful returns separately.
Independently audit actual directory listings, preserving both raw per-path
series and phase placement. Require one aggregate discovery call, one scan per
effective root, and one ordinary inventory per admitted target. Relevant
unplaced events or overflow fail. Equivalent fresh quiet fixtures must have
equal listing series and physical outcomes. Timing overhead is measured later.

Obligation V2 is fidelity. Exercise marked whole-only, combined preview and
combined mutation on fresh fixtures with a cold whole target, retained
mixed-age target and real Git-owned partial fallback target. Include both Cargo
grammars for the partial group. Observe actual successful fallback admission
and its enrolment/recheck separately; an ordinary directory that fails evidence
is a negative control. Expected counts are reasoned from actual control flow
and independent audit intent, never learned from the same instrumented counter.
Check original return and exception objects through injected failures and
cancellation, restore adapters and reacquire leases.

Obligation V3 is non-vacuity. Plant an extra ordinary inventory confined to one
target; the ordinary-inventory assertion must fail even if totals are otherwise
plausible. Drop a whole-phase observation and independently a fallback-phase
observation; the intended correspondence checks must fail. Make a whole target
busy after planning and require preservation plus an independent positive
removal. Preserve existing whole/descendant veto even when invalidated. Do not
claim that a synthetic process table is an actual process-lifetime witness.

Trusted boundaries are Python3.14 audit intent semantics, pytest's child
execution, real local filesystem operations and Git's isolated ignored-file
answer. Audits precede operations and cannot prove completion. Finite directed
histories establish these schedules only, not universal race freedom or native
Cargo qualification. Use named regressions and independent positive controls;
add no formal mirror or Verus dependency. A timeout is inconclusive.

## Milestones and commands

### M1d. Qualify the remaining traversal phases

Commit and push this planning checkpoint after documentation gates. Open a
draft with roadmap4.2.2 in its title; request a substantive design challenge,
revise findings and execute immediately. No separate owner approval is needed.
First add the smallest failing attribution/fidelity tests and record their
specific failures, then implement scoped adapters and the bounded probe.

Run the child serially through pytest with a fresh explicit private basetemp;
filter inherited pytest options as in the predecessor. Bound each child to
30seconds,20000 retained events and4096characters per placed path. Retain one
bounded structured report and no arbitrary command or path. Reuse an existing
bounded command helper if suitable; do not introduce a second deadline layer.
Failure preserves owned evidence and restores scoped adapters. Audit hooks die
with the child. An unknown surviving child is not successful retirement.

Run focused pytest, the three directed mutations and restored focused tests.
Then run make fmt, make check-fmt, make typecheck, make lint, make test with
two workers, make audit, make markdownlint and make nixie sequentially. Run
staged CodeScene and git diff --check. No source edits during gates. A missing
gate remains blocked. Commit and push the milestone without the checkpoint
marker; earlier checkpoints end their body with that marker. Record the gated
tree, exact source hashes, commands, actual report counts, failure controls and
limitations under docs/design. Obtain current whole-plan/proof assessments,
readiness and formal review through the ordinary lifecycle.

Suggested behavioural scenario, exercised through the existing pytest probe
rather than adding another feature framework:

```gherkin
Feature: Truthful cleanup traversal accounting
  Scenario: Whole rechecks remain distinct from ordinary inventory
    Given private cold whole, retained partial and fallback Cargo targets
    When one combined sweep runs with scoped observation
    Then every admitted target has one ordinary inventory
    And whole and fallback rechecks retain their own phases
    And the quiet control has equal listings and physical outcomes
```

The stable end state is a tested observer suitable for later workload trials.
The full many-agent stress, measured cost comparison, native concurrency,
matched Buildlimits admission and systemd acceptance remain separate work.

## Tolerances and risks

Compare against1331ac201c239bbeedcfb08705df060f300d0131. Classify tests and
executable helpers as code, declarative gate exceptions as configuration, and
prose/structured receipts as documentation. ExecPlans are excluded. Initial
limits are1000 net code lines across at most five files,100 net configuration
lines and1000 net documentation lines across at most five files; no file may
exceed400code lines. Count with git diff --numstat and inspect classification
manually. This survey uses the predecessor's roughly300line observer and
roughly300line probe; that slice required source isolation and independent
audit repairs, hence an explicit testing contingency rather than assuming a
single wrapper is enough. Revisit scope before crossing a limit; the owner's
standing authorization permits a justified plan revision without a new pause.

Primary risks are captured callables, phase nesting erasing whole context,
observer-induced traversal, fallback rereads warming atime, and falsely
counting pre-operation intent as removal. Patch before construction, compare
quiet fixtures, use the existing no-atime/fallback policy and physical checks.
Record unsupported evidence conservatively; do not alter product policy.

## Progress

- [x] Reconcile predecessor, graph and exact production call sites.
- [x] Publish planning checkpoints and obtain two substantive design challenges.
- [x] Establish red tests, implement and qualify M1d source controls.
- [x] Complete ordered local gates and the bounded source receipt.
- [x] Repair intermediate parent restoration coverage and qualify revision7.
- [x] Bind all original call shapes and verify positional/keyword identity.
- [ ] Complete current assessments and formal review.

## Surprises and discoveries

The existing inventory wrapper labels every invocation inventory, including a
whole activity recheck. The extension must retain enclosing whole identity; raw
summed inventories cannot establish one ordinary traversal per target.

## Decision log

D1. Keep this independently complete observer slice below the later workload
and native trials. Do not carry an unsettled producer into every child now. D2.
Reuse real Git/fallback fixtures and independent audit placement. A mocked
fallback decision would not establish the traversal being measured.

## Outcomes and retrospective

Revision8 closes the valid-call and identity gap in the permissive sentinel.
Four original signature bindings fail before repair; all nine now bind before
patching, and all forwarded argument/keyword values retain their identities.
The125focused cases pass in57.62seconds, with53actual source reports. Dropped
keywords and equal-copy keyword values fail their specific checks and restore
exact source. The final eight ordered gates pass at
`b24fd00b5d312818d388d23923c5247583d27638`:4,053 tests,810 explicit
optional/native skips and eleven snapshots in161.15seconds. The separate
signature-forwarding JSON binds all14current source hashes and the actual
red/green/fault/gate results. Current hosted checks, candidate assessments and
formal review remain required.

Revision7 completes the nested-restoration verification repair after M1e. All
eight ordered local gates pass at `6bd214e1d40b6ee39bef291bbed8e550644fbe9b`:
4,044 tests,810 explicit optional/native skips and eleven snapshots in164.58s.
The final28boundary/property cases pass after the fixture factoring, and the
full gate reruns all actual source schedules. The earlier116focused schedule
selection and53reports retain their stated scope. An intermediate phase-reset
mutation passes the old property and fails both strengthened checks; exact
source bytes are restored. The separate JSON records14current source hashes,
all gates and this additional targeted control. Current hosted checks,
assessments and formal review remain required; native and cost qualification
remain separate programme work.

M1d source `3839a26cc003ea0d90d7cc3d049fb60bc6088c3f` passed its83 focused
cases and all eight local gates at tree
`9f1ead6ba1c540e3e87bd3614fdae6d90da05d3e`:4,011 tests,810 explicit skips and
eleven snapshots. The later independent review identified three genuine
correspondence gaps; the original receipt remains an immutable historical
boundary rather than qualification of the repair.

M1e source `2a754b17d8d5866d3409f8f58612ceaf5858b2a3` fixes whole ancestry,
confined signed raw deltas and per-directory event histories. Four regressions
fail before repair;89 focused cases and eight specific-red restored mutants
qualify the repaired oracle. All eight local gates pass at tree
`d7bfec49e1df05bc9b4d573d35edc1b55a129aa5`:4,017 tests,810 explicit skips and
eleven snapshots. CI52420131890 and Act52420131885 pass. The current structured
receipt retains53 actual reports, including six complete normal rows, with the
source and evidence bounds stated explicitly.

Current assessments, formal review and stack handoff remain pending delivery
work. Neither boundary establishes native Cargo, managed admission, scale,
cost, systemd or rollout qualification. Carry stable upstream changes bottom up
when their review findings settle; the wider4.2.2 roadmap task remains open.

## Revision 2: explicit nested scopes and falsifiable correspondence

Design response8164195532 requires the following contract before source work.
Its review is against2342b588, not an implementation verdict. Preserve this
revision's full acceptance obligations alongside the original purpose.

Every observation has an ordered context lineage, canonical target where
applicable, kind, attempt ordinal, attempt/return state and raw-audit start/end
positions. Exclusive listing attribution belongs to the innermost active scope.
Inclusive parent totals are derived separately and never added to exclusive
totals. Unknown contexts, target mismatches and unexplained events refuse.
Whole activity walks remain inside whole-recheck lineage and do not increase
ordinary inventory counts. Full group keys retain target, profile, grammar and
unit hash, without resolving another path in the callback.

Patch sweep_discovery.scan_roots at the module used by
sweep_telemetry.scan_every_root, and discovery.scan_target_dirs at the module
used by sweep_discovery._checked_scan. An unstable root has one aggregate
attempt but can have zero actual root-scan calls; record its incomplete scan
rather than claiming one walk. Patch both inventory import sites without
changing activity.newest_mtime's identity or collector. Patch aggregate
Enrolment.enrol_targets separately from per-target _enrol_one and its two
possible _still_verified calls. Dry-run aggregate calls return without any
per-target enrolment. Patch both fallback_survey.survey and structural_veto;
the latter performs a real recursive check if a fallback candidate later passes
the base rule, including group_attempt's evidence recheck. Attribute their
origin through discovery, enrolment, whole or group lineage. Retain the
existing original return objects and exceptions.

Use an explicitly prepared three-target fixture R: a marked stale whole target,
a marked retained mixed-age target containing one eligible group, and a real
Git-ignored fallback target with two accepted families, no root metadata and
stale whole-target activity. Stamp all observed members before the sweep. The
mixed target runs separately with legacy and per-unit groups. The fallback
fixture uses the certified legacy evidence it actually supports; do not label
it a new per-unit fallback qualification. All three are identified and the scan
completes. Keep normal usage constant, all guards available, a synthetic empty
process table and the existing fixed clock. Independently declare these
expected counts from the control flow before executing the observer:

| R mode              | Aggregate discovery / root walks | Ordinary inventories | Aggregate / per-target enrolment | Fallback surveys by origin     | Whole checks | Group attempts | Physical outcome                                                              |
| ------------------- | -------------------------------- | -------------------- | -------------------------------- | ------------------------------ | ------------ | -------------- | ----------------------------------------------------------------------------- |
| Whole-only mutation | 1 / 1                            | 3                    | 1 / 3                            | discovery1, enrolment2, whole1 | 2            | 0              | Both cold whole targets removed; mixed target unchanged                       |
| Combined preview    | 1 / 1                            | 3                    | 1 / 0                            | discovery1                     | 0            | 0              | No mutation; two whole operations and one group planned                       |
| Combined mutation   | 1 / 1                            | 3                    | 1 / 3                            | discovery1, enrolment2, whole1 | 2            | 1              | Two whole targets and the eligible mixed group removed; mixed target retained |

Each row requires an attempt and matching successful return for its listed
calls, raw per-path listing intent for traversing scopes and independent
physical outcomes. No universal one-listing-per-call assertion is valid: walks
list multiple directories and early refusals can stop before walking. If a
fixture cannot satisfy an assumption, repair or split the fixture and revise
this matrix with evidence before accepting results; never learn expected counts
from the observer under test.

Add directed rows for incomplete discovery, early per-target enrolment refusal
and cancellation, with successful-return counts below attempts as appropriate.
Add a fallback-admitted retained target whose root marker appears after
planning: require structural_veto during the real group evidence check rather
than assuming survey still runs. Keep an ordinary fallback-group row where
survey does run during group revalidation. Preserve no-atime refusal and
normal_reads reporting exactly. Use an independent positive unit, and retain
the frozen whole/descendant veto for a whole-selected target made busy after
planning. A separate eligible whole target must reach actual activity and
evidence rechecks and be physically removed; the busy target can stop before
activity, so it cannot stand in for that positive witness.

Prepare expected canonical target keys, permitted listing paths and ordering
intervals before the sweep. Retain the raw per-path audit series independently
from wrapper records and reconcile scope intervals against those declared paths
and the directed schedule. Wrong or dropped labels must not be rescued by
equality of two counters sharing a mutable phase. Python hooks observe this
process's listing intent only. Git subprocess traversal is not audited here;
its real answer establishes admission, not measured Git traversal cost.

Run equivalent fresh quiet fixtures with the same private Git configuration,
ages, process input, state and mode. Compare raw listings and physical
outcomes. Retain the separate constant-reader planning baseline: compare its
relevant planning listing delta, without requiring identical cleanup outcomes
after changing activity input. The extra-inventory control invokes the counted
boundary itself: its chosen target goes from one ordinary inventory to two,
other targets remain one and raw per-path audit deltas identify that target.
For dropped-record controls first pass the normal row, then drop only a whole
record and separately only a fallback record; raw audit and physical outcomes
stay unchanged and the specific correspondence assertions must fail.

Callbacks do no target resolution, content reads or survivor snapshots. Reuse
only descriptor-name placement; take fixture identities before and physical
snapshots after observation. The fixed-clock rows prove structural accounting,
not absence of real deadline interference. Later real-clock cost trials must
measure that separately. For every new adapter inject ordinary exception and
cancellation under meaningful nested scopes, preserve original exception
identity, restore lineage and every patched callable, and reacquire the real
outer/profile guards independently.

Bound the child report as well as retained events. Use an owned process session
and the established deadline/exit-observation helpers where applicable. On
timeout retire only the owned child and known descendants with verified
identities, retaining evidence and checking actual exit. Any unknown retirement
is inconclusive; do not delete its fixture or call the row accepted. This
boundary matters because fallback launches actual Git children. No native Cargo
or host-manager permission follows from these tests.

Revision note: acceptance now includes both fallback walkers, nested exclusive
attribution, a declared mode matrix, independent raw paths/intervals, the
constant-reader comparison and controls that exercise actual counted
boundaries. Implementation remains the next step after reconciling this
challenge; the ongoing installed-lane repair proceeds independently.

## Revision 3: bind every group input and prove the placement control

Response8164875254 accepts that existing ports support the mode matrix but
requires four further details before source execution. The R counts remain
explicit hypotheses under their named fixture assumptions until measured.

Override inert_sweep's activity_getter=None, active_build_detector=None and
detector_factory=None so the production selector reaches the adapted snapshot
and real activity inventory. Explicitly set artefact policy and prune_groups
for off, preview and mutating rows. The metadata-free fallback candidate is
named target under its own Git repository; an arbitrary name without root
metadata is not a discovery candidate. Bind preview mount lookup as well as
whole mount checks to the known fixture evidence.

Adapt constructed AttemptPorts before dispatch. The opening build detector
alone does not bind the group-stage executable inspection: its running default
calls runs_within against the host's real /proc. Delegate that real function to
the owned process table and measured ProcReader instead. Retain its actual
query semantics and assert the executable-check call and process listing were
reached. Bind the classifier factory too, using the established deterministic
matrix_attempts mount probe; run.mounts alone only controls preview. Assert the
group-stage classify call, keeping actual scope/evidence/lease/profile guard
and remover. This is controlled source input, not a native mount qualification.

Declare distinctive paths and intervals outside inventory/fallback scopes as
well: discovery and Cargo lock probes can list the same target or profile. Use
partial-order constraints where directory enumeration order is unspecified. Add
a named control that relabels one present lineage or shifts one interval
boundary without changing the underlying traversal, raw listing series or
physical outcome. The correspondence oracle must reject that misplaced record.
Drop-only controls remain separate. Together these controls establish more than
agreement of two counters sharing a phase label.

For the late-busy whole-selection row, put a competing eligible group in the
same reclaim unit. Reuse the shared-unit arrangement in
test_combined_reclamation.shared: first demonstrate that the group is selected
without a whole operation, then make the whole target stale and freeze its
selection. Introduce the busy condition after that freeze. Require preservation
of both whole target and competing group with no partial refill, alongside an
independently successful whole removal. Empty group results without that
competing selectable group do not qualify the veto.

Revision note: this revision binds the second process reader and deletion-time
mount classifier, makes inert_sweep overrides and fallback naming explicit, and
adds misplacement and competing-group controls. No safety invariant, product
scope or native admission decision changes. These addressed planning findings
are incorporated under the owner's standing execution authorization; source red
tests and M1d implementation follow the planning checkpoint.

## Implementation decision D4: bounded probe lifetime

The existing phase probe uses subprocess.run with captured terminal output.
That cannot bound retained output or establish descendant retirement. The
held_process helper assumes a gated pipe witness and may signal after wait;
proc_exit_support models the cleaner's process evidence, rather than owning a
test child. Neither provides this probe's required lifetime contract. Cuprum's
current checked_run boundary has no private-session option. Reuse the actual
fixture, audit and guard helpers, but use a narrowly scoped test-only Popen
driver for this fixed Python probe. Do not generalize it into an application
process port or migrate unrelated witnesses.

The child starts a fresh session, with terminal streams sent to DEVNULL and a
streamed, one-MiB structured report written separately. It receives explicit
private roots and a small environment; inherited pytest options and Python or
Cargo redirects cannot select its fixtures. One thirty-second wait is the
execution deadline. On timeout or cancellation, signal the private group while
the original child is still unreaped, then reap within a separate bounded
retirement allowance. The unreaped PID cannot be reassigned to a foreign group.
Never signal that numeric group after reaping. Independently query group
absence after either normal completion or retirement; uncertainty is an
inconclusive test, with all fixtures retained. This is a controlled Python/Git
probe, not containment of arbitrary processes that create another session.

Actual child controls must cover terminal flooding, report overflow, timeout,
nonzero exit, inherited options and a surviving same-group descendant. Preserve
the original timeout/cancellation object if retirement also fails. A zero child
status or a report alone cannot establish retirement. This decision is within
M1d's existing owned-process boundary and changes no product process handling.

## Implementation decision D5: coherent source-fixture boundaries

The initial five-file,1000line allowance undercounted the reviewed controls.
The observed source now needs separate observer, fixed child driver, probe,
owned fixtures, explicit injected inputs, normal and shared-unit schedules,
independent oracle and four focused suites. Keep these twelve modules below
400lines each, rather than merging ownership, observation and the independent
oracle into an oversized helper. Revise the bounded source allowance to 2600net
lines across twelve files,100configuration lines and1200documentation lines
across six files. Reassess any further excess before committing. This
implements the same reviewed obligations; no production feature or native
admission scope is added.

The source sweep reuses inert_sweep, matrix_attempts, real guards/remover,
existing group/fallback factories and captured original selectors. Inputs binds
the fixture-specific process table, mount classification and generation facts
explicitly. The observer never becomes the expectation oracle. The independent
raw-path comparison and physical survivor checks run outside wrapper state.
Unexpected source failures remain original exceptions; diagnostic retirement
and evidence failures may add bounded notes but must not replace cancellation.

The existing predecessor return-error and nested-scope tests remain intact.
This revision also records the justified fixed-process driver in D4, avoiding
any generic subprocess framework. The owner's standing authorization covers
this measured tolerance revision. Record actual gates and receipts before
claiming the implementation milestone or requesting formal review.

The initial staged CodeScene inspection found complexity in scope unwinding,
interval/path ordering and directed fixture resource ownership. Split those
coherent operations within their existing modules, preserving the independent
oracle. The revised83-case source run passes, all three source mutations fail
again against the final observer bytes and are restored exactly, and staged
CodeScene is clear. Earlier lint findings in the diagnostic regression were
corrected; the bounded Popen owner has a documented permanent exception because
its context manager waits without the required deadline. Run all eight ordered
gates against this final source before publishing the milestone.

The full lint sweep also identified repeated mode parsing, import-only
families, one-line audit/control calls and structurally similar independent
schedule classes. Parse the mode once in Inputs. The remaining considered
exceptions name every reported location and explain distinct state machines or
observation points in developers-guide; existing inert_sweep and real guards
already provide shared execution. No threshold or unrelated exception changes.
The standalone duplication gate passes; repeat all ordered gates after these
final source and declarative configuration repairs.

## Implementation decision D6: retain bounded raw qualification evidence

The pre-commit diff measures 8,605 JSON receipt lines, mostly the six complete
normalized raw audit/lineage reports. Summaries alone cannot let a reviewer
independently inspect the placement oracle; omitting raw paths to meet a prose
allowance would weaken evidence. Revise the documentation tolerance to 1,200
prose lines across five files and a separate 10,000-line, one-MiB JSON receipt
in one file. The ExecPlan remains excluded. Actual prose is below one hundred
net lines across those five files. Code remains below 2,600 lines across twelve
files, each below 400; configuration adds 32 lines, below 100. The receipt
retains 52 finite report summaries, with the six normal reports expanded; no
unbounded logs or credentials are included.

This is a measured evidence-format correction under the owner's standing
authorization, not a product scope or safety change. Commit this planning
checkpoint after documentation gates before the implementation milestone.
Whole-project gates and hosted/current review remain required.

The documentation gate correctly flags two pytest-truncated directory names in
the retained JSON receipt. Preserve these exact evidence identifiers and add
only their two full-line spelling patterns, regenerating typos.toml through the
normal gate. This is related configuration within the existing100line
allowance, not a bare accepted word or an unrelated dictionary refresh.

M1d all eight ordered local gates pass at tree
`9f1ead6ba1c540e3e87bd3614fdae6d90da05d3e`:4,011 tests,810 explicit skips and
eleven snapshots. The subsequent83-case focused run passes58.13seconds and
retains52 final-source reports, including the six complete normal rows. Three
final observer source defects fail their intended regressions and exact bytes
are restored. Staged CodeScene is clear. All source/build/workflow bytes match
the gated tree before this receipt-only update; renew documentation gates and
CodeScene, then publish the M1d milestone. Current assessments, hosted CI and
formal review remain open. The wider4.2.2 task is not complete.

## M1e: strengthen evidence correspondence after inspection

Whole-plan response8168959459 against `3839a26c` finds three genuine oracle
gaps. Treat its counterexamples as the design challenge for this bounded
repair, not as a reason to relax real-fixture or deletion guarantees.

First, a whole-inventory leaf must have the same canonical target as every
enclosing whole scope. Relabelling a cold whole and all copied lineage prefixes
as the fallback target must fail even when raw paths, intervals, counters and
physical outcomes remain unchanged. Add that actual-row regression and show red
against the published oracle before fixing it. Reuse existing lineage and path
checks; a small named whole-ancestor check has this scope only.

Second, compute signed per-event/per-path audit deltas directly from raw
records after normalizing only the owned case root and certified random holding
component. The actual extra inventory must add events strictly within its
chosen retained target; cold, fallback and process domains have no delta.
Retain negative deltas rather than silently discarding them with Counter
subtraction. Plant a changed foreign raw event while leaving summary counters
and physical outcomes untouched; the corresponding check must refuse.

Third, quiet comparison must read raw events, preserve event kinds and compare
chronological event-kind histories for each normalized directory. Directory
enumeration order across different directories is unspecified and may vary; its
interleaving is not an invariant. The observed independent interval oracle
still requires discovery before ordinary planning, all planning before whole
work and whole work before groups. This explicit partial-order contract
replaces the overbroad phrase equal raw listing series. Add negatives for a
changed event kind and reordered kinds at one path despite equal aggregate
counts, plus a positive for permitted interleaving across separate paths. None
of these pure-oracle controls substitutes for the six actual quiet pairs.

Keep new correspondence regressions in one focused test module so the existing
matrix remains below400lines. Revise the code allowance to3,000net lines across
thirteen files, still400per file; keep the existing100configuration, 1,200prose
and10,000-line/one-MiB JSON receipt allowances. This small extension implements
the accepted review findings and adds no product or native scope. Sweep
existing helpers first: traversal_contract already owns normalization and
correspondence, and no event-kind-preserving raw comparator exists there.
Extend that qualification-only boundary, never the production library.

Acceptance: named regressions fail against3839 behaviour before repair; all
actual positive/fault/quiet rows still pass afterwards; specifically planted
ancestor, kind/order and escaped-delta defects fail their intended assertions.
Restore exact source after each mutation, retain raw evidence and qualified
source pins, run all eight ordered gates and hosted CI, then renew affected
whole-plan/proof assessments and saved pre-merge rows. Formal review remains
blocked until those gates clear. The wider4.2.2 task remains open.

M1e red controls fail four cases against the published3839 oracle, with the
permitted interleaving positive passing. The repaired final source passes89
focused cases in62.26seconds. Eight planted source defects fail intended
regressions, including actual uncounted fallback walking, lost event kinds,
reordered same-path events, lost negative deltas and changed whole ancestry;
exact bytes restore after every control. A new finite signed-delta property
uses independent list counts, two lists of at most twelve events, two kinds and
three paths, with explicit addition/removal examples. Its inventory row is
added. The current receipt preserves the original3839 boundary by immutable Git
blob and distinguishes the repaired source; no earlier result is relabelled.
Run the full ordered gates next, then complete receipt and hosted
reconciliation.

M1e all eight ordered gates pass at tree
`d7bfec49e1df05bc9b4d573d35edc1b55a129aa5`:4,017 tests,810 explicit
optional/native skips and eleven snapshots. Final89focused cases and all eight
restored source mutations pass their respective controls; staged CodeScene is
clear. Source/build/workflow bytes match the gated tree before this receipt
update. Renew documentation gates and CodeScene, publish the M1e milestone,
then renew hosted CI, affected assessments and saved pre-merge rows. The wider
native, cost and many-agent programme remains open.

The saved Developer Documentation row8164132182 still references the earlier
3839 Outcomes wording. This section now records both historical M1d and the
actual repaired M1e results consistently with Progress and the receipt. It
keeps current review and delivery work pending, without relabelling either
qualified source as this later metadata-only update.

## Revision 7: intermediate restoration at captured adapters

Whole-plan response8170728350 confirms the three revision6 correspondence
repairs but identifies an unfulfilled verification obligation from revision2.
Final restoration is insufficient: assert the enclosing phase and exact stack
while the parent remains entered after each child returns or raises. Extend the
finite context property with those intermediate assertions on every unwind,
including ordinary exception and cancellation. An explicit two-level example
must make a temporary reset to planning observable even if final state is right.

Exercise all nine newly captured watch call sites under meaningful parent
contexts using their real owner/name bindings and valid argument shapes. Inject
an original sentinel failure at each boundary, preserve that exact object,
assert child lineage and parent phase/stack before parent exit, and verify all
captured callables restore afterwards. These deterministic adapter controls do
not claim real Cargo or process lifetime. Applicable real guard
acquisition/release remains the separate directed group interruption witness;
do not invent guards for discovery-only adapters.

Reuse the existing observer, captured_sites and pytest patch contexts. Add one
coherent test module for captured adapter restoration if the existing module
would exceed400lines; its scope is qualification-only regression coverage. The
bounded allowance becomes14code modules below3000netlines, with each still
below400; retain the existing JSON/prose bounds. No production or observer
implementation change is intended. Plant an intermediate-phase reset in the
actual inherited context implementation, require the targeted new check to
fail, and restore exact bytes. Preserve all eight earlier controls and their
original receipt rather than relabel their tested source. Run the new focused
checks and actual source schedules, all ordered gates, then append a separate
current receipt, publish and renew whole-plan/proof/saved-row assessments.
Commit this plan checkpoint before implementing the repair.

The revision7 targeted mutation is non-vacuous: an intermediate reset to
planning passes the old context property but fails both the strengthened
property and the27captured-adapter cases. Exact inherited source bytes are
restored. The new checks assert parent state before parent exit, exact original
exception and all captured callable identities. The focused suite
passes116cases in57.86s. Existing real held-group guard-release checks remain
separate and pass in that suite. Recounting by the automated inventory
convention finds119properties, matching119table rows; the introduction is
corrected from117. No observer or production implementation changes. The
separate JSON receipt preserves earlier M1e evidence and binds this additional
source qualification. Full gates and current assessments remain pending.

Gate preflights require small test-only signature and model helpers to keep
method size, local count and nesting within the existing limits. Their reuse is
restricted to the captured-boundary fixture, as documented in the developer
guide. A one-line cardinality assertion is ranked with the unrelated matrix
universe assertion; retain both independent semantic bounds in one considered
two-location duplication exception. No assertion, threshold, runtime port or
acceptance criterion is weakened. Earlier unsuccessful style-gate attempts are
retained; repeat the same ordered gates on the corrected source.

The final revision7 candidate passes the actual eight ordered gates at
`6bd214e1d40b6ee39bef291bbed8e550644fbe9b`, including4,044tests/810explicit
optional/native skips and eleven snapshots. Style-gate failures are retained
separately; the accepted run has no failed or unexecuted gate. The duplicate
detector reports only file-level members for the single cardinality family; the
considered exception names both files and both intended functions. No threshold
changes. Source/build/workflow bytes match this gated tree before receipt-only
updates. Publish after renewed documentation gates and CodeScene, then renew
the exact candidate's hosted checks, whole-plan/proof verdicts and ten saved
rows.

## Revision 8: validate original call shapes and delegated identity

Response8171469105 correctly finds four invalid fixture call shapes accepted by
the permissive sentinel: enrol_targets lacks self/targets, both per-target
enrolment methods lack admission, and survey lacks keyword-only notices. The
restoration assertions themselves pass, but those calls do not fulfil the
planned source-boundary contract. Supply complete valid positional and keyword
arguments, bind each against the original signature before patching, and assert
object identity for every delegated positional and keyword value. Preserve the
snapshot adapter's deliberate process-root/measured-reader construction.

Use annotationlib.Format.STRING for inspect.signature on Python3.14, so
TYPE_CHECKING-only annotations are not evaluated. Add nine explicit original
signature-binding cases; they must expose the current missing arguments before
repair. Exercise actual keyword forwarding and plant a dropped-keyword defect
in the observed wrapper, require the named delegation check to fail, and
restore exact bytes. Retain the intermediate-phase-reset control, original
exception identity, parent phase/stack assertions and all callable/real guard
restoration. Keep these helpers private to the existing test fixture; no
production port or observer implementation change is intended. Record current
source, focused and ordered gates separately from the earlier revision7
receipt. No native scope, threshold or source-schedule oracle changes. Commit
this response checkpoint before implementing the bounded verification repair.

The nine original-signature controls fail four current call shapes before the
repair and pass after complete argument binding. All125focused cases pass in
57.62seconds, retaining53actual source reports. The wrapper's dropped-keyword
and equal-copy keyword defects each fail the named identity/forwarding check;
all mutated source bytes restore exactly. The intermediate-restoration mutation
also repeats. Current original bindings and keyword identities are checked
before and after the actual watch adapters. The new JSON section keeps this
source boundary separate from revision7. Ordered gates remain pending.

The final original-signature repair passes all eight ordered gates at tree
`b24fd00b5d312818d388d23923c5247583d27638`, including4,053tests/810explicit
optional/native skips and eleven snapshots. The initial composite-assertion
style failure is retained separately; the corrected assertions preserve every
count and object identity condition. Source/build/workflow bytes match this
gated tree through the receipt-only update. Publish after renewed documentation
gates and CodeScene, then reconcile current hosted checks and
whole-plan/proof/ten-row assessments. No native, managed-admission or cost
claim follows.

## Revision 9. Reconcile traversal evidence with joined process observations

Roadmap 4.2.2 M1d. Continue under the standing owner authorization. The
predecessor has moved through ecec2547 and is correcting the absolute M1c
listing prediction after CI 52704124515 and Act 52704124466. Preserve that
change. The process fixture uses native generation-bearing identity where
available. This traversal fixture deliberately supplies deterministic
identities or their absence. Its two verification counts must still distinguish
the cases independently. No production or policy change.

- [x] EP-T1. Challenge the actual join with the settled PR143 revision.
  The rehearsal against d4c09f4a conflicted in the developers' guide, generated
  inventory and spelling inputs. Retain both sections, count properties from
  discovery, preserve exact local spelling patterns and regenerate the shared
  file. Compare runtime and predecessor tests byte for byte. Record both
  parents. Do not adopt stale pre-integration source digests.
- [x] EP-T2. Check all traversal cases in the joined tree with the same
  physical schedules, original signatures and keyword identity. Reconcile
  changes in the producer before updating any measurement. Replay the omission,
  misplacement, restoration, duplicate walk and forwarding controls in leased
  private exports. Require the intended failure between successful original and
  restored cases. Keep isolation, event bounds and the two independent identity
  schedules. Never count an unplaced event as evidence.
- [x] EP-T3. Run formatting, CodeScene on both differences, make check-fmt,
  typecheck, lint, test with two workers under shared admission, audit,
  markdownlint and nixie. Record exact gates, skips, hosted outcomes and review
  separately. Preserve failures and stop the affected lane on lost ownership or
  capacity. Retain prior reports for their own revisions only.

Use the existing test helpers. The private fixtures cannot establish managed
admission, host performance or service qualification. M1d cannot close the
wider programme. No release, engine or deployment is part of this join.

## Revision 10. Child source and schedule evidence

Review 8214133837 challenged the revision 9 rehearsal against 0e08898a. It
passed 126 focused checks and twelve before, fault and restored controls. The
rehearsal was discarded to allow the predecessor's identity observations to
settle. Carry forward the resolutions only after repeating EP-T1.

- [x] EP-T2 supplement. Reuse the bounded traversal report and compare the
  child module locations and SHA-256 source digests against a fixed list of
  producer and observer files in this checkout before spawn and after exit.
  Missing modules, relocated copies with identical bytes and changed bytes at
  the original location must fail. Keep this source evidence internal to the
  test driver and preserve the existing row schema. Driver controls do not
  qualify source imports. This detects mismatched source locations and content
  at sampling time. It cannot attest to arbitrary interpreter state.
- [x] Check the injected identity schedules independently of listing totals.
  Verify which targets receive each answer and the three versus six admission
  checks. Reject swapped schedules. Preserve nested process attribution. Only
  the separate phase probe claims the held group observation. Replay its
  assertions alongside the traversal checks without changing either claim.
  Restore each private control before proceeding and repeat EP-T3.

### EP-T2 comparison and scope

The first private export loaded the observers from that export but the runtime
from the editable worktree. Both layout cases failed the new import check. Give
the isolated pytest child the project root as its import path and keep the
independent origin and digest checks. Both then passed. Inverting the enrolment
answers failed all four mutation rows with the identity diagnostic between
passing runs. The joined tree passed 130 focused cases including property
discovery. Keep the separate phase probe as the held-claim witness.

Allow up to 3050 net code lines within the same fourteen modules for the
explicit source inventory and its negative controls. The prior 3000 allowance
did not include the requested list of 23 independent module names. The current
3019 lines preserve the reviewable list and unchanged report limit. This
amendment adds no production path, runtime dependency or physical claim.

## Joined qualification on 30 December

[Joined rows](../design/traversal-phase-joined-2026-12-30.json) cover
0eb79e947bb212b3869585dd9ddf5f9343236794. The 130 focused cases passed in
142.23 seconds. The receipt retains raw report digests and byte counts, removes
private paths and counts path lists. All 51 measured children matched the 23
Git source blobs by path and SHA-256. Two driver controls supply no source
evidence. The earlier receipt remains historical. The subsequent PR143 join at
b0f57e574739cb94a1fe1014ae3d74c9ddf339a9 changes only predecessor documentation.

Private tree 963ed2c03704e3f46c8208442af3946b576ef973 differed only in the
project configuration. All twelve controls passed before and after restoration
and failed with the planted change. They cover whole and fallback phases,
ancestry, extra walks, nested adapters, observer properties, event kind and
order, scope intervals, signed deltas and dropped or copied keyword arguments.
Changing the enrolment answers separately failed four of eight cases between
two clean runs. The initial child import mismatch failed both layouts.

The joined candidate passed the seven local gates with 4402 passes, 786 skips
and 11 snapshots. CodeScene checked all fourteen changed modules against the
parent. Two warnings in the integration difference concern files identical to
the parent. CI 52712906731 and Act 52712906714 passed. Assessment 8215199009
found no further source defect. Formal review and wider qualification remain
open. These measurements cannot establish service readiness or host cost.
