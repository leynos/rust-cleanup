# Combined policy interactions on 28 December 2026

The [compact receipt](combined-matrix-2026-12-28.json) identifies the staged
source tree over the 4.2.1 planning commit. Documentation followed the run. The
test and runtime tree identifiers allow comparison after integration. The
serial commands ran on x86-64 Linux with CPython 3.14.10. Temporary test trees
used the private user runtime directory. The checkout used XFS with relative
access times. Injected mount classifications and usage histories provide no
native mount or disk-pressure qualification.

## Interpreting the counts

The
[serial commands](../developers-guide.md#verifying-combined-policy-interactions)
passed 29 process controls and 142 cases with exactly one passing setup, call
and teardown each. The 89 matrix rows cover all 622 input pairs across 66 axis
pairs. A disabled or refused stage cannot earn credit for a later action. Of
1,214 possible execution pairs across 120 axis pairs, 991 were reachable and
witnessed. The receipt assigns each of the other 223 pairs to one of 15
exclusion reasons. Of the covered pairs, 116 input pairs and 299 execution
pairs had only one witness each. Removing even one row can therefore matter.
The membership digest binds the node file. The separate witness digests bind
the identities of the rows supporting each pair.

The 53 additional cases include directed refusals and retries, partial failure,
lost usage readings and a generated comparison of two fresh forests. The
comparison checks the mutating commands' own frozen selections. A stronger veto
must reduce the actual removal set for the selected unit. Three explicit
examples supplement eight bounded generated examples. A separate bounded
comparison checked 24,576 projections and 49 histories.

## Controls and limits

Moving a reread before removal failed the timeline oracle even with identical
readings. The sibling beyond the configured roots was removable when the scope
was deliberately widened. Releasing the outer lease too soon and suppressing
the mtime disturbance each failed in both layouts. The Make controls rejected
reused output and dangling links even when pytest could exit successfully
without configuring the plugin.

The ordinary two-worker run initially rejected a custom timeline object in a
worker report. Only the serial collector now receives the rich payload. All 92
tests in the affected module then passed with two workers. The serial run
independently checked exact membership and event counts.

These results exercise disposable fixtures and injected histories. See the
[installed Cargo receipt](installed-cargo-2026-12-28.md) for the separate
command boundary. Repeat the matrix when integrating custody fences, before
qualifying concurrent writers. The finite checks cannot establish universal
race freedom.

## Replay after the guard changes

The [second receipt](combined-matrix-guards-2026-12-28.json) covers the staged
merge with `95252b23` after the updated removal, guard, policy and persistence
checks reached the suite. The runtime tree changed to
`b9b2ead000c934319c0c8d8708e4e101bae50edc`. All 29 controls and 142 cases
passed again. The node manifest, pair classifications and per-pair witness
digests matched the first run. No custody states are included in either
denominator.

## Pending custody after the guard merge

The [custody receipt](combined-matrix-custody-2026-12-28.json) records the
staged suite on parent `823307d2`. All 29 publication controls passed. All 101
generated and 57 directed cases completed setup, call and teardown. The
expanded universe covers 656 setup pairs and 1,053 reachable execution pairs.
The receipt partitions the other 258 pairs by exclusion reason.

Four directed cases isolate a pending custody link as the only veto at planning
or at exclusive acquisition, in each layout. They check both same-unit groups,
an independent successful deletion, the untouched shared container, a young
sibling and an outside project. Clearing the fence does not expand that
invocation's fixed plan. A fresh invocation must acquire the right unit and
reclaim both eligible groups. These are real registry operations on synthetic
trees with scripted usage and writer activity. They establish no result about a
live supervisor or concurrent Cargo.
