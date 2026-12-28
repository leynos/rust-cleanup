# 1.3.4 Generated properties for configuration, state and telemetry

This ExecPlan (execution plan) is a living document. The sections `Constraints`,
`Tolerances`, `Risks`, `Progress`, `Surprises & discoveries`, `Decision log`,
`Outcomes & retrospective`, `Conformance basis`, and `Verification plan` must
be kept up to date as work proceeds.

Status: COMPLETE (approved by the desk on 2026-12-25)

Branch: `roadmap-1-3-4`, created from `roadmap-1-2-2` at `f68e5e9` and replayed
on 2026-12-26 onto the roadmap 1.3.3 branch at `fefbda5`. On 2026-12-27 it was
replayed with the stack onto main, above the replayed 1.3.3 layer. Commit names
below are those of before that replay.

Roadmap item: `1.3.4` in `docs/roadmap.md`.

## Purpose / big picture

`rust-cleanup` reads retention settings from a file and the command line,
remembers a pressure mode for each filesystem in a JSON document, and reports
what it did as bounded telemetry records, which it can export as StatsD metric
lines. Each of these boundaries refuses bad input. Today they are tested mostly
with hand-picked examples. After this task, `make test` also searches them with
Hypothesis, a library that generates inputs and shrinks a failing one to a
small case. A maintainer who weakens one of these refusals sees a test fail.
One behaviour changes (D4): the StatsD renderer writes every accepted value in
full, where it lost digits of a float below `0.0001` and wrote negative zero as
`-0`. Nothing else the cleaner does changes.

## Constraints

- Tests only, with one permitted production change (D4): `_format_number` in
  `rust_cleanup/statsd_lines.py` and its import, at most 6 net lines. No other
  file under `rust_cleanup/`, and nothing under `scripts/`, `tests/contracts/`
  or `.github/`, changes. No dependency or tool pin changes.
- `tests/test_pressure_cleanup.py`, `tests/test_scan_roots.py`, and the
  pressure, ordering and root-selection properties belong to roadmap 1.3.3.
- Named examples and real file-system checks stay. No existing test is removed
  or weakened.
- The existing valid state round-trip property is not duplicated.
- The history stays linear: nothing is merged into the branch.
- A module holds at most 400 lines and a function takes at most four arguments.
  A lint suppression is written `# ruff: ignore[...]`.
- The repository is public: no host names, user names or home paths.

## Tolerances (exception triggers)

The comparison base is the head of the 1.3.3 layer, `roadmap-1-3-3`. Lines are
net (additions minus deletions), counted with
`git diff --numstat origin/roadmap-1-3-3...HEAD`, excluding `docs/execplans/`.

- Production code: anything beyond the D4 change, or over 6 net lines, stop.
- Scripts, workflows, configuration: any change, stop.
- Test files: more than 6 changed or added, stop.
- Test code: more than 730 net lines, stop (raised from 600; D7, D8, D9).
- Documentation: more than 12 net lines, stop (raised from 5; D10).
- A property that finds behaviour differing from the design or a docstring:
  keep the shrunk case as a named test, stop on that point, and report it.
- Three failed attempts at the same gate, stop.

Survey behind the figures: the four production boundaries are `config.py` (172
lines), `config_loading.py`, `state.py` and `statsd_lines.py` with
`observability.py`. The nearest existing tests are
`test_config_and_pressure.py` (263 lines), `test_state.py` (342),
`test_statsd_lines.py` (356) and `test_observability.py` (196). The first three
cannot take much more without passing 400, so new properties go in new modules
of 60 to 130 lines each, with required docstrings. Roadmap 1.3.1 had to raise
two code budgets because lint added docstrings and helpers, so the 600 includes
about 30% contingency.

## Risks

- Risk: a generator rarely reaches the boundary it is meant to test. Severity:
  medium. Likelihood: high for large integers. Mitigation: explicit `@example`
  values at numeric boundaries, and a planted fault for each property.
- Risk: an oracle repeats the production rule and shares its mistake. Severity:
  medium. Likelihood: medium. Mitigation: each generated value is labelled
  "kept" or "refused" by the strategy that built it, or two inputs are compared
  with each other; no test recomputes the rule.
- Risk: per-example file writing makes a property slow under the 30-second
  timeout. Severity: low. Likelihood: low. Mitigation: the suite's Hypothesis
  profile sets no per-example deadline (`tests/hypothesis_support.py`), small
  documents, default example counts.
- Risk: roadmap 1.3.1 plans an inventory test that fails for any `@given`
  function without a row in `docs/verification-inventory.md`. That file does
  not exist on this branch. Severity: medium. Likelihood: high on replay.
  Mitigation: `Outcomes & retrospective` will list each new property with what
  it asserts and leaves uncovered, ready to copy into the inventory.

## Progress

- [x] (2026-12-25) Reconnaissance and draft plan.
- [x] (2026-12-25) Plan approved by the desk at `8845f38`.
- [x] (2026-12-25) D4 fixed. `test_a_tiny_value_keeps_every_digit` failed on
  all three cases, then passed. `_format_number` also returned unsigned,
  exponent-free text that reads back to the value for 400,000 floats across the
  accepted range, among them `5e-324` (326 characters) and `float(10**12)`. Net
  production lines: 0.
- [x] (2026-12-25) `EP-M1` configuration and state properties. Each planted
  fault was caught in three of three runs, each with an empty example database,
  against copies that passed unchanged: minutes worth 61 seconds and hours
  worth 60 (scaling property); command-line values applied before the file, and
  two TOML keys swapped (precedence property); a bad state entry skipped, and
  earlier modes kept (state property). Neither module has an `@example`, so all
  six are found by random data alone. Every source was drawn for every setting.
- [x] (2026-12-26) `EP-M2` telemetry properties and the `home` example. All
  eleven planted faults were caught in three of three runs: booleans accepted
  as counters, upper bound made strict, unknown names accepted and the mode
  vocabulary removed (emitter property); field-name `or` made `and`, boolean
  check removed, bound and finiteness check removed (refusal property); six
  decimals, upper bound made strict, and the former exponent branch (read-back
  property); and the `home` function not called.
- [x] (2026-12-26) The same faults with every `@example` line removed (D6), each
  with an empty example database. Nine of the ten property faults were caught
  in three of three runs, among them the unknown numeric field in both the
  emitter and the renderer. The renderer's strict upper bound was not reliably
  found: none of three runs in one round and two of three in the next. Its
  explicit `float(10**12)` example, and the `10**12` example on the counter
  property, are what hold that bound.
- [x] (2026-12-26) `EP-M3` roadmap checkbox and outcomes. `fmt`, `check-fmt`,
  `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` and `test` pass; the
  tests ran on four workers, 1,992 passed and 513 skipped.
- [x] (2026-12-26) Review follow-up, after the desk accepted `EP-M1`. The
  refusal property first checks that the accepted record's own numbers and
  labels were written, so two empty outputs cannot pass, and it and the scaling
  property gained boundary `@example` lines. Three more planted faults (nothing
  rendered, counters dropped, labels dropped) were each caught 3 of 3 times,
  and 6 of 6 without examples. All earlier faults were run again: each caught 3
  of 3 times; without examples, 6 of 6 for every `EP-M2` property fault and for
  the two scaling faults, except the renderer's strict upper bound, 2 of 6. Net
  test lines: 616.
- [x] (2026-12-26) Replayed onto the 1.3.3 branch at `fefbda5` with no
  conflict. The duplication gate then matched the configuration property's
  imports against `test_scan_root_properties.py`, so it now imports
  `TemporaryDirectory` by name; no exception was added. All eight gates pass,
  1,998 passed and 513 skipped on four workers, and the six configuration and
  state faults were each caught 3 of 3 times again.
- [x] (2026-12-26) Second assessment: two gaps. The unknown-name filter used
  production `FIELDS`, which nothing pinned, and the read-back property counted
  two lines without saying which series they were. A pass over every assertion
  found one more of the first kind: the state property took its mode names from
  `Mode`. Three planted faults (`FIELDS` gains `path`; the timer line replaced
  by a second `deleted` counter; `Mode` gains a member) each passed the earlier
  tests 0 of 3 times caught, and are now caught 3 of 3 times. The refusal
  property also identifies each series by name and type. All eight gates pass,
  2,000 passed and 513 skipped on four workers. Net test lines then: 702.
- [x] (2026-12-26) The assessment of the pull request found two acceptance
  gaps: the precedence oracle called the parser it was judging, and a refused
  label was compared with an absent one and never with `unset`. Both are fixed.
  So are the same flaw in the defaults (taken from `DEFAULT_CONFIG`) and in the
  scaling property (two parser outputs compared), and `operation`, `lifecycle`,
  every line's labels and the metric names are now asserted. A named test pins
  the vocabulary. Eight faults each passed the previous tests (0 of 3 runs) and
  are caught by these (3 of 3): minutes worth 61 seconds, seen by the
  precedence property; a shared clamp of long durations; a changed default;
  `unset` spelt `none`; operation and lifecycle swapped; labels only on the
  first line; a fixed operation in counter names; and an added outcome. The
  seven property faults among them were also caught 6 of 6 times without
  examples. All earlier faults were run again: caught 3 of 3, and 6 of 6
  without examples, except the renderer's strict upper bound, 3 of 6 this time.
- [x] (2026-12-27) Replayed onto main above the replayed 1.3.3 layer, and the
  leftover `deadline=None` settings removed. Final gate run: `make fmt`,
  `check-fmt`, `lint`, `typecheck`, `markdownlint`, `nixie`, `audit` and `test`
  all pass, the tests on four workers (`PYTEST_XDIST_WORKERS=4`): 2,032 passed,
  513 skipped. Net test lines, from `git diff --numstat` against the 1.3.3 layer
  (`e9973bf`): 700.

## Surprises & discoveries

Both were seen on 2026-12-25 with CPython 3.14.10 by calling the production
functions directly. The first is fixed by this task (D4); the second is not.

- Observation: `render_statsd_lines` loses digits of a value below `0.0001`.
  `repr` writes such a float with an exponent, and `_format_number` then
  reformats it with six decimals: `1.2345678e-05` is written `0.000012` and
  `1e-07` is written `0`. Its docstring says the value "is written as the
  record carries it". `EventEmitter` rounds every counter to three places
  first, so no record from the sweep reaches this; only a record handed
  straight to the renderer does. Impact: the read-back property cannot hold
  over every float. See D4.
- Observation: a TOML value that a command-line option overrides is never
  validated: `stale_after = 1.5` loads when `--normal-stale-after 2h` is given.
  Design section 7.2 says invalid values fail validation before deletion. The
  effective policy is still valid. Impact: no property asserts either behaviour
  for an invalid shadowed value. See D5.

`render_statsd_lines` also wrote negative zero as `-0`, which passes the lower
bound. The D4 change writes it `0`.

- Observation: the duplication gate matches import blocks by shape. The state
  property imports `state` as a module and `TemporaryDirectory` by name so that
  its imports do not read as a copy of another test's. Impact: no exception was
  added to `pyproject.toml`.
- Observation: one run of the unchanged code failed the `too_slow` health check
  on a `from_regex` strategy, from an empty Hypothesis storage directory, as on
  a fresh checkout. The cause is not established; the load was not recorded for
  that run, though it was about 50 later in the session. Later instrumented
  runs showed that the slow part of a cold start, the UTF-8 codec table, is
  built during strategy validation, which the health check does not count.
  Impact: the new modules keep explicit alphabets because they need no codec
  table and so are cheaper. Twenty runs from empty storage passed with them.
- Observation: one fault-harness run of an unchanged copy hit the 30-second
  test timeout while a shared fixture was importing `rust_cleanup`, at a load
  average of 50. Impact: none on these modules; the remaining faults were run
  again and passed their unchanged copies.

## Decision log

- D1. Decision: new modules `test_config_properties.py`,
  `test_state_properties.py`, `test_telemetry_properties.py` (emitter),
  `test_statsd_properties.py` (renderer) and `test_scan_root_lazy_home.py` under
  `tests/`, and two `@example` lines in `test_statsd_lines.py`. Rationale: the
  400-line cap, and no overlap with the 1.3.3 modules. No shared strategy
  module is needed. Date/Author: 2026-12-25, implementer.
- D2. Decision: built-in strategies and `st.composite` only; no state machine.
  Rationale: none of these boundaries keeps history between calls, apart from
  `StateStore.load` replacing what it held, which one sequence covers.
  Date/Author: 2026-12-25, implementer.
- D3. Decision: properties are added to passing production code, so there is no
  failing-first stage in the usual sense. Each property is shown to fail
  against a copy of the production code with one planted fault. Date/Author:
  2026-12-25, implementer.
- D4. Decision: fix `_format_number` in this task, as its own commit, before
  the read-back property: a named test seen failing, then
  `format(Decimal(repr(value)), "f")`. The read-back property covers every
  accepted finite value, with no lower floor. Negative zero is written `0` if
  the same change allows it. Rationale: the docstring states the contract and
  the code broke it, so an expected-failure marker would only record a defect
  that costs one line to remove. No record from a sweep was affected, because
  the emitter rounds to three places first. Date/Author: 2026-12-25, desk.
- D5. Decision: record the shadowed-value behaviour and assert nothing about
  it. Rejecting a shadowed value would make a configuration that loads today
  fail, so the desk puts that to the user. Date/Author: 2026-12-25, desk.
- D6. Decision: for each planted fault, also run the property with its
  `@example` lines removed, and record which faults random data alone finds.
  The unknown numeric field must be one of them. Date/Author: 2026-12-25, desk.
- D7. Decision: the test limit is 660 net lines. Rationale: 600 left the second
  milestone 18 spare lines. Date/Author: 2026-12-26, desk.

- D8. Decision: the test limit is 700 net lines, for the assessment fixes.
  Date/Author: 2026-12-26, desk.
- D9. Decision: the test limit is 730 net lines. The telemetry and state tests
  own the vocabularies they draw from, the telemetry one in
  `tests/telemetry_vocabulary.py`, shared by two modules. Date/Author:
  2026-12-26, desk (limit); journeyman (module).
- D10. Decision: the developers' guide names the tests' own vocabulary and how
  values are written, because a maintainer who adds a field must change both.
  The documentation limit rises to 12 net lines for it. Date/Author:
  2026-12-26, desk.

## Outcomes & retrospective

The four boundaries are now searched with generated input, and the four gaps
named by the roadmap 1.3.1 plan are closed. Writing the read-back property's
domain found one defect, fixed under D4. One question is left for the user: a
shadowed invalid TOML value loads (D5).

What the properties do not cover is stated beside each obligation under
`Verification plan`. The weakest point is the renderer's upper bound, which
random data alone finds only sometimes; explicit examples hold it.

Net test lines came to 700 of the 730 allowed (measured against the 1.3.3 layer,
`e9973bf`), and net production lines to 0. Boundary `@example` lines exist for
the duration amount, the emitter's fields, the refusal property and the written
value; the composite precedence and state strategies have none.

Rows for the inventory that roadmap 1.3.1 adds in
`docs/verification-inventory.md`. Its completeness test will fail until they
are there. Files are named without the `test_` prefix and `.py` suffix.

| File and property                                                                   | Asserts                                                                  | Uncovered                                                                    |
| ----------------------------------------------------------------------------------- | ------------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `config_properties`: `each_larger_unit_is_sixty_of_the_next`                        | Seconds are literal; `m` and `h` each scale by sixty                     | Rejected spellings; non-ASCII digits; very long amounts                      |
| `config_properties`: `the_command_line_outranks_the_file_and_the_file_the_defaults` | Each setting comes from the highest source supplying it                  | Invalid merged policies; invalid shadowed values; `[scan]`; argument parsing |
| `state_properties`: `one_invalid_entry_rejects_the_whole_document`                  | One bad value rejects the document and clears earlier modes              | Bad envelope; non-string or duplicate keys; key syntax                       |
| `telemetry_properties`: `a_record_holds_exactly_the_fields_within_the_vocabulary`   | Kept fields survive, refused ones are absent, output is strict JSON      | Unknown operation or lifecycle; scalar subclasses; the sink                  |
| `statsd_properties`: `a_refused_field_changes_no_line`                              | Accepted numbers and labels are written; refused additions alter no line | Records that are not exportable; field order; the socket                     |
| `statsd_properties`: `a_written_value_reads_back_as_the_record_value`               | Counter and timer text reads back to the value, without sign or exponent | Integers; values outside 0 to `10**12`                                       |

## Context and orientation

- `rust_cleanup/config.py`: `parse_duration(text)` turns `"90s"`, `"10m"` or
  `"2h"` into seconds; `DEFAULT_CONFIG` holds the built-in policy.
- `rust_cleanup/config_loading.py`: `load_config(path, cli_overrides)` overlays
  command-line values on TOML values on the defaults, then validates: each
  percentage is an integer from 0 to 100, each exit is below its entry, and the
  critical entry is above the pressure entry.
- `rust_cleanup/state.py`: `StateStore.load(warn)` reads
  `{"version": 1, "filesystems": {"<mount>\u0000<device>": "<mode>"}}` and
  returns `LOADED`, `ABSENT` or `MALFORMED`. One bad entry rejects the whole
  document and leaves the store empty.
- `rust_cleanup/observability.py`:
  `EventEmitter.emit(operation, lifecycle, **fields)` drops a field whose name
  or value is outside the vocabulary. A counter is a non-boolean number from 0
  to `10**12`, rounded to three places.
- `rust_cleanup/statsd_lines.py`: `render_statsd_lines(record)` turns a finish
  record into metric lines and applies its own checks, so that a forged record
  cannot add a series.
- `rust_cleanup/roots.py`: `select_scan_roots(explicit=, configured=, home=)`
  takes `home` as a path or as a function returning one. The command line
  passes a function.

The property inventory and mutation appendices of the roadmap 1.3.1 plan name
four gaps this task closes: no test sends an unknown numeric field to the
renderer; none sends exactly `10**12` to a counter; none checks the written
text of a float with more than six decimals; and none selects default roots with
`home` as a function. The first matters most, because that check is what stops
a forged record widening the metric series.

Skills used: `execplans`, `hypothesis`, `python-router`, `leta`.

## Conformance basis

- `docs/roadmap.md` task 1.3.4 and `docs/design-doc.md` sections 4, 5, 7 and
  9.1 at `f68e5e9`. There is no separate terms of reference.
- Roadmap 1.3.4 lists 1.3.1 as a prerequisite. The layer
  now directly below is 1.3.3; 1.3.1 is not yet below this branch, so this plan
  uses only its inventory text.
- `REQ-duration`: `s`, `m` and `h` scaling holds over constructed valid input.
- `REQ-precedence`: command line over TOML over default holds.
- `REQ-state`: a malformed state entry invalidates the whole document.
- `REQ-telemetry`: vocabulary, numeric bounds, booleans, non-finite values and
  structured payloads are exercised by generated field and value combinations.
- `REQ-independent`: assertions are independent or metamorphic.
- `REQ-preserve`: named examples and real I/O checks stay.

Trace: `REQ-duration`, `REQ-precedence`, `REQ-state` to `EP-M1`;
`REQ-telemetry` to `EP-M2`; `REQ-independent`, `REQ-preserve` to all.

Design section 9.1 is not edited: roadmap 1.3.1 rewrites its table and
inventory in a lower layer.

## Verification plan

### Invariants

- `INV-duration`: for a positive integer `n`, `parse_duration(f"{n}s")` is `n`;
  `n` minutes equal `60n` seconds; `n` hours equal `60n` minutes; leading zeros
  change nothing.
- `INV-precedence`: for each of the seven settings, the loaded value is the
  command-line value if given, else the TOML value if present, else the
  default, and a shadowed (valid) TOML value has no effect.
- `INV-state`: a document with one invalid entry at any position among valid
  ones loads as `MALFORMED`, warns once, and leaves no mode behind, including a
  mode loaded before.
- `INV-emit`: an emitted record holds `operation`, `lifecycle` and exactly the
  fields labelled "kept", and encodes as strict JSON.
- `INV-render`: adding a field the renderer must refuse leaves its output
  unchanged, and a refused label reads `unset`.
- `INV-written`: a written counter or timer value reads back as the input, over
  every accepted finite value.

### Axioms (trusted, not verified here)

- `AXIOM-libraries`: `tomllib`, `json`, `float(text)` and Hypothesis behave as
  documented.

### Methods per obligation

Each property runs in ordinary pytest under `make test`. "Planted fault" names
the change made in a copy of `rust_cleanup/` that the property must reject.

`INV-duration`, in `tests/test_config_properties.py`. The amount is drawn from
1 to `10**9` with up to three leading zeros. The oracle is the unit factors 1,
60 and 3,600, written out in the test. Planted faults: minutes worth 61
seconds; hours worth 60 seconds; long durations clamped. Not covered: rejected
spellings, which the named examples sample; non-ASCII digits; amounts too long
for `int` to read.

`INV-precedence`, in the same module. A composite strategy first chooses, for
each setting, a source: default, TOML, or command line with or without a second
TOML value beneath it. It then builds an effective policy that obeys the
ordering rules, holding the default settings at their defaults, so no example
is filtered out. The oracle is that effective policy, with expected seconds
worked out from the drawn amount and unit and the defaults written out, so
nothing expected comes from the code under test. It writes a real TOML file and
calls `load_config`. Non-vacuity: `event()` counts show each source for each
setting. Planted faults: command-line values applied before the TOML values;
one TOML key mapped to another setting. Not covered: invalid merged policies
(named examples); invalid shadowed values (D5); `[scan]`; how the command line
builds the override mapping; choice of the configuration file.

`INV-state`, in `tests/test_state_properties.py`. It draws one to five valid
entries, and one bad value (null, boolean, number, list, object, or a string
that is not a mode, including changed case and padding) at a drawn key and
position. It loads the valid document first, checks one of its modes is found,
then loads the broken one into the same store through a real file. Planted
faults: skip the bad entry and keep the rest; keep earlier modes when
rejecting. Not covered: a bad version or envelope and undecodable bytes (named
examples); a non-string key, which JSON cannot carry; duplicate keys; key
syntax, which the loader does not check.

`INV-emit`, in `tests/test_telemetry_properties.py`. Each drawn field is a
name, a value and a label "kept" or "refused" fixed by the strategy that made
it: counters in range, at `10**12` and one past it, negative, non-finite,
boolean, text and structured; `dry_run` with booleans and others; `outcome`,
`mode` and `correlation` with vocabulary and other text; unknown names with any
value. Several fields go into one record. `operation` and `lifecycle` are drawn
and asserted. The vocabulary is written out in `tests/telemetry_vocabulary.py`,
and one named test pins production to it. A kept float is within `0.0006` of
the input: three places, plus the spacing of floats near `10**12`. Planted
faults: booleans accepted as counters; upper bound `<` instead of `<=`; unknown
names accepted; mode vocabulary check removed. Not covered: unknown operation
or lifecycle (named example); fields named `operation` or `lifecycle`, which
Python rejects; subclasses of the scalar types; the logging sink.

`INV-render`, in `tests/test_statsd_properties.py`. A generated finish record
of accepted fields is rendered; then refused additions are merged in: unknown
field names with bounded numbers, and known counters with negative, oversized,
non-finite, boolean, textual or structured values. The two outputs must be
equal. Every line of the accepted record must carry its operation in the metric
name and the three labels, with `unset` written out for an absent one, so a
refused label is shown to read `unset`. The accepted record's own numbers and
labels are first read back from its lines, so two empty outputs cannot compare
equal; further planted faults render nothing, drop counters and drop labels.
Planted faults: `or` changed to `and` in the field-name test; the boolean check
removed; the finiteness and bound check removed. Not covered: records that are
not finish records or name an unknown operation (named examples); order of
fields; the socket sink.

`INV-written`, in the same module. A finite float from 0 to `10**12`,
subnormals included, is written as a counter and as the duration; `float()` of
the written text equals it, and the text holds no exponent and no sign.
Examples include `0.1234567`, `5e-324`, `-0.0` and `float(10**12)`. The two
`@example` values `10**12` and `10**12 + 1` join the existing counter property.
Planted faults: format with six decimals; upper bound `<`; the former exponent
branch. Not covered: integers, whose text is `str`.

### Where expected values come from

For each assertion: which name imported from `rust_cleanup` does its expected
value, filter or drawn population depend on, and what pins that name? Names
that are only the code under test are not listed as dependencies.

| Property          | Code under test               | Expected values, filters and populations                                  | Pinned by                                    |
| ----------------- | ----------------------------- | ------------------------------------------------------------------------- | -------------------------------------------- |
| Unit scaling      | `parse_duration`              | Literal units and factors in the module                                   | No other import                              |
| Precedence        | `load_config`                 | Literal setting names, defaults, units and ranges                         | No other import                              |
| One invalid entry | `StateStore.load`, `mode_for` | Literal mode names, version 1 and `"malformed"`; `FilesystemIdentity`     | `test_the_mode_names_are_the_persisted_ones` |
| Emitted record    | `EventEmitter.emit`           | Vocabulary and bounds as literals                                         | `test_the_vocabulary_is_the_documented_one`  |
| Refused field     | `render_statsd_lines`         | Vocabulary literals; series named by full name and type; literal tags     | The same test, for the vocabulary            |
| Written value     | `render_statsd_lines`         | Literal names and types of the `deleted` counter and the `duration` timer | No other import                              |

`FilesystemIdentity` only builds the lookup key. That the lookup can succeed is
shown by the property itself, which first finds a mode from the valid document.
`Mode` is imported only by the test that pins its values. `FIELDS`, the names
the emitter accepts, is pinned to the union of the three kinds.

The default-roots gap gets one example in `tests/test_scan_root_lazy_home.py`:
`select_scan_roots` with `home` as a function returns both built-in roots under
a real temporary directory and calls the function once. Planted fault: the
function is not called. Not covered: a function that raises, which
`test_cli_scan_home_errors.py` samples.

No proof or symbolic search is planned: these are input checks, and roadmap
1.3.2 owns symbolic search.

### Suggested acceptance scenarios (proposed; no BDD runner here)

```gherkin
Feature: Bounded boundaries refuse generated bad input
  Scenario: One bad state entry discards the document
    Given a loaded state document
    When a document with one invalid entry is loaded
    Then it is reported malformed and no mode remains
  Scenario: A forged field cannot add a metric series
    Given a finish record
    When an unknown numeric field is added
    Then the rendered lines do not change
```

## Plan of work

`EP-M1` adds the configuration and state modules. `EP-M2` adds the two
telemetry modules, the two examples and the `home` test. `EP-M3` ticks roadmap
1.3.4 and completes this plan.

For planted faults, copy `rust_cleanup/` to a directory outside the worktree,
change one line in the copy, and run the one test module with that directory
first on `PYTHONPATH`. Before trusting a result, check that
`rust_cleanup.__file__` resolves into the copy and that the module passes
against an unchanged copy. No tracked file is edited. Record each fault and the
failing test here.

## Milestones and plateaus

- `EP-M1`: configuration and state properties pass and reject their faults.
  Conformance: no production change. Recovery: revert the commit. Remaining:
  telemetry, `home`, documents. Compatibility: none.
- `EP-M2`: telemetry properties and the `home` example likewise. Recovery:
  revert. Remaining: documents. Compatibility: none.
- `EP-M3`: roadmap ticked, plan complete. Compatibility: none.

## Concrete steps

Working directory: the repository root.

```plaintext
Focused:  uv run pytest tests/test_config_properties.py   -> all pass
Fault:    PYTHONPATH=<copy> uv run pytest <module>        -> the property fails
Gates:    make fmt check-fmt lint typecheck markdownlint nixie audit test
```

Gates run one at a time, in that order, with four test workers.

## Validation and acceptance

- `make test` passes.
- Each planted fault above makes its named property fail.
- `git diff --stat origin/roadmap-1-3-3...HEAD` shows only `tests/`,
  `docs/roadmap.md`, `docs/developers-guide.md` (D10),
  `rust_cleanup/statsd_lines.py` and this plan.

## Idempotence and recovery

Every command can be repeated. Fault copies live outside the worktree and can
be deleted at any time.

## Artefacts and notes

Fault-run logs are kept in the repository's scratch sidecar and expire; the
results are recorded here.

## Interfaces and dependencies

No new interface or dependency.

## Revision note

- 2026-12-25: first draft.
- 2026-12-25: approved. D4 became a fix in this task, D5 goes to the user, and
  D6 adds the random-data-only fault runs. The constraints, tolerances,
  `INV-written` and acceptance changed to match.
- 2026-12-26: completed. Recorded results, outcomes and inventory rows.
- 2026-12-26: review follow-up. Stronger refusal property, explicit alphabets,
  and the test limit raised (D7). No milestone changed.
- 2026-12-26: replayed onto 1.3.3; the comparison base and acceptance diff
  changed to match. No milestone changed.
- 2026-12-27: replayed with the stack onto main. Leftover deadline settings
  removed, and the line count, gate run and timeout risk brought up to date. No
  milestone changed.
