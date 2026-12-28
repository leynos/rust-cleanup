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
- [ ] Commit and publish this planning checkpoint; obtain a design challenge.
- [ ] M1c. Implement scoped observation and meaningful failure controls.
- [ ] Run ordered gates and publish the implementation milestone.
- [ ] Reconcile exact candidate assessments, required checks and formal review.

## Context and architectural fit

`Planner.snapshot` obtains the reusable inventory through activity. The
`GroupExecution` dispatcher constructs `AttemptPorts` and calls `run_batch`.
The batch invokes `attempt_group`. Under a real profile guard, `_checked`
consults `checks.detector_factory()` before relisting and removal. The default
factory takes a new `ProcActiveBuildDetector.snapshot` for each check. An
explicitly injected detector is intentionally fixed; do not change that public
testing contract or mistake it for the default production path.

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
