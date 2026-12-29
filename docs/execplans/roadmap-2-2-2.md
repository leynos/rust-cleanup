# 2.2.2 Preview combined cleanup in one dry run

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE (2026-12-26; accepted at `6545e50`). Approved at `4ac55d0` (D1
to D9) with five conditions, recorded as D10 to D14.

Branch: `roadmap-2-2-2`, a layer of a stack. Its boundary is
`23e6126465a81f89eeb54d4d71291c989586c011`, exclusive: the head of task 2.1.2's
EP-M4, over 2.2.1. On 2026-12-27 the stack was replayed onto main; the boundary
is now the head of that layer, `roadmap-2-1-2-m4`, and commit names in this
plan are those of before that replay.

Roadmap item: `2.2.2` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` removes whole Cargo build directories ("targets") that have not
been written for long enough. A later release will also remove old *groups*
(the files of one compiled item) from targets that are kept. This task lets a
user see what that would take, without taking anything.

After it, `rust-cleanup --dry-run` prints what it prints today and then, unless
artefact cleanup is turned off, an *artefact preview*: how many old groups a
later release could remove from the targets that are kept, roughly how large
they are, and how many groups would be kept, by reason. A real run does exactly
what it does today.

### Two sample outputs

A dry run with nothing unusual:

```plaintext
  Would clean (mode=normal): 1 candidate(s)
  Would delete (mode=normal): /home/sam/Projects/old-tool/target
Would delete 1 of 3 target directories
Artefact preview: this release removes none of these. It removes only whole
targets.
  Old groups a later release could remove: 214, in 2 kept target(s)
  Estimated size of those files: 3.2 GiB (not a measure of space freed)
  Old groups it would keep, by reason: 37
    22: a build might not restore this kind of file
    12: over the limit of one run for one build tree
    3: a build lock file is missing
  Entries not recognized as groups, and kept: 4
```

A verbose dry run with a running build, a mount that records no access times,
and one target that could not be examined:

```plaintext
  Keeping (protected): /srv/work/busy/target
  Would clean (mode=pressure): 0 candidate(s)
Would delete 0 of 3 target directories
Artefact preview: this release removes none of these. It removes only whole
targets.
  Target /srv/work/app/target: 1 old group(s), about 1.4 MiB
  Planned group, not removed: /srv/work/app/target/debug/.fingerprint/serde-4ee1367aad25fba0 (not used for 9 days)
  Old groups a later release could remove: 1, in 1 kept target(s)
  Estimated size of those files: 1.4 MiB (not a measure of space freed)
  Old groups it would keep, by reason: 8
    5: a build may be using this build tree
    3: access times are not recorded (on /mnt/cache)
  Targets not examined: 1 (part of this build tree, or its disk usage, could not be read);
  their groups are not counted above
  Entries not recognized as groups, and kept: 0
```

The heading and the "not examined" sentence are one line of output each; they
are wrapped above only for this document.

## Constraints

- Nothing removes, renames, truncates, or writes inside a target.
- A real run is unchanged in output, events, decisions, and cost. It builds no
  group inventory.
- In a dry run every line, event, event field, receipt, exit status, and StatsD
  line printed today stays byte for byte, apart from durations. Preview lines
  are appended to standard output after them. With `--no-artefacts`, or
  `enabled = false`, the output is exactly today's. The one exception is the
  warning of D24, which is on standard error and concerns the whole sweep.
- At most one planning traversal of each target. A target planned for whole
  removal never yields a group.
- A dry run writes no mode state, and the preview writes no file in a target and
  reads none of a group's files. Where admission has to read a fingerprint
  record normally, as it did before this task, that record's access time is
  renewed and its target is not examined.
- Structured events carry no path, and this task adds no event or field (D5).
- Two-value unpacking of `CleanupOutcome` and its target counters keep their
  meaning.
- No new dependency, option, or configuration key. At most 400 lines in a
  module and four parameters in a function. British English, Oxford spelling.
- Do not touch `tests/contracts/`, `scripts/`, workflows, or tool pins, or the
  modules task 2.1.2 owns, beyond what `Interfaces` agrees.

## Tolerances (exception triggers)

Stop and report when a limit is reached. Lines are whole-file sizes, measured
against the base after the replay.

| File                                             | Now     | Estimate | Limit |
| ------------------------------------------------ | ------- | -------- | ----- |
| `rust_cleanup/artefact_selection.py` (new)       | 0       | 150      | 200   |
| `rust_cleanup/artefact_preview.py` (new)         | 0       | 220      | 300   |
| `rust_cleanup/render_artefacts.py` (new)         | 0       | 130      | 210   |
| `rust_cleanup/planning.py`                       | 255     | 285      | 320   |
| `rust_cleanup/sweep.py`                          | 400     | 395      | 400   |
| `rust_cleanup/sweep_discovery.py`                | 307     | 335      | 360   |
| `rust_cleanup/diagnostics.py`                    | 336     | 346      | 360   |
| `rust_cleanup/render.py`                         | 214     | 220      | 230   |
| `rust_cleanup/cli.py`                            | 280     | 295      | 310   |
| `rust_cleanup/cli_arguments.py`                  | 372     | 374      | 385   |
| `tests/test_artefact_selection.py` (new)         | 0       | 230      | 320   |
| `tests/test_artefact_preview.py` (new)           | 0       | 300      | 390   |
| `tests/test_artefact_preview_output.py` (new)    | 0       | 200      | 300   |
| `tests/test_planning_listings.py`, its probe     | as base | +170     | +170  |
| `tests/test_cli_artefacts.py`                    | 244     | 290      | 320   |
| `tests/__snapshots__/`                           | as base | +60      | +90   |
| `tests/workload_baseline.py`, its counts test    | as base | +40      | +70   |
| users' guide                                     | as base | +70      | +110  |
| design, developers' guide, together              | as base | +50      | +80   |
| `examples/config.toml`, policy file, `roadmap`   | as base | +6       | +12   |
| `docs/design/cleanup-baseline.json` (one record) | as base | +50      | +70   |

*Table 1: Estimates and limits, in lines.*

Added by approval during EP-M4: `tests/preview_baseline.py`, limit 235, 185
lines at the end, and 191 after the replay onto main. `render_artefacts.py`
rose from 180 to 210 and the listing test from +110 to +170, each by approval.
The borrowed commits of Table 5 change other files, `render.py` (264 lines)
among them; their lines do not count here.

The warning of D24 was added by assignment after the second replay. It takes
`sweep.py` to 399 lines of 400 and changes files outside Table 1:
`bounded_reads.py` (372 lines), `cargo_artefacts.py` (345), `fallback.py` (367),
`fallback_survey.py` (398), and their tests.

2026-12-27, desk: `tests/test_cli_artefacts.py` is 332 lines against 320, and
its limit is raised to 340, for making its real sweeps independent of the
host's disk.

2026-12-27, desk: a duplication-gate allowance in `pyproject.toml` for
`tests/test_baseline_record.py` and `tests/test_preview_baseline.py` is
approved: their import blocks match by shape alone, both testing a
measurement's record with cmd-mox, and their cases share no arrangement.

- Scope: a file not in Table 1, other than this plan, needs approval.
- Behaviour: an existing assertion must change, other than the help snapshot
  and the three help lines.
- Interface: 2.1.2 delivers something else than `Interfaces` states.
- Cost: a figure in `Cost` is exceeded.
- Gates: a gate still fails after two attempts, or the duplication gate asks
  for a new exception.

## Risks

- Risk: the preview reads as work done, or as a promise. Severity: high.
  Likelihood: medium. Mitigation: the heading says that nothing is removed by
  this release; no line says that a group was removed, deleted, or freed;
  "could" and "would keep" throughout; snapshot tests pin the words.
- Risk: groups of targets planned whole, the oldest of all, fill the run's
  group budget and hide the groups of kept targets. Severity: high. Likelihood:
  high if the inventory is assembled during the walk. Mitigation: a target
  planned whole is never assembled, and withheld units never offer groups to
  the budget (`INV-budget`).
- Risk: the preview takes its own copy of the protection rules and drifts from
  the real plan. Severity: high. Likelihood: low. Mitigation: `Planner` is
  split so that both passes call the same functions; a test compares the whole
  targets the two passes plan.
- Risk: 2.1.2 changes its records after this plan. Severity: medium.
  Likelihood: medium. Mitigation: `Interfaces` is agreed with its owner, and no
  code starts before 2.1.2 is below this branch.
- Risk: appended lines break a script that reads the last line of a dry run.
  Severity: low. Likelihood: low. Mitigation: `--no-artefacts` gives today's
  output; the users' guide says so.

## Progress

- [x] (2026-12-26) Branch and boundary recorded; code, design, ADR, and the
  2.1.2 plan surveyed; today's costs measured; interface proposed to the owner
  of 2.1.2; plan drafted.
- [x] (2026-12-26) Plan approved with conditions (D10 to D14).
- [x] (2026-12-26) EP-M0, as far as EP-M1 needs it: replayed above `cafe024`;
  interface confirmed against the contracts and with the owner of 2.1.2.
- [x] (2026-12-26) EP-M1: `artefact_selection.py`, 177 lines, and its tests;
  eight gates passed; four planted faults caught three times in three. Accepted
  at `7467b3d`, D15 included. 2.1.2's EP-M3 is final at `8ef9e10`, with the
  same contracts. EP-M2's base, with 2.2.1 below 2.1.2, comes from the desk
  when 2.1.2's EP-M4 is accepted; EP-M3 needs `render.shown` in its base.
- [x] (2026-12-26) Replayed above `126efc9` (2.1.2's EP-M4, over 2.2.1).
- [x] (2026-12-26) EP-M2: the preview pass in the sweep, with the fault of its
  first review repaired. `artefact_preview.py`, 297 lines; `sweep.py` 392;
  fourteen planted faults caught three times in three. The preview is carried
  on the outcome and nothing prints it yet.
- [x] (2026-12-26) EP-M3: output, the real-run notice, and help. The preview is
  printed after today's lines, from `render_artefacts.py`.
- [x] (2026-12-26) EP-M4: measurement, documents, roadmap checkbox.
- [x] (2026-12-26) Accepted at `6545e50`. Plan read against the final code; a
  dry-run test of a group's files added, five faults planted and caught.
- [x] (2026-12-26) Replayed above `26b8c2b`; the warning of D24 added, and the
  overlay reason's phrase. All gates pass: 2,576 passed, 528 skipped.
- [x] (2026-12-26) Moved onto `23e6126`. The no-write test's control skips where
  a read moves no access time, and the repository layout says what a dry run
  calls.
- [x] (2026-12-27) Four faults of the published layer's assessment repaired:
  times past 64 bits of nanoseconds, a build hidden by unknown activity,
  settled units' records held, and a build reported as certain. Each has a test
  that failed first. `artefact_preview.py` may now reach 330 lines, by approval.
- [x] (2026-12-27) Second assessment answered (D24 amended, D27, D28).
  `render_artefacts.py` is 219 lines against 210, by the module docstring it
  asked for; `artefact_preview.py` is 318 of 330; `sweep.py` stays at 399.
- [x] (2026-12-27) Replayed onto main with the stack. The borrowed commits are
  dropped, the preview's measurement uses the reviewed record, and the
  inventory covers 82 generated properties. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` pass.
  `test`, on four workers (`PYTEST_XDIST_WORKERS=4`): 2,597 passed, 528
  skipped, and 4 real sweeps ended with status 3 on a host whose disk was over
  the pressure threshold; their files pass with `--basetemp` on tmpfs.

## Surprises & discoveries

- (2026-12-26) `rust_cleanup/sweep.py` is at 400 lines. `_resolve_targets`
  moves to `sweep_discovery.py` to make room.
- (2026-12-26) `TargetInventory` must be assembled after the whole-target
  decision, but the walk feeds that decision. So the walk's listing and the
  assembly are two steps.
- (2026-12-26) The 2.1.2 plan drops the records of preserved groups and keeps
  counts, while design §11.8 derives every counter from one record per group.
  The preview therefore adds 2.1.2's counts to its own records (D7).
- (2026-12-26) Today's dry run prints names as they are. A newline or an escape
  sequence in a directory name reaches the terminal raw, and a name that is not
  UTF-8 raises `UnicodeEncodeError` under a UTF-8 locale such as `en_GB.UTF-8`:
  the run ends with a traceback and status 1 after its first line (under
  `C.UTF-8` the bytes are written). Seen with temporary targets on this base.
  Fixed apart from this task, on branch `fix-unprintable-names`, which adds the
  function that D11 uses.
- (2026-12-26) The generated baseline workload names its outputs so that they
  match no group. It measures the walk, not the assembly.
- (2026-12-26) Skylos follows a method only through a name with one concrete
  type, not through `Planner | PreviewPlanner`. So the sweep builds both, marks
  which it uses with `previewing`, and calls each by its own name. A
  `PreviewPlanner` built in a real run reads nothing.
- (2026-12-26) The test that compares the two passes' whole targets is in
  `tests/test_planning_listings.py`, to keep the preview tests within their
  limit.
- (2026-12-26) The first EP-M2 counted every candidate of an unmeasurable
  filesystem as of unknown activity, because it recorded them before their
  walk. The comparison test drew only readable usage and missed it. It now
  draws a failed reading, unknown activity, builds, and leases, and compares
  the whole outcome and the order of probe calls.

## Decision log

D1 to D9 were approved with the plan; the rest were decided as recorded.

- D1. Decision: the group plan is computed in planning, per filesystem, only in
  a dry run with the strategy enabled. For each filesystem the mode is chosen
  first; then, one reclaim unit at a time, each target is walked once, judged
  by the whole-target rules, and only if it is kept is its group inventory
  assembled. After the unit's last target, its groups are offered to the run's
  budget, or counted as preserved if the unit is vetoed. Rationale: one walk
  and whole targets first. D10 says what is held.
- D2. Decision: a real run builds no inventory and prints nothing new. It costs
  what it costs today. Rationale: nothing can remove a group, and the timer
  runs every few minutes.
- D3. Decision: a real run given `--artefacts` or `--artefact-stale-after`
  prints one line on standard error:
  `rust-cleanup: artefact cleanup is not
  available in this release; only whole targets are removed`.
  The file's settings and the default print nothing. Rationale: roadmap 2.2.2
  says an unavailable strategy cannot be requested silently, and these two
  options are requests. This changes 2.2.1's D7, which had no notice because
  there was no preview to point to.
- D4. Decision: the preview is shown in every dry run while the strategy is
  enabled, which is the default. Rationale: design §11.3 makes `enabled` the
  single switch; a second opt-in would be a new option. ADR 001 allows previews
  to stay opt-in until roadmap 5.1.1, so this is a choice.
- D5. Decision: no new structured event or field. Rationale: design §11.8's
  group events describe attempts and outcomes, which roadmap 3.2.2 delivers
  with them; adding names now would fix a vocabulary before there is anything
  to count. The sweep's existing events are unchanged.
- D6. Decision: `--verbose` names each planned group by its fingerprint
  directory (per-unit: its unit directory), and nothing names preserved groups.
  Rationale: their records are not kept.
- D7. Decision: the preview's preserved counts are 2.1.2's counts by reason
  plus its own records for unit veto and cap. One reason per group, in this
  order: the inventory's marks, the whole-target veto, the target's build or
  lease state, the profile's locks, the cap.
- D8. Decision: the estimate is the sum of file sizes, each file counted once
  within a group, labelled as an estimate that is not space freed. A file also
  linked from outside its group is counted although removing the group frees
  nothing of it; the users' guide says so. It is never subtracted from a usage
  reading.
- D9. Decision: an inventory that fails never changes the exit status or the
  whole-target plan. The target is counted as not examined, with its reason.

- D10. Decision (amends D1): a target is assembled as soon as it is judged
  kept, and its listing is dropped then; only candidate records are held. A
  unit can plan at most 512 groups, so only the first 512 of a unit in the
  order of design §11.5 are held, and the rest are counted at once under
  `batch-group-cap`. If the unit is vetoed after all its targets are judged,
  all of them, held and counted, are recorded under the veto's reason (D7's
  order). The run's budget of 100,000 groups then binds only from about 200
  full units, and keeps the oldest; the rest are counted `run-group-cap`. Units
  are not taken one at a time (D19): where the candidates of several units
  interleave, each open unit holds up to 512 groups before the run's budget
  sees any of them, so the records held are bounded by 512 times the units open
  at once, not by 512. The walk order normally keeps a unit together.
  Date/Author: 2026-12-26, desk.
- D11. Decision: every line of the preview that can hold a path passes
  through `render.shown`, so that it stays on one line and cannot raise.
  Characters that are not printable, bytes that are not UTF-8, and characters
  the stream cannot encode become backslash escapes (`\n`, `\x1b`, `\xff`). A
  backslash is left as it is, so that ordinary names print as before.
  Date/Author: 2026-12-26, desk (rule); journeyman (form).
- D15. Decision: the run budget of 100,000 groups stays in 2.1.2's
  `GroupBudget`, between `settle` and `unit_batched`. EP-M2 offers it each
  settled unit's candidates; so `INV-budget`'s run limit is verified there, and
  its per-unit limit in EP-M1. A planned group is recorded without the records
  of preserved ones, which are only counted. Date/Author: 2026-12-26,
  journeyman.
- D12. Decision: with `--verbose`, one line for each target with planned groups
  comes before its groups, with their count and estimated size. The users'
  guide says how long the output can be: at most 512 group lines for each build
  tree and 100,000 in a run, and one line a target. Date/Author: 2026-12-26,
  desk.
- D13. Decision: the wording is "Old groups it would keep, by reason". What
  could not be examined has its own line with the number of targets, printed
  whenever there is one, so that an unexamined target never looks like a clean
  one. The users' guide says that under pressure a later run may stop as soon
  as there is enough space, so the preview is the most it could take.
  Date/Author: 2026-12-26, desk.
- D14. Decision (amends D3): the line is printed for `--artefacts`, however
  written (`--artefacts=true` too), and for `--artefact-stale-after`, in a real
  run only. `--no-artefacts` prints nothing. Date/Author: 2026-12-26, desk.

- D16. Decision: where a filesystem's usage cannot be measured, its targets are
  walked as they are today and counted as not examined
  (`inventory-unavailable`); no group there is planned. Rationale: nothing is
  removed where usage is unknown, and a target left out silently would look
  clean. Date/Author: 2026-12-26, journeyman.
- D17. Decision: with an injected `activity_getter` the preview pass still runs
  and walks nothing, so every kept target is not examined. Rationale: one
  planner for every dry run. Date/Author: 2026-12-26, journeyman.
- D18. Decision: a unit's state is settled from the targets of one filesystem.
  A reclaim unit that spans two filesystems can therefore show groups beside a
  target removed whole on the other. Rationale: design §11.5 plans each
  filesystem by itself, and removal (3.x) checks again under its guards.
  Date/Author: 2026-12-26, journeyman.
- D19. Decision: the preview pass walks and judges candidates in the order
  `Planner` does, and offers a unit as soon as its last target is judged. Where
  usage cannot be measured, candidates are recorded only after their walk.
  Rationale: warnings keep their order, and the whole-target outcome is the
  same with the preview on or off. Cost: several units can be open at once,
  each holding up to 512 group records (D10). Date/Author: 2026-12-26,
  journeyman.
- D20. Decision: with more than one reason for targets not examined, the line
  gives each with its count, largest first: `3 (2: ...; 1: ...)`. With one
  reason the count before it says enough. Date/Author: 2026-12-26, journeyman.
- D21. Decision: `cli.py` calls `render_preview` after `render_outcome`, so that
  `render_artefacts.py` can use `render.shown` without an import cycle, and
  `render.py` does not change. Date/Author: 2026-12-26, journeyman.
- D22. Decision: one assertion of `tests/test_observability_cli.py`, that the
  dry run's summary is the last line, becomes: the summary appears exactly once
  and is the line before the preview's heading. Rationale: the preview follows
  it, and the test's purpose, that telemetry never displaces the summary, is
  kept. Date/Author: 2026-12-26, desk.

- D23. Decision: the preview is measured by its own script,
  `tests/preview_baseline.py`, not by a subcommand or a changed generator of
  `make baseline`. Rationale: the existing workload matches no group, and
  changing it would break comparison with the recorded figures. Date/Author:
  2026-12-26, desk.

- D24. Decision: every sweep, real or dry, warns once for each target whose
  fingerprint records could not be opened or read for a reason other than
  `EPERM`, with the number of records. Rationale: the desk assigned this report
  to this task when it accepted 2.1.2's `EP-M2`, which records nothing for it.
  It changes `bounded_reads.py`, `cargo_artefacts.py`, `fallback.py`, and
  `fallback_survey.py`, which 2.1.2 owns, and adds no structured event.
  `ReadNotices` carries both notices, so no function passes four parameters.
  Date/Author: 2026-12-26, desk.

- D25. Decision: a target of unknown activity withholds its unit under
  `inventory-unavailable`, weakest of the unit's states. Rationale: the
  whole-target judge stops there before it asks about builds, so a build in
  that target would go unseen. The reason's phrase becomes "part of this build
  tree, or its disk usage, could not be read", which is true of the unit's
  other targets too. "A build may be using this build tree" replaces "a build
  is using": an inspection that could not tell gives the same reason.
  Date/Author: 2026-12-27, desk.
- D26. Decision: the manifest packs modification and change times in 16 bytes,
  a repair of 2.1.2 made in this layer. Rationale: nanoseconds since the epoch
  exceed 64 bits for times that ext4 and tmpfs keep, and the error stopped the
  run. The digest is stored nowhere. Date/Author: 2026-12-27, desk.

- D24, amended 2026-12-27. The warning covers reads made to decide admission,
  including those the sweep's checker makes again at enrolment and before a
  removal. The structural veto, applied to a directory that has gained a cache
  marker since its admission, walks records only in passing: a record that
  cannot be opened leaves its answer the same, so it reports none. Date/Author:
  2026-12-27, desk.
- D24, corrected 2026-12-27. Only the refusal of `O_NOATIME` itself, which the
  normal open answers, is left out of the warning. An `EPERM` from that open or
  from a later read counts the record as unread, as the reader does.
  Date/Author: 2026-12-27, desk.
- D29. Decision: the preview's walk does not go through the injected
  `activity_getter`. That seam is the library caller's activity adapter, which
  gives a time and no listing (D17). Date/Author: 2026-12-27, desk, declining
  an architecture check's wish.
- D27. Decision: a target whose file system could not be identified is counted
  as not examined under `inventory-unavailable` (D13). It does not withhold its
  unit, as a unit spanning two file systems is not withheld: a unit is settled
  from the targets on one file system. Date/Author: 2026-12-27, desk.
- D30. Decision: `tests/test_artefact_preview_units.py` holds 192 lines
  against the 160 granted, within the desk's margin of a fifth for test lines
  that a review causes; the lint and docstring-coverage gates made most of the
  difference. Date/Author: 2026-12-27, desk rule.
- D28. Decision: the preview carries the time the run judged with, and
  `CleanupRun.mounts` supplies the mount lookup. Rationale: ages are told by
  one clock, and tests need no patched mount table. Date/Author: 2026-12-27,
  desk.

## Outcomes & retrospective

Delivered: a dry run lists what a later release could remove from the targets
it keeps, and a real run is as it was. Nothing removes a group. The success
criteria are met as Table 3 shows, within the limits of `Cost`.

What review and measurement found that the tests first written did not:

- The first EP-M2 changed whole-target results where usage could not be
  measured. The comparison test drew only readable usage; it now draws every
  state and compares the outcome, the warnings, and the probe questions.
- That test also passed at first with nothing scanned, its roots being targets.
  It now asserts the number found.
- The interleaved measurement does not show the record bound in peak memory:
  the records are small against the rest of the run, so the plan states the
  traced figure and the arithmetic instead.
- The read of this plan against the code, after acceptance, found two controls
  and three planted faults claimed and not there. The dry-run test of files was
  added and the faults planted.

## Context and orientation

- `rust_cleanup/sweep.py` discovers targets, resolves their filesystems, calls
  `Planner.snapshot` (which walks every target once through `inventory_target`
  and keeps only the newest modification time), then plans and reclaims each
  filesystem.
- `rust_cleanup/planning.py`: `Planner.plan` measures usage and chooses the
  mode (`open_plan`), then judges each candidate (`judge`), filtering
  candidates by activity, build, Cargo lock, and lease; what remains and is
  older than the cutoff is planned whole.
- `rust_cleanup/reclamation.py` records a dry run's plan and deletes in a real
  one.
- `rust_cleanup/render.py` prints; the library prints nothing.
- `rust_cleanup/activity.py`: `inventory_target(directory, collect)` is the one
  walk; a collector receives each entry and costs one extra `lstat` a file.
- `rust_cleanup/artefact_contracts.py`: `TargetInventory`, `ArtefactGroup`,
  `OperationPlan` (which refuses a group inside a whole target),
  `GroupDisposition`, and `GroupCounts`.
- `lease_identity.reclaim_unit` maps a path to the directory one build lease
  covers; a unit can hold several targets.
- `docs/design/combined-sweep-cases.json` holds `preview_cases`: a unit's
  state, lock shortfall, and group count against planned and preserved counts.

## Plan of work

All five milestones are done.

### EP-M0: replay and agree

The branch was replayed above 2.1.2, the boundary recorded, and `Interfaces`
checked against the code.

### EP-M1: selection

`artefact_selection.py`, pure. `UnitCandidates` takes one reclaim unit's
targets one inventory at a time and holds the first 512 candidates in planning
order (D10); `settle` applies the unit's state and returns the candidates and
the preserved counts. `unit_batched` puts what the run budget kept into
unit-batched order (design §11.5: groups by last use, target, profile, and
hash; units by their first group), and `planned` makes the dispositions. A
group kept for its locks uses no slot. The tests take the six `preview_cases`
and handwritten ordering cases.

### EP-M2: the preview pass

`Planner.plan` was split into `open_plan`, `judge`, and `record_verdicts`, with
no change in behaviour. `artefact_preview.PreviewPlanner` offers the same
`snapshot` and `plan` as `Planner`: `snapshot` groups resolved targets without
walking them; `plan` follows D1 and returns the same `FilesystemPlan`. The
sweep uses it when the run is a dry run and the policy is enabled. With an
injected `activity_getter` it still runs but walks nothing (D17), so every kept
target is reported as not examined. The outcome gained
`artefacts: ArtefactPreview | None`.

### EP-M3: output

`render_artefacts.py` prints the block shown above from the outcome, after
everything printed before. Reasons are fixed phrases, one for each
`PreservationReason`, sorted by count, then phrase. `cli.py` calls the renderer
(D21) and prints the line of D3 and D14. Each line goes through `render.shown`
(D11), borrowed from main (Table 5). The three help texts changed from "No
effect yet in this release": `--artefacts` and `--artefact-stale-after` say
"Shown by --dry-run; no artefact is removed by this release", and
`--no-artefacts` says "Remove only whole targets, and preview no artefacts;
overrides the configuration file".

### EP-M4: measurement and documents

`tests/preview_baseline.py` generates 300 targets of 40 units over 25 build
trees and runs four cases (D23): the preview off; on; on with a veto at the end
of each tree; and the same with the trees' targets interleaved on the command
line, so that all trees are open at once. The users' guide, design §§11.3 and
11.8, the developers' guide, the example file, the policy proposal, and the
roadmap checkbox were updated.

## Cost

Measured 2026-12-26 on the plan's base: 300 generated targets of 250 files, on
a 32-CPU XFS machine at load average 34 to 37, five repeats each, CPU seconds
because wall time on this host varies sevenfold (2.1.1's finding).

| Figure (median)                              | Value  |
| -------------------------------------------- | ------ |
| Walk of all targets, no collector            | 1.07 s |
| The same, with a collector that does nothing | 1.65 s |
| Whole dry run today, CPU                     | 2.18 s |
| Whole dry run today, peak resident memory    | 33 MiB |

*Table 2: Today's costs.*

So collecting costs about 8 µs a file before any grouping. Limits, measured by
EP-M4 with 2.1.1's baseline method (one run on each side, three repeats,
listing counts and memory decisive, times reported):

- directory listings: equal with the preview on and off;
- a dry run with the preview: at most 2.5 times the CPU time of the same dry
  run without it, on the same generated tree, run alternately;
- peak resident memory: at most 100 MiB above the run without it (2.1.2 bounds
  its records at 90 MB);
- a real run: the same listing count as today.

Measured 2026-12-26 at `f17bb04`, 300 targets of 40 groups over 25 build trees,
three runs a case; median, with smallest and largest. Times include the audit
hook, which sees more events with the preview on.

| Case                | CPU seconds          | Peak resident KiB      | Records held at once |
| ------------------- | -------------------- | ---------------------- | -------------------- |
| off                 | 6.36 (6.27 to 7.49)  | 36608 (35840 to 36864) | none                 |
| preview             | 11.20 (10.4 to 11.4) | 45568 (45312 to 45824) | 12,000 by the end    |
| vetoed              | 10.68 (9.93 to 11.2) | 41984 (41216 to 42496) | 440                  |
| vetoed, interleaved | 10.60 (10.3 to 11.4) | 42240 (41984 to 43008) | 11,000               |

*Table 6: The preview's costs.*

The limits hold: listings are equal (14,426 in every case), the preview takes
1.76 times the CPU time, its peak is 9 MiB higher, and a real run of the
default workload lists 1001 directories, as recorded before (checked once; the
figure is not recorded again).

The interleaved peak hardly differs because these records are small against the
rest of the run. Traced with `tracemalloc` at the point of most records, 11,000
records took 5.4 MB more than 440, about 515 bytes each; the traced peak of
both runs was 9.9 MB, reached elsewhere. The bound is open units × 512 × 515
bytes: 6.6 MB for 25 units. Nothing caps the number of open units.

## Concrete steps

Run from the worktree root, gates one at a time through the shared queue with
`PYTEST_XDIST_WORKERS=4`: `fmt`, `check-fmt`, `lint`, `typecheck`,
`markdownlint`, `nixie`, `audit`, `test`. Stage new files first. Logs go to
`evidence/roadmap-2-2-2` in the scratch directory.

## Validation and acceptance

| Roadmap 2.2.2 success criterion               | Evidence                  |
| --------------------------------------------- | ------------------------- |
| A recent target can show old groups           | `INV-recent`              |
| A whole-target plan contains no descendants   | `INV-disjoint`            |
| Preview writes no payload or mode state       | `INV-no-write`            |
| Stable rendering snapshots                    | `INV-output`, `INV-names` |
| No silent request for an unavailable strategy | `INV-real-run`, D3        |

*Table 3: Acceptance.*

## Verification plan

Expected values are written by hand from a tree the test builds, never computed
by the code under test. Every claim that something does not happen has a
control in the same test that shows it can.

| Invariant      | Claim                                                                                                                   | Control                                                                                                                 | Planted fault                                                               |
| -------------- | ----------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `INV-recent`   | A recent target's old groups are planned; its young ones are not.                                                       | The young group is planned when the age is made to include it.                                                          | Judge groups by the target's activity.                                      |
| `INV-disjoint` | No group of a target planned whole is planned or counted.                                                               | The same target, made recent, yields its groups.                                                                        | Assemble before the whole decision.                                         |
| `INV-veto`     | A unit with a whole target, a held or unknown lease, a build, or a target of unknown activity plans none.               | For a lease, a build, or unknown activity, the same unit, free, plans them.                                             | Ignore the unit's state.                                                    |
| `INV-budget`   | Withheld and whole targets take no budget. A unit over its limit keeps its oldest; over the run limit, the oldest stay. | Lowered limits: a kept group survives an older vetoed one and displaces a younger kept one; a unit over a limit of two. | Offer before the veto; keep the newest of a unit; keep the newest of a run. |
| `INV-names`    | A printed name stays on one line and never raises: a newline, an escape sequence, and bytes that are not UTF-8.         | A plain name prints as it is (the verbose snapshot).                                                                    | Print the line unescaped.                                                   |
| `INV-order`    | Unit-batched order; 512 a unit; lock shortfall uses no slot.                                                            | The preview cases.                                                                                                      | Global order; count shortfalls against the cap.                             |
| `INV-walk`     | One listing of each directory, preview or not.                                                                          | The probe counts listings, so a second walk shows.                                                                      | Walk again to assemble.                                                     |
| `INV-real-run` | A real run collects nothing and prints today's lines, plus D3 and D14 when asked.                                       | The dry run of the same tree does collect.                                                                              | Collect whenever enabled.                                                   |
| `INV-output`   | Today's lines are unchanged and first; `--no-artefacts` prints only them.                                               | With the preview, more lines follow.                                                                                    | Print the preview first.                                                    |
| `INV-events`   | The same events and fields with the preview on or off; no path in any.                                                  | Events are emitted; the mount test finds no path of the tree in them.                                                   | Add the preview's flag to a field of the sweep event.                       |
| `INV-no-write` | No state file; no file of a group written or read.                                                                      | Reading one of the files afterwards shows in the same comparison.                                                       | Read, or touch, a group's files while assembling.                           |

*Table 4: Invariants.*

Each planted fault was caught three times in three. They were planted in a copy
of the package, except EP-M2's, which were planted in place and restored. The
faults of `INV-names` and `INV-output`, the run limit's, and those of the
dry-run test of files were planted after acceptance, when the read of this plan
found them missing. The comparison test (`tests/test_planning_listings.py`)
compares, with the preview on and off, the outcome apart from `artefacts`, the
warnings, and the probe questions, on generated trees; it is not an oracle for
groups. No proof tooling: the selection is a sort, a filter, and a count.

## Conformance basis

- Design §§11.3, 11.4, 11.5, and 11.8; ADR 001 with amendments A1 to A3; ADR
  005.
- Roadmap 2.2.2's success criteria (Table 3). Tasks 3.1.1 to 3.2.2 own guards,
  revalidation, removal, group outcomes, and their events; none starts here.
- `combined-sweep-cases.json`, `preview_cases`.

## Idempotence and recovery

Every step is an edit and a test run. Each milestone is a commit. Each replay
was recorded with its old head and boundary before it started.

The layer sat over two commits borrowed from main unchanged:

| On main                      | Copy on the branch | What it brings         |
| ---------------------------- | ------------------ | ---------------------- |
| `bc17fae` (pull request 101) | `6525e01`          | `render.shown`         |
| `697ffdd` (pull request 104) | `82cdb70`          | one Hypothesis profile |

*Table 5: Borrowed commits.*

They were not this task's. At the replay onto main on 2026-12-27 they were
dropped, since main holds both. At the same replay the preview's measurement
was brought up to the record's lock, replacement and recheck, which the review
of 1.2.2 added, and its workload test moved to `tests/test_preview_baseline.py`.

## Interfaces and dependencies

Agreed with the owner of 2.1.2 on 2026-12-26, with the change of D10: a budget
offer carries at most 512 groups of one unit. EP-M1 started on the commit that
held the contracts of 2.1.2's EP-M3, and EP-M2 on its EP-M4.

Owned by 2.1.2, read here, as its owner confirmed on 2026-12-26:

- `artefact_collect.ArtefactCollector(target)`, the listing, given to
  `inventory_target`;
- from its EP-M4,
  `artefact_inventory.assemble(inventory, listing, invocation, *, renewed)` with
  `Invocation(now, policy, mounts)`, returning a `TargetInventory` of all
  candidates, without a budget; `mounts` is one `MountClassifier` for the
  invocation, and `renewed`, with no default since 2026-12-27, says whether the
  fallback survey had to read the target normally;
- from the same, `GroupBudget` with `offer(inventory)` and `finish()`, which
  returns the inventories in offer order; `dropped` counts the groups over the
  run cap, which the preview records as `run-group-cap`;
- `TargetInventory`, with `preserved` (at most 64 entries),
  `preserved_entries` (reason and count, over every preserved entry, listed or
  not), `preserved_groups` (reason and count, only of groups that age selects)
  and `unusable_mounts` (mount point and reason, for standard output only);
- `ArtefactGroup`: `target`, `profile`, `hash`, `layout`, `last_used`,
  `roots` (relative to the target), `digest`, `entries`, `logical_bytes`,
  `links`;
- groups of a profile with a missing or unlisted lock are only counted.

### Calls EP-M2 makes into 2.1.2

Checked on 2026-12-26 against 2.1.2's EP-M4. The tests are in
`tests/test_artefact_preview.py`, through the sweep, unless a row says
otherwise.

| Call or field                                                           | Test that shows it                                                                                                                           |
| ----------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `ArtefactCollector(target)` as `inventory_target`'s collector           | The probe lists each directory once, with the preview on or off (`INV-walk`, in the listing test).                                           |
| `assemble(renewed=)`, set from `checker_for(..., on_normal_read=)`      | A fallback target whose no-atime open is refused is not examined, for that reason; its neighbour is.                                         |
| `Invocation(now, policy, mounts)`, one `MountClassifier` a run          | A group just over a day old is planned at an age of one day and not at the default. One lookup for each mount is tested with the classifier. |
| `assemble(...)`, for kept targets only                                  | A target planned whole is never assembled (`INV-disjoint`); an unreadable entry makes one not examined.                                      |
| `unavailable`                                                           | `inventory-unavailable` and `atime-evidence-read-refused` are counted apart; the exit status is unchanged.                                   |
| `groups`                                                                | An old group of a recent target is planned, with its `logical_bytes` as the estimate (`INV-recent`).                                         |
| `preserved_groups`                                                      | A profile short of a lock counts its old group. That it takes no place is in the selection tests.                                            |
| `preserved`, `preserved_entries`                                        | A target with 70 unrecognized entries reports 70.                                                                                            |
| `unusable_mounts`                                                       | A `noatime` table gives the mount in the preview and in no event; the output snapshot prints it.                                             |
| `GroupBudget(max_groups=...)`, `offer` per target of a settled unit     | A vetoed unit's older groups take no place; the oldest of two units stay (`INV-budget`).                                                     |
| `finish()`: inventories in offer order, `run-group-cap` in their counts | The count of groups over the limit appears once: it is read from the returned counts, and `dropped` is not.                                  |

*Table: what EP-M2 calls, and the test that would expose a mismatch.*

The preview offers the budget an inventory of its own for each target, holding
only the settled candidates, so the counts `finish` returns for it are the run
cap's alone and nothing is counted twice.

The check found these, and this task settled them:

- `on_normal_read` receives the candidate as discovery spelt it, so the preview
  matches it to targets by canonical path; `_resolve_targets` moved to
  `sweep_discovery.identify_targets` to make room in `sweep.py`. An injected
  fallback checker gives no signal.
- Counts are by reason, not by mount, so the output names the mounts beside one
  count for each reason, and `disabled_mounts` carries (mount, reason) pairs. A
  mount that cannot be located is given as the target.
- "Targets not examined" needs a count for each of its two reasons.
- EP-M3 wrote phrases for `unwitnessed-kind`, `no-output`, and
  `shared-fingerprint`.

And one order for both: `GroupBudget` broke ties of last use differently from
`order_key`. The key moved to `artefact_contracts.py`, as written here, and the
budget uses it (desk, 2026-12-26). EP-M2 deleted `order_key` from
`artefact_selection.py` and imported that one; EP-M1's ordering tests stay and
cover both. A reason is shown with one count, and the mounts it concerns are
named beside it.

Owned here: planning order, `artefact_selection`, `artefact_preview`, the
rendering, and `CleanupOutcome.artefacts`. The preview makes `GroupDisposition`
records; it builds no `OperationPlan` and no `GroupCounts`, which wait for
removal.

```python
@dataclasses.dataclass(frozen=True, slots=True)
class ArtefactPreview:
    planned: tuple[GroupDisposition, ...]
    preserved: Mapping[PreservationReason, int]
    skipped_entries: int
    unexamined: Mapping[PreservationReason, int]
    estimated_bytes: int
    disabled_mounts: tuple[tuple[Path, PreservationReason], ...]
```

No new dependency.

## Addendum (2026-12-27, 1.2.3)

From 1.2.3, every evidence file read in a target asks for `O_NOATIME`, and a
refused read leaves the target unexamined. The constraint above on a dry run
describes this task as it was built, when only the fingerprint record asked. See
[roadmap-1-2-3.md](roadmap-1-2-3.md).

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
