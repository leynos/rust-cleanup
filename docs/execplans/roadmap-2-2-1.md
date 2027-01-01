# 2.2.1 Add artefact settings, command-line overrides, and day durations

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE (approved 2026-12-26 at `068eb02`, with the conditions in D9
to D14; replayed and closed the same day)

Branch: `roadmap-2-2-1`, a layer of a stack. It was cut from `255c763`, the
accepted head of task 2.1.1, which sits on task 1.3.3 (`fefbda5`). It will be
replayed above task 1.3.4 later. The boundary of this layer is therefore
`255c763`, exclusive.

On 2026-12-26 it was replayed, as local branch `roadmap-2-2-1-r1` and published
as `roadmap-2-2-1`, above the accepted end of task 2.1.1, which now sits above
1.3.4, with every commit unchanged at each move. The exclusive boundary of this
layer is `a8a72ec`; before it `22d6419`, `89ec577` and, first, `ace1a16`. The
old head was `cdbb613`. On 2026-12-27 the stack was replayed onto main; the
boundary is now the head of the layer below, `roadmap-2-1-1`, and commit names
below are those of before that replay. The layers below are landing on main one
at a time, so the boundary of this layer is main's merge of 2.1.1 (pull request
107), `4954dcc2`. The branch was replayed onto `8081ba80`, which adds only pull
request 162 above it, and sizes are measured from there.

Roadmap item: `2.2.1` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` removes whole Cargo build directories ("targets") that have not
been written for long enough. A later release will also remove old build
artefacts (the files of one compiled item) from targets that are kept. This
task adds the settings for that later strategy, so that they are named,
checked, and documented before anything can delete with them.

After this change a user can:

- write `7d` wherever a duration is accepted;
- set `[cleanup.artefacts]` in the XDG configuration file,
  `$XDG_CONFIG_HOME/rust-cleanup/config.toml` (default `~/.config`);
- pass `--artefacts`, `--no-artefacts`, or `--artefact-stale-after DURATION`;
- see an invalid value refused with exit status 2 before anything is removed.

Nothing else changes. No artefact is removed by this task. The help text and
the users' guide say so in plain words.

To see it work after implementation:

```bash
rust-cleanup --dry-run --artefact-stale-after 48h .
```

exits 2 and says that the age must be a whole number of days, and why. With
`7d` instead, it exits 0 and reports what it reports today.

## Constraints

- Nothing deletes, selects, or counts artefact groups. No module of the sweep,
  planning, inventory, reclamation, rendering, or telemetry changes.
- Every command line and configuration file accepted today keeps its meaning.
  Inputs that are refused today may become accepted only where this plan says so
  (`d`, and the new table and options).
- The treatment of an invalid file value that the command line overrides does
  not change for existing settings. The user has been asked about it and has
  not answered.
- Names, defaults, and precedence follow
  [design §11.3](../design-doc.md#113-retention-policy-and-proposed-configuration)
  and [ADR 001](../adr-001-combined-target-and-artefact-cleanup.md).
- No new dependency. Settings come only from the command line and the
  configuration file, never from an environment variable.
- Help and error text must make sense to a user who knows nothing of this
  project's plans. It must not contain task numbers or internal names.
- At most 400 lines in a module and four parameters in a function. British
  English with Oxford spelling.
- Do not touch `tests/contracts/`, `scripts/`, workflows, or tool pins.

## Tolerances (exception triggers)

Stop and report to the team lead when any of these is reached.

| File                                          | Lines now | Estimate after | Limit |
| --------------------------------------------- | --------- | -------------- | ----- |
| `rust_cleanup/config.py`                      | 125       | 145            | 175   |
| `rust_cleanup/config_values.py` (new)         | 0         | 110            | 140   |
| `rust_cleanup/config_loading.py`              | 400       | 320            | 360   |
| `rust_cleanup/artefact_config.py` (new)       | 0         | 120            | 170   |
| `rust_cleanup/cli_arguments.py`               | 310       | 360            | 390   |
| `rust_cleanup/cli.py`                         | 280       | 280            | 290   |
| `tests/test_artefact_config.py` (new)         | 0         | 220            | 320   |
| `tests/test_cli_artefacts.py` (new)           | 0         | 180            | 260   |
| `tests/test_combined_contracts.py`            | 373       | 390            | 400   |
| `tests/test_combined_design.py`               | 108       | 118            | 140   |
| `tests/test_config_and_pressure.py`           | 249       | 255            | 275   |
| `tests/__snapshots__/test_cli_snapshots.ambr` | as found  | +14            | +25   |
| `tests/test_config_properties.py` (1.3.4)     | 188       | 255            | 320   |
| `docs/users-guide.md`                         | as found  | +70            | +110  |
| `docs/design-doc.md`                          | as found  | ±20            | ±40   |
| `docs/developers-guide.md`                    | as found  | +15            | +30   |
| `docs/design/artefact-policy-proposal.toml`   | as found  | ±6             | ±12   |
| `examples/config.toml`                        | 18        | 27             | 32    |
| `docs/roadmap.md`                             | as found  | 1 line         | 1     |
| `rust_cleanup/cli_converters.py` (review)     | 0         | 110            | 120   |
| `docs/repository-layout.md` (review)          | as found  | +2             | +4    |
| `rust_cleanup/artefact_contracts.py` (review) | 294       | 297            | 305   |
| `docs/contents.md` (review)                   | as found  | +3             | +8    |

*Table 1: Estimates and limits, in lines.*

Net lines of this layer against that boundary, from `git diff --numstat`,
additions minus deletions, without this plan (2027-01-01): production 445,
tests 654, documentation 101, configuration 6, and 28 files counting this plan
and the scope note this branch adds to the 2.1.1 plan. Table 1 limits whole
files. `rust_cleanup/cli.py` is at 311 lines, over its 290, of which this layer
adds 2: the file grew on main beneath it. `rust_cleanup/artefact_config.py` is
at 198 lines, over its 170, for the examples that `AGENTS.md` requires of
function documentation; the desk approved the overrun on 2027-01-01. Every
other file in the table with a numbered limit is within it, or within the 20%
allowance on test lines recorded below.

2027-01-01: the review of pull request #108 brought two files into the change,
`rust_cleanup/artefact_contracts.py` and `docs/contents.md`; the last two rows
of Table 1 record them. The desk approved both, because the review required
them.

The desk added one file during the work: `tests/test_cli_config_errors.py`, 30
lines, for the over-long integer (see `Progress`).

2026-12-26: `docs/verification-inventory.md` is also outside Table 1. It did
not list these properties when the plan was drafted, and its test requires a
row for each. Taken under the desk's rule for up to 20% over on files.

2026-12-26: the pull request review needs more of the parser than its limit of
390 lines holds, and lint stops any module at 400. The desk granted a new
module, `rust_cleanup/cli_converters.py`, with a limit of 120; the last two
rows of Table 1 record it. The percentage converter was moved there first, with
no change of behaviour. The fix then took `tests/test_cli_artefacts.py` to 265
lines, over its 260, under the desk's rule for up to 20% over on test lines.

2026-12-26, interface tolerance: the desk approved two public names,
`artefact_config.age_in_days` and a way to give the loader its values, approved
as `PolicyOverrides.as_mapping`. That method became the function
`cli_arguments.loader_values`, because the dead-code check reports the method
as unused. The new module also offers `Percent`, `ArtefactAge` and `Switch`.

2026-12-27, scope: the desk approved `docs/v0-1-0-migration-guide.md`, a file
outside Table 1, for a signpost to the artefact settings.

- Scope: a change to any file not in Table 1 (other than this plan) needs
  approval.
- Behaviour: an existing test must change its expectation, other than the three
  and the one approved later that are named in `Plan of work`.
- Interface: a public name other than those in `Interfaces and dependencies`
  must change or be added.
- Gates: a gate still fails after two attempts to fix it, or the duplication
  gate asks for a new exception.

## Risks

- Risk: the settings read as if partial cleanup already runs. Severity: high.
  Likelihood: medium. Mitigation: all three options say "No effect yet" in
  their help; the users' guide and the example file say the same; a test runs
  the command on a target with long-unused artefacts and checks that they
  survive.
- Risk: the move of value validators out of `config_loading.py` changes an
  error message. Severity: medium. Likelihood: low. Mitigation: it is its own
  milestone, with no other change, and the present tests must pass unedited.
- Risk: a user writes `[cleanup.artefacts]` and later installs an older
  release, which refuses the unknown table and exits 2. Severity: low.
  Likelihood: low. Mitigation: the users' guide says that the table needs this
  release or later.
- Risk: the default `enabled = true` makes a later release start removing
  artefacts for people who never asked. Severity: medium. Likelihood: certain,
  by design. Mitigation: the contract already requires that change to be
  documented before release (design §11.8, roadmap 5.1.1); the users' guide
  states the default now.
- Risk: replay above 1.3.4 conflicts in `tests/` or `docs/`. Severity: low.
  Likelihood: low. Mitigation: 1.3.4 changes no file that milestones 0 to 3
  edit, apart from the roadmap and guides; check with `git diff --stat` at the
  replay.

## Progress

- [x] (2026-12-26) Branch and boundary recorded; code, design, and contracts
  surveyed; Cyclopts switch behaviour probed; plan drafted.
- [x] (2026-12-26) Plan approved with conditions, recorded as D9 to D14.
- [x] (2026-12-26) EP-M0: value validators moved to `config_values.py`; every
  test passes unedited. `config_loading.py` is 289 lines and `config_values.py`
  133.
- [x] (2026-12-26) EP-M1: `d` durations and `[cleanup.artefacts]` loading. The
  new tests failed first. The duplication gate matched the import block of the
  new module against `config.py`, so it imports `artefact_contracts` as a
  module; no exception was added.
- [x] (2026-12-26) Added by the desk before EP-M2: a decimal integer longer
  than Python converts (4,300 digits by default) under any key was a traceback
  with exit 1, because `tomllib` raises `ValueError`. `_load_toml` now catches
  it (1 net production line; `tests/test_cli_config_errors.py`, seen to fail
  first on a retention, a `[scan]`, and an unknown key). This changes behaviour
  for existing settings: a crash becomes the configuration error. Nothing that
  loads changes. It goes in the pull request body under its own heading.
- [x] (2026-12-26) EP-M2: command-line switches, help, and behaviour tests.
  Against the previous parser 22 of the 31 new command tests failed. Eight
  planted faults were each caught 3 of 3 times: a day of 3,600 seconds; hours
  accepted as an artefact age; a default that follows the mode cutoff; the file
  outranking `--no-artefacts`; the file unchecked when the command line gives
  the age; a configuration error that lets the sweep run; no upper bound; and
  old files removed from kept targets. A switch may be repeated; an explicit
  `=false` anywhere is refused (D4).
- [x] (2026-12-26) EP-M3: users' guide, design §11.3, developers' guide, policy
  file, and example.
- [x] (2026-12-26) EP-M4: replayed onto `ace1a16` with no conflict; the range
  diff shows all seven commits unchanged. The two properties of 1.3.4 cover `d`
  and the artefact settings; the duplicate scale test left
  `test_artefact_config.py`. The verification inventory has its rows (65
  generated properties), and roadmap 2.2.1 is ticked. Ten planted faults were
  each caught 3 of 3 times. The new precedence property first caught the file
  outranking `--no-artefacts` only 2 of 3 times, so the value the command line
  shadows is now always the opposite one.
- [x] (2026-12-26) Pull request review: repeated `--artefact-stale-after`
  values are each checked, and `=false` or `=none` among repeated switches is
  refused. Seven new cases failed first. `--artefacts=none` had been read as
  "not given".
- [x] (2026-12-27) Replayed onto main with the stack. The inventory now covers
  68 generated properties, main's three among them. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` and `test`
  all pass, the tests on four workers (`PYTEST_XDIST_WORKERS=4`): 2,236 passed,
  513 skipped.
- [x] (2026-12-27) The two real sweeps in `test_cli_artefacts.py` now give the
  command a filesystem under no pressure: on a host over the pressure threshold
  they ended with status 3.

- [x] (2026-12-28) Review of pull request #108 against `f20f5404` found
  five new CodeScene issues. On `e63da3bd` the validator for a single setting
  could not compare the three pairs of merged watermarks. The parser's switch
  check accepts lists of tokens, while library callers supply scalar values.
  Extract the two checks privately, preserving the first error. Split the
  generated switch and age inputs and combine disjoint layers without changing
  the order of draws. The existing mode builder uses different file keys and
  cannot encode both artefact switches.
- [x] (2026-12-28) Before and after the refactor, 146 focused tests passed.
  A bounded comparison found identical results and error text for 2,240 loader
  cases, including 140 switch conflicts and 80 invalid file settings with the
  disabling switch present. It also matched all 256 generated policies,
  overrides, expected values and event sequences with seed 108. These
  observations cover the sampled domain only. Both loader modules now score 10.
  The property module returns to its base score of 9.84, with the pre-existing
  finding in `_assemble`.

## Surprises & discoveries

- Observation: `rust_cleanup/config_loading.py` was exactly 400 lines.
  Evidence: `wc -l`. Impact: nothing could be added to it until something moved
  out, hence EP-M0.
- Observation: Cyclopts accepts `--artefacts=false` for a switch declared with
  no negative form, and returns `False`. Evidence: a probe against the locked
  Cyclopts; the same probe gave `True, True` for both switches together.
  Impact: the parser must decide both cases itself (D3, D4).
- Observation: Cyclopts drops all but the last occurrence of a flag before any
  converter or validator runs, and reads `--flag=none` of an optional boolean
  as not given. Evidence: `--artefacts=false --artefacts` gave `True`. Impact:
  D15.
- Observation: a decimal duration longer than Python converts (4,300 digits by
  default) raised `ValueError`, not `ConfigError`, so the command printed a
  traceback and exited 1. Evidence: `parse_duration("1" * 5000 + "s")`. Impact:
  D6.
- Observation: the file also accepts a bare positive integer, meaning seconds,
  for the mode `stale_after` settings, although the users' guide asks for a
  suffix. Evidence: `duration_or_seconds`. Impact: unchanged for those; refused
  for the artefact age (D2).
- Observation: the contracts already held the policy type,
  `ArtefactPolicy(enabled=True, stale_after_days=2)`, and nine worked limit
  cases that no code resolved. Impact: this task filled
  `CleanupConfig.artefacts` with that type and runs the nine cases through the
  loader.
- Observation: `tests/test_combined_design.py` asserted that the proposed
  policy file was refused. Impact: that assertion is reversed here.

## Decision log

D1 to D8 were approved with the plan. D9 to D14 are the desk's conditions.

- D1. Decision: the `[cleanup.artefacts]` table is validated whenever it is in
  the file, even when the command line overrides the value. Rationale: the
  table is new, so no working file depends on leniency; design §7.2 says
  invalid values fail before deletion; an overridden typo would otherwise
  surface on the first run without the flag. Cost: `--no-artefacts` does not
  get a user past a broken artefact table, and the file differs from the
  existing settings, where an overridden invalid value still loads. If the user
  later asks for one rule everywhere, this table already follows the strict
  one. Date/Author: 2026-12-26, journeyman.
- D2. Decision: the artefact age is written only as `<whole number>d`, in the
  file and on the command line. `48h`, `172800s`, and the bare integer `7` are
  refused. Rationale: the requirement is whole days; `48h` is two days exactly,
  but accepting it would make the accepted set depend on arithmetic, and a bare
  number could mean days or seconds. The message says that access times are
  only accurate to about a day. Date/Author: 2026-12-26, journeyman.
- D3. Decision: `--artefacts` and `--no-artefacts` together are a usage error,
  exit 2, in either order. Rationale: design §11.3 makes them exclusive. Cost:
  a script that appends `--no-artefacts` to a command line that already has
  `--artefacts` stops with an error and sweeps nothing, unlike repeated value
  options, where the last wins. Date/Author: 2026-12-26, journeyman.
- D4. Decision: an explicit value, `--artefacts=false` or
  `--no-artefacts=false`, is a usage error that names the two switches; `=true`
  is the same as the bare switch. The rule holds wherever the value stands
  among repeated switches, and covers `=none`. Rationale: a reader cannot tell
  whether `--artefacts=false` means "off" or "not given", and a wrong guess
  here is about deletion. Date/Author: 2026-12-26, journeyman.
- D5. Decision: `d` is accepted by every duration setting, not only the
  artefact age. Rationale: one grammar is easier to explain than a unit that
  works in one place; design §11.3 extends the parser itself; no input that
  loads today changes its value. Date/Author: 2026-12-26, journeyman.
- D6. Decision: `parse_duration` reports an over-long number as `ConfigError`.
  Rationale: a new setting must not print a traceback, and the parser is
  shared. For existing settings this turns a traceback with exit 1 into the
  documented configuration error with exit 2; it changes no input that loads.
  Date/Author: 2026-12-26, journeyman.
- D7. Decision: no run-time notice says that the settings have no effect; the
  help, the users' guide, and the example file say it. Rationale: the default
  is enabled, so a notice on every timer run would be noise, and a notice only
  for explicit settings would need rendering and exit-path work that 2.2.2
  replaces with a real preview. Date/Author: 2026-12-26, journeyman.
- D8. Decision: the names keep the spelling of the accepted contract,
  `artefact`; no `artifact` alias is added. Rationale: ADR 001 fixes the names.
  A user who types `--artifacts` is told "Did you mean --artefacts?" by
  Cyclopts. Cargo's documents spell it `artifacts`, so the users' guide
  mentions the spelling. Date/Author: 2026-12-26, journeyman.

- D9. Decision: durations have an upper bound, and going over it is a
  `ConfigError`. The bound is the largest number of seconds that Python can
  convert to a float, `2**1024 - 2**970 - 1`, because planning subtracts the
  seconds from the clock and that conversion is the step that fails. No value
  that works today is refused. It applies to the duration text, to the bare
  integer that the file accepts for mode cutoffs, and to the artefact age in
  seconds. The users' guide does not mention it: it has 309 digits, so nobody
  meets it by meaning to. This completes D6, which caught only numbers too long
  to read. Date/Author: 2026-12-26, desk (condition); journeyman (bound). Added
  2026-12-27, desk: the users' guide now states the bound, after the
  User-Facing Documentation check.
- D10. Decision: the help of `--no-artefacts` also ends "No effect yet in this
  release". Date/Author: 2026-12-26, desk.
- D11. Decision: an error in `[cleanup.artefacts]` names the file, the key, and
  the fix; with `--no-artefacts` it also says that the switch does not skip the
  check. `artefact_policy` therefore takes the file's path as a third argument.
  Date/Author: 2026-12-26, desk.
- D12. Decision: the old files of `INV-inert` form groups that a later
  selection would take, in both layouts, and the test's name says that this
  release removes nothing, so that the task that ends this knows to replace it.
  Date/Author: 2026-12-26, desk.
- D13. Decision: `INV-precedence` compares with literals written from Table 3,
  never with a helper that repeats the rule. Date/Author: 2026-12-26, desk.
- D14. Decision: a setting other than a duration that accepts an over-long
  integer in the same way is reported to the desk, not fixed here. Date/Author:
  2026-12-26, desk.
- D15. Decision: every occurrence of `--artefact-stale-after` must be valid, and
  among valid ones the last wins. The parser checks the earlier ones and the
  loader checks the last, so a single bad value reads as it did. The switches
  are declared as lists, which is how Cyclopts keeps every occurrence; the
  parser does not read the argument vector itself. Rationale: a value that is
  refused when given alone must not pass because another follows it.
  Date/Author: 2026-12-26, desk (rules); journeyman (method).
- Known, not changed here: an earlier occurrence of `--normal-stale-after`,
  `--pressure-stale-after` or `--critical-stale-after` is dropped unchecked,
  and the four percentage options check the 0 to 100 and enter or exit rules on
  the last occurrence only. This is how released versions behave; the question
  is with the user.

## Outcomes & retrospective

The settings are accepted, checked, and documented, and have no effect until
partial cleanup lands. Files stayed within Table 1's limits until the pull
request review, whose two overruns are dated under `Tolerances`. One behaviour
of existing settings changed: an integer too long to read is a configuration
error and no longer a traceback.

## Context and orientation

Paths are relative to the repository root.

- `rust_cleanup/config.py` holds the data model: `ConfigError`,
  `RetentionPolicy`, `PressurePolicy`, `CleanupConfig`, `DEFAULT_CONFIG`,
  `bounded_seconds`, and `parse_duration`, whose pattern accepts `s`, `m`, `h`,
  and `d`.
- `rust_cleanup/config_loading.py` reads the TOML file, overlays defaults, file
  values, then command-line values, and only then validates the merged
  settings. It also holds the XDG path helpers. It refuses unknown root and
  `[cleanup]` sections and unknown keys.
- `rust_cleanup/config_values.py` checks single values and tables.
- `rust_cleanup/artefact_config.py` resolves `[cleanup.artefacts]` and its
  three options.
- `rust_cleanup/scan_config.py` validates the `[scan]` table and is the pattern
  for a table with its own module.
- `rust_cleanup/cli_arguments.py` owns the Cyclopts grammar. Each field of
  `PolicyOverrides` is named after its option, `None` means "not given", and
  `rust_cleanup/cli.py` passes `loader_values()` to `load_config`. Any field
  that is not `None` conflicts with `--trust-output`, so the switches default to
  `None`, not `False`.
- `rust_cleanup/artefact_contracts.py` defines `ArtefactPolicy` and
  `SECONDS_PER_DAY = 86_400`. It reads no file. The review of pull request #108
  required `ArtefactPolicy` to refuse a non-boolean `enabled`, and it now does;
  the desk approved the change on 2027-01-01.
- `docs/design/combined-sweep-cases.json` holds `limit_cases`: mode, mode TTL,
  command-line value, file value, and expected days.
- `docs/design/artefact-policy-proposal.toml` shows the table.

## Plan of work

### EP-M0: move the value validators (no behaviour change)

Done. `rust_cleanup/config_values.py` took `require_table`, `duration_value`,
`percent_value`, `duration_or_seconds`, and a new
`reject_unknown_keys(table, allowed, where)` from `config_loading.py`, which
imports those it uses. The error texts did not change, and no test did. Apart
from this plan, the commit touches only the two modules.

### EP-M1: day durations and the artefact table

Done. The tests of `INV-unit`, `INV-days`, `INV-mode`, `INV-precedence`, and
the file half of `INV-fail-closed` were written first and seen to fail. Then:

1. `config.py` gained `d` (86,400) in the pattern and the factors, turns a
   number too long to read, or a result over the bound of D9, into
   `ConfigError`, names `d` in the error text, and holds
   `artefacts: ArtefactPolicy = DEFAULT_ARTEFACT_POLICY` in `CleanupConfig`.
   `config_values.py` applies the same bound to the bare integer.
2. A new `rust_cleanup/artefact_config.py` holds `artefact_policy`, which takes
   the `[cleanup]` table and the command-line values. It validates the file's
   table in full (D1), then each given command-line value, then applies
   precedence. Errors name their source, `[cleanup.artefacts] stale_after` or
   `--artefact-stale-after`, and for a wrong unit read, for example:
   `artefact age '48h' must be a whole number of days such as 2d or 7d; other
   units and bare numbers are refused because access times are only accurate to
   about a day`.
3. `config_loading.py` excludes `artefacts` from the unknown-section check and
   passes the policy to `CleanupConfig`.

Existing tests that change expectation, the only ones allowed:
`test_policy_file_shows_the_contract_defaults` (the file now loads and yields
the defaults), and `test_limit_case_data_is_consistent_about_precedence`
(replaced by a test that resolves each case through `load_config`). The third
is the help snapshot, in EP-M2. A fourth, approved on 2026-12-26:
`test_parse_duration_rejects_unsafe_values` lists `10w` where it listed `10d`,
because D5 accepts `10d`.

### EP-M2: the switches

Done, with the tests in `tests/test_cli_artefacts.py` and the snapshot written
first. `PolicyOverrides` gained:

| Field and option                                          | Help text                                                                                                |
| --------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `artefacts`, `--artefacts`                                | Allow removal of old build artefacts from targets that are kept (default). No effect yet in this release |
| `no_artefacts`, `--no-artefacts`                          | Remove only whole targets; overrides the configuration file. No effect yet in this release               |
| `artefact_stale_after`, `--artefact-stale-after DURATION` | Whole days after which a build artefact counts as old, for example 7d. No effect yet in this release     |

*Table 2: The new options.*

`parse_arguments` refuses the two cases of D3 and D4 with
`rust-cleanup: error: …` and status 2, before any configuration is read.

#### Precedence of the rollback switches

| Command line                | File `enabled`   | Result                                |
| --------------------------- | ---------------- | ------------------------------------- |
| neither switch              | absent           | enabled (default)                     |
| neither switch              | `true`           | enabled                               |
| neither switch              | `false`          | disabled                              |
| `--artefacts`               | absent or either | enabled                               |
| `--no-artefacts`            | absent or either | disabled                              |
| both switches               | any              | usage error, exit 2, nothing is swept |
| either switch with `=false` | any              | usage error, exit 2, nothing is swept |
| any                         | not a boolean    | configuration error, exit 2           |

*Table 3: Whether the artefact strategy is enabled.*

The age limit is resolved separately: `--artefact-stale-after`, then the file's
`stale_after`, then `2d`. It never enables a disabled strategy. A limit given
while disabled is still checked. The mode TTLs take no part.

### EP-M3: documents

Done:

- Users' guide: `d` in the duration paragraph; a short subsection on the
  artefact settings that opens with the fact that this release removes only
  whole targets; Table 3 in the user's terms; the three options in the command
  reference; the D1 difference in the paragraph on invalid values.
- Design §11.3: the settings are accepted now and have no effect until partial
  cleanup lands; it records D1 to D4 and the bound of D9.
- Developers' guide: the loader's modules, and the rule that a switch field
  defaults to `None`.
- `artefact-policy-proposal.toml`: "accepted and checked", with no effect yet.
- `examples/config.toml`: the commented table with the same warning.

### EP-M4: replay and close

Replay the commits after `255c763` above the accepted 1.3.4 layer, run every
gate, extend the two properties of 1.3.4 named below, and tick roadmap 2.2.1.
Implementation started without 1.3.4 below it, so the extensions belong here.

The extended properties of 1.3.4, both in `tests/test_config_properties.py`:

- `test_each_larger_unit_is_sixty_of_the_next` gains `d`. A day is not sixty
  hours, so it is renamed `test_every_unit_has_its_own_scale`, with the literal
  `"d": 86_400` in its table. `tests/test_artefact_config.py` already has a
  test of that name and claim; keep one.
- `test_the_command_line_outranks_the_file_and_the_file_the_defaults` gains the
  two artefact settings, with literal defaults `True` and `2`, and draws `d`
  among the mode durations.

Its other properties (state decoding, telemetry, StatsD lines) are untouched.

## Concrete steps

Run from the worktree root, one gate at a time:

```bash
UV_PYTHON=3.14 PYTEST_XDIST_WORKERS=4 \
  PYTEST_ADDOPTS=--basetemp="${TMPDIR:-/var/tmp}/pytest-r221" \
  env --default-signal=HUP,INT,QUIT make <target>
```

with `<target>` each of `fmt`, `check-fmt`, `lint`, `typecheck`, `markdownlint`,
`nixie`, `audit`, and `test`. New files are staged before the gates. Logs go
to the task's scratch directory, `evidence/roadmap-2-2-1`. During red and green
steps, one test module may be run alone with `uv run pytest <module>`.

## Validation and acceptance

| Roadmap success criterion                             | Evidence                        |
| ----------------------------------------------------- | ------------------------------- |
| Default limit `2d` in every mode                      | `INV-mode`, limit cases         |
| `2d` under customized or command-line mode TTLs       | `INV-mode`                      |
| Explicit `7d` means 604,800 seconds                   | `INV-unit`, the literal example |
| A sub-day unit and invalid input fail before mutation | `INV-fail-closed`               |
| Rollback switches have deterministic precedence       | `INV-precedence`, Table 3       |

*Table 4: Acceptance.*

Every gate exits 0, and `make test` starts four workers.

## Verification plan

Expected values are written as literals or built from the drawn parts, never
read back from the code under test.

| Invariant         | Statement                                                                                                                                                        | Method                                                                                                                   |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| `INV-unit`        | `Nd` is `N × 86400` seconds; `s`, `m`, `h` are unchanged; `7d` is 604,800 and yields `stale_after_days` 7.                                                       | Hypothesis over amounts and leading zeros, plus literal examples.                                                        |
| `INV-days`        | The artefact age loads exactly when the text is a positive whole number followed by `d`, up to the conversion bound of D9 and Python's integer-conversion limit. | Hypothesis over other units, signs, spaces, decimals, capitals, zero; parametrized TOML types (integer, float, boolean). |
| `INV-mode`        | With no artefact age given, the limit is 2 days whatever the mode TTLs, from either source.                                                                      | Hypothesis over the six TTL inputs, drawn with `d` too; the four default limit cases.                                    |
| `INV-precedence`  | Table 3 and the age order hold.                                                                                                                                  | Exhaustive parametrized table over command line × file, run through `cli.main`; the nine limit cases.                    |
| `INV-fail-closed` | Each invalid file or option exits 2; the stale target survives and no mode state is written.                                                                     | Real `cli.main` on a fixture with a removable target, one case per error class.                                          |
| `INV-inert`       | Enabled artefact settings remove nothing from a retained target.                                                                                                 | Real `cli.main`, not a dry run: a recent target with long-unused fingerprint files and `--artefact-stale-after 1d`.      |

*Table 5: Invariants.*

Non-vacuity: each invariant failed against a planted fault, three times in
three, in a copy of the package, with the harness used for 1.3.4. The faults:
scale `d` by 3,600; accept `48h` for the artefact age; take the default limit
from the selected mode's TTL; let the file outrank `--no-artefacts`; skip file
validation when the command line supplies the value; make the loader's error a
warning, so that the sweep runs (`INV-fail-closed`); and drop the bound of D9.
No removal code exists for `INV-inert`, so its fault is a few planted lines in
`cli.py` that unlink the old files when the strategy is enabled.

No proof tooling is warranted: the logic is a finite table and a linear unit
conversion.

## Conformance basis

- Design §11.3 (names, defaults, `d`, precedence), §7.2 (invalid values fail
  before deletion), §11.8 (rollback paths).
- ADR 001, "Decision outcome" and "Default operation"; ADR 005 (Cyclopts, no
  environment variables, lazy import).
- `combined-sweep-cases.json`, `time_model.day_seconds` and `limit_cases`.
- Roadmap 2.2.1's success criteria, Table 4. Roadmap 2.2.2 owns the preview and
  4.x owns removal; neither is started here.

## Idempotence and recovery

Every step is an edit and a test run, and may be repeated. Each milestone is a
commit, so a failed step is undone by restoring the files from the last commit.
The replay is recorded with its old head and boundary before it starts.

## Interfaces and dependencies

```python
# rust_cleanup/config.py
def bounded_seconds(seconds: int) -> int: ...  # D9, approved


class CleanupConfig:
    ...
    artefacts: ArtefactPolicy = DEFAULT_ARTEFACT_POLICY

# rust_cleanup/artefact_config.py
def artefact_policy(
    cleanup_data: Mapping[str, object],
    overrides: Mapping[str, object],
    source: Path,
) -> ArtefactPolicy: ...

# rust_cleanup/cli_arguments.py, new PolicyOverrides fields
artefacts: list[bool] | None
no_artefacts: list[bool] | None
artefact_stale_after: str | None
def loader_values(overrides: PolicyOverrides) -> dict[str, object]: ...

# rust_cleanup/artefact_config.py
def age_in_days(value: object, name: str) -> int: ...
```

`config_values.py` offers the five helpers named in EP-M0.

`load_config` keeps its signature. A library caller that passes both
`artefacts` and `no_artefacts` gets `ConfigError`. No new dependency.
