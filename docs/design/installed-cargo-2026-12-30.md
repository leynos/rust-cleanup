# Installed Cargo recovery on 30 December 2026

The [case record](installed-cargo-2026-12-30.json) qualifies opt-in normal
operation for [roadmap 3.2.3](../roadmap.md) on the joined PR134 candidate. Its
source is `9825e6c152de6d1c42cbab1db81e4bef3c4edfb6`, with runtime tree
`85d20633f54b2292a5224a5911f37024fbc70127` and wheel SHA-256
`b316e0afb4f9a9b3622173e172f13ad9d145928435f3fe8af54e3dd52629c154`. The
[earlier result](installed-cargo-2026-12-28.md) remains on its own source.

## Admission and controls

The host had no configured build supervisor or Cargo overrides. Trials ran
serially under the shared test lock on Linux x86-64, XFS mount 678 with
relatime. The installation and verified Git export were private children of the
worktree build directory. The wheel used CPython 3.14.10 and Cyclopts 5.10.0.
Use the [integration plan](../execplans/marathon-134-integrated.md) and
[original procedure](../execplans/marathon-3-2-3.md) to repeat the work.

The seven local gates passed with 3658 passes, 813 skips and ten snapshots. The
separate required lanes used serial pytest with capture disabled. The pinned
cargo-sweep 0.8.0 run passed 46 tests including all twelve pristine
comparisons. The installed corpus run passed 49 tests in 56.24 seconds. Its
twelve copies and six controls all reported success. The per-unit copy lost six
expected entries even though upstream lacks that layout. A rewritten unread
group and ambiguous ownership each lost zero. Controls with a busy, missing or
unrecognized lock retained protected material while a separate eligible group
progressed.

Private replay against the verifier at `46a3c910` failed both quoted launcher
cases, including the spaced path, with seven passes. All ten current cases
passed, including the generated property. Incorrect source and wheel pins each
failed for the expected reason. The correct identity passed before and after
the workload and again after both refusals.

## Recovery and limits

The 17 recovery cases passed in 403.92 seconds. The independent receipt check
matched each version, command vector, layout, lock set, entry count and
teardown. Cargo ran offline with one build job and JSON compiler output. The
160 workload commands exclude version checks and probe executions.

- Cargo 1.96.0, 1.97.1, 1.98.1 and 1.99.1 used the legacy layout. Cargo
  1.100.1 used per-unit output. Each ran host, custom `acceptance` and explicit
  `x86_64-unknown-linux-gnu` profiles. Each side of cleanup ran build and check
  with `--all-targets`, test, then two builds with `--all-targets`. Ordinary
  recovery and fresh repeats preceded the additional offline clean and rebuild
  on the two newest host profiles.
- Those two versions also ran check, cleanup, check and first build. Both
  required locks remained present. The conditional `.cargo-artifact-lock`
  appeared only on build.
- Preview and disabled operation preserved the trees. Enabled operation
  removed 146 verified entries across the 17 retained targets. Each full
  workspace retained six hashed controls, including generated output. Counts
  include directories and make no claim about measured recovery.

Peak resident memory reported by GNU time was 119496 KiB. The largest sampled
target allocation was 97005568 bytes. Minimum sampled free space was
60239167488 bytes. Samples may miss peaks. All 17 case paths were absent after
teardown. After rechecking ownership and identities the controller retired the
export and wheel stage and verified both absent.

These results do not establish managed concurrency, pressure recovery, systemd
behaviour, release readiness or rollout. Later runtime changes need their own
installed evidence. Issue #80 and the upstream roadmap prerequisites remain
open.
