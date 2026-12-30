# Combined policy interactions on 30 December 2026

The [serial record](combined-matrix-2026-12-30.json) binds the integrated
candidate at `ffd1dda1` to its runtime and tests. Merge `8b43f3cf` carried the
[installed Cargo candidate](installed-cargo-2026-12-30.md) at `811c9510`. The
[earlier run](combined-matrix-2026-12-28.md) predates normal observations.

## What changed

A normal group attempt now consumes a usage observation even after a refusal
inside removal or a partial failure. A lost observation stops further work on
that filesystem and withholds the mode update. Only measured pressure or
critical recovery can yield unresolved pressure. Neither a pre-entry veto nor a
normal whole-target deletion earns credit for a group observation.

The 89 rows witnessed all 622 setup pairs and 992 of 1214 execution pairs. The
new reachable pair is normal mode with loss of the reread. Independent
enumeration covered 297 reachable pairs in the reduced model. The remaining 222
pairs have 15 exclusion reasons. Single rows account for 116 setup and 299
execution pairs with no second witness. The 53 other cases include ordered
interruption checks in both layouts. An unlink can take effect without a
confirmed return. The observed missing member and the reported completed prefix
then differ.

## Reproduction and limits

Use the
[serial commands](../developers-guide.md#verifying-combined-policy-interactions)
with a fresh output path. The source file contains the three lines from
`git rev-parse HEAD HEAD:rust_cleanup HEAD:tests`. All 29 process controls and
142 cases passed. The collector reported exactly the expected nodes, one pass
per phase and two names for the same completed receipt inode. The membership
digest hashes the sorted node array as compact JSON without a final newline.

In a private copy, dropping a sole witness, omitting the normal reread and
moving it before removal each failed between passing controls. The separate
`make verify-contracts` run confirmed 33 bounded clauses, refuted the expected
counterexample and identified the unsatisfiable control. The two-worker suite
passed 3822 tests with 813 skips and ten snapshots. The checkout was on XFS
with relative access times. Injected mount, pressure and participant histories
do not qualify native filesystems, actual disk pressure or concurrent
Buildlimits writers.

## Exceptional-path check

The timeline and contract modules passed 22 separate tests outside the serial
manifest. The original six interruption cases accepted an early reread in both
layouts. The revised cases require one delivered disposition, an outer lease
that still refuses a shared holder and free inner profile locks at the second
reading. Moving that read ahead of removal failed all six cases between passing
runs. The serial assignment and both pair witness digests were unchanged. These
checks cover injected cancellation inside the remover.
