# Extract the fixed reclaim-unit batch (3.2.1)

## Scope and decision

Review 8216579753 measured PR130 at 64f6a9c6 against PR129 f446057a. The 2,315
lines of code churn exceed the original 2,200 limit. The 92 configuration and
140 documentation lines fit their independent ceilings. The extra directed
cancellation and full-capacity tests must stay. Compressing the assertions
makes review harder. Increasing the budget is excluded. Retain the exact
internal unit dispatcher, guard handling and batch suite as a predecessor. This
creates another review and gate run but leaves room for the caller repair. Join
into PR130 by merge and retarget it without rewriting history. Preserve the
earlier scratch copies unchanged.

Base this work on PR129. Follow design sections 11.4 to 11.6 and ADR001
amendments A1 to A3. Leave CLI dispatch, cross-filesystem selection, outcome
projection and pressure to their existing PRs. The batch is an internal caller
of attempt_group, never an alternative remover. No live fixtures, installed
acceptance, changed deadlines, reordered groups or release here.

## Invariants and tests

A unit owns one finite sequence from a frozen plan. Each iteration consumes one
position. Refusal cannot increase the remaining positions. The sets of stopped
targets and profiles only grow, so interleaving cannot revive one. The outer
lease encloses every inner guard and is released on interruption. A secondary
release error can annotate the primary and must propagate when alone. Test busy
and uncertain leases, changed mappings, refusal followed by a sibling, failed
usage, the clock boundary, 512 busy positions, an interrupted real outer lease
and generated interleavings. The oldest slow group can still prevent progress.
This work makes no fairness claim.

## Execution and recovery

- [ ] EP-U1. Compare the three code blobs to 64f6a9c6. Update the inventory,
  layout and developer guidance. Check the guard and lease tests with pytest
  and the inventory enumeration. In a private copy forget a profile stop and
  require the interleaved or generated test to fail between passes.
- [ ] EP-U2. Check CodeScene and run make check-fmt, typecheck, lint, test
  with two workers under the shared lock, audit, markdownlint and nixie.
  Recount against PR129. Require hosted checks and source review. If a
  dependency changes, recheck identities and rerun affected cases. Keep PR130
  on its current base until the new predecessor is ready for adoption. Abandon
  a failed extraction without changing published history.

## Progress

The original plan and implementation remain accessible on PR130. This branch
starts at its published predecessor. The owner authorized the split within the
existing roadmap. No safety decision is reopened.
