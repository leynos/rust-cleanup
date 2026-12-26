# 1.2.3 A dry run leaves a fallback-admitted target's file access times alone

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: IN PROGRESS

Branch: `roadmap-1-2-3`, made from `d6b17ec` (2.2.2 `EP-M2`). That commit is
the replay boundary: `git rebase --onto <new-base> d6b17ec`.

Roadmap item: `1.2.3` in `docs/roadmap.md`.

## Purpose / big picture

The age of an artefact group is judged from its files' access times (design
§11.7). A sweep must not renew them by reading. The survey that admits a
partially cleaned target through the fallback reads three kinds of file, and
only the fingerprint record asks the kernel to leave the access time alone. So
today a dry run, and every real run, renews the first `.rmeta` it reads: under
`relatime` once a day, so that group can never grow old. After this task it
renews no file's access time, and a witness on real Cargo output shows it.

## Constraints

- A kernel refusal (`EPERM`) on any of the reads leaves the target unexamined,
  as it does for the fingerprint record.
- The fallback admits and declines exactly what it did before.
- No widening of admission for the per-unit layout.
- Directory access times are outside the claim (see `Decision log`).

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
| `holding.is_holding`                        | our own marker in a holding directory    | plain `Path.open`                | `O_NOATIME`; a refusal reads normally  |
| `cargo_locks._lock_state`                   | `.cargo-lock`, `.cargo-build-lock`       | `os.open`, `flock`, nothing read | none: no read, so no access time moves |
| `durability` (real runs)                    | writes the holding marker; syncs         | write and directory descriptors  | none: nothing read                     |
| `atime_mounts`                              | the target's mount identity              | directory descriptor             | none: nothing read                     |

Removal (`shutil.rmtree`, the holding renames) reads no content. Git is asked
`rev-parse`, `check-ignore` and `ls-files`, which moved no time in a probe. The
remaining opens are of files outside targets: state, receipts, leases,
configuration, manifests, `/proc`, and the provenance store, which uses
`opened_regular`.

The guard against a later silent reader has two parts. `read_prefix`,
`opened_regular` and the four `cargo_artefacts` readers take the notice as a
required argument; a caller outside a target passes `unheeded` by name. And a
test records every `open` of a file below a target during a sweep, through
`os.open` and `io.open`, and requires `O_NOATIME` of each but the lock files.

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

1. Red. In `tests/test_fallback_noatime.py`, a synthetic partial target with an
   old group: the open guard above, and the consequence. A second dry run plans
   the group as the first does. Both fail at `d6b17ec`.
2. Green. The changes in the table. `unheeded` and a public `open_read` move to
   `bounded_reads`.
3. Witness. `tests/test_cargo_witness_atime.py`, one case per toolchain of
   `docs/design/cargo-lock-matrix.json`.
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
`cargo-witness` workflow run it on every pinned toolchain; the default
`make test` skips it. The workflow's paths gain `bounded_reads.py`,
`cargo_artefacts.py`, `fallback_survey.py`, and `holding.py`. The existing
`atime-witness` target is unchanged and runs in no workflow.

Limits: `EPERM` for another user's file is simulated by refusing the flag in
`os.open`, since that needs a second user. A filesystem that accepts the flag
and ignores it is not detected. The witness covers the mount it runs on.

## Conformance basis

Design §11.7 and §4.1; roadmap 1.2.3.

## Risks

- A marked target is not surveyed, so the open guard must cover a partial
  target; one marked target is in the guard too.

## Progress

- [x] 2026-12-26: probe, opens listed, plan written.
- [ ] `EP-M1`.

## Surprises & discoveries

- The fault is in production today, and the existing dry-run witness passed
  because it compared fingerprint files only.

## Decision log

- 2026-12-26, desk: the roadmap's "every access time" is narrowed to every
  file's access time. Listing a directory renews its access time, as any `ls`
  does, and no rule reads it: last use is a file's `atime` or `mtime`, or a
  directory's `mtime`. The alternative was to open every listed directory with
  `O_NOATIME` in five readers, for no change in any decision.
- 2026-12-26, desk: the per-unit limit is recorded, not fixed here.

## Outcomes & retrospective

Pending.
