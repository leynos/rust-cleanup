# 1.2.1 Certify the profile lock sets with real Cargo

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE

Branch: `roadmap-1-2-1`, based on `roadmap-1-1-2`.

Roadmap item: `1.2.1` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` will later remove old build units from a Cargo target that stays
in use. It may do so only while holding the lock files that stop Cargo writing
there ([ADR 001](../adr-001-combined-target-and-artefact-cleanup.md), design
§11.6). No Cargo version is certified yet, so nothing may delete. This task
proves, with real Cargo, which locks exclude which commands, records the result
as data, and names the certified lock set. A maintainer can then run one
command and see every claim in the matrix reproduced or refuted. The cleaner's
behaviour does not change.

## Constraints

- No deletion code, guard implementation, planner, or command-line change.
- Never download a toolchain or a crate while tests run.
- Probe crates have no dependencies and a few lines of source.
- Cargo shares the default Cargo home and its package cache. Build output stays
  inside the worktree, under `build/cargo-witness/` (D5).
- Gates and witness runs go through the gate-slot wrapper, so at most two run
  at once on a machine; witness cases run serially.
- Python 3.14, standard library only; no file over 400 lines.
- The text is public: no host details and no private repository links.

## Tolerances (exception triggers)

Counted against `roadmap-1-1-2`, excluding this file.

- Files: more than 14.
- Production code: more than 40 net lines (only the certified set).
- Test and harness code: more than 900 net lines (raised from 700; D6).
- Data, configuration, and workflow files: more than 250 net lines.
- Other documentation: more than 120 net lines.
- A witness that contradicts ADR 001 beyond what D1 covers: stop and report.
- The additions approved with the plan do not raise any limit.
- A new runtime or test dependency: stop and report.

## Risks

- Risk: `cargo clean` cannot be excluded. Severity: high. Likelihood: observed.
  Mitigation: D1.
- Risk: a later Cargo changes its locks or layout. Severity: high. Likelihood:
  medium. Mitigation: rows name witnessed versions only; a weekly run against
  current stable reports drift; unlisted lock names are already `unsupported`.
- Risk: blocking tests flake under load. Severity: medium. Likelihood: medium.
  Mitigation: wait for Cargo's "Blocking waiting for file lock" message or its
  exit, never a fixed sleep.
- Risk: the runtime cannot tell which Cargo will write next. Severity: medium.
  Likelihood: certain. Mitigation: every witnessed version takes `.cargo-lock`,
  and process inspection stays in force for writers outside the matrix.

## Progress

- [x] (2026-12-24) Reconnaissance and first draft.
- [x] (2026-12-24) Plan approved with changes; 1.1.2 assessment repairs
  merged in.
- [x] (2026-12-24) `EP-M1` harness, toolchain handling, and blocking witnesses.
- [x] (2026-12-24) Merged the reviewed 1.1.2 branch and `main`.
- [x] (2026-12-24) `EP-M2` late lock, removers, build directory, handle
  harness, output-first removal, and the review findings on `EP-M1`: a
  directory per case, process groups stopped and reaped, `build.target`
  detected, and every shared matrix key read by a test.
- [x] (2026-12-24) `EP-M3` design drift check, CI workflow, design §11.6, ADR
  001 A3, roadmap, and developers' guide.
- [x] (2026-12-24) `EP-M2` conditional-lock, clean, `--target`, and
  build-directory cases.
- [x] (2026-12-24) `EP-M3` matrix, certified set, CI job, and documentation.
- [x] (2026-12-24) Assessment repairs: A3 restated with eligible kinds, change
  time in the identity, per-member checks and interleavings in the harness,
  removal witnesses, tighter clean, late-lock, build-directory, and design
  table witnesses.
- [x] (2026-12-24) Link groups: the protocol no longer stops on its own
  unlink, witnessed over every eligible unit on every certified row.
- [x] (2026-12-24) Second assessment: every prefix of the removal order
  witnessed, locks compared with the held descriptors and rechecked before the
  fingerprint, claimed kinds required of the fixture, the outside-link window
  stated, and the protocol's invariants tested over generated cases.

## Surprises & discoveries

- (implementation finding) With change time in the identity, unlinking one name
  of a hard-linked pair made the other look changed. On the legacy layout the
  build script unit holds such a pair, so an eligible kind would always have
  been recorded `failed`. The removal witnesses deleted files directly, never
  through the protocol's checks, and so missed it.

- (assessment) A build script run unit that loses a file under `out/` is never
  rerun: every later build fails. The earlier rebuild witness covered only
  `.rlib`, `.rmeta`, and `.d`, so it missed this.
- (assessment) A profile moved to a separate build directory keeps its lock
  files, so lock names cannot show the move.

Measured before drafting, on Linux with a one-package crate:

- `check` and `clippy` never create `.cargo-artifact-lock`; `build`, `test`,
  and `doc` do. Holding `.cargo-lock` or `.cargo-build-lock` blocked `check` and
  `build`; holding `.cargo-artifact-lock` blocked only `build` (Cargo 1.100.1
  and 1.98.0-nightly; issue #80).
- Lock files and default layout by version:

| Cargo                  | Locks after `build` | Default layout |
| ---------------------- | ------------------- | -------------- |
| 1.94.0                 | `.cargo-lock` only  | legacy         |
| 1.96.0, 1.98.1, 1.99.1 | all three           | legacy         |
| 1.100.1                | all three           | per-unit       |

- **Full `cargo clean` did not wait for any of the three locks** and removed the
  target while all were held (1.94.0, 1.96.0, 1.98.1, 1.99.1, 1.100.1).
  `cargo clean -p` did wait (1.96.0, 1.100.1).
- (`EP-M1`) On 1.96.0, 1.97.1, 1.98.1, 1.99.1, and 1.100.1, `.cargo-lock` or
  `.cargo-build-lock` alone blocked every command, so no command was found that
  only `.cargo-build-lock` blocks. `.cargo-artifact-lock` alone blocked `build`,
  `test`, `doc`, `clean -p`, `run`, and `build --release`, not `check` or
  `clippy`.
- A `target/` directory at the repository root breaks the package build: two
  top-level packages are discovered. See D5.
- (`EP-M2`, measured, not yet committed) `clean`, `clean --release`,
  `clean --profile dev`, and `clean --doc` waited for no tested lock; the
  artefact lock did not appear while a late writer waited; the handle harness
  kept every file of the new build, and lost files without the lock check.
- With a separate `build.build-dir`, the build directory's profile holds the
  units and only `.cargo-build-lock` (1.96.0 to 1.100.1); the target profile
  holds `.cargo-lock` and `.cargo-artifact-lock` and no units.

## Decision log

Approved by the desk under delegated authority, 2026-12-24.

- D1. **A remover that takes no lock**: a full `cargo clean`, `rm -rf target`,
  or any other tool. The protection must not depend on knowing which one ran.
  ADR 001 admits a set only if it excludes every writer of every admitted row,
  and roadmap 1.2.1 asks for `clean` to block. It does not. Deleting alongside
  a remover is harmless in itself. The hazard is what follows: the lock files
  go, a new build creates new ones, and a cleaner still holding the old,
  unlinked files no longer excludes it. The profile directory handle alone is
  not enough, because an interrupted remover can take the lock files and leave
  the directory, so a new build works in the directory the cleaner holds open.
  Amendment A3 to ADR 001 records such a remover as outside the writer rule. It
  is an addendum in the Amendments section only: it names the text it
  supersedes, which is left as accepted. It requires of roadmap 3.1.1:
  - removal relative to directory handles, with the group's own directories
    opened by handle too;
  - a check that every held lock is still the file at its name before each
    group, and again before that group's fingerprint is removed;
  - in both layouts, a check of each manifest member's identity immediately
    before its unlink; only manifest members are removed, and directories only
    when empty.

  A failed check keeps what remains of the group, with `revalidation-changed`,
  and ends work in that profile. A window remains between a member's check and
  its unlink: a member replaced inside it is removed. This task demonstrates
  the rule with a harness. Rejected: certifying nothing, which ends partial
  cleanup; relying on process inspection alone, which has a wider window.
- D2. **Versions.** Certify rows for the latest patch of every stable minor
  from 1.96 to the current stable, so the range has no gaps:

| Version | Role             | Reason                                            |
| ------- | ---------------- | ------------------------------------------------- |
| 1.94.1  | negative witness | writes `.cargo-lock` only: must be `unsupported`  |
| 1.96.0  | row              | oldest witnessed release with `.cargo-build-lock` |
| 1.97.1  | row              | closes the gap; not yet witnessed                 |
| 1.98.1  | row              | legacy layout, current lock set                   |
| 1.99.1  | row              | named by the roadmap                              |
| 1.100.1 | row              | current stable; first default per-unit layout     |

  1.95 is not witnessed and gets no row. If 1.97.1 lacks a lock, it gets no row
  either. No nightly is certified. The runtime recognizes lock names, not
  versions, so a nightly that writes the same three names will pass the guard;
  the matrix and design §11.6 say so plainly. The measured 1.98.0 nightly is
  kept as an observation, marked not certified.

- D3. **Where the result lives.** `docs/design/cargo-lock-matrix.json` records
  the rows; `CERTIFIED_LOCKS`, a `LockSet` in
  `rust_cleanup/artefact_vocabulary.py`, is the set; design §11.6 summarizes. A
  test fails when they disagree.
- D4. **Conditional lock.** `.cargo-artifact-lock` stays conditional only if the
  late-creation cases pass for every row. Otherwise it becomes required, as A1
  already provides; no further amendment is needed.

- D5. Witness output goes to `build/cargo-witness/`, which is ignored and
  removed by `make clean`, not `target/cargo-witness/`.

- D6. The test and harness limit is 900 net lines; no witness or control is
  dropped. Desk decision, 2026-12-24.
- D7. A check that fails partway through a group: with nothing removed yet, the
  group is `preserved` with `revalidation-changed`; once something has been
  removed, it is `failed` with the removed members listed. Roadmap 3.1.1
  decides whether failed records gain a reason. Outputs are removed before the
  fingerprint; a witness shows Cargo builds such a unit again. Desk decision,
  2026-12-24.
- D8. The matrix keeps observations, certified rows, and the rule for other
  versions apart. The guard reads lock names, so a version with no row that
  writes the same names is not preserved by the guard; only a profile whose
  names differ is. No command was found that needs `.cargo-build-lock`; it is
  required because Cargo takes it.

- D9. A3 requires the per-member identity check in both layouts, not only for
  shared legacy directories, which would have left per-unit outputs exposed
  from the group's lock check until the fingerprint's. The manifest already
  records each member's device, inode, size, and modification time, so the cost
  is one `lstat` per member. Desk decision, 2026-12-24.
- D10. (2026-12-24, desk) Partial cleanup preserves build script run units. A
  kind is eligible only with a recovery witness; see ADR 001 A3 for the
  alternatives.
- D11. (2026-12-24, desk) The test and harness limit is 1,250 net lines, up to
  1,500 for the assessment repairs, and 1,650 for the link groups.
- D12. (2026-12-24, desk) Keep change time, and remove members that share an
  inode as a link group (ADR 001 A3).
- D13. (2026-12-24, desk) The test limit is 1,950 net lines, for the evidence
  the second assessment asked for: removal prefixes, lock identity, required
  kinds, the outside-link window, and a property test of the protocol.
- D14. (2026-12-25, desk) The test limit is 2,050 net lines, for the third
  assessment: the profile as it was under each blocking single lock, and member
  parents opened by handle with its directed test.
- D15. (2026-12-25, desk) Accepted deviation. Counted against `main` at
  `d0b47ac`, which holds roadmap 1.1.2 and #87, excluding this file: 19 files
  (limit 14); 9 net lines of production code (limit 40); 2,258 of test and
  harness code (see D17); 241 of data, configuration and workflow files (limit
  250); and 223 of other documentation (limit 120). The files and documentation
  overruns come from what review asked for after approval: ADR 001 amendment A3
  and its design and roadmap text, and test modules split by what they witness.
  Code already in `main` is not in these figures.
- D16. (2026-12-25, desk) The test limit is 2,100 net lines, for the fourth
  assessment: two directed tests, one component-wise helper, and `identity()`
  and the lock opens going through handles.
- D17. (2026-12-25, desk) The test limit is 2,175 net lines, for the fifth
  assessment: the build script witness with its control, and the fixes from
  reading each witness and harness test against its claim. The desk allows up
  to 2,250 without a further decision; the interrupted-clean witness, compared
  by content, brought the figure to 2,203. Amended 2026-12-25 (desk): the limit
  is 2,300, for the command lists checked between design and matrix,
  `absent_after_a_passing_build` held to A3, `preserved_kinds` and
  `kinds_built` held to what is witnessed, and the layout helper with its
  control. The figure is 2,258.
- While 1.1.2 was unmerged, the diff against its branch also held `main`'s mount
  protection (#81). It left the diff when 1.1.2 merged; D15 counts against
  `main`.

## Outcomes & retrospective

All three milestones are complete. Five Cargo versions have certified rows,
1.94.1 is shown unsupported, and 413 witness cases pass with 2 skipped by
design. Nothing consumes `CERTIFIED_LOCKS` until roadmap 3.1.1. The CI workflow
runs on the pull request. Test and harness code is 2,258 net lines (D17).

## Context and orientation

- `rust_cleanup/artefact_vocabulary.py` defines `LockSet` and
  `lock_file_shortfall`; when this task started, no certified set existed.
- `rust_cleanup/cargo_locks.py` probes `.cargo-lock` for whole-target cleanup.
  It is not the guard and is not changed.
- `tests/cargo_fixture_support.py` writes artefacts by hand and never runs a
  toolchain. This task adds the first tests that run real Cargo.
- Host-dependent tests are opt-in by environment variable
  (`RUST_CLEANUP_HOST_ACCEPTANCE`); this task follows that pattern.

## Conformance basis

ADR 001 with amendments A1 and A2, design §§11.2 and 11.6, and roadmap 1.2.1,
as on `roadmap-1-1-2`.

## Verification plan

A *witness* runs one Cargo command against one profile while the harness holds
a chosen set of locks. It passes only if Cargo reports that it is waiting, the
profile's contents (each entry's inode, size and modification time, lock files
aside) are the same when Cargo reports waiting as before it started, and the
command succeeds after release. This does not show that nothing was written and
removed again in between.

- INV-EXCLUDE: for every row and writer command, holding the required set
  excludes it. Commands: `check`, `check --tests`, `clippy`, `build`, `test`,
  `test --no-run`, `doc`, `clean -p`; each plain and with `--target` set to the
  host triple (no extra standard library needed). The current stable also runs
  `run` and `build --release`.
- INV-SINGLE: which single lock blocks which command is recorded, not assumed.
- INV-LATE: starting from a `check`-only profile (no `.cargo-artifact-lock`),
  with the required locks held, `build`, `test`, and `doc` wait with the
  profile's contents as they were. The case records whether
  `.cargo-artifact-lock` appeared and whether Cargo holds it while waiting.
  Repeated 20 times for the current stable, since it is a race.
- INV-BUILDDIR: with `build.build-dir`, neither directory's profile presents
  the required set, so both are `unsupported`; recorded by lock names. Design
  §11.6 says such setups get no partial cleanup for now.
- INV-CLEAN: full `clean` is not blocked (recorded), and whether
  `clean --release`, `clean --profile`, and `clean --doc` wait is measured and
  recorded. With locks held: clean, rebuild, and remove a unit relative to the
  old handles; every file of the new build survives. Interrupted clean: the
  lock files are removed and recreated while the profile directory survives;
  the check of the held locks fails before anything is removed, and every file
  of the new build survives.
- INV-LAYOUT: each row's observed layout matches the matrix.
- INV-RECORD: the matrix, `CERTIFIED_LOCKS`, and design §11.6 agree.

Non-vacuity: with no lock held the same command changes the profile; with an
unrelated file locked it does not wait; a candidate set lacking
`.cargo-build-lock` must fail INV-EXCLUDE for a command that only needs it, or
the matrix must say no such command was found.

Not proved: other operating systems, other filesystems, `cargo fix`, custom
profiles, `cargo run` outside the current stable, and third-party tools that
write targets. These are listed in the matrix as unwitnessed.

## Plan of work

### `EP-M1` harness and blocking witnesses

- `tests/cargo_witness_support.py`: resolve each toolchain with
  `rustup which --toolchain <v> cargo` and `rustc`, with
  `RUSTUP_AUTO_INSTALL=0`; run those binaries directly with `--offline` and a
  cleared environment (`CARGO_TARGET_DIR`, `CARGO_BUILD_BUILD_DIR`, `RUSTFLAGS`,
  `RUSTC_WRAPPER`); create crates under `build/cargo-witness/`.
- `tests/test_cargo_witness.py`, marked `cargo_witness`.
- Opt-in: without `RUST_CLEANUP_CARGO_WITNESS` every case is skipped with that
  reason. With `1`, a missing toolchain skips its cases, naming it and the
  install command. With `required`, a missing toolchain fails.
- `make cargo-witness-toolchains` installs the pinned versions explicitly
  (minimal profile plus clippy); `make cargo-witness` runs the cases and never
  installs.

Ordinary `make test` stays as fast as before and needs no toolchain.

### `EP-M2` late lock, clean, `--target`, build directory

Add the INV-LATE, INV-CLEAN, and INV-BUILDDIR cases. If INV-LATE fails, apply
D4 and report it.

### `EP-M3` record, CI, documentation

- The matrix file and `CERTIFIED_LOCKS`; a toolchain-free test for INV-RECORD.
- A `cargo-witness` workflow: one job per version, toolchains cached by version
  so a download happens only on a cache miss, `required` mode. Runs on pull
  requests that touch the matrix, the vocabulary, or the witnesses, and weekly.
  The weekly run adds current `stable` and fails if it differs from the newest
  row, without certifying it; the failure message says what to do. Actions are
  pinned by commit, permissions are read-only, and every job has a timeout.
- Design §11.6 table, ADR 001 A3, roadmap 1.2.1 and 3.1.1, and the
  developers' guide.

## Milestones and plateaus

Each milestone ends with passing gates and its own commit; `EP-M1` and `EP-M2`
end with `[skip ci]`. Nothing consumes `CERTIFIED_LOCKS` until roadmap 3.1.1,
so every plateau is safe. Compatibility decision: none.

## Concrete steps

```bash
make cargo-witness-toolchains
RUST_CLEANUP_CARGO_WITNESS=required make cargo-witness
make check-fmt
make lint
make typecheck
make audit
make test PYTEST_XDIST_WORKERS=4
make markdownlint
make nixie
```

Run one at a time through the gate-slot wrapper. `git add` new files before the
spelling and Markdown gates, which skip untracked files.

## Validation and acceptance

`make cargo-witness` in `required` mode passes for every row; `make test`
passes without any pinned toolchain and reports the witnesses as skipped with a
reason; changing the set in one place fails a test.

## Idempotence and recovery

Witness crates are recreated on each run and removed with `build/`.

## Artefacts and notes

The reconnaissance scripts are kept outside the repository.

## Interfaces and dependencies

`rust_cleanup.artefact_vocabulary.CERTIFIED_LOCKS: LockSet`. Test-time tools:
`rustup` and the pinned toolchains. No dependency is added.

## Revision note

- 2026-12-24: first draft.
- 2026-12-24: approved. A3 covers any remover that takes no lock and requires
  repeated lock and member checks; `run` and a release build join the current
  stable's witnesses; the nightly gap and the separate build directory are
  stated in design §11.6; CI requirements added.
