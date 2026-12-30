# 1.2.3 A dry run leaves a fallback-admitted target's file access times alone

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE

Branch: `roadmap-1-2-3`, a layer of a stack over task 2.2.2. Its boundary is
`7536ccc`, exclusive. On 2026-12-27 the stack was replayed onto main; the
boundary is now the head of the layer below, `roadmap-2-2-2`, and commit names
in this plan are those of before that replay.

Roadmap item: `1.2.3` in `docs/roadmap.md`.

## Purpose / big picture

The age of an artefact group is judged from access times (design §11.7), and a
sweep is not to renew any by reading. The survey that admits a partially
cleaned target through the fallback reads three kinds of file, and at `d6b17ec`
only the fingerprint record asks the kernel to leave the access time alone.
Released code reads the others plainly too, but no released rule uses access
times: artefact ages exist only in the unmerged stack this branch sits on. Nor
do the reads in question date a group there (see `Surprises & discoveries`).
The fix is for the roadmap's criterion, and so that a later rule, or another
tool that reads output access times, is not misled. After this task the survey
renews no file's access time, and a witness on real Cargo output shows it.

## Constraints

- A kernel refusal (`EPERM`) on any of the reads leaves the target unexamined,
  as it does for the fingerprint record. (2026-12-27: this includes the holding
  marker inside a candidate. It dates nothing, but the criterion is every
  file's time, so an earlier narrowing to Cargo output is withdrawn.) For rustc
  output, incremental files and the marker this is stricter than the age rule
  needs. It errs towards keeping.
- The fallback admits and declines exactly what it did before. What that
  compares, and what it rests on, is in `Acceptance`.
- No widening of admission for the per-unit layout.
- Directory access times are outside the claim (see `Decision log`).

## Acceptance

| Criterion or constraint                                                    | Held by                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| -------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Roadmap: on real Cargo output every file's access time stays               | `test_cargo_witness_atime.py::test_a_dry_run_renews_no_file_of_a_fallback_target`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Roadmap: or the target's access-time evidence is reported unavailable      | `test_fallback_noatime.py::test_a_target_read_normally_supplies_no_group`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| A refusal on a read of Cargo output is noted for its target                | `test_fallback_noatime.py::test_a_refused_flag_is_read_normally_and_noted`, `::test_a_refusal_of_one_read_alone_is_noted`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| A refused holding marker is recognized, noted                              | `test_fallback_noatime.py::test_a_refused_marker_is_still_recognized`, `::test_a_refused_marker_inside_a_target_is_noted`; on its own marker, end to end: `test_holding_readers.py::test_a_refusal_on_a_candidates_own_marker_is_noted`                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Admits and declines as before                                              | `test_fallback_noatime.py::test_only_eperm_is_retried_without_the_flag`, `::test_a_refused_flag_leaves_the_sweep_as_it_was`, `::test_another_error_leaves_the_other_evidence_to_admit`; `test_fallback_discovery.py`, unchanged; `test_unread_evidence_properties.py::test_a_refusal_changes_no_decision_and_is_noted_when_it_happens`; the two differences: `test_holding_readers.py::test_a_marker_replaced_before_its_open_declines_unless_it_is_a_file`, `::test_a_candidate_that_is_a_holding_directory_is_declined` (refused and complete is asked of the survey, as discovery leaves a complete one out), `::test_a_marker_completed_after_discovery_passes_declines_the_target` |
| No widening for the per-unit layout                                        | the witness, which requires that layout to be declined                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| Directory access times are outside the claim                               | the witness: a directory's time moves and no group's last use does                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| No later reader opens a file of a target without the flag, in this process | `test_noatime_guard.py`, with the guard's controls in `test_open_guard_support.py`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| A file of evidence that cannot be read is warned of, once removed or not   | `test_unread_evidence.py::test_a_sweep_counts_the_files_it_could_not_read`, `::test_a_cache_file_that_fails_and_then_goes_is_still_unread`, `::test_a_session_that_cannot_be_searched_is_unread`; never written: `::test_a_cache_file_a_session_never_wrote_is_not_unread`; over file states: `test_unread_evidence_properties.py::test_each_target_is_warned_of_once_for_what_went_unread`                                                                                                                                                                                                                                                                                             |

"Admits and declines as before" compares the fallback's decline token, and for
a sweep the paths it deletes. The reads of Cargo output open with the flags
they had at `d6b17ec`, plus `O_NOATIME`. `EPERM` is retried without it, so it
decides the same. open(2) gives `EPERM` as the one error that `O_NOATIME` adds;
no other error is retried. A filesystem that answers the flag with another
error breaks that contract and lies outside this claim.

There are two deliberate differences. The first is the holding marker's open,
which also gained `O_NOFOLLOW` and `O_NONBLOCK`, and is followed by an `fstat`.
None of this changes what a regular file gives, so it counts only if another
process replaces the marker between the `lstat` and the open. Whatever is then
there and is not a regular file declines the candidate: a link is not followed
and the open fails with `ELOOP`, and a FIFO or a directory is an `OSError`
after the open. Before, a link was followed and a FIFO made the open wait for a
writer. The other two replacements are as they were: another regular file is
read and judged by its content like any marker, and a marker that is gone means
"not a holding directory". The other readers of the marker take the error as
any other: the walks skip the directory, the lock probe answers "unknown",
discovery counts a failure, and a removal or leftover records a failure for its
one target.

The second is that the survey now asks whether the candidate itself is a
holding directory, as it asks about each child. If by then it is one, or the
question fails (its marker cannot be read, or was replaced as above), the
candidate is declined as `fallback-unreadable`, whatever else the tree holds.
Before, the survey did not ask and admitted such a candidate on its evidence.
In a sweep only a candidate that changed after discovery looked at it can
differ, since discovery leaves a complete holding directory out and does not
offer one it cannot ask about. It is accepted: asking is what notes a refusal
on the candidate's own marker, a complete marker says that a removal owns the
directory, and the difference only ever keeps.

The other reads open with the flags they had, but for one: the provenance store
now asks for `O_NOATIME` too, through `DISCARD`, and `EPERM` is retried, so it
reads the same bytes.

## Tolerances (exception triggers)

Net lines from `d6b17ec`, excluding this file: production 90, tests 450,
documentation 90, configuration 5; 16 files. Also stop when an existing test
needs a changed assertion, or a gate fails after three attempts.

## Every open of a file inside a target

Found by reading every `open`, `read_prefix` and `opened_regular` in
`rust_cleanup` on 2026-12-26.

| Where                                       | What                                     | How at `d6b17ec`                 | Change                                 |
| ------------------------------------------- | ---------------------------------------- | -------------------------------- | -------------------------------------- |
| `cargo_artefacts._holds_fingerprint_record` | fingerprint `.json`                      | `O_NOATIME`, refusal noted       | none                                   |
| `cargo_artefacts.has_rustc_output`          | `deps/*.rmeta`, then `deps/*.d`          | plain read                       | `O_NOATIME`, refusal noted             |
| `cargo_artefacts._holds_session`            | incremental `dep-graph.bin`, query cache | plain read                       | `O_NOATIME`, refusal noted             |
| `holding.is_holding`                        | the tool's marker in a holding directory | plain `Path.open`                | `O_NOATIME`; refusal noted by survey   |
| `cargo_locks._lock_state`                   | `.cargo-lock`, `.cargo-build-lock`       | `os.open`, `flock`, nothing read | none: no read, so no access time moves |
| `durability` (real runs)                    | writes the holding marker; syncs         | write and directory descriptors  | none: nothing read                     |
| `atime_mounts`                              | the target's mount identity              | directory descriptor             | none: nothing read                     |

Removal (`shutil.rmtree`, the holding renames) reads no content. Git is asked
`rev-parse`, `check-ignore` and `ls-files`, which moved no time in a probe. The
remaining opens are of files outside targets: state, receipts, leases,
configuration, manifests, `/proc`, and the provenance store, which uses
`opened_regular`.

The guard against a later silent reader has two parts. `read_prefix`,
`opened_regular` and the four `cargo_artefacts` readers take the notices as a
required argument; a caller outside a target passes `DISCARD` by name. And a
test records every `open` of a file below a target, through `os.open` (a name
relative to `dir_fd` included), `io.open` and `builtins.open`, in a dry run and
in a real run, each over two kept partial targets, one that the real run
removes, and a marked one. It requires `O_NOATIME` of each open but the lock
files', and that it saw a fingerprint record, a `.rmeta`, a `.d` (only read in
a target with no `.rmeta`), an incremental file and the holding marker. That
the notice reaches the recorder is shown for each kind of read by refusing the
flag for that kind alone, the marker inside a candidate included.

On a dry run the only files in a target that are read are the evidence files,
which the fallback survey reads with notices, and the markers of holding
directories, which discovery, `classify`, the activity and inventory walks and
the lock probe read without one; the survey reads every such marker of a
candidate it admits, its own included, so a refusal is noted there. The
inventory and preview otherwise only `stat`, the lock probe reads nothing from
a lock file, and a target the base rule admits is not surveyed, so a refusal on
a holding marker inside one is reported nowhere; that is outside the criterion,
which is about fallback targets.

## Limit: Cargo's per-unit layout

The fallback looks for fingerprints in `.fingerprint/` and outputs in `deps/`.
Cargo's per-unit layout has neither, so a partially cleaned target of that
layout may not be recognized; it is then kept. Probe of 2026-12-26:
`cargo build` of the witness crate, root metadata removed, directory ignored by
Git, every entry's `atime` 10 and `mtime` 5 days old, then `--dry-run`.

| Cargo   | Layout   | Fallback                                   | Files whose `atime` moved | Directories |
| ------- | -------- | ------------------------------------------ | ------------------------- | ----------- |
| 1.94.1  | legacy   | admitted                                   | 3                         | 13 of 13    |
| 1.96.0  | legacy   | admitted                                   | 3                         | 13 of 13    |
| 1.97.1  | legacy   | admitted                                   | 3                         | 13 of 13    |
| 1.98.1  | legacy   | admitted                                   | 3                         | 13 of 13    |
| 1.99.1  | legacy   | admitted                                   | 3                         | 13 of 13    |
| 1.100.1 | per-unit | declined, `fallback-insufficient-evidence` | 1                         | 16 of 16    |

The three files are `deps/*.rmeta`, its hard link `metadata.rmeta` in the
incremental session, and the session's `dep-graph.bin`; per-unit moved only the
last.

## Milestone `EP-M1`: the fix and its witness

One milestone.

1. Red. In `tests/test_fallback_noatime.py`, the open guard above, which fails
   at `d6b17ec`. Beside it the consequence: a second dry run plans an old group
   as the first does. That one passes at `d6b17ec` (see
   `Surprises & discoveries`); it guards the fingerprint read, and fails when
   that read is made plain.
2. Green. The changes in the table. `unheeded` and a public `open_read` move to
   `bounded_reads`.
3. Witness. `tests/test_cargo_witness_atime.py`, one case per toolchain of
   `docs/design/cargo-lock-matrix.json` that has a certified row.
4. Documents: design §11.7, the users' guide's fallback section, the roadmap
   success line and a line under 6.2.1.

## Verification plan

The witness builds with real Cargo, removes the root metadata, ignores the
directory in Git, and sets every entry's `atime` 40 and `mtime` 35 days old
from a list of paths made beforehand, since listing moves a directory's time.
It then only calls `lstat`.

- Positive control: a file aged the same way, read normally, must move, or the
  case cannot witness (it fails in `required` mode).
- Two dry runs. On a legacy toolchain the target is admitted and the preview
  plans the same groups both times. On the per-unit one it is declined.
- No file's `atime` or `mtime` moves.
- Some directory's `atime` did move, and each group's last use, computed by the
  production inventory before and after, is the same. This is what makes it
  safe to leave directories out.

It is named `test_cargo_witness_*`, so `make cargo-witness` and the
`cargo-witness` workflow run it on every certified toolchain; the default
`make test` skips it. The workflow's paths gain `bounded_reads.py`,
`cargo_artefacts.py`, `fallback_survey.py`, and `holding.py`. The existing
`atime-witness` target is unchanged and runs in no workflow.

Limits: `EPERM` for another user's file is simulated by refusing the flag in
`os.open`, since that needs a second user. A filesystem that accepts the flag
and ignores it is not detected. The witness covers the mount it runs on, and
runs dry runs; on a real run only the guard on synthetic trees speaks.

## Conformance basis

Design §11.7 and §4.1; roadmap 1.2.3.

## Risks

- A marked target is not surveyed, so the open guard covers partial targets.

## Progress

- [x] 2026-12-26: probe, opens listed, plan written.
- [x] 2026-12-26: `EP-M1`. Net lines: production 24, tests 360, documentation
      16, configuration
  4; 17 files. The 17th file was granted at review.
- [x] 2026-12-26: review fixes to the open guard and the developers' guide.
- [x] 2026-12-26: read through against the code. No test failed when a rustc
  output or incremental read stopped passing the notice on; each now has a
  case, and each fails when its read passes `unheeded`. Net lines since
  `d6b17ec`: production 24, tests 500, documentation 19, configuration 4; 19
  files, over the limits of 450 test lines and 16 files through review's
  additions.
- [x] 2026-12-26: the new witness passed on the five certified toolchains;
  `make cargo-witness` selected for 1.99.1 (94 passed) and 1.100.1 (106 passed,
  2 skipped); `make atime-witness` (20 passed). A whole `make cargo-witness`
  was stopped unfinished; CI runs it per toolchain.
- [x] 2026-12-26: replayed above 2.2.2 (`23e0698`). The users' guide section
  "The artefact preview" now says that a dry run renews no file's access time,
  with its exception, and 2.2.2's plan says the same of every evidence file.

- [x] 2026-12-27: five points of assessment `rc-116-execplan-1`. The open
  guard now records a name relative to the working directory; a cache file is
  looked for before it is read, so a failure is reported even if the file then
  goes; the witness compares the recently modified file too; the users' guide
  names the ignored request and the privileged process; this plan gained
  `Acceptance`.
- [x] 2026-12-27: net lines from `7536ccc` after those five points: tests 640,
  production 40, in the same 26 files. The added test lines are the
  assessment's cases.

- [x] 2026-12-27: three points of assessment `rc-116-execplan-2`. The survey
  notes a refused holding marker; the claim about other errors rests on
  open(2); the open guard compares the path really opened. The developers'
  guide no longer lists the witness workflow's paths.

- [x] 2026-12-27: assessment `rc-116-execplan-3` and two pre-merge rows. A
  marker swapped for a link has a regression test; two properties cover the
  unread warning and refused reads; 2.2.2's plan keeps its constraint and gains
  an addendum.
- [x] 2026-12-27: a marker replaced by a FIFO was read as empty, so its
  directory was not taken for a holding one. It now declines, with a case for
  each replacement.

- [x] 2026-12-27: net lines from `7536ccc`: tests 983, production 50, in 29
  files, against the last grant of 640, 40 and 26. The test lines are review's
  cases, over a fifth more than that grant.

- [x] 2026-12-27: assessment `rc-116-execplan-4`. The marker claim is limited
  to replacements that are not regular files, `is_holding` requires its notice,
  and design §11.7 describes the marker's open.

- [x] 2026-12-27: assessment `rc-116-execplan-5`. The survey asks about the
  candidate's own marker as about a child's, so a refusal there is noted and a
  root that holds by then is declined. `structural_veto` is left as it is: no
  dry run calls it, only enrolment and the re-check before a deletion.
- [x] 2026-12-27: granted by the desk, up to 1,100 test lines, 75 production
  lines and 42 files. As built from `7536ccc`: 1,097, 62 and 41.

- [x] 2026-12-27: assessment `rc-116-execplan-6`. The root check's change of
  decision is named in `Acceptance` and has its cases; the users' guide, design
  §11.7 and `is_holding` say the same about a replaced marker. Each of four
  planted faults (the `|=`, the `except`, the two open flags) failed a case.
- [x] 2026-12-27: granted by the desk, up to 1,250 test lines. As built from
  `7536ccc`: 1,202 test lines, 62 production lines, 41 files.
- [x] (2026-12-27) Replayed onto main with the stack. The inventory covers 84
  generated properties, main's three among them. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` pass.
  `test`, on four workers (`PYTEST_XDIST_WORKERS=4`): 2,644 passed, 533
  skipped, and 4 real sweeps ended with status 3 on a host whose disk was over
  the pressure threshold; their files pass with `--basetemp` on tmpfs.
- [x] (2026-12-27) On the replayed code, `tests/test_cargo_witness_atime.py`
  and `tests/test_atime_evidence.py` with `RUST_CLEANUP_CARGO_WITNESS=1`: 25
  passed, none skipped.

## Surprises & discoveries

- The existing dry-run witness passed because it compared fingerprint files
  only.
- The renewals the fix removes date no group. A group's last use is its
  fingerprint directory's immediate children and its own directories
  (`contracts.UseEvidence`), so renewing a `.rmeta` or `dep-graph.bin` does not
  keep a group young. The first report of this task said it did; the test of
  the consequence passing at `d6b17ec` showed otherwise. The one read that
  could, the fingerprint record, already asked for `O_NOATIME`.

- The witness was shown failing on the production code of `d6b17ec`, on all
  five toolchains.
- At review on 2026-12-26 the open guard was found to miss `builtins.open` and
  names relative to `dir_fd`. Each now has a case in which a reader in the test
  opens that way and is noted as renewing.

## Decision log

- 2026-12-26, desk: the roadmap's "every access time" is narrowed to every
  file's access time. Listing a directory renews its access time, as any `ls`
  does, and no rule reads it: last use is a file's `atime` or `mtime`, or a
  directory's `mtime`. The alternative was to open every listed directory with
  `O_NOATIME` in five readers, for no change in any decision.
- 2026-12-26, desk: the per-unit limit is recorded, not fixed here.
- 2026-12-26: 17 files against a tolerance of 16. The seventeenth is
  `tests/test_leftovers.py`: it refused an unreadable marker through
  `Path.open`, which the marker read no longer uses, so it now refuses through
  `os.open`. Its assertions are unchanged.
- 2026-12-26, desk: 500 test lines against 450, and 19 files against 16, are
  granted. Both come from review's additions: the open guard's cases and the
  refusal case for each kind of read.
- 2026-12-27, desk: the holding marker stays opened without following a link.
  It is safer than the old open. A marker replaced between the look and the
  open by anything but a regular file declines the candidate; another regular
  file, or none, is treated as before (see `Acceptance`).
- 2026-12-27, desk: 26 files and the test lines from splitting the open guard
  and the warning's cases into modules of their own are granted as they stand.
- 2026-12-27, desk: 983 test lines, 50 production lines and 29 files are
  granted, and up to 1,010, 65 and 40 for the round that requires
  `is_holding`'s notice. As built from `7536ccc`: 1,011 test lines, 62
  production lines, 41 files; one line and one file past that, within a fifth
  of it.

- 2026-12-26: replayed above 2.2.2's warning for unread files, which now
  covers all the survey's reads. `ReadNotices` carries both notices, `unread`
  and `renewed`, and a caller outside a target passes `DISCARD`, or `unheeded`
  to `open_read`. A session's cache file that does not exist is not counted.
  The open guard moved to `tests/test_noatime_guard.py` and the warning's cases
  to `tests/test_unread_evidence.py`, to keep each module within 400 lines.

## Outcomes & retrospective

The survey and the marker read renew no file's access time, and real Cargo
output shows it. The witness that existed had compared fingerprint files only;
comparing every file found the fault. The first account of its harm was wrong,
and a test of the consequence showed it.

## Review return: mount preconditions and wording, 29 December 2026

Formal review of `ebc5a56cb306a945cdd01dbc507c8045d5964b36` against
`9b77cdb568d374c3fb83c19420084f0ee8fa0716` identifies two bounded repairs. The
marker documentation should say the tool's marker. The real atime witness
checks moving file time but also requires moving directory time later; on a
nodiratime mount that missing precondition fails the witness instead of
skipping when optional. Check a separately owned directory's access time before
building Cargo. A non-moving directory skips in optional mode and fails with a
named directory-time diagnostic in required mode. Keep the existing file-time
probe.

Use deterministic injected lstat observations over private control paths to
model moving file time with stationary directory time. Both optional and
required cases must fail against the old helper before repair, then reach the
correct skip/fail outcome after it. A positive supports both observations.
These unit controls do not qualify an actual nodiratime mount. The required
real-Cargo workflow must still execute on a natively witnessed supported mount.
No local or shared-host native compiler is authorized by this repair.

The source sweep finds the existing _require_moving_times helper owns the
precondition and mode policy; extend it rather than add a generic filesystem
port. There is no production runtime or predicate change. Keep file sizes
below400lines and this repair below100net test lines across two modules and
100documentation lines across the two existing plans. Commit this reviewed
checkpoint first, implement the specific regressions, then run all ordered
local gates and applicable hosted Cargo witnesses before publishing the final
repair. Preserve original refs and the immediate predecessor; do not restack
descendants while this review round is active.

The separate Domain Architecture warning requests a broad reader refactor.
Disposition request RC116-DOMAIN-DISPOSITION-20261229 explains why the named
Path-based functions already are filesystem evidence adapters and the byte
predicates remain pure. Await a specific causal defect or a corrected
disposition; do not silently remove required renewal notices or alter accepted
A2 failure semantics to satisfy that generic structural request. Current formal
review, affected assessments and pre-merge rows must clear before merge.

The old helper fails both new stationary-directory controls: optional and
required each return without observing the directory. The repaired helper
probes both owned paths and applies the existing skip/fail mode policy with a
directory-specific diagnostic. Both negative and both moving-time positive
controls pass, and type checking passes. These four deterministic unit cases
simulate observations; they do not claim native nodiratime qualification. The
original real-Cargo witness remains mandatory on a supported mount.

The final repair passes all eight ordered local gates at tree
`81d3a11c86dd727c2be7257c6c89e0cc33184421`:2,663 tests,562 explicit
optional/native skips and six snapshots. The four precondition unit cases pass;
the two stationary-directory cases fail against the original helper before
repair. Red log SHA-256 is
`6116407a3ea6206ad93f09863b437eacb833ae4e1b2a62283760442222f370eb`. Production
modules remain byte-for-byte unchanged from the reviewed ebc5a56c source. Only
the owned witness precondition and marker wording change.

Response8169430010 withdraws the Domain Architecture warning and broad reader
rewrite after checking the existing filesystem-adapter boundary. Preserve the
explicit notices and marker-error contracts. The response does not itself
update the saved row or formal approval state; reconcile both after publishing
the actual inline repairs. Required hosted Cargo witnesses, affected current
assessments and formal re-review remain pending before merge. Do not claim the
deterministic mount model as native nodiratime qualification.
