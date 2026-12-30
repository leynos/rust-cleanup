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
partition. Its unit remains vetoed even after a failed deletion. Each remaining
position either records a refusal or reaches one attempt under one exclusive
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
- [ ] EP-N3. Verify installed wheel provenance, command behavior, real Cargo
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
