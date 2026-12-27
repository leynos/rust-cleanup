# 1.2.2 Record the upstream comparison corpus and workload baseline

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE (2026-12-24)

Branch: `roadmap-1-2-2`, stacked on `roadmap-1-2-1`.

Roadmap item: `1.2.2` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` will later remove old build units from a Cargo target that stays
in use. A *unit* (or *group*) is the set of files for one compiled item, named
by a 16-digit hexadecimal *hash*; Cargo records it in a *fingerprint*
directory. The established tool cargo-sweep chooses units by *access time*
(`atime`, when a file was last read). The design here also counts *modification
time* (`mtime`). Before any code chooses units, this task records, as data a
test can check:

1. what cargo-sweep 0.8.0 selects from known trees, and every way the design's
   rule differs;
2. what access times really do on common Linux filesystems and mount options;
3. what today's sweep costs on a tree like many parallel agents produce, so
   later work can be compared with it.

The command's behaviour does not change. A maintainer can run one command and
see the corpus and the access-time records reproduced or refuted.

### The question about just-written units

Can a unit that was just written have only old access times? **Yes.** A probe
on an XFS `relatime` mount (2026-12-24) backdated a file five days, rewrote it
in place without reading it, and found its `atime` still five days old and its
`mtime` current. Cargo rewrites fingerprint files in place. Then:

- the *access-time rule* (cargo-sweep: newest `atime` among the fingerprint
  directory's files) calls the unit old and selects it;
- the *last-use rule* (ADR 001 amendment A2: newest `atime` or `mtime` of those
  files and of the unit's own directories) calls it recent and keeps it.

The probe shows the filesystem permits it. It does not show how often Cargo
produces it, because Cargo reads some files before rewriting them, which
refreshes `atime` under `relatime`. `EP-M2` measures that: see INV-WRITTEN.

## Constraints

- No inventory, selection, or deletion code in `rust_cleanup/`, and no change to
  the command. If a production change is needed, stop.
- Nothing privileged runs on a developer's machine. Mount cases need their own
  variable, `RUST_CLEANUP_MOUNT_WITNESS=1`, require root or passwordless `sudo`
  on a GitHub-hosted runner (`RUNNER_ENVIRONMENT=github-hosted`), and otherwise
  skip, saying why. With the variable set on such a runner and no root, they
  fail.
- No user namespaces, and nothing that asks the user to mount anything.
- cargo-sweep is the pinned build in `build/cargo-sweep/`, never one on `PATH`.
  It is only run with `--dry-run`, only on trees below `build/`, and with
  `CARGO_TARGET_DIR` set to that tree, because it asks `cargo metadata` where
  the target is and a user's configuration could point it elsewhere.
- Measurements that delete (the baseline sweeps for real) run only on a tree the
  harness created below `build/`, with private XDG directories. The generated
  tree is passed as the only scan root, and the harness refuses to start if the
  resolved configuration names any other, so a user's own rust-cleanup settings
  cannot widen it.
- cargo-sweep is compiled into a target directory below `build/`, removed
  afterwards; the shared Cargo registry cache is kept.
- Timing and memory are recorded as observations. No test or gate asserts them.
- Python 3.14, standard library only; no file over 400 lines. The text is
  public: no host names, user names, or private paths, including in recorded
  machine descriptions.

## Tolerances (exception triggers)

Measured as net lines (`git diff --numstat`) against the milestone's start,
excluding this file. *Test and harness* is Python under `tests/`; *data* is
JSON; *configuration* is `Makefile`, `pyproject.toml`, and workflows;
*documentation* is other Markdown.

| Category         | `EP-M1` | `EP-M2` |
| ---------------- | ------- | ------- |
| Production code  | 0       | 0       |
| Test and harness | 720     | 3,000   |
| Data             | 350     | 300     |
| Configuration    | 100     | 150     |
| Documentation    | 90      | 140     |
| Files            | 9       | 25      |

Each limit includes about a quarter for review fixes. They are deliberately
generous against the first estimate: 1.1.2 raised production from 300 to 420
lines and overran tests (400 planned, 549 used), and 1.2.1 raised tests from
700 to 900 and ended at 897. Also stop and report when:

- a new runtime or Python test dependency is needed;
- cargo-sweep's selection differs from the design's in a way no label explains;
- a witness contradicts ADR 001 or design §11 (record it; do not adjust the
  rule);
- a gate still fails after three attempts.

## Risks

- Risk: hosted runners refuse a loop device or a filesystem. Severity: high.
  Likelihood: low. Mitigation: the first `EP-M2` commit is a workflow that only
  makes and mounts the images; if it fails, stop.
- Risk: `relatime` behaviour after backdating differs from natural ageing,
  because `utime` also sets the change time, which cannot be backdated.
  Severity: medium. Likelihood: certain. Mitigation: ages of five days, past
  the kernel's one-day refresh, behave alike; say so beside the records.
- Risk: cargo-sweep reaches outside the throwaway tree. Severity: high.
  Likelihood: low. Mitigation: `--dry-run`, explicit target, and the harness
  refuses any reported path outside the tree.
- Risk: recorded times depend on the machine. Severity: low. Mitigation: they
  are observations with machine, kernel, tree shape, and repeat count.
- Risk: the classifier written for the tests and the one roadmap 2.1.2 writes
  drift. Severity: medium. Mitigation: 2.1.2 must run the same records.

## Progress

- [x] (2026-12-24) Reconnaissance and first draft.
- [x] (2026-12-24) Plan approved with changes.
- [x] (2026-12-24) `EP-M1` corpus, pinned cargo-sweep, and rule comparison. The
  witness reproduces all recorded selections. Seeded faults failed it: `>` for
  `>=` in the age rule, one removed label, and one changed age.
- [x] (2026-12-24) Merged the 1.2.1 assessment repairs; the mount-image probe
  passed on ext4, XFS, and btrfs.
- [x] (2026-12-24) Mount classifier, access-time record, and baseline written;
  the mount job reproduces the record on every mount.
- [x] (2026-12-24) Design §11.7, roadmap tick and D6, developers' guide.
- [x] (2026-12-24) `EP-M2` access-time records, mount job, and baseline.

## Surprises & discoveries

- The design pins cargo-sweep "0.8.0 at commit `94a7cf0`". The crate published
  as 0.8.0 was built from commit `82f42d3`, three commits earlier. The
  difference is one log message and the wording of the final report; selection
  is identical. See D2.
- cargo-sweep keeps a unit whose age is *less than* the limit, so a unit exactly
  at the limit is selected, as in the design's rule.
- cargo-sweep selects every hashed entry whose hash is not kept, including
  outputs with no fingerprint at all. The design preserves those.
- Roadmap 2.1.2's success criterion already requires that a fallback-admitted
  sweep leave access times unchanged or report them unavailable. It does not
  name `O_NOATIME`, which design §11.7 does.

- (2026-12-24) cargo-sweep 0.8.0 reads a profile's `build` and `deps`
  unconditionally. Without them it logs an error for the whole target, selects
  nothing, and exits 0. The witness fails on any logged error.

- (2026-12-24, desk) Partial cleanup preserves build script run units. The
  `EP-M2` baseline also reports the bytes under them (`OUT_DIR`) as a share of
  the target.

- (2026-12-24) On `noatime` mounts a no-op build, check, or test, and a read,
  leave both `atime` and `mtime` old, so neither rule sees a group that is only
  read. Design §11.7 preserves candidates on a `disabled` mount. A file Cargo
  creates anew (dep-info, after an edit or a lost output) has a new `atime`
  there too.
- (2026-12-24) `strictatime` and `relatime` gave the same record in every
  scenario.
- (2026-12-24) The first baseline: 400 targets of 250 files, 4009 planning
  scans, 401 process scans. Times vary widely with host load.
- (2026-12-25) That first run left 35 of 400 targets, and it was not a deletion
  failure. Run again on the same code, every kept target was protected as
  `active-build`. No build worked in the generated tree: a build process
  elsewhere that cannot be inspected leaves a snapshot uncertain, which the
  sweep reports under that reason, and 2 of 100 snapshots on the busy host were
  uncertain.
- (2026-12-25) Since durable removal (#87), one 250-file target takes about ten
  seconds to remove on the same loaded XFS disk.
- (2026-12-25) The first dry-run witness passed when the target was protected
  and nothing was planned: it only looked for the path.

## Decision log

Desk decisions, 2026-12-24.

- D1. Mount cases run in a hosted CI job that makes loop-mounted ext4, XFS, and
  btrfs images with `strictatime`, `relatime`, and `noatime`, a bind mount of
  each class, and a btrfs subvolume. Unprivileged machines record only the
  mount they have.
- D2. cargo-sweep 0.8.0 comes from crates.io with SHA-256
  `cec716511a84b252eddd058bdbed93c54780ec63a430c1c7461877d558bf51ab`, installed
  with `--locked` into `build/cargo-sweep/`. The harness verifies the checksum
  of the downloaded crate before building it. The design names the published
  crate and its build commit, `82f42d3`, beside `94a7cf0`.
- D3. The selection is recorded once as data; the default suite needs no
  cargo-sweep.
- D4. Timing and memory are observations. The default tree takes about a minute
  and is removed afterwards; a larger size is opt-in.
- D5. Only today's whole-target sweep is measured, in a format later tasks
  append to.
- D6. Name `O_NOATIME` in roadmap 2.1.2, the task that extracts groups
  and already carries the behaviour; it is the first to read payload files for
  the fallback inspection before partial cleanup is enabled (3.1.2).
- D7. The second mount guard (`github-hosted`) in addition to root, so
  that a developer with passwordless `sudo` who sets the variable still mounts
  nothing.
- D8. The cases that fix the test-local reading of design §11.2's grouping live
  in the corpus data. Roadmap 2.1.2 runs the same data and deletes the local
  grouping, and its roadmap line says so.
- D9. The mount job and the cargo-sweep job have path filters, and the built
  cargo-sweep is cached by the crate's checksum.
- D10. Labels `unknown-name` and `preserved-container`, named in the first
  draft, mark no difference: cargo-sweep never selects an unhashed name or a
  container either. `nested-target-root` was needed instead.

- D11. (2026-12-24, desk) Plan amendment: `EP-M2` may touch twelve files, not
  eleven. The plan's own list for it came to twelve.
- D12. (2026-12-24, desk) The `noatime` rule stays: the `disabled` class
  preserves candidates and is what protects content that is only read.
- D13. (2026-12-24, desk) The `OUT_DIR` share is measured read-only on real
  targets of one machine, and only aggregates are published.
- D14. (2026-12-25, desk) The classifier tests cover only the test-side
  classifier and the wording of design §11.7; roadmap 2.1.2 must test the real
  one, and its success criterion now says so.
- After reading each test against its name: the `noatime` test checks the read
  and every no-op command, not the build alone; the design's other statements
  are asserted from the record; the baseline record's shape check, which the
  verification plan promised, now exists; the refusal is tested through the
  measurement itself; and the two "times unchanged" witnesses skip on a mount
  where no read moves a time. That skip has not been exercised: no `noatime`
  mount was available to the run.
- D15. (2026-12-25, desk) The `EP-M2` test limit is 1,000 net lines, not 900.
  Reasons: the reading above added 49 lines, to 931, and each addition closes a
  real gap (a claim in a test name or in the verification plan that nothing
  checked); the remainder is room for one assessment round.
- D16. (2026-12-25, desk) First assessment, all findings taken. The last-use
  decision now counts the unit's own directories. The access-time record names
  each file by profile, unit, and file. The pruning witness removes a whole
  unit and compares every surviving path. The dry-run witness requires a line
  only an admitted target gets. The default baseline workload falls from 400 to
  100 targets, because removal is now durable and one run of 400 took about an
  hour on a loaded XFS disk, and three repeats are recorded. The test-code
  limit for `EP-M2` is 1,200; it stands at 1,200. The `noatime` record was
  derived by hand, as the machine that wrote it has no such mount. The mount
  witnesses disagreed in two fields: on `noatime`, the `output-*` files also
  have a new `atime` after an edit and after a lost output, being written as
  new files. The record now holds their observation. The mount witnesses then
  confirmed the `noatime` record: all 15 cases passed on 70be749.
- D17. (2026-12-25, desk) Plan amendment: `EP-M2` may touch fourteen files. The
  pruning witness and the removal witness share `remove_whole`, which is better
  than recording a duplication exception; that adds
  `tests/cargo_removal_support.py` and `tests/test_cargo_witness_removal.py`.
- D18. (2026-12-25, desk) The recorded trees check the age rule only at chosen
  points, so `EP-M1` gains property tests beside them, within its test limit.
  It now touches nine files.
- D19. (2026-12-25, desk) Second assessment, all three findings taken, and the
  `EP-M2` limits rise to 1,500 lines of test code and sixteen files. The
  baseline's child now refuses every tree but a marked one that its parent
  generated, with private XDG directories and no other configured root. The
  pruning witness removes a unit's directories as well as its files. The
  baseline names its filesystem by mount ID, before it sweeps. The recorded
  baseline is not repeated: the refusal runs before the measurement starts, the
  marker is one file beside the targets, and the sweep's own code is unchanged.
- D20. (2026-12-25, desk) The `EP-M2` test limit is 1,600 net lines: closing
  the second assessment's gaps with their refusal tests came to 1,534.
- D21. (2026-12-25, desk) Third assessment, both points taken. Planning scans
  were counted until the first removal, so the deletion pass's re-checks were
  counted as planning; counting now ends when that pass begins. The claim that
  a preserving copy looks as old as its source is tested by comparing their
  times. The default baseline was run again and its record replaced: planning
  scans fell from 1018 to 1007 a run, and each run now records its uncertain
  inspections, which equal its `active-build` count (1, 2 and 3 of 100), so no
  preserved target showed a real build. Times also fell, from 129-789 to 12-48
  seconds, on a much less loaded host; they are not comparable.
- D22. (2026-12-25, desk) The `EP-M2` test limit is 1,750 net lines: the third
  assessment's tests came to 1,641.
- D23. (2026-12-25, desk) Fourth assessment. Every test and witness this task
  adds was read for three faults: comparing a collection that can be empty,
  accepting a weaker fact than its name claims, and passing by a skip where the
  run is required. Those found are fixed; a required witness now fails where it
  would have skipped.
- D24. (2026-12-25, desk) The `EP-M2` limits are 2,000 lines of test code and
  eighteen files. Closing the fifth assessment took two more files,
  `tests/sweep_events.py` and `tests/test_baseline_counts.py`, to keep every
  file within 400 lines.
- D25. (2026-12-25, desk) Fifth assessment. A listing through a descriptor was
  counted as a planning scan: every listing and removal is now placed by its
  absolute path, planning scans are listings in the tree before the deletion
  pass, snapshots are listings of `/proc` itself, and an unplaceable event
  fails the run. Each record names the measured commit and, per run, how many
  process snapshots were uncertain in each pass. The baseline was run once more
  for that field, on 047d2f9, and every repeat recorded; the earlier record is
  kept, dated, as records are appended. Planning scans are not comparable
  between the two: the new count leaves out listings outside the tree. A first
  run, on 09bbe73, was not recorded, because nothing could say why one repeat
  removed nothing. Its repeats had 1001, 801 and 1001 planning scans, 101, 1
  and 101 snapshots, and removed 100, 0 and 99 of 100 targets; the second kept
  all 100 as `active-build` after its only snapshot, the planning one. A run
  that removes nothing is now accepted only when that snapshot is recorded as
  uncertain. After #93 landed, which changes how process inspection resolves
  paths, the baseline was run again on 50ec964, which includes it, and
  appended: 100, 99 and 98 removed, no uncertain planning snapshot, 0, 1 and 2
  in the deletion pass.
- D26. (2026-12-25, desk) Known remainder, left for production work: in one case
  observed by the desk, 1 of 1,825 snapshots was uncertain because a
  multi-threaded linker caught mid-exit had lost its working directory and was
  not yet judged ended. It is one observation, not a proven cause of the
  unrecorded run.
- D27. (2026-12-25, desk) The `EP-M2` test limit is 2,100 net lines: closing
  the fifth assessment, with the per-pass snapshot count, came to 2,053.
- D28. (2026-12-25, desk) The test helpers follow the repository's scripting
  standards, as review asked: Cyclopts command lines, commands through a cuprum
  catalogue in each file, and cmd-mox where a test stands in for git or the
  measured child. cuprum 0.1.0 and cmd-mox 0.2.0 are development dependencies,
  which this decision approves. cuprum 0.1.0 neither raises on a non-zero exit
  nor takes a deadline, so `tests/checked_run.py` does both; cargo's output is
  now echoed through a pipe, not inherited. The `EP-M2` test limit is 2,300 net
  lines (2,127 used). The milestone touches 22 files, which the desk approved
  above the first limit of 18; merge commit b6b2e97 carries it onto main. On a
  five-target run the listing counts did not change. The child's peak resident
  memory rose by about 2.5 MiB, from 31 MiB, because it now imports cuprum and
  asyncio: compare that figure only between records made on the same side of
  this change.
- D29. (2026-12-25, desk) #94, which looks again at a build caught in the
  middle of exiting, is merged in (b6b2e97); it is the production work D26 left
  open. Fewer uncertain snapshots is its purpose, so the kept counts and
  deletion-pass snapshot figures recorded on afa67f3, 047d2f9 and 50ec964
  describe inspection before it, and their peak memory predates D28. An
  unrecorded run on b6b2e97 removed 100 of 100 targets three times, with 1,001
  planning and 101 process snapshots, none uncertain: one observation, not a
  rate. The records are not repeated, since each names the commit it measured.
- D30. (2026-12-25, desk) Formal review of 436af03. A dry run does refresh
  some access times of a fallback-admitted target, so that part of the dry-run
  criterion is split into roadmap 1.2.3, which needs the `O_NOATIME` read of
  2.1.2; the design says the same. `checked_run` now returns within its
  deadline plus four seconds when a descendant holds a pipe, by cancelling
  cuprum's run a second time (D32); the descendant is not signalled. The share
  under run units now counts a legacy unit's fingerprint directory, and follows
  no link to a marker or a file. The share the design quotes came from a
  one-off script whose sample was not kept, and it omitted legacy fingerprint
  bytes. On the targets holding that layout today, not the lost sample,
  counting them moves a share by at most 0.019 percentage points, below the
  precision quoted, so the figure stands without being measured again. The
  script counted no link.
- D31. (2026-12-25, desk) The test limits are 720 net lines for `EP-M1`, whose
  installer tests, witness fixture and cause checks the review added, and 2,400
  for `EP-M2`; files stay at 22. Each difference label is now checked against
  the tree's own data, and the deadline cases show that the child started and
  ended. The recorded baselines were measured under CPython 3.15.2, the newest
  the checkout's environment took, while CI runs 3.14; the final gates and
  witnesses of this round ran under 3.14.10.
- D32. (2026-12-25, desk) `run_checked` returns within its deadline plus four
  seconds: two cancellations of two seconds each, then the run is left behind.
  It drives an event loop of its own, because `asyncio.run` awaits whatever is
  left as it closes; it therefore ends the child itself on an interrupt.
- D33. (2026-12-25, desk) The share counts nothing through a linked directory:
  a unit root that is a link, or lies past one, is left out. The one-off script
  behind the quoted share listed files with `find`, which follows no link, so
  neither that figure nor the 0.019-point bound changes. A corpus cause is now
  looked for in the difference's own profile. A linked target is measured as
  the directory it names.
- D34. (2026-12-25, desk) While `run_checked` runs, an interrupt cancels the
  run instead of raising where the loop happens to be, which could leave a
  child that was still being spawned. The full test run failed once that way.
- D35. (2026-12-25, desk) The `EP-M2` test limit is 2,500 net lines, up from
  D31's 2,400, to make room for the two points D33 records.
- D36. (2026-12-25, desk) Review of the harness's architecture. The share
  report and the record's reading and appending are their own modules, the
  environment is passed in, and the interrupt handling is a context manager
  apart from the runner's deadline. The `EP-M2` limits are 2,600 test lines and
  25 files. The measured child still patches `render.render_outcome` and adds
  an audit hook, in a process that measures once and exits, because an explicit
  sink means changing production code, which this plan excludes. Roadmap work
  that adds an outcome observer to the command line should replace the patch.
- D37. (2026-12-27) Full review of f68e5e9. The record is read again and
  replaced whole under a lock on its directory. A measurement is now refused if
  `HEAD` has moved, or `rust_cleanup/` or `tests/` differ from it, when it
  ends. An edit made and undone during the run is not seen: the check guards
  against a forgotten change, and does not measure a snapshot. The entries
  already in the record were made without that second check, so each names the
  commit its run started on. The share counts a marker only in Cargo's legacy
  or per-unit fingerprint place, at any depth, and each file once. On ten real
  targets on one machine this and the earlier rule gave equal shares and no
  marker lay elsewhere. The sample behind the design's figure was not kept, so
  it is not measured again; nothing the record holds uses the share. Admission
  and record handling have modules of their own, and `observe` takes its time
  from its caller.
- D38. (2026-12-27, desk) The `EP-M2` test limit is 3,000 net lines, up from
  2,600. The cause is the full review D37 records, whose tests and module split
  took the two milestones to 3,649 net lines against 3,320 together.

## Outcomes & retrospective

Both milestones are complete. The corpus reproduces cargo-sweep's selections;
the mount job reproduces the access-time record on ext4, XFS, btrfs, bind
mounts, and a subvolume. The finding that matters: on `noatime`, a group that
is only read looks unused to both rules. The share under build script run units
was small in the sample (median 0.03%, at most 2.1%).

## Context and orientation

- `rust_cleanup/artefact_contracts.py` has `group_last_used` and
  `is_artefact_eligible`, the production age rule. Nothing groups files by hash
  yet; roadmap 2.1.2 will.
- `tests/cargo_witness_support.py` (from 1.2.1) resolves pinned toolchains,
  creates probe crates, and runs Cargo in its own process group.
- `rust_cleanup/mount_table.py` parses `/proc/self/mountinfo` for mount points,
  not for a file's access-time class.
- `rust_cleanup/fallback_survey.py`, through `bounded_reads.py`, reads
  fingerprint records without `O_NOATIME`.
- `docs/design/combined-sweep-cases.json` holds worked cases of the design's
  rules; the corpus adds upstream's answer.

## Conformance basis

Roadmap 1.2.2; design §§11.2 and 11.7; ADR 001 with A1 to A3; as on
`roadmap-1-2-1` at `151b7f7`.

| Roadmap clause                                      | Milestone | Evidence     |
| --------------------------------------------------- | --------- | ------------ |
| Known upstream eligible sets from recorded names    | `EP-M1`   | INV-CORPUS   |
| Orphan, empty, unknown differences labelled         | `EP-M1`   | INV-LABEL    |
| Last-use difference from cargo-sweep labelled       | `EP-M1`   | INV-LABEL    |
| Detection and selection on filesystems and modes    | `EP-M2`   | INV-ATIME    |
| Mount-ID lookup on btrfs subvolumes and bind mounts | `EP-M2`   | INV-MOUNT    |
| Just-written unit with old access times             | `EP-M2`   | INV-WRITTEN  |
| Pruning and a marked target's dry run are quiet     | `EP-M2`   | INV-QUIET    |
| A fallback-admitted target's dry run is quiet       | open      | 1.2.3        |
| Walks, process snapshots, memory, latency           | `EP-M2`   | INV-BASELINE |

## Verification plan

Axioms: the kernel's documented `strictatime`, `relatime`, and `noatime`
behaviour; cargo-sweep's published crate is what its users run; `stat` does not
change access time.

- INV-CORPUS: `docs/design/upstream-corpus.json` lists trees as names, kinds,
  and ages, and the set cargo-sweep selected. The default suite rebuilds each
  tree and checks that the file is internally consistent. An opt-in witness
  runs the pinned cargo-sweep on the same trees and must reproduce the sets.
  Trees cover both layouts, custom and target-triple profiles, fingerprint
  names that real Cargo 1.99.1 and 1.100.1 wrote, the exact limit, a future
  time, and several fingerprints for one hash. Non-vacuity: changing one
  recorded age fails the witness.
- INV-LABEL: for every tree, a test applies the production age rule and a
  test-local reading of design §11.2's grouping. Every unit where the answer
  differs from upstream's carries a label (`orphan`, `empty-fingerprint`,
  `per-unit-layout`, `newer-mtime`, `nested-target-root`); every label is used;
  an unlabelled difference fails. Seeded faults: removing a label, and changing
  `>=` in the age rule.
- INV-ATIME: for each filesystem and option, the records state whether a read,
  a no-op `build`, `check`, `test`, and `doc`, and a rebuild refresh each
  fingerprint file's `atime` and `mtime`. Run on 1.99.1 (legacy) and 1.100.1
  (per-unit). Each row is asserted as booleans, not times. A file is recorded as
  `<profile>/<unit>/<file>`, the unit named for the file Cargo names after its
  target, so no hash appears; every file is listed, `output-*` included. One
  record serves both layouts, and the legacy comparison drops `output-*`, which
  only the per-unit layout writes.
- INV-MOUNT: a test implementation of design §11.7 (mount ID from `fdinfo`,
  `mountinfo` entry, `statvfs` cross-check) names the class on each mount, bind
  mount, and subvolume, including a `noatime` bind of a `relatime` filesystem.
  Crafted tables in the default suite cover the unmatched and disagreeing
  answers. Non-vacuity: a classifier that reads the superblock options instead
  of the per-mount ones must fail the bind case.
- INV-WRITTEN: after backdating a built unit five days, each of these is run and
  recorded with both rules' decisions: no-op build, rebuild after a source
  edit, rebuild after deleting an output, and a copy with `cp -a` (which
  preserves old times), and an entry added to and removed from the unit's
  fingerprint directory, which only the last-use rule counts. The record says,
  per mount class, whether any child's `atime` is new. The probe case (rewrite
  without read) is the positive control that the two rules can disagree.
- INV-NOATIME: the records say what a `noatime` mount means. Reads do not update
  `atime` there (explicit timestamp changes still can, and a new file has a
  recent one), so the access-time rule says nothing about reads and the
  last-use rule sees only `mtime` for them. A no-op build, which only reads, is
  recorded with both rules' decisions. If it leaves both times old, that is a
  finding for design §11.7, reported before `EP-M2` closes; the rule is not
  changed. §11.7 already preserves candidates on a mount classed `disabled`.
- INV-QUIET: snapshot every fingerprint file's `atime`, run
  `rust-cleanup --dry-run`, and compare. Include a target admitted by the
  partial-output fallback, which is expected to renew access times today;
  record it as the fact 2.1.2 has to change. There is no pruning code yet, so
  "pruning" is the handle harness removing one unit, after which the others'
  times must be unchanged.
- INV-BASELINE: a child process runs today's sweep on the generated tree under
  an audit hook that counts directory scans (listings in the tree until the
  deletion pass begins, and listings of `/proc` as process snapshots), places
  each by absolute path, and records the time of the first removal and, by
  pass, the snapshots that could not rule a build out; peak memory is the
  child's maximum resident size. It keeps the sweep's own outcome, so every
  target is counted under a reason. A record holds three repeats and what they
  ran on: kernel series, filesystem type, CPU count, and memory rounded to a
  power of two, nothing that identifies the machine. The default suite checks
  the record's shape, that every target is accounted for, and that no deletion
  failed. A test shows the harness refusing a configuration that names another
  root.

Not proved: other operating systems; network and overlay filesystems; how often
real agent workloads meet the just-written case; latency of an inventory that
does not exist yet.

## Plan of work

Each behaviour is written test-first: the drift test fails for want of data or
harness before either is added.

### `EP-M1` corpus and rules (no privilege)

- `tests/upstream_corpus_support.py`: build a tree from corpus data with
  `os.utime`; the grouping rule of §11.2.
- `tests/test_upstream_corpus.py` (default suite): INV-LABEL and consistency.
  The same module holds the opt-in witness (`RUST_CLEANUP_SWEEP_WITNESS`).
- `tests/test_upstream_corpus_properties.py`: Hypothesis properties of the age
  rule over generated units of both layouts. A unit is selected exactly when
  its newest time is at least the limit, with the limit and one second to each
  side always run; a newer file never adds a unit; a fresh own directory keeps
  it. The expected answer comes from the generated ages, not from the selector.
- `docs/design/upstream-corpus.json`.
- `make cargo-sweep-pinned`: download the crate, verify the checksum, install it
  with `--locked --root build/cargo-sweep` and a target directory below
  `build/` that it removes; it prints what it will install.
  `make sweep-witness` runs the witness and installs nothing.
- A `sweep-witness` workflow with its own path filters; design §11.2; roadmap
  2.1.2; developers' guide.

### `EP-M2` access times and baseline

- `tests/atime_support.py` (classifier, both rules, snapshots),
  `tests/test_atime_evidence.py` (opt-in local run on the existing mount, and
  the default-suite checks of crafted tables and record shape).
- `tests/mount_images.py` (create, mount, unmount in `finally`; both guards) and
  `tests/test_mount_witness.py`.
- `tests/workload_baseline.py`: generate, measure, remove; `--large`. Its
  child refuses any tree the parent did not generate and mark.
- `tests/baseline_share.py`: the run-unit share report.
  `tests/baseline_record.py`: the record, its lock and replacement, and the
  commit a measurement names.
- `tests/baseline_admission.py`: which tree the measured child may sweep.
- `tests/test_baseline_record.py`: the record's writes and refusals;
  `tests/test_atime_observe.py`: an observation at a given time.
- `tests/mount_entry.py`: the `mountinfo` entry of a directory, by mount ID.
- `tests/sweep_events.py`: what the child sees of its own sweep;
  `tests/test_baseline_counts.py` checks it and the record's shape.
- `tests/test_workload_baseline.py`: every test of the measurement: the
  refusals, the mount lookup, the record's shape and the run-unit share.
- `docs/design/access-time-evidence.json`, `docs/design/cleanup-baseline.json`.
- `.github/workflows/mount-witness.yml`: installs `xfsprogs` and `btrfs-progs`,
  runs as the runner user with `sudo` only for `mount`, `umount`, and the
  `chown` of each mounted root; read-only permissions, pinned actions, a
  timeout.
- `make mount-witness`, `make baseline`; design §11.7; roadmap (tick 1.2.2, D6);
  developers' guide.

## Milestones and plateaus

One push each; checkpoints carry `[skip ci]`.

`EP-M1` ends with the corpus reproducible and every difference labelled, gates
green. Compatibility decision: none. Recovery: revert the commit. Left: all
access-time and baseline clauses.

`EP-M2` ends with the records, the mount job green on the pull request, and the
baseline recorded. The roadmap item is ticked only here.

## Concrete steps

```bash
make cargo-sweep-pinned
RUST_CLEANUP_SWEEP_WITNESS=required make sweep-witness
RUST_CLEANUP_CARGO_WITNESS=required make atime-witness
make baseline
make check-fmt
make lint
make typecheck
make audit
make test PYTEST_XDIST_WORKERS=4
make markdownlint
make nixie
```

Run one at a time through the gate-slot wrapper, never under `nohup` (it makes
the children ignore `SIGHUP`, which one existing lease test depends on).

## Validation and acceptance

```gherkin
Feature: The upstream comparison is recorded
  Scenario: A difference from cargo-sweep has no label
    Given a corpus tree with an orphan output
    When its "orphan" label is removed
    Then the default test run fails, naming the unit

  Scenario: A developer sets the mount variable on their own machine
    Given RUST_CLEANUP_MOUNT_WITNESS=1 outside a GitHub-hosted runner
    When the mount witnesses run
    Then every case is skipped with the reason and nothing is mounted
```

`make test` passes without cargo-sweep, extra toolchains, or privilege. The
opt-in runs reproduce the recorded data. The hosted mount job passes on the
pull request, and its log names each filesystem and option it mounted.

## Idempotence and recovery

All trees and images are created below `build/` and removed; a stale mount
after an interrupted CI job dies with the runner. Re-running a measurement
appends a record and never rewrites earlier ones.

## Artefacts and notes

The probe and the inspected crate are in the repository's scratch sidecar.

## Interfaces and dependencies

No production interface changes. Test-time tools: the pinned cargo-sweep and
toolchains; in the mount job, `xfsprogs` and `btrfs-progs`. No runtime
dependency is added; cuprum and cmd-mox are development dependencies (D28).

## Revision note

- 2026-12-24: first draft.
- 2026-12-24: approved. Added the target directory for building cargo-sweep,
  the single-root refusal, the `noatime` record, grouping cases as corpus data,
  path filters, and caching.
