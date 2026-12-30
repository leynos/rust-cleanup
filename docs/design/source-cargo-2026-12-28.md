# Cargo source regressions on 28 December 2026

The [3.2.3 M4 regression gate](../execplans/marathon-3-2-3.md) exercised the
checkout at `79b181ee28bc5cac3d4e3b2db68279126805770a`. Across 11 source
modules, 693 distinct cases passed and two deliberately skipped. The
[series record](source-cargo-2026-12-28.json) binds the Git trees, collection,
selectors, outcomes, timings and log digests. The
[installed wheel](installed-cargo-2026-12-28.md) came from a later revision,
`302026a6`. Its pressure integration changed the runtime, including how a
failed recording callback is handled during interruption. These results apply
only to the earlier source. They cannot certify the later runtime.

## What the cases establish

- All 15 production attempt cases passed. Cargo 1.96.0, 1.97.1, 1.98.1 and
  1.99.1 used the legacy layout. Cargo 1.100.1 used the per-unit layout. Each
  ran `build --all-targets`, `check --all-targets` and `doc`. The witness
  required a non-empty eligible set, exercised a complete removal, restored the
  original tree and refused each successive removal in turn. It checked the
  confirmed prefix, surviving suffix and ordinary recovery. These 15 cases are
  separate from installed command trials.
- All five build script run-unit controls reproduced missing generated
  output and exit 101 even after a source edit. A syntax error alone failed the
  diagnostic predicate. Preserve the run-unit veto.
- Other cases exercised profile guards, running programs, commands that
  use no tested lock, fallback access times, configuration, revalidation, late
  locks and clean interleavings. Cargo 1.94.1 supplied one unsupported lock-set
  control outside the five certified rows. The clean observations establish no
  general exclusion of concurrent full cleans.
- The [lock matrix](cargo-lock-matrix.json) adds `run` and
  `build --release` only for 1.100.1. In the required-lock test both host rows
  passed. Both extra `--target` variants were explicitly skipped by
  `test_required_locks_exclude_the_command`. No triple evidence is claimed for
  these two variants.

## Admission and reconciliation

Each series used a clean source preflight and one serial pytest session. The
host had no detected managed build launcher or supervisor. The fixture used
offline Cargo inside its own worktree. Serial pytest does not bound compiler
parallelism within a build. The toolchain labels come from the source harness.
Full compiler version output, binary digests and peak fixture sizes were not
preserved by this lane. Do not borrow them from the installed receipt.

The source driver ran `make cargo-witness` with each recorded selector. The
private admission hook required at least 12 GiB free and less than 99% used
before every case. It recorded the admitted ID and available bytes. The
following exits matter when reconciling the record.

- After 23 of 70 removal cases, capacity admission stopped pytest with
  status 3. Make and the second wrapper returned 2. This was a test admission
  stop, unrelated to the cleaner's unresolved-pressure status. A fresh
  preflight admitted the remaining 47, starting at the deferred 1.97.1 build.
  The two admitted sets were disjoint.
- The third wrapper returned 1 before the configuration series because an
  extra 2 GiB start margin below 99% was unavailable. The last wrapper used a 1
  GiB start margin. The per-case limits stayed unchanged.
- The matrix Make invocation exited 0 with 298 passes, two skips and 395
  deselections. The last wrapper returned 1 because its summary check expected
  300 passes. The independent check matched each admitted ID to its exact
  result and both skipped IDs to passing host controls. Across all series every
  collected ID had one terminal result. The 47 resumed cases are counted once.
  ID digests use ordered UTF-8 node names with a line feed after each name.

## Resources and teardown

The nine timed Make calls totalled 3,303.78 seconds excluding pauses. Maximum
reported resident memory was 225,280 KiB. The lowest free-space sample at an
admitted case was 20,790,910,976 bytes. Samples do not bound usage between
cases. The source witness directory was empty at verification. Separate
teardown checked ownership, mount boundaries, expected contents and lock
availability, then confirmed all nine private pytest roots absent.

## Repeat after the guard changes

The [new series record](source-cargo-guards-2026-12-28.json) pins
`95252b23f079bb2f01883f849e87a7f04e6af5e1`. It records 693 passes and two
explicit triple-profile exclusions across all 695 distinct cases. The matching
host rows for Cargo 1.100.1 run and release build passed. Eight altered records
were rejected, including a missing host control.

The first 130 cases completed before the host restart. The interrupted removal
case was retained. A fresh worktree on the same commit completed 70 removal,
145 guard and holding, 50 configuration and 300 matrix cases. The matrix
stopped for capacity after 136 passes and two skips. Its partial record was
retained and its session temporary tree removed after validation. Unused
verification environments from this run were retired. The complete 300-case
matrix then passed with its two declared exclusions. The record retains
separate mount observations, minimum free space, command selectors, exact case
membership, timings and hashes for each session. No interrupted or
capacity-stopped attempt is credited as a complete series.
