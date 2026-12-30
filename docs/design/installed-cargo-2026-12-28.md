# Installed Cargo recovery on 28 December 2026

[Roadmap 3.2.3](../roadmap.md) tests the installed candidate in #134 against a
disposable workload. The [case record](installed-cargo-2026-12-28.json) pins
the source, wheel, interpreter, dependencies, comparator, Cargo tools, harness
and command sequences. This receipt concerns the opt-in candidate for
[issue #80](https://github.com/leynos/rust-cleanup/issues/80). It does not
exercise pressure recovery, concurrent writers or scheduled deployment.

## Candidate and scope

- Clean source `302026a687a01f533eab615edf5995c68c97ac5d`, wheel SHA-256
  `f50c7f8c2cb760f34ef290d2aa383785f9cd81d9bc574fb38bc363485f4ffb61`.
- Linux x86-64, XFS mount 978 with relatime, CPython 3.14.10 and
  Cyclopts 5.10.0. A private virtual environment loaded the installed
  distribution with an isolated home. There was no managed admission on this
  host. Each toolchain ran offline and serially with one build job.
- Use the [ExecPlan](../execplans/marathon-3-2-3.md) admission and stage
  checks before repeating the trials. The installed executable received the
  private config, verbose output and a single explicit project. Its preview,
  disabled sweep and enabled sweep ran in that order. Each trial started in
  normal mode with measured usage below 99%. Pressure entered at 99% and exited
  below 75%. Critical entry and exit were 100% and 90%. These fixture settings
  isolate normal operation on a busy host.

## What changed on disk

The wheel identity check passed. The pinned cargo-sweep 0.8.0 reference lane
passed 46 checks, including the twelve corpus comparisons. The installed
candidate passed all twelve corpus rows and six extra controls. The reference
cannot reclaim per-unit groups. Agreement on an empty selection would establish
nothing about that layout. The candidate requires complete ownership and
last-use evidence, including recent writes and owned directories even where
fingerprint access alone looks old.

All five Cargo versions ran host, custom profile and explicit target triple
builds. Each sequence used build, check and test, with a paired repeat before
and after cleanup. The two newest versions also ran a check-first trial. After
checking again, a full build added the conditional lock. The two newest host
profiles also completed a clean and rebuild.

| Cargo   | Observed layout | Completed cases |
| ------- | --------------- | --------------- |
| 1.96.0  | Legacy          | 3               |
| 1.97.1  | Legacy          | 3               |
| 1.98.1  | Legacy          | 3               |
| 1.99.1  | Legacy          | 4               |
| 1.100.1 | Per-unit        | 4               |

In each retained target the selected library had five-day-old evidence against
a two-day threshold. The disabled command and preview preserved the tree. The
enabled command removed the expected group. Across 17 cases the exact
differences contained 146 entries. The command never removed the whole target.
The record lists the planned anchor separately from the files and directories
actually removed. Recovery required the library to return. The full workspaces
kept the executable, libraries, example and generated output. A retained
unknown name guarded against over-removal.

An earlier 1.98.1 triple trial differed in the rewrite of `libprobe.d`.
Repeated builds without cleanup also varied. On this candidate, all observed
pairs agreed. Within each pair the oracle checks compiler product digests,
fresh records and file identities. Between pairs it permits different rewrite
sets only for verified `probe.d`, `libprobe.d` and `examples/demo.d` with
identical contents. That allowance grants no deletion rights. Build script run
units remain ineligible.

## Cost and teardown

The matrix ran 160 Cargo workload commands, apart from version queries and
executions of the built probe. The pilot passed in 20.22 seconds and the other
16 cases in 118.50 seconds. Peak recorded resident memory was 120,724 KiB. The
largest sampled case occupied 100,851,712 bytes. Minimum available space during
the matrix was 21,755,105,280 bytes. Samples can miss short peaks. Every case
and the owned stage were verified absent after teardown. No real agent
directory was a cleanup fixture.

## Evidence limits

The earlier wheel from `a6fd9745` preserved a possible active build in a 1.99.1
custom preview. The log could not distinguish a live holder from uncertain
inspection. The test stopped before requesting removal. Its fixture was
retained separately. On the joined head, check the preview snapshot even on a
veto and require complete correlated group events during mutation. Neither the
guard nor the expected selected set changed to obtain the passes.

Across the installed corpus and recovery lanes the command ran 105 times. The
record retains pre-clean identities, last-use samples and retained digests.
Fifteen altered records were rejected, including a duplicate case, an omitted
lock transition, inconsistent effects and missing teardown. The guarantee is
limited to the observed command and platform. Other mount modes, a full clean
racing removal, actual queued writers and service interruption require separate
witnesses.

## Repeat after integrating the guard fixes

The [second case record](installed-cargo-guards-2026-12-28.json) covers clean
source `95252b23f079bb2f01883f849e87a7f04e6af5e1` and runtime tree
`b9b2ead000c934319c0c8d8708e4e101bae50edc`. The wheel SHA-256 was
`ee1334073c499bd46047b5ab7462e8eebd3ae094d8dd30bbe3f64b169f05c9f4`. Identity,
46 reference cases and 18 installed corpus cases passed. All 13 legacy and four
per-unit workloads passed, including Cargo 1.99.1 and 1.100.1. The repeat used
160 Cargo workload commands and 105 installed cleaner invocations. The harness
confirmed 146 expected removals and rejected all 15 altered receipts.

The pilot took 9.48 seconds and the other cases took 112.98 seconds. Peak
recorded resident memory was 120,756 KiB. The largest sampled case occupied
101,478,400 bytes and minimum available space was 21,568,602,112 bytes. The
private case trees and installation stage were verified absent afterwards. The
same limits on concurrency, mounts and service evidence apply.
