# Attribute discovery and whole-target traversal costs (4.2.2 M1d)

Status: planning; revision 1; 28 December 2026.

## Purpose and conformance basis

Complete the remaining host-free phase accounting required by roadmap 4.2.2 and
M1 of docs/design/concurrent-cargo-qualification-programme.md. The existing
process-phase slice qualifies ordinary inventories and guarded group work but
explicitly leaves whole-target checks unqualified. Before comparing workload
costs, distinguish discovery, fallback surveys, provenance enrolment, ordinary
inventory, whole-target activity rechecks and group revalidation. A repeated
necessary safety check must not be presented as a redundant planning traversal.
This slice changes qualification helpers only, with no product optimization.

The immediate predecessor is PR143, branch marathon-4-2-2-phases, exact head
1331ac201c239bbeedcfb08705df060f300d0131. Target that predecessor until it
merges. Its current production runtime predates the independent custody carry;
no new installed or integrated producer claim follows from this source slice.
Preserve ADR001 A1–A3, ADR002, design sections11–12, fixed whole-first plans,
unknown preservation and one invocation lock. No separate terms of reference
exists. The owner authorizes plans, implementation and review without a new
approval question. Agent launches and Daybreak connectors remain suspended.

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
- [ ] Publish planning checkpoint and obtain design challenge.
- [ ] Establish red tests, implement and qualify M1d.
- [ ] Complete gates, receipt, current assessments and formal review.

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

Planning only. No M1d acceptance or native result is claimed. Next execute the
reviewed tests and implementation, then carry stable upstream changes bottom up
when their review findings settle.
