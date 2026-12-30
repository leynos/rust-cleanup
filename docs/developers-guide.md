# Developer guide

Read the [technical design](design-doc.md) for the implemented architecture and
its safety boundaries, and the [users' guide](users-guide.md) for operation. The
[draft roadmap](roadmap.md) and
[accepted ADR 001](adr-001-combined-target-and-artefact-cleanup.md) describe
combined cleanup work that is not implemented yet.
[ADR 003](adr-003-statsd-metrics-export.md) records the optional metrics export.

## Source import

The initial implementation and test suite were imported from
`dev-env-rocky/python/rust_cleanup` at revision
`8dbf0e665127b9cd8b1dda3a0f48a22e6717abdd`. Runtime modules were copied into
the existing top-level `rust_cleanup/` package. Explicit status reads preserve
inspection errors on Python 3.14, whose `Path.exists()` and `Path.is_file()`
predicates suppress those errors. The imported regression tests cover
unreadable roots and linked candidates. Explicit type narrowing records the
validated TOML table and string-list contracts for the pinned type checker. The
console entry point remains `rust-cleanup = rust_cleanup:main`. This repository
retains its generated Python 3.14 baseline and quality tooling; the original
package declared an older Python floor.

The cleaner's command line is parsed with Cyclopts, the only direct runtime
dependency (see [ADR 005](adr-005-cyclopts-cleaner-command-line.md)); the rest
of the runtime uses the Python standard library, and the lease launcher stays
on argparse. `rust_cleanup.cli` imports the parser module lazily so importing
the package does not load Cyclopts. Hypothesis supplies the imported property
tests, Syrupy preserves the CLI snapshot contracts, and Jinja2 renders the
timer acceptance fixture. Tests remain under top-level `tests/`. The subprocess
locking test uses this repository's package root. The original Ansible timer
template is retained under `tests/fixtures/` for the timer tests; Ansible
provisioning remains in `dev-env-rocky`.

Ordinary tests do not modify systemd units. The host acceptance test requires
`RUST_CLEANUP_HOST_ACCEPTANCE=1` and an available Linux systemd user manager.
Run it only on a suitable test host. The cleaner itself relies on Linux process
inspection and advisory filesystem locks.

See [Repository layout](repository-layout.md) for the imported component
boundaries and [Users' guide](users-guide.md) for cleanup policy and usage.

This guide explains the contributor workflow for rust-cleanup.

## Symbolic contracts

`make verify-contracts` searches the contracts under `tests/contracts/` with
CrossHair. It is not part of `make test` or `make all`. It builds its own
environment at the project baseline, Python 3.14, in `.tools/verify-venv`,
because verdicts depend on the interpreter.

`scripts/verify_contracts.py` exits 0 only when every required claim is
reported "Confirmed over all paths" and every control is rejected, 1 for a
counterexample, and 2 for anything unverified: an inconclusive or missing
report, a skipped target, a tool failure, or a wall-clock limit reached. A
counterexample gives 1 even when something else went unverified. A target whose
search fails is named and the rest are still searched. CrossHair is silent on
standard error when it works and exits 1 only to report a counterexample, so a
process that does otherwise leaves its target unverified.

Those statuses are the script's. `make verify-contracts` only fails or passes,
because Make exits 2 for any failing recipe. The verdict is the last line of
the script's standard output: `verified`, `REFUTED` or `NOT VERIFIED`. Make
prints its own error after it, on standard error. No verdict line, as when
preparing the environment fails, means not verified. A run narrowed with
`--module` says that it was partial and names what it searched.

The script takes its options from the command line only. This departs from the
[scripting standards](scripting-standards.md), which ask for `INPUT_`
variables: an inherited `INPUT_MODULE` or `INPUT_SOURCE` would narrow the run,
or search another tree, and it would still report `verified`.

### Writing a contract

Write a function under `tests/contracts/` that calls the production predicate.
Import its annotated types at run time. CrossHair silently skips a function
whose annotations it cannot resolve. State the domain in PEP 316 `pre:` clauses
and each claim in a `post:` clause. The runner selects `--analysis_kind=PEP316`.

Add the function to `MANIFEST` in `scripts/verify_contracts.py`, with one
`Expect` value per postcondition in source order. Use `CONFIRMED` for required
claims. An `OPTIONAL` claim may remain inconclusive, but a counterexample still
fails the run. Use `REFUTED` for a deliberately false control and `UNMET` for a
control with an impossible precondition. Neither counts as evidence for a
production claim.

In `scripts/contract_source.py`, `read_harness` reads one source file into a
`ParsedHarness`. Reuse its precondition and postcondition line numbers for
every target in that module. A missing, undecodable or malformed source raises
`UnverifiedError` before the runner lists the module. The function
`check_targets` requires an array of targets. Its private `_listing_entry`
parser checks each entry, even a skipped target, for a non-blank string name
and a JSON Boolean `checked`. A string such as `"false"` fails the listing
before any claim in the module is searched. The checked names must match the
manifest. In `scripts/contract_report.py`, `read_report` associates reports
with claims and `status_of` compares observed verdicts with expectations. The
launcher in `scripts/crosshair_process.py` sets the executable and deadline. It
uses `tests/checked_run.py`'s `run_within` to return the command result even
for a non-zero exit or raise `TimeoutError` at the deadline. In tests, the
`let_the_stub_answer` fixture in `tests/crosshair_double.py` lets the runner
find the CmdMox double and pass its socket and timeout settings.

Run `make verify-contracts`, or dispatch the "Verify contracts" workflow,
before merging a change to `initial_mode`, `transition_mode`, `mode_cutoff`,
`exit_watermark`, `is_eligible`, or `is_recovered`, to a harness, or to the
`crosshair-tool` or `z3-solver` pin. Nothing runs it on a push or a schedule.

### Budgets and run time

The pins are `crosshair-tool` 0.0.118 and `z3-solver` 5.5.0.0. Each condition
has 60 CPU seconds, each harness 600 wall-clock seconds, and the whole run
1,500. On 2026-12-26 a whole run took 47 to 58 wall-clock seconds on a loaded
32-core machine, and no claim took more than 7 CPU seconds. A slower machine
takes longer.

The condition and path budgets count CPU seconds. Each Z3 query also has a
wall-clock limit of half the per-path timeout, which the runner sets to 30.

Each target is searched in a CrossHair process of its own. Claims confirmed
alone were seen not to confirm when their whole module was searched in one
process, so do not merge the processes to save time.

### When a claim counts

"Not confirmed" means that the search gave up, not that a counterexample
exists. The script's exit status 2 means "not established", never "wrong".

The number of environment variables a CrossHair process has can decide whether
it confirms a claim. The cause is not known. Three claims failed together
within a run and confirmed together at other times, from the same code. On a
32-core machine they failed at loads of 13 to 40 and passed at 57 to 110, so a
heavy load was not needed for the failure. They failed with the per-path limit
at 30; whether 30 helps under a heavy load was not compared. One of them,
replayed by hand, was unaffected by the length of the environment values and
behaved as it did when the runner started it. None of this shows that load or
the path limit never matters: each Z3 query has a wall-clock limit. The runner
therefore starts CrossHair with six named variables (`PATH`, `HOME`, `TMPDIR`,
`LANG`, `PYTHONHASHSEED` and `PYTHONPATH`) and none of the caller's others,
which removes the difference in number that was seen to matter. The values of
`PATH`, `HOME` and `TMPDIR` are still the caller's. With the cause unknown,
this does not promise the same answer everywhere.

A claim therefore counts only after `make spread-contracts` has confirmed it at
every size in `scripts/spread_contracts.py`: 6 to 82 variables in steps of
four, and 67, 79, 83 and 87, made up with variables that nothing reads. Name
claims to search only those, as in
`make spread-contracts CLAIM=pressure_contracts.critical_is_held`, which passes
`--claim`. `CLAIM` counts only on Make's command line, not from the
environment, and the script reads no `INPUT_` variables. It runs at most four
searches at once and stops each claim at its first failure. It prints the
versions first, and its last line of standard output is the verdict:
`qualified`, `REFUTED` or `NOT QUALIFIED`, followed for a narrowed run by how
many of the claims it searched. Repeated runs in one environment are one
sample. Do this when a claim, the code under it or a pinned tool changes; it is
not a gate and no workflow runs it. A claim that fails at any size is restated
over parts that cover exactly the same inputs, and measured again.

The spread reads each selected harness once with `read_harness` before starting
its workers. It uses the same source line numbers for every size. An unreadable
source or a mismatch in a selected target's postcondition count means that
target cannot qualify. Keep the checkout unchanged until the run finishes.

If a run leaves a claim unconfirmed, do not raise limits or add retries. First
record the `argv`, working directory, environment variable names, load,
`/proc/pressure` and memory figures, then search the claim again by hand with
`crosshair check -v`. Environment values can hold credentials, so do not copy
them into reports.

### What the contracts do not cover

The filesystem, `/proc`, locks, subprocesses, and the whole sweep are outside
symbolic search.

Table: Input domains the contracts assume.

| Input         | Domain                                                       |
| ------------- | ------------------------------------------------------------ |
| Watermarks    | `0 <= px < pe <= cx < ce <= 100`, the symbolic search domain |
| Usage         | Finite, from 0 to 100                                        |
| Activity time | Any float, or `None` for unknown                             |
| Cutoff time   | Any float                                                    |

The loader checks each exit against its own entry and requires critical entry
above pressure entry. Only the symbolic watermark search requires `pe <= cx`.
For example, pressure entry and exit (80, 75) and critical entry and exit (95,
70) are valid. This configuration is outside that search. The generated
histories below include an explicit regression that remains critical at 70 and
leaves critical at 69.

A target is eligible only when its activity is strictly before the cutoff.
Unknown, equal, `+inf` and NaN activity are never eligible, and nothing is
eligible under a `-inf` or NaN cutoff.

Usage cannot be NaN in production: `usage_percent` in `filesystem.py` computes
`used * 100 / total` from whole block counts and raises `OSError` for a zero
total. A NaN would read as normal mode from `initial_mode`, and would take a
critical filesystem down to pressure mode, so a new source of usage must refuse
it.

Table: What is not searched, and the generated property that stands in.

| Gap                                 | Fallback                                                                                       |
| ----------------------------------- | ---------------------------------------------------------------------------------------------- |
| Previous mode left symbolic         | `test_each_reading_selects_the_latched_mode`                                                   |
| Valid configurations with `cx < pe` | `test_each_reading_selects_the_latched_mode`                                                   |
| Configuration left symbolic         | `test_each_reading_selects_the_latched_mode`                                                   |
| A whole plan and its order          | `test_a_plan_holds_exactly_the_stale_targets_in_a_total_order`                                 |
| A sweep's deletions and saved mode  | `test_sweeps_stop_only_below_the_watermark_and_keep_the_selected_mode` and the sweep histories |

Some shapes do not search well. Write a claim around them.

- A symbolic `Mode` beside a float can crash CrossHair, so harnesses name the
  mode in code.
- A symbolic `CleanupConfig` or `FilesystemPlan` was not confirmed, so
  harnesses build them from numbers. In the pressure harness each fixed pair
  holds the entry and exit values for one mode. These four integers vary
  independently, subject to the claim's preconditions.
- Some claims are confirmed dependably only when split at a watermark, each
  part having one outcome. These are entry into critical, for any starting
  mode; "normal exactly when usage is below `pe`" at the start; and "normal
  again only below `px`" from critical mode. The parts must still cover the
  whole usage range, watermarks included.

### Comparing a pure refactor

Before replacing a pure predicate, compare the old and new forms with
`crosshair diffbehavior`. It cannot read the signature of a production function
whose annotations are imported only for type checking, so write a scratch
module with an `old` and a `new` wrapper that take plain numbers, import every
annotated type at run time, and call the two forms. Then run, with that
module's directory on `PYTHONPATH` beside the repository root:

```bash
.tools/verify-venv/bin/crosshair diffbehavior \
  --per_condition_timeout=60 comparison.old comparison.new
```

Exit status 1 shows an input on which they differ. Exit status 0 means that no
difference was found within the budget, which is evidence and not a proof. The
wrappers carry no preconditions, so check that a difference lies in the domain
above.

## Static analysis exceptions

The serial matrix uses six pytest hooks for option registration, configuration,
collection, deselection, phase reports and session completion. Pytest discovers
these by exact name, along with the sequence suite's autouse fixture
`_synthetic_processes`. Vulture lists those seven names explicitly. Revisit
these entries when changing the matrix plugin or fixture. The process controls
exercise plugin discovery and refusal of incomplete runs.

Vulture checks the top-level test tree. Its configured name exceptions cover
pytest plugin registration (`pytestmark`, `pytest_plugins`), the logging
restore fixture (`_restore_package_logging`), the autouse fixture
`_isolated_cargo_environment`, the shared XDG fixture and its per-module
wrappers (`isolate_xdg`, `_isolate_xdg`), the autouse fixture that keeps the
lease launcher's exec out of the test process
(`_never_replace_the_test_process`), Python's `__call__` and
`DatagramSender.send` protocols, and `RunOptions` fields consumed through
keyword expansion into `CleanupRun` (`dry_run`, `state_store`, `file_identity`,
`active_build_detector`, `usage_getter`, `identity_getter`, `events`,
`correlation`). These are runtime entry points and typed-dictionary keys;
removing them changes test behaviour. Methods decorated with `@rule` or
`@initialize` are also excepted, because Hypothesis calls them by way of those
decorators; an undecorated unused method beside them is still reported. Other
test helpers remain checked.

Vulture skips `tests/contracts/`, whose functions CrossHair calls, not Python.
`tests/test_verify_contracts_shipped.py` requires the runner's manifest to name
every one of them.

Subprocess tests use fixed executable arguments without a shell. Their narrow
Ruff annotations describe why a separate process is necessary to test lock
contention, or why importing `CompletedProcess` is harmless.

`tool.skylos.whitelist.documented` records `_fields_`, which `ctypes` reads
from a structure's class body to define its layout. `df12-skylos prune` lists
entries that no longer hide anything, and `df12-skylos prune --write` removes
them.

### Import duplication follow-up

The imported test suite contains repeated arrangements for separate safety
contracts. Its source import retains those scenarios and records reviewed
families in `tool.duplication_gate.allow`, with a reason, the imported
locations, and a link to this follow-up. The whole checkout remains in the
detector's scope with the existing mode and size threshold.

The allowlist format supports path and symbol keys, rather than content hashes.
A named entry covers that symbol; an unnamed detector location requires a path
key. Path keys can therefore cover later families wholly within the same listed
paths. Treat these entries as an import baseline, not as permission to add
further duplication. Review changes in those paths for repeated logic.

Reduce that baseline in focused refactors after the import:

- Parameterize malformed-state and account-home cases while retaining their
  distinct corrupt inputs and semantic assertions, then remove their entries.
- Consolidate repeated CLI isolation and invocation arrangements using the
  existing `conftest.py` and rendering helpers, then remove matching entries.
- Reuse telemetry sweep arrangements while keeping lifecycle, timing, and
  secrecy assertions visible in each test, then remove matching entries.
- Review filesystem, process, and scan-root families for reusable setup. Keep
  scenario-specific safety assertions separate, and remove obsolete entries.
- Retain deliberate API re-exports, explicit imports, and separate telemetry
  event schemas only where their recorded reasons still apply.

Run `make lint` and `make test` after each refactor. Do not replace these
entries with directory exclusions or a higher detector threshold.

## Local workflow

The public entrypoint for formatting, linting, typechecking, tests, and
spelling is `make all`. Narrower Make targets may be invoked when investigating
a specific failure, and changes should be reconciled with the aggregate gate
before being considered complete.

`make lint` checks tracked and untracked Python sources discovered by Git,
including sources under hidden action directories. It runs Ruff 0.17.8,
Interrogate for 100% docstring coverage, Pylint, the DF12 Python lint plugin,
Ambrleaks on `tests/`, the strict Skylos gate and Vulture on test helpers, the
shared Nose duplication gate, and workflow/action validation. Pylint's base
sweep runs on CPython 3.14, and the pinned DF12 Python Lints, Ambrleaks,
Skylos, Vulture, and duplication tools run as isolated tools on Python 3.14.

With default Git source discovery, `fmt`, `check-fmt`, `lint-python`, and
`typecheck` stop with a diagnostic before running tools if Git or repository
metadata is unavailable. GNU Make 4.2 or newer captures one Git result and
checks its `.SHELLSTATUS` immediately; the tools share that captured source
list. `help` and `build` do not depend on source discovery; run the quality
gates from a Git checkout.

`make typecheck` runs `ty`, pinned at `0.0.56`: unpinned installations broke
repositories when ty 0.0.56 landed. Bump the pin deliberately — update the
version and fix any new diagnostics in the same pull request.

Ruff and `ty` run from isolated tools on Python 3.14; their versions are pinned
to Ruff 0.17.8 and `ty` 0.0.56. `make check-fmt` and `make fmt` also check or
apply Markdown table formatting with mdtablefix 0.6.1.

`make lint-actions` validates YAML under `.github/` with yamllint 1.38.0,
workflow syntax with actionlint, composite actions with action-validator, and
shell scripts with shellcheck. `make markdownlint` runs markdownlint-cli2 and
the spelling gate. Spelling uses `typos-config-builder` with scope `all`.
`make nixie` validates the Mermaid diagrams in Markdown; it is separate from
`make all`, so run it whenever a diagram changes.

`tests/test_removal_cargo.py` builds real crates and stops their removal. It is
opt-in: set `RUST_CLEANUP_CARGO_ACCEPTANCE=1` and give `RUST_CLEANUP_CARGO` a
comma-separated list of Cargo toolchains (default `stable`), all of which must
be installed, for example:

```bash
RUST_CLEANUP_CARGO_ACCEPTANCE=1 RUST_CLEANUP_CARGO=1.99.1,1.100.1 \
  pytest tests/test_removal_cargo.py
```

Run `make audit` as the dependency vulnerability gate. It runs `pip-audit` for
the Python dependencies.

Property tests run without Hypothesis's per-example deadline, which on a loaded
machine fails on the load rather than the code. `tests/hypothesis_support.py`
is the one place that sets this: its profile takes every other setting from the
profile in force, Hypothesis's `ci` profile included, and an explicit
`@settings` still wins. Do not add `deadline=None` to a test.
`--hypothesis-profile` replaces the profile, deadline and all. pytest's time
limit, in `pyproject.toml` or a test's `timeout` mark, stops a hung test.

No test may depend on how full the machine's filesystem is, or on which
processes are running on it, unless that is its subject. A test that sweeps in
process supplies `usage_getter` and, where the result depends on it,
`active_build_detector` to `cli.main`. These keyword arguments feed the existing
`CleanupRun` ports for one invocation. Neither has a command-line or
configuration equivalent. A test that asserts what a run of the command does
starts it through `tests/fixed_host.py`, which gives the child both before it
calls the command's entry point.

## Command-line parser

`rust_cleanup/cli_arguments.py` owns the grammar of `rust-cleanup` and nothing
else. `parse_arguments(argv)` returns a `CliArguments`, and
`rust_cleanup/cli.py` consumes that typed result and decides what it means.
[ADR 005](adr-005-cyclopts-cleaner-command-line.md) records the decision.
`rust-cleanup-lease` is separate: `rust_cleanup/lease_arguments.py` parses it
with argparse.

`parse_arguments` reads `sys.argv[1:]` when `argv` is `None`. A usage error is
reported on standard error and raises `SystemExit` with status 2
(`USAGE_ERROR_STATUS`); help is printed and raises `SystemExit` with status 0.

- `CliArguments` is the whole result: `paths`, `dry_run`, `verbose`, `config`,
  `trust_output` and `overrides`. An empty `paths` means the configured
  defaults. Paths are not checked here.
- `PolicyOverrides` holds the retention and artefact options. Each field is
  named after its option, and `None` means the option was not given. A switch
  field must default to `None`, not `False`, because any other value conflicts
  with `--trust-output`. The artefact switches are lists, one boolean for each
  occurrence, because Cyclopts discards a flag's earlier occurrences before any
  converter or validator sees them. `cli.py` passes `loader_values()`, which
  turns a given switch into `True`, to `load_config`, so a field name must
  match the loader's override key. Durations stay text; the loader validates
  them.
- `InvocationOptions` groups the other options for Cyclopts, which offers each
  field as its own flag. Nothing outside the parser module uses it.

`cli.py` imports the parser module only inside `main`. Importing `rust_cleanup`
or running the lease launcher must not load Cyclopts;
`tests/test_cli_process.py` checks that importing either one does not, in a
fresh interpreter.

Cyclopts converts only the last occurrence of a repeated scalar option. An
option whose conversion can fail needs `n_tokens=-1` and a converter that
checks every token, as the percentages have, plus an explicit `metavar` to keep
`...` out of the help. Such types live in `rust_cleanup/cli_converters.py`,
which holds only what makes Cyclopts keep and check every occurrence; defaults,
precedence and file values stay in the loader. Reuse an existing type before
adding another. A flag cannot use a converter in this way, so the artefact
switches are declared as lists.

The loader is split by concern. `config_loading.py` decides precedence between
sources, `config_values.py` checks single values and tables, `scan_config.py`
owns `[scan]`, and `artefact_config.py` owns `[cleanup.artefacts]` and its
options. Keep `_watermark_error` private to the loader. It compares thresholds
only after all settings have been resolved. The loader's `_switches` checks
scalar override values before the file policy. Cyclopts checks repeated tokens
separately. In `tests/test_config_properties.py`, combine the independent
switch and age layers only for disjoint settings. Each layer supplies its own
expected value without consulting the loader.

When an option changes, update:

- `rust_cleanup/cli_arguments.py`, then `cli.py` or the configuration loader if
  its meaning changes;
- `tests/test_cli_arguments.py`, marking a deliberate change of behaviour as
  `DELIBERATE CHANGE`, and `tests/test_cli_repeated_values.py` for a value that
  is converted;
- `tests/__snapshots__/test_cli_snapshots.ambr`, which pins the help and usage
  errors;
- `tests/cli_support.py`, if the option's value reaches somewhere the helper
  does not record; and
- the [users' guide](users-guide.md).

`tests/cli_support.py` provides `make_invoker` and the `invoke` fixture. They
run `cli.main` in-process with the loader, lock, sweep and renderer replaced by
recorders, and return an `Observed` holding the status, the values those
recorders received and both output streams. `tests/test_cli_process.py` runs
the installed command instead, with a private home and XDG directories.

## Ports and injectable boundaries

The sweep is a hexagonal application: the domain defines narrow ports, the
adapters implement them, and `sweep.py` composes both through `CleanupRun`.
Tests script the ports instead of patching module attributes.

- `profile_guard`, `revalidate`, and `remove_group` are adapters, not ports:
  each is written against system calls. `AttemptPorts` in `group_attempt.py`
  supplies the port above them. The tests in `tests/attempt_world.py` script
  that port. Adapter tests inject faults at the system calls and their thin
  wrappers by patching `os` and `fcntl`, and supply a mount table by path.
  `fcntl`. An optional `mount_source` callable supplies fresh mountinfo bytes
  per guard acquisition; the default reads the live kernel table. This adapter
  evidence seam is not a user option. The pure `profile_guard_mounts` decision
  reuses the shared parser and unchanged accepted-type policy, including
  duplicate accepted matching entries. It belongs only to profile locking; the
  stricter atime policy remains separate.
- `UsageGetter`, `IdentityGetter`, `DirectoryDeleter`, and `LeftoverDeleter`
  (`filesystem.py`) measure used capacity, identify a backing mount, remove one
  tree, and finish a stopped removal. `filesystem.py` implements the first two;
  `removal.py` implements the deleters. A sweep given its own
  `DirectoryDeleter` and no `LeftoverDeleter` leaves stopped removals alone.
  `delete_directory` (`removal.py`), which the package exports, deletes without
  the checks below, the mount check among them, and is only for callers that
  have made them.
- Stopped-removal boundary. `removal.py` (`delete_directory`, `finish_target`)
  composes `durability.py` (marker, moves, directory syncs, `discard`) and
  `freeing.py` (`free_rebuildable_space`, the full-disk policy). `holding.py`
  recognizes holding directories: `is_holding` raises when an entry with the
  prefix cannot be read, `entered_directories` reports such a one and keeps a
  walk out of it, and `walk_outside_holdings` is the discovery walk.
  `leftovers.py` (`finish_leftovers`, given a `LeftoverRequest`) finishes what
  a removal left; `sweep_leftovers` calls it for a sweep and emits its
  telemetry. Invariant: every reader that treats a target as build output must
  skip a directory that is recognized as holding, and must not take one it
  cannot read for output. The readers are `discovery.py`, `activity.py`,
  `cargo_layout.py`, `cargo_locks.py`, `fallback_survey.py`, `removal.py` and
  `freeing.py`.
- `ActivityGetter`, `EvidenceChecker`, and `ScopeResolver` (`reclaim.py`)
  answer the reclamation questions: newest artefact activity, whether discovery
  would still accept the directory, and whether the live path is still the
  planned directory inside an effective root. `evidence.py` and
  `FilesystemScopeResolver` (`sweep_discovery.py`) implement the latter two.
- Target inventory (`activity.py`). One walk, `inventory_target`, serves
  planning and the deletion pass. Planning takes an `InventoryGetter`, which
  `inventory_getter` makes from the `ActivityGetter` the sweep chose, once, for
  both passes: given `newest_mtime` it walks, and with any other it asks the
  adapter and walks nothing. A `Collector` is given the target and every entry
  in it with its `lstat` result, except the target's own cache marker and what
  is inside a holding directory. Neither a cache marker nor a holding directory
  counts as activity. A call with `None` for the status means that something
  could not be read and the entries are not the complete set. The collector's
  errors propagate. A collector costs one extra `lstat` per file; in the
  command, both preview and explicit group reclamation supply one.
  `tests/legacy_activity.py` is a frozen copy of the earlier walk, kept until
  roadmap 2.1.2 is merged. It shares `entered_directories` and the marker name
  with production. `tests/activity_trees.py` draws the trees on which the two
  walks are compared, and `tests/listing_probe.py` counts, in a child process,
  the directories one planning sweep lists. The probe uses one synthetic
  filesystem and stops at the first `filesystem_decision` start event. A
  missing event fails the measurement.
- `runs_within` (`running_programs.py`) says whether a process's executable
  lies below a directory, under ADR 001 A6. Only the group attempt calls it;
  `tests/test_unreached_modules.py` follows the imports of every console entry
  point. Only the cleaner may reach the guarded group path.
- Use `group_attempt._guarded` only around the profile guard. On a failed
  operation its exit stack delivers the original exception to the guard once. A
  secondary release error must leave that exception and its reason intact. This
  does not guarantee release through repeated asynchronous interruption.
- Use `group_attempt.preserve_primary` only for group recording, warning and
  lease release during unwinding. Without a primary exception the error must
  propagate. Otherwise keep the original exception and attach only the
  operation and secondary exception type. Never put paths or exception text in
  the note.
- The group callback consumes one observation per remover entry, including
  a refused first call. Use `refresh_usage(after_group=True)` after profile
  release, while the outer hold clock still runs. Buffer warnings until both
  guards have unwound. The normal plan has no recovery watermark. Failure to
  measure stops further mutation on this filesystem and withholds its mode
  write. A pre-entry refusal or a copied reason consumes no observation.
- `GroupExecution` partitions the final selection by filesystem once.
  `run_batch` claims the planned unit and checks the handle and every live
  target mapping. A mismatched lease preserves the batch. Only the record
  callback appends outcomes. Reuse it for progress even on interruption. Keep
  profile stops keyed by target and profile across interleaved groups. No more
  than 512 positions run under one lease. At five seconds no new group may
  begin. Already started attempts finish under their guards. The dispatcher's
  local remover records entry so that only actual calls trigger pressure
  readings. A copied refusal cannot trigger a second read. Keep the reading
  after profile release and before any next attempt, inside the outer time
  budget. Deliver its warning after release. Reuse the whole plan's
  `is_recovered` check before leasing and between groups. A deletion stage
  covers every fixed position, including a suffix preserved before leasing. Its
  outcome is `skipped` on prior recovery or `failed` on prior measurement loss.
  `Reclaimer.deletion_checks` supplies the same live adapters to both paths.
  The default `CleanupRun.prune_groups` is false. A command sets it only on
  explicit opt-in. The switch applies to all modes.
- `Lab` in `tests/test_mixed_policy.py` drives the command through fixed
  time, private state and new readers for each invocation. Reuse it for
  mixed-policy cases with several roots or non-zero exit statuses.
  `Site.command` remains the simpler single-root success fixture. `History` in
  `test_group_pressure_faults.py` supplies finite usage scripts. Its
  `trace_leases` method wraps a real private registry for both single sweeps
  and repeated CLI commands. Initial loss requires an adapter that raises
  `OSError` on each call, including preview. Two synthetic mount points on the
  same device exercise independent budgets and state keys. Native mount
  qualification requires separate witnesses. Keep the sibling comparison in
  `test_mixed_pressure_state.py` local to that fixture. Its `_check_sibling`
  uses the only critical stage to identify one filesystem in bounded telemetry.
  Other scenarios can have several filesystems in that mode.
- `attempt_group` (`group_attempt.py`) attempts one planned group and says what
  its outcome stops: nothing, the profile, or the target, by Table 2 of the
  3.1.2 plan. Its `AttemptPorts` default to the production guard, second
  listing, remover, and running-program check, so a caller gives the target
  checks, the invocation, and where records go. Locks that cannot be read count
  as changed, and a remover's `inventory-unavailable` is judged like any other
  refusal: the group alone stops when nothing went, the locks are current, and
  it lists again as checked.
- `ActiveBuildDetector` (`active_build.py`) reports active, uncertain, or free
  build ownership, and `LockProbe` (`cargo_locks.py`) reports a Cargo lock as
  held, free, or unknown. `proc_inspection.py` reads one process;
  `read_process_location` takes the resolver for absolute arguments, by default
  `path_resolution.resolve_argument`. The detector makes one
  `path_resolution.shared_resolver` for each pass over the processes, the first
  and each retry round, and never keeps it for another. It remembers only a
  path whose every part was there: sharing an answer from a failed lookup or a
  missing part could hide a target from the next build that names it.
  `path_containment.py` (`any_within` and `any_overlaps`) then compares those
  canonical paths as text, by whole components; never give it a path that has
  not been resolved. `proc_exit.py` judges whether a process that could not be
  read has exited, and answers `Liveness.ENDED`, `RUNNING` or `UNKNOWN`. It
  relies on kernel behaviour named in its docstring and must only ever answer
  `ENDED` on positive evidence; only that answer counts as gone.
  `judge_process` requires the `cwd` link to be absent;
  `judge_process_without_memory` judges the same threads for a process seen to
  have no memory, whose link may still read. Its `look_up_entry` only asks
  whether a process still has an entry, and answers `Presence.GONE`, `PRESENT`
  or `UNKNOWN`. The detector calls it when inspecting a process fails, and only
  `GONE` leaves the snapshot certain. `proc_reader.py` holds `ProcReader`, the
  port every read of a process's entry goes through;
  `ProcActiveBuildDetector.snapshot` takes it as `reader`, and tests replace it
  to refuse a read or to change a process between two. The real-process tests
  snapshot a table linking to the processes they made, so the host's other
  builds do not reach them. `exec_or_exit.py` says why a command line reads
  empty: `classify_empty_command_line` answers with an `EmptyCommandLine`, and
  only `HAS_MEMORY` (`execve`) and `ENDED` let the reading stand; the others
  fail the inspection with that reason. `exit_retry.py` has the detector look
  again, from the beginning, at a process that could not be inspected and was
  seen to lack its `cwd` link or its memory (`caught_exiting`). `memory_sign`
  reads `cmdline` and `statm`, and `cwd_link_sign` reads the `cwd` link; each
  answers `Sign.LACKING`, `HELD` or `UNREADABLE`, and only `LACKING` is
  evidence of an exit. `settle` sleeps each of `PAUSES` in turn while anything
  is pending, calls `new_look` once a round so that nothing resolved before a
  pause is reused, stops once `decided` says the snapshot is uncertain for
  another reason, does no I/O, and returns a `Retried` of counts that
  `inspect_active_builds` records. `snapshot` takes the `sleep` a test replaces.
- `LeaseInspector` and `LeaseGuard` (`reclaim.py`) separate read-only
  inspection from exclusive acquisition, `TreeLease` owns one held lease, and
  `FileIdentityGetter` re-reads a candidate's device and inode under the lease.
  `lease_registry.py` implements the guard with persistent `flock` files;
  `lease_inspection.py` is its read-only query half; `lease_handle.py` owns one
  holder descriptor and `lease_sidecar.py` publishes the advisory unit path;
  `cargo_env.py` interprets the GNU `env` wrapper and `cargo_supervision.py`
  refuses shells and process wrappers that hide Cargo; `lease_identity.py`,
  `cargo_wrapper.py`, `cargo_config.py`, `cargo_overrides.py` (Cargo's
  `--config`), `cargo_command.py` (the one reader of Cargo's global options),
  `cargo_settings.py`, `cargo_workspace.py`, `cargo_paths.py`, and
  `cargo_dirs.py` resolve and normalize units; `lease_policy.py` decides what
  needs no lease; `cargo_workspace.py` refuses unreadable or malformed
  manifests. `lease_launcher.py` is the build-side adapter, `lease_handoff.py`
  validates and passes descriptors to the workload, and `lease_lock.py` maps
  kernel `flock` outcomes. `lease_handoff.listed_descriptors` returns the raw
  `RUST_CLEANUP_LEASE_FDS` entries without registry validation; the launcher
  uses that list for the marker collision check, so a descriptor the caller
  listed is refused as a marker even when the registry cannot confirm it.
  `lease_arguments.py` parses the command line. For `--unleased-on-refusal`,
  `lease_unleased.py` starts the workload, `lease_lock_targets.py` names the
  trees, `lease_unleased_locks.py` decides which locks may be skipped, and
  `lease_journal.py` records the run. `lease_revalidation.py` owns the
  pre-execution working-directory, output, and environment checks and the
  `Refusal` value; `lease_refusal.py` is the launcher-only refusal marker: the
  `RefusalClass` values, the bounded `refusal=<class>` line, the `--refusal-fd`
  argument check, and the lease-file collision check. `lease_workload.py` execs
  the workload and maps a start failure to its shell-style status.
  `lease_streams.py` owns the launcher's standard streams: it gives a missing
  descriptor 0, 1, or 2 to the null device, keeps the three open across the
  exec, writes diagnostics, and writes the `--print-units` bytes. `main` fills
  the missing descriptors before it opens anything, because the next open takes
  the lowest free number, and a lease lock opened as standard error would be
  written into and released by the workload. `lease_refusal.py` and
  `lease_workload.py` write through `lease_streams.write_diagnostic`, and
  `lease_streams.py` depends on `render.py`. `atomic_publish.py` owns the
  temporary-write and exclusive-link helpers shared by the marker and sidecar
  writers.
- `MountCheck` (`reclaim.py`) answers whether anything is mounted at or below a
  directory, returning `None` only when the answer is a definite no.
  `mount_table.py` is the strict parser of `mountinfo` bytes and performs no
  I/O. `parse_mount_points` serves `mount_probe.py`, and `parse_mount_entries`
  serves the classifier in `atime_mounts.py` (see
  [Access times and the baseline](#access-times-and-the-baseline)). Both refuse
  a whole table that holds a NUL, a line with an empty or malformed file system
  type, and a mount ID of more than 20 digits. `mount_probe.py` is the adapter
  that reads the table several times with different read sizes and takes the
  union. Discovery (`scan_target_dirs`) and `DeletionChecks` share the port,
  injected through `CleanupRun.mount_check`. Tests point
  `mount_probe.MOUNT_TABLE` at a file written with `tests/mount_support.py`, so
  they mount nothing. The real bind-mount case in
  `tests/test_mount_namespace.py` creates an unprivileged mount namespace and
  runs only with `RUST_CLEANUP_MOUNT_ACCEPTANCE=1`.
- `DeletionChecks` (`deletion_checks.py`) runs the ordered post-lease safety
  checks. Its order and fixed rejection reasons are an observable contract: add
  a new check there rather than reordering callers.
  `DeletionChecks.protection()` returns the first failed check's `Protection`,
  or `None`. A check only reports: it returns a `Protection` with its fixed
  reason and records nothing on the plan, which `Reclaimer` does. Only the
  build check sets `inspection_incomplete`, when the detector answers
  `UNCERTAIN`. `Reclaimer` counts those in
  `FilesystemDiagnostics.uncertain_inspections`, which the `deletion` finish
  event carries and `examples/statsd_exporter/mapping.yml` maps.
- `FallbackChecker` (`fallback.py`) is the independent-evidence port for
  partially cleaned output. `fallback.py` holds the pure decision over
  `FallbackObservation` and the fixed tokens; `fallback_check` is the default
  survey-and-decide callable. `fallback_survey.py` performs the single bounded
  walk (`MAX_ENTRIES`), asks Git through `fallback_git.git_view`, finds
  profiles by shape (a directory holding `.fingerprint`, `deps`, or
  `incremental`), and returns the observation. `checker_for` combines the store
  with the required `on_normal_read` and `on_unread_record` callbacks.
  Discovery applies the fallback only to the base tokens in
  `cargo_layout.RECONSIDERABLE`, and never surveys a target the base rule
  accepts.
- `cargo_artefacts.py` validates the three artefact families by content, using
  `bounded_reads.py`, the shared no-follow, non-blocking, byte-capped read
  helper. The fallback survey and the provenance store read through the same
  helper.
- `GitOwnership` (`git_evidence.py`) is the port for the Git adapter. The
  adapter strips Git's repository-redirection variables, resolves `git`
  absolutely with `shutil.which`, and reports an absent Git, a failed query,
  and a timeout alike as absent evidence.
- `provenance_identity.py` reads the ext4 generation-bearing identity;
  `provenance.py` holds the record value and the revalidation rule;
  `provenance_store.py` is the atomic, owner-only store. `decline_reason` and
  `DeclineReasonChecker` re-apply the fallback at deletion time, so a
  fallback-admitted candidate is re-checked on the same grounds.
  `DiscoveryScan.base_accepted`, narrowed by
  `sweep_discovery.veto_exempt_targets`, names the only paths checked by the
  base rule alone; `decline_reason` given a fallback stays strict for all
  others. `Enrolment.enrol_targets(targets, base_accepted=frozenset())` in
  `sweep_enrolment.py` chooses the admission rule per target: the base rule
  alone for a path in `base_accepted`, and the fallback with its vetoes for
  every other path, including all of them when the argument is omitted. It
  applies the chosen rule before and after reading the directory's identity,
  and writes nothing on a dry run.
- `trust_output.py` implements `--trust-output`, including its own confirmation
  and failure lines. `render.py` owns the sweep's human rendering: the omission
  lines, the empty-scan summary, and the per-filesystem detail.
- `render.shown(value, stream)` makes text printable on one line of a stream.
  Pass every line for a person through it if the line can hold a path or an
  error's message, and give it the stream that is written to: a print that
  fails on a file name loses every line after it. Log messages need no call,
  because `render.LineFormatter` does it for the live log handler. Do not use
  it for output that a script reads as a path, since the escapes are not
  reversible, nor for a path that is opened, compared or stored. A backslash in
  the text is left alone, for the reason in design section 7.3.
  `observability.py` and `trust_output.py` depend on `render.py` for this. The
  messages of `rust-cleanup-lease` use it, through
  `lease_streams.write_diagnostic`; `--print-units` does not, because scripts
  read it, and writes each path's own bytes.
- `private_directory.py` is the shared owner-only (`0o700`) rule for the
  registry, receipts, and any new per-user state directory. It refuses a
  symlinked directory before changing its mode, and refuses an ancestor another
  account may write unless it is sticky. The registry opens the validated
  directory once and creates its marker and locks relative to that descriptor.
- `ReceiptPort` (`receipts.py`) receives one bounded local decision, and
  `LocalReceipts` writes size- and retention-bounded JSONL files.
- `EventPort` and `EventSink` (`observability.py`) receive bounded telemetry.
  `LoggingEventSink` is the journal transcript and `FanoutEventSink` adds a
  second destination without changing the record between them.
- `Monotonic` (`timing.py`) supplies the clock the sweep measures spans with.

### Combined-cleanup contracts

`rust_cleanup/artefact_contracts.py` holds the records, age rule, and batch
bounds for design §11, and `rust_cleanup/artefact_vocabulary.py` the fixed
tokens, the lock-set rule, the layout's names, and `preserves`. `order_key`
(`artefact_contracts`) is the one planning order: `GroupBudget` and whatever
plans must both use it, so add no other. Preview and enabled removal share the
same selection. `activity.partial_inventory` translates a whole-target
inspection into an inventory without groups, so the contracts do not depend on
the adapter. `tests/test_combined_contracts.py` fails when the contract cases
disagree with the code, and `tests/test_combined_design.py` when the proposed
policy file or design §11 does, so change them together.
`tests/test_combined_properties.py` holds the rules over generated inputs.

Grouping uses six modules shared by preview and execution. `ArtefactCollector`
(`artefact_collect`) is given to `inventory_target` and keeps what a group
could hold; its `device` and `partial` say what the walk saw. `find_groups`
(`artefact_layout`) arranges those records by design §11.2. It requires the
device, the records, and the keyword `partial`, and raises `ValueError` for a
partial walk or one without a device. `manifest_of` (`artefact_manifest`)
reduces one `Listing` to a digest and returns its last use with it, so compare
both. `artefact_members` has `member_reason`, which takes the device, a group's
roots, and all its members and says why they keep it whole, `marks_a_target`,
the rule it applies to each, and `name_of`; anything that lists a group again
must apply `member_reason`. `assemble` (`artefact_inventory`) takes a target's
inventory, its walk result, and an `Invocation` of the time, the policy, and
the mount lookup; with the policy disabled it supplies no candidate. It marks
what is kept (`artefact_kinds` holds the rules on a unit's own files) and
records only candidates, and `GroupBudget` bounds them over a run. A budget
serves one run, and its byte count is an estimate measured on CPython.
`assemble` asks its mount lookup and walk result through the `MountLookup` and
`WalkResult` protocols. Planning and revalidation both use
`MountClass.preservation_reason`. An explicit reason always vetoes removal. A
disabled or unavailable mount without one supplies `atime-disabled` or
`atime-unreadable` respectively. `unit_reason` judges `Member.nlink`, so
whoever lists a group again must fill it. Its keyword `renewed`, which has no
default, says whether the fallback survey had to read a record of the target
normally. A new unit kind becomes eligible only with a real-Cargo witness, in
`docs/design/cargo-lock-matrix.json` and `ELIGIBLE_KINDS` together. A
`TargetInventory` says what was kept in four fields. `preserved` lists some of
the entries that yield no group, each with its reason. `preserved_entries`
counts all of those by reason. `preserved_groups` counts by reason the groups
that age selects and a mark keeps, and those over the run's budget.
`unusable_mounts` names each mount whose access times kept a group, for a
person to act on. `tests/artefact_trees.py` builds records with known groups.

`artefact_vocabulary` also holds the names of Cargo's layout (`CONTAINERS`,
`HASHED`, `SKIPPED` and `PROFILE_DEPTHS`), `CACHEDIR_TAG` and `HOLDING_PREFIX`;
`holding` and `cargo_layout` take theirs from there. So the grouping modules do
not import `artefact_collect`, or any module that walks a target.

In a dry run with the strategy enabled the sweep plans through
`artefact_preview.PreviewPlanner`, which plans whole targets as `Planner` does
and collects groups on the same walk; it judges candidates with
`Planner.open_plan`, `Planner.judge`, and `planning.record_verdicts`.
`PreviewPlanner.freeze` completes every filesystem plan before finalizing the
shared group budget. Its `FixedSelection` retains the original candidates and
unit names of the winners. Use those observations for revalidation. Looking up
identities again to construct the plan could adopt replacements. The whole-only
path still measures and processes each filesystem in turn. `artefact_selection`
settles a reclaim unit's state, keeps each unit's groups together
(`unit_batched`), and records what the run's budget keeps (`planned`).
`render_artefacts.render_preview` prints the result, and requires the keyword
`verbose`. A new `PreservationReason` needs a phrase there, or
`tests/test_artefact_preview_output.py` fails.

Use `artefact_reporting.project` for completed selections. The library, command
and telemetry share the same group accounting. A dry run passes only its
preview. A real run supplies terminal dispositions and an explicit count of
positions on filesystems outside the supported modes. Never infer that count
from missing records. Only `GroupExecution._verify_stage` has the executable
partition and the returned dispositions together after guard release. Compare
each returned group with its frozen position there. A mismatch stops projection
and permits the warning to count only the preceding matched prefix.
`group_execution.group_results` supplies only these optional outcome fields and
does no filesystem work. Stop before projection if an interruption leaves only
a prefix.

Use `group_execution.freeze_groups` to run the shared inventory exactly once.
Its callback keeps the walk within the inventory span. Use
`artefact_reporting.group_stage` only at the inventory and deletion boundaries.
A deletion finish takes its counts from the current slice of records after the
guards unwind. Never emit an event per member. Extend the fixed fields,
independent vocabulary checks and StatsD exporter mappings together.

### Profile guard

`rust_cleanup.profile_guard.profile_guard` holds every lock of one profile for
the length of a `with` block, and yields `acquired`, `busy`, `unsupported`, or
`unknown` with the reason to keep. The batch enters it through `attempt_group`.
Design §11.6 describes which Cargo operations can proceed without these locks
and what else the guard cannot see. Its `current()` maps `FileNotFoundError` and
`NotADirectoryError` from either the path walk or the post-listing lock stat
to false. Permission failures and other read errors remain errors. A missing
original path cannot establish a current identity.

The order of locks is the build-tree lease, then the guard. A build takes its
lease and then Cargo's locks, and may wait for either; the cleaner waits for
neither, so it cannot complete a cycle of waiters. Hold the guard only inside a
batch with a bounded hold time, because `flock` can let the next acquisition
overtake a waiting `cargo`. Never call `FileLockProbe` on a guarded profile: it
would report the guard's own lock as a build's.

The scope of `rust_cleanup.anchored` is walking below a directory that others
can change, where the result will be acted on: the profile guard, and the
second listing and remover of roadmap task 3.1.1. Reuse it there, and write no
second component-by-component walk. It follows no link, refuses a component on
another device, and leaves closing to the caller's list. It creates nothing and
checks no owner or permission: a private per-user directory stays with
`private_directory.open_private_directory`. The single-level `dir_fd` opens of
the lease and provenance modules need none of this.

Only `attempt_group` uses the private `_Progress` record. It keeps the member
list and remembers entry into removal through guard release. On unexpected
exit, discard the last remaining name. The original parent handles have closed
and a lookup by name could see a replacement. If a failed operation already
popped its name, this rule can omit an earlier successful removal. Use the
failed disposition to trigger a usage reread even when both the confirmed
member count and affected retained-target count are zero.

`lease_lock.close_all(descriptors)` closes each number once with
`os.closerange`, ignoring errors, and empties the caller's list, all in one
call into C, so no interrupt leaves some closed. A negative number is skipped:
where Python uses `close_range(2)`, `os.closerange(-1, 0)` closes every
descriptor of the process. `profile_guard`, `lease_registry`, `lease_unleased`,
and `lease_unleased_locks` release through it.

`HeldProfile.current()` says whether the held locks are still the profile's. It
is `False` when the profile has gone or moved, or its lock names or files have
changed, and raises `OSError` when a read fails. It cannot see a Cargo that
took its locks before `cargo clean` removed them.

`cargo_locks.HELD_ERRNOS` and `UNAVAILABLE_ERRNOS` say which `flock` errors
mean a lock is held and which that locking is unavailable. The lock probe and
the guard share them.

`rust_cleanup.group_relisting.revalidate` lists a planned group again through
the held profile and answers `CheckedGroup`, or why to keep it. It opens no
artefact file, so it renews no file's access time; its mount check does read
`/proc/self/mountinfo`. It takes the directories that date a group from
`artefact_manifest.group_shape`; planning records them as it groups, and
`tests/test_group_relisting.py` holds that an unchanged group is listed as
planning listed it. What it then decides is
`artefact_manifest.revalidation_verdict`, which takes the group, the listing,
the profile's device, and the invocation, reads nothing, and answers why to
keep the group, or the listing's manifest.

The second look keeps no copy of a rule planning has. Both take the container
names and `hash_of` from `artefact_vocabulary`, the names that make a profile
from `PROFILE_ENTRIES` there, and `ABOVE_MARKS` and `may_mark_a_target` from
`artefact_members`. The second look asks less on purpose in one place: any
entry of a profile's name keeps a group below it, where planning also asks what
is under it. `tests/test_group_rules.py` holds that the two agree.

Two rules are asked about what is not a member.
`artefact_manifest.barred(entry, device, marked=...)` is the one rule for a
directory above members, for planning and the second look alike. It takes the
entry's record, the target's device, and whether the directory holds a mark,
and answers `member-link`, `member-other-device`, `nested-target-root`, or
`None`. `group_surroundings.barred_above(held, group)` asks it of every
directory above the group's roots and, for a legacy group, of every container.
Below the profile, `_marked_container` checks every container, including a
per-unit package. A cache tag, root marker or holding directory bars it. For
the profile and its parent, `_marked_above` checks only the root marker. The
returned `Surroundings` records the first refusal from the top down in
`reason`, or `None` if all checks pass. A nested profile whose parent now holds
a `.fingerprint` or a `build` gives `revalidation-changed`. The `directories`
field records the device and inode of each directory that passed. An unreadable
directory raises `OSError`. A recorded container must still be a directory when
listed, or the group is kept as `revalidation-changed`. One that was absent or
a file may stay so.

`rust_cleanup.group_removal.remove_group` takes only a `CheckedGroup`, under
its open guard. Before anything goes it asks again whether the locks are
current and whether the directories above the members may be looked into; the
mount table is not read again. It removes what the group lists and nothing
else: outputs, then the fingerprint, then the directories that are left empty,
the deepest first. It fills the caller's list as it goes, so that an empty list
means nothing was removed; an interrupt can leave the list one name ahead.

### Selection and pressure properties

`tests/pressure_strategies.py` draws configurations through `load_config`, and
readings and ages on and beside each boundary. `tests/planner_doubles.py`
builds the production `Planner` and `Reclaimer` over in-memory ports. Use both
for a property over pressure, ordering or reclamation. Its `MemorySweep` takes
every other port answer from a `planner_doubles.Host`, whose defaults are the
unremarkable ones; a property that needs a lock, build or filesystem answer to
vary should inject its own port there, by passing a `Host` that holds it.

In `pressure_strategies`, `configs()` draws a configuration as the loader
builds it, and is the one a property should use. `thresholds()` draws the
numbers behind it, the pressure and critical entry, exit and cutoff, for a
caller that builds the configuration another way.

### Histories of the sweep

`tests/history_world.py` runs the real planner and reclaimer over facts that
change during and between sweeps, and checks each removal at the instant it is
made. `tests/history_rules.py` predicts each sweep's outcome from the design
alone, so keep it free of production functions and reason constants. Both
properties fail if a class in their `FLOOR` is never reached. A changed floor,
strategy or round limit means measuring again, as each module's docstring says.

`tests/history_labels.py` classifies the same recorded observations for
coverage reporting. It does not predict eligibility or recovery.
`history_rules` retains the existing `FLOOR` and `classes` imports for its
consumers. Keep expected decisions independent of both production predicates
and observed labels. The local accounting helpers preserve attempt order and
duplicate multiplicity; they are intended only for this model. The expected
outcome intentionally repeats plain diagnostic fields rather than inheriting
its production subject.

The
[bounded oracle comparison receipt](design/property-oracle-equivalence-2026-12-28.json)
records original/refactored comparisons, malformed accounting controls and
stateful label checks. These supplement the original assertions and coverage
floors. They do not prove correctness over arbitrary histories or filesystem
races. Configuration layer helpers and root coverage predicates remain local to
their suites; they are not application configuration or selection ports.

`tests/history_facts.py` holds their plain data. `Facts` is everything a port
can be asked about one target, a `Script` is what one sweep is told (readings,
interruptions and whether it is a dry run), and a `Record` is what the ports
saw the sweep do. `history_world` answers the ports from the facts through a
`Host`.

`tests/history_strategies.py` draws them: `target_facts`, `readings`,
`interruptions` and `scripts`, with `CHANGES` for one change to a fact. Its
`configs()` gives the default configuration or one built in memory, with
`policy`, from `pressure_strategies.thresholds()`, so that a history reads no
file; `described` shows such a configuration in a failing history.

Build each round's settings with `history_strategies.round_settings`. It turns
off `derandomize`, which Hypothesis's CI profile sets and which would make
every round the same draw. A failure in CI prints a `@reproduce_failure` line:
put it on `each_sweep_satisfies_both_judges` for a single sweep, or on the
`_Reporting` class in `reach` for a history. A class never reached prints no
such line.

### Witnessing Cargo's profile locks

`CERTIFIED_LOCKS` rests on real Cargo. `docs/design/cargo-lock-matrix.json`
records what each pinned version did, and `tests/test_cargo_witness*.py`
reproduce it against a crate with no dependencies. They are skipped unless
`RUST_CLEANUP_CARGO_WITNESS` is set.

- `make cargo-witness-toolchains` installs, with rustup, the minimal profile and
  clippy for every version the matrix names under `observed`. It prints that
  list before installing. It does not remove anything.
- `make cargo-witness` runs the cases and installs nothing. A missing toolchain
  skips its cases; with `RUST_CLEANUP_CARGO_WITNESS=required` it fails them.
  `CARGO_WITNESS_SELECT` limits the run, for example to one version.

`tests/test_cargo_witness_removal.py` deletes each file of each unit kind alone
and runs the command again; the matrix's `partial_removal` records which kinds
are eligible. `tests/test_removal_interleavings.py` steps the production guard
and remover through the schedules of ADR 001 A3, in the default suite;
`tests/group_removal_support.py` lists a unit by hand for them and for the
witnesses, whatever planning would select.

`tests/test_cargo_witness_holding.py` witnesses the modes Cargo holds its locks
in and for how long, what the build detector says while tests, doc tests, and
`run` programs execute, the host profile under `--target`, and profiles whose
builds moved to a separate build directory. It stops Cargo at gates: files that
the crate's programs, and wrappers around `rustc` and `rustdoc`, write and wait
on. `tests/test_cargo_witness_guard.py` shows a build waiting while the
production guard is held.

`tests/test_cargo_witness_running.py` records what a program that `run` or
`test` started loses when the files below `deps` and `build` are unlinked: a
guard stops Cargo, not what Cargo started. The same program with nothing
removed is the control. It also shows that the build detector reports a target
active while a build waits for held locks.

`tests/test_cargo_witness_attempt.py` finds the fixed fixture's eligible,
output-bearing units in the plan. It attempts each with the production guard,
refuses its n-th removal for every n, and runs the command again.
`tests/test_group_attempt_failures.py` fails the same steps over built units in
the default suite. The shared injection hook records the operation, parent
device and inode, and leaf name including the refusal. Each restore must match
the saved tree's content, link groups, modification times and regular file
access times before the copy. The witness independently enumerates fixture
files and owned directories before the attempt, groups hard links, and compares
the entire surviving target with the expected prefix removed. A successful
command must restore every required name except the explicit matrix omissions.
The synthetic controls in `tests/test_attempt_recovery_contract.py` exercise
the oracle independently of the hosted Cargo run. They do not establish native
recovery.

`tests/test_cargo_witness_config.py` compares the directories the launcher
resolves from `--config` with what `cargo metadata` reports, under the same
opt-in. A version that reads it differently fails there.

Crates are written below `build/cargo-witness/`; a failing case leaves its
crate there. A `build.target` in a Cargo configuration file moves the profile
directory, so the harness fails and names the setting; unset it for the run.

The `cargo-witness` workflow runs each version on changes to the paths named in
the workflow (the matrix, the witnesses and their support, and the modules that
read or date Cargo output), and weekly. The weekly run also holds current
stable to the newest row. To certify a version, add it to `observed` and
`certified_rows`, run the witnesses, and update design §11.6 in the same change.

### Comparing with cargo-sweep

`docs/design/upstream-corpus.json` records trees, what cargo-sweep 0.8.0
selects from them, what design §11.2 selects, and a label for each difference.
`tests/test_upstream_corpus.py` checks the native side and the labels in the
default suite, selecting with the production grouping.

- `make cargo-sweep-pinned` downloads the crate, checks its SHA-256, and builds
  it below `build/cargo-sweep/`. It prints what it installs and leaves any
  other cargo-sweep alone.
- `make sweep-witness` runs the pinned binary with `--dry-run` and installs
  nothing. Without the binary its cases skip; with
  `RUST_CLEANUP_SWEEP_WITNESS=required` they fail.

The `sweep-witness` workflow runs on changes to the corpus or its tests.

These test helpers follow the [scripting standards](scripting-standards.md).
Their command lines use Cyclopts. Each runs its commands through cuprum with a
catalogue of its own, and `tests/checked_run.py` turns a non-zero exit or an
expired deadline into a failure. The contract runner takes its deadline from
the same module. Tests stand in for git and for the measured child with
cmd-mox; the witnesses run the real tools.

### Access times and the baseline

- `make atime-witness` runs the scenarios of
  `docs/design/access-time-evidence.json` on the mount that holds the checkout,
  with the pinned toolchains, and checks the dry-run cases.
- `rust_cleanup/atime_mounts.py` is the mount classifier of design §11.7. Make
  one `MountClassifier` for each invocation: it looks a mount up again only
  when its ID, device, or flags differ, and answers `unavailable` rather than
  raising. `MountClassifier.locate` also gives the mount point, or `None`, from
  the same per-invocation cache: it is for a person to act on and must not
  reach structured events. `tests/test_atime_mounts.py` covers it with crafted
  tables.
- Every file read inside a target goes through `bounded_reads`, which opens it
  with `O_NOATIME`, by `open_without_renewal`. Only on `EPERM` does it call the
  notice of a refusal and then retry without the flag, so that notice says that
  a plain open was needed, not that the read succeeded. `read_prefix` and
  `opened_regular` require a `ReadNotices`, and so do the four readers of
  `cargo_artefacts` and `fallback_survey.survey`; `open_read` requires the
  notice of a refusal alone, and so does `holding.is_holding`, for the marker
  it reads: only the fallback survey listens. A caller to whom neither means
  anything passes `bounded_reads.DISCARD`, or `bounded_reads.unheeded` to
  `open_read`. A file that cannot be opened or read for any other reason, an
  `EPERM` from that plain open or a later read among them, is passed to
  `ReadNotices.unread`, and the target then needs its other evidence. A holding
  marker is the exception: an error there, other than the marker's absence, is
  not passed to `ReadNotices.unread` but makes the survey unreadable, and the
  fallback declines the target. `fallback_survey.checker_for` requires
  `on_normal_read`, given the target's path, and `on_unread_file`, given the
  target and the file. The sweep collects the first for the preview and gives
  the second to `UnreadEvidence`, which warns once for each target when the
  sweep ends. The preview counts a target of the first as not examined.
  `tests/test_unread_evidence.py` covers the warning, and
  `tests/test_fallback_noatime.py` covers the access times, and fails rather
  than skips on a GitHub runner where access times do not move. The open guard
  is in `tests/test_noatime_guard.py`, over `tests/open_guard_support.py`.
- `make mount-witness` does so on loop-mounted ext4, XFS, and btrfs images. It
  mounts only on a GitHub-hosted runner; the `mount-witness` workflow is where
  it runs. With `RUST_CLEANUP_MOUNT_WITNESS=required` it fails elsewhere.
- `make baseline` generates targets below `build/baseline/`, sweeps them for
  real with private XDG directories, three times over, appends the observation
  to `docs/design/cleanup-baseline.json`, and removes them. The child that
  sweeps refuses any tree but one marked by its parent, with the run's own XDG
  directories. It records the commit it measured, so it refuses to run while
  `rust_cleanup/` or `tests/` differ from `HEAD`, and refuses to record if they
  differ from it, or `HEAD` has moved, when the measurements end; an edit
  undone before then is not seen. The record is replaced whole under a lock.
  `BASELINE_LARGE=1` takes a larger size.
  `python tests/workload_baseline.py --share DIR` reads a target and reports
  the share under build script run units. That report is in
  `tests/baseline_share.py`; the record and its commit are handled in
  `tests/baseline_record.py`, and the child's refusals in
  `tests/baseline_admission.py`.
- `uv run --group dev python tests/preview_baseline.py` measures a dry run with
  the artefact preview and appends to the record's `previews`; it is not part of
  `make baseline`, and, like it, refuses to run while `rust_cleanup/` or
  `tests/` differ from `HEAD`, or to record if they or `HEAD` changed while it
  ran. Its `vetoed` cases drop the records of every build tree at the tree's
  last target, so that the interleaved order holds them all first. Times
  include the harness's audit hook, which sees more events with the preview on,
  since the preview reads every kept target's entries. Each figure is recorded
  as smallest, median, and largest of three runs.

Keep generated layout builders private to their property tests. The share
fixture records written sizes and markers. The removal fixture derives owned
directories independently from its generated paths.

## Metrics export

The StatsD export is an outbound adapter, decided in
[ADR 003](adr-003-statsd-metrics-export.md). Keep the following boundaries when
changing it:

- The record vocabulary in `observability.py` is the contract, not the
  exporter. Never add a field to a record so it can be exported; derive the
  series from a field that already exists, as `statsd_lines.py` does. The same
  rule covers labels: `outcome`, `mode`, and `dry_run` are exported because
  they are already validated vocabularies, and a path, a mount point, or a
  correlation token must never become one.
- Change `tests/telemetry_vocabulary.py` together with that vocabulary. It is
  the copy that the property tests draw from and compare with, written out so
  that a mistake in production cannot also change what they expect.
  `test_the_vocabulary_is_the_documented_one` fails when the two differ.
- `render_statsd_lines` writes each accepted value in full, as the shortest
  decimal that reads back to it, without an exponent; negative zero is `0`.
- `statsd_lines.render_statsd_lines` is the single place a record becomes a
  series. It is pure, so the test suite pins names, values, and label sets
  without a socket. `metrics.StatsdEventSink` only encodes and applies the
  warn-once policy; `statsd_transport.UdpSender` owns resolution and the UDP
  socket.
- The export is composed once, in `metrics.configured_event_sink`, and wired by
  the command line, which passes `resolve_endpoint` so the name lookup happens
  during startup and never inside the invocation lock. Do not construct a
  StatsD sink anywhere deeper: the sweep and the domain modules depend on
  `EventPort`, and a second wiring point would let two invocations disagree
  about whether the export exists.
- The sink fails soft by design. A send error warns once per invocation and is
  swallowed; propagating it would let a stopped collector change an exit status
  or abandon a sweep, which the safety contract forbids.
- `examples/statsd_exporter/mapping.yml` must stay in step with the vocabulary.
  `tests/test_statsd_mapping.py` fails when a counter field has no mapping, a
  mapping names an unknown field, or the rules disagree about their labels. Add
  the mapping and the vocabulary entry in one change.
- The endpoint is deployment configuration read from
  `RUST_CLEANUP_STATSD_ENDPOINT`, not a TOML setting. It names where metrics
  go, not how the cleaner treats space, and keeping it out of the schema keeps
  the two concerns separable. `statsd_endpoint_setting` returns unset, a
  `MalformedSetting` carrying the parse reason, or a parsed endpoint, so the
  composition can report a typo without the parser logging anything itself.

A missing export and a healthy recovery look different in the metrics, and the
users' guide spells out which series answers which question. When a dashboard
claim depends on a series, check that the mapping and the record still produce
it rather than assuming the name.

## Discovery queries must expose failure

`discovery.scan_target_dirs` is the only public query over the tree, and it
returns a `DiscoveryScan` rather than a list. The scan separates a decided
omission from a failed inspection: `omissions` records the candidates that were
deliberately declined, while `failures` counts the scan's own traversal and
candidate inspections that could not be read. `complete` is true only when
`failures` is zero. Deliberately skipped directories and directories below an
accepted target are not walked, so `complete` covers the candidates the walk
examines. Optional fallback evidence that cannot be inspected is declined as a
`fallback-unreadable` omission, not counted as a failure, so a complete scan
can still carry such an omission; a caller that needs to know about one inspects
`scan.omissions`.

Keep that distinction when adding discovery code:

- Return the failure count, or a value that carries it, from any new query. Do
  not add a convenience wrapper that returns a bare target list; a list looks
  complete even when the scan that produced it was not, and the caller least
  likely to look for a failure count is the one about to delete what the list
  contains. This is why `find_target_dirs` was removed rather than repaired, as
  issue 57 decided.[^1]
- A caller that only lists paths reads `scan.targets`. A caller that deletes
  reads `scan.complete` first.
- Do not fold an omission into `failures`. Declining a candidate is a
  decision, and counting it as a failure would make every scan with a lookalike
  directory refuse to run. That includes the fallback's `fallback-unreadable`
  decline: the candidate is dropped, while the scan can still be complete.

The destructive path already follows this rule. `sweep_discovery.scan_roots`
aggregates per-root scans, `sweep_telemetry.scan_every_root` reports the
outcome and failure count on the discovery telemetry event, and
`sweep_telemetry.abandon_sweep` returns an unresolved outcome for an incomplete
scan before anything is deleted or persisted. Keep the abandonment test in
`tests/test_observability_sweep.py` and the CLI refusal test in
`tests/test_cli_rendering.py` passing whenever this boundary changes.

Use `root_coverage.selected` and `root_coverage.refused` to project the typed
selection evidence into the same bounded counts for both output formats. These
pure functions share the classification of skipped roots and explicit errors.
No existing selection helper handled both. Keep this projection independent of
lock acquisition, traversal and output. Report only the first explicit error
and withhold the remaining arguments. The `_dispatch` boundary catches both
initial validation and a subsequent selection error. Trust-output validation
keeps its own error path. The `origin` token stays out of metric labels.

Only discovery can establish whether a walk occurred. Count successful and
failed walks in `sweep_discovery.scan_roots` using the existing per-root
inspection and holding evidence. A holding directory selected as a root
contributes to neither count. Send those same counts through `discovery` and
`CleanupOutcome` even after a failed scan. Avoid inferring completed walks from
selection totals or scanning again.

Run `.venv/bin/pytest tests/test_root_coverage.py` after `make build`. The
development group includes pytest-bdd so the feature scenarios exercise the
real CLI with an isolated home. Its step decorators evaluate annotations at
runtime, so Ruff treats them accordingly. Vulture recognizes only the fully
qualified step decorators as runtime entry points to avoid masking unrelated
functions such as Hypothesis properties using `@given`.

## Build-tree leases

The lease protocol is documented in
[ADR 002](adr-002-process-lifetime-build-tree-leases.md) and
[design §12](design-doc.md#12-process-lifetime-build-tree-leases).
`rust-cleanup-lease` is the build-side console script described in the
[users' guide](users-guide.md#coordinate-builds-with-process-lifetime-leases).
Keep the following boundaries when changing it:

- `lease_identity.reclaim_unit` is the single normalization shared by the
  build and cleanup sides. Do not add a second path identity rule.
- `lease_batch` acquires the launcher's ordered shared leases. It checks each
  descriptor against the refusal marker while open and unwinds a partial batch
  in reverse order. Cleanup takes exclusive leases through the registry.
- `lease_registry` owns descriptor lifetime. Never unlink or rotate a lock
  file, and never unlock a shared open file description explicitly while
  another legitimate holder may use it. `lease_marker` publishes the version
  marker atomically and reads it without blocking.
- `lease_sidecar.publish_unit` leaves a regular file owned by the effective
  user alone when it holds exactly the expected bytes, and replaces anything
  else through a synced temporary and a rename. It is best-effort: something in
  the way, such as a directory, stops it, and it answers `Publication.FAILED`.
  Every acquisition calls it, including that of each build started under a
  lease (an opted-in unleased start may proceed without one), so keep writes
  and syncs out of the case where nothing is wrong. Publication itself reads
  the sidecar; no lock or deletion decision may depend on it. The sweep's
  registry reports a failure; the launcher's says nothing, because it has no
  channel that could not disturb the build.
- `lease_launcher` takes leases before starting the workload and passes the
  descriptors on. It execs rather than supervising, so nothing may depend on
  code running after the workload starts, and any descriptor the workload must
  not have is made non-inheritable first. Do not move acquisition into each
  `RUSTC_WRAPPER` invocation; that would lose the outer lifetime.
  `lease_handoff` accepts an inherited descriptor only when it names a regular
  file above the standard streams.
- A refusal is reported by class through `lease_refusal`, never inferred from
  an integer status or from standard error. The five classes map one-to-one to
  the refusal sites in `lease_launcher`, and the marker descriptor is never
  inherited by the workload, so a workload status cannot write one. A marker
  descriptor that names the same file as any lease — one inherited through
  `RUST_CLEANUP_LEASE_FDS` (validated or merely listed) or one acquired here —
  is refused before the workload starts because writing into a registry lock
  file would corrupt it.
- Every refusal site goes through `lease_launcher._refuse`, so that
  `--unleased-on-refusal` covers it; `busy` alone reports directly, because a
  held tree is never started unleased. A new refusal class must decide which it
  is.
- An unleased start skips a lock only when no cleaner could be holding it. Add
  an errno to the skipping sets in `lease_unleased_locks.py` only with an
  argument that the cleaner's own open or `flock` must fail the same way
  ([ADR 002](adr-002-process-lifetime-build-tree-leases.md#the-lock-rule)).
- The planner's lease query is read-only: it reads the kernel lock table and
  creates no registry state. A listed lock is held, but an unlisted one may
  have been skipped by a read that resumed after other processes changed the
  table, so treat the answer as a forecast. Do not probe the lock file with a
  transient `flock` to confirm it: an exclusive probe makes a `--no-wait`
  launcher refuse, and a shared probe cannot see shared holders. Only the
  reclaimer's exclusive acquisition authorizes deletion, and it must be held
  through the removal.

Lease contracts use real registries and child processes rather than mocked
`flock` calls: shared holders, a blocked builder, an inherited descriptor that
outlives the workload that started it, and both race orders. In-process calls
to the launcher run the workload in a child (`tests/isolation_support.py`),
because a real exec would replace pytest; `tests/test_lease_exec.py` covers the
exec itself with real launcher processes. Keep barrier timeouts bounded and the
registry in an isolated temporary directory. The vulture exception
`_isolated_cargo_environment` names the autouse fixture that keeps host Cargo
configuration out of those cases.

`CleanupRun` (`run.py`) carries optional overrides for these ports.
`_CleanupSweep._build_ports` in `sweep.py` supplies the live adapters when a
caller does not inject one.

## Automation scripts

The [Scripting standards](scripting-standards.md) document provides guidance
for adding or updating helper scripts. New and updated scripts are expected to
use `Cyclopts` for command-line interfaces, `cuprum` for typed and
catalogue-bound external command execution, `pathlib` for filesystem paths, and
`cmd-mox` for tests that mock external executables.

Script changes should update the scripting guide when they introduce a new
convention, command catalogue, testing pattern, or operational expectation that
future contributors need to follow.

## GitHub Actions

The repository includes GitHub Actions workflows and local composite actions
under `.github/`.

- `.github/workflows/ci.yml` runs on pushes to `main` and on pull requests. It
  sets up the Python 3.14 baseline, installs `uv`, validates the `Makefile` with
  `mbake`, installs CLI tools, then runs `make build`, `make check-fmt`,
  `make lint`, `make typecheck`, `make markdownlint`, and `make audit` except
  for Dependabot pull requests via `if: github.actor != 'dependabot[bot]'`. The
  Markdown target includes repository-wide spelling. CI provisions Go and
  Rust/Cargo toolchains for installing CLI tools, then delegates coverage
  generation to the shared coverage action. The Python ratchet is scoped to the
  shipped `rust_cleanup` package, so test helpers and the host-only systemd
  harness, which no pull-request runner executes, do not depress it;
  `coverage-main.yml` publishes the trunk baseline on the same scope. Both set
  `ratchet-floor: '0'`, which keeps the plain ratchet: with the action's
  default of 85, coverage here could fall to 85%. A drop of more than one point
  below the baseline fails, and a rise of more than one point moves the
  baseline up; exactly one point does neither. The two workflows must agree, as
  one writes the baseline that the other compares with.
- `.github/workflows/audit.yml` runs `make audit` against the default branch
  weekly as the compensating control for the Dependabot CI bypass.
- `.github/workflows/act-validation.yml` runs rendered workflow validation in a
  separate workflow. It installs `act`, checks Docker availability, and runs
  `make test WITH_ACT=1` outside the coverage path.
- `.github/workflows/release.yml` publishes wheels when a `v*.*.*` tag is
  pushed. It builds a pure Python wheel, creates a GitHub release with
  generated release notes, downloads wheel artefacts, and uploads them to the
  tag release.
- `.github/workflows/build-wheels.yml` is a reusable workflow for wheel builds.
  It accepts a Python version and builds wheels across Linux, Windows, and
  macOS architectures via `.github/actions/build-wheels`.

- `.github/workflows/mutation-testing.yml` runs daily at 09:30 UTC and supports
  manual dispatch. It delegates to reusable workflows from
  `leynos/shared-actions`; stagger its cron schedule against other repositories
  that run the same workflow. The caller pins `mutmut-version: "3.10.0"`. The
  shared default, mutmut 3.6.0, reads `Node._nodeid`, which pytest 9.2 removed,
  so its baseline fails before any mutant runs. mutmut 3.8.1 is the first
  release that reads the public `nodeid`, and `tests/test_mutation_workflow.py`
  fails if the pin is dropped or falls below that floor. Once the
  `leynos/shared-actions` default moves past 3.8.1, remove the pin and, in the
  same change, remove or rewrite that test, which otherwise fails because it
  requires an explicit version. mutmut works in a generated copy of the tree
  under `mutants/`, which Git ignores. That copy holds only `source_paths`, the
  tests, and what `also_copy` in `pyproject.toml` lists, so a test that reads
  another file needs it added there. List only whole top-level entries, as
  `docs/` and `examples/` are: mutmut 3.10.0 copies a nested file without
  making its directory, and then fails. `tests/test_mutation_workflow.py`
  rejects a nested entry, and fails when a test names a repository path the
  copy leaves out. It reads string constants, so write such a path as one
  (`ROOT / "docs"`), not assembled from characters or found by globbing the
  root.

- `.github/actions/build-wheels` wraps `cibuildwheel` with `uvx` and uploads
  architecture-specific wheel artefacts.
- `.github/actions/pure-python-wheel` builds a pure Python wheel with
  `uv build --wheel` and uploads the resulting artefact.
- `.github/dependabot.yml` enables dependency update pull requests for GitHub
  Actions and Python packages.

CI provisions Go 1.27 before installing Actionlint 1.7.12, whose minimum is Go
1.25; module caching is disabled because the project has no Go module. It also
provisions stable Rust/Cargo for the `mdtablefix` `cargo-binstall` installer.
These prerequisites do not change the Python 3.14 application baseline.

The `CS_ACCESS_TOKEN` secret must be configured when CodeScene coverage upload
is required. The main coverage publisher checks for it in a `codescene-token`
step and skips the upload when it is absent; the uploader pins its own CLI, so
no digest variable or refresh workflow is needed.

## Preview sweep boundaries

Keep injected deletion and leftover handling together in the sweep's
`_adopt_removal` method. Replacing the directory deleter must never silently
enable another deletion path. Use `_process_targets` for the single snapshot
and deterministic filesystem order. After closing receipts, call
`SweepTrace.finish` for a completed sweep. Incomplete discovery still takes the
separate abandonment path.

## Freezing group listings

Keep layout recognition and profile vetoes in `artefact_layout`. Index legacy
names using the same rule for outputs and fingerprints, with distinct maps for
each profile and kind. Per-unit entries take their own route. Rejecting a
container preserves the first reason found, including for unmatched outputs.

Use `GroupRoots.listing` in `artefact_manifest` only after checking every
member. It freezes paths and records without deciding ownership. The same
module's `layout_of` orders the preserved paths. Neither helper reads a file or
confers eligibility on any record.

## Comparing held listings

Use the same legacy name index as the inventory in #111, with `hash_of` shared
by both walks. Keep the fingerprint and output maps separate. `group_shape`
selects only immediate children in listing order. The revalidation entry point
rejects a closed or mismatched guard before reading the mount or any directory.
Only the legacy path searches shared containers. Both paths read members
through the same held directory and return the original refusal when a
previously observed container vanishes. These private helpers never open a lock
or authorize deletion.

## Guarded removal stages

Use `member_reason` when classifying an entire group. Its private kind check
keeps refusal precedence across members, so a link takes priority even if the
walk found another defect first. Inside `remove_group`, pass the same checked
listing, held locations and mutable completion record to both stages. The file
stage refuses shared fingerprints before any unlink. It checks each fingerprint
lock again in the existing group order. Only then may the directory stage
remove empty owned directories. Never call either stage independently of the
outer guard and descriptor cleanup.

## Recording an interrupted sweep

Use the existing `test_normal_group_interrupt._inject` fixture for both
measurement and reporting tests with distinct unit hashes. Select the second
unlink by its opened metadata parent as well as the leaf. A different target
can contain the same metadata name. Keep disk loss and the confirmed prefix as
independent expectations.

The sweep constructs its reclaimer after the planner so both use the same
probe, registry and evidence sources. Keep the two reclaim calls inside
`_reclaim_with_receipts`. Its finalizer records decisions even when an attempt
raises. Only a normal return can advance to the filesystem outcome and mode
persistence. Neither the constructor nor the receipt writer may start another
inventory or retry a deletion.

## Shared spelling configuration

Run `make spelling` to enforce en-GB-oxendict spelling. The shared
`typos-config-builder` gate regenerates `typos.toml` from the live estate
dictionary in `leynos/agent-helper-scripts` and the `typos.local.toml` overlay
on every run, then checks tracked Markdown. A word added to the shared
dictionary therefore needs no change here, and `typos.toml` must never be drift
checked in continuous integration. `typos.toml` is generated output, but it is
tracked: commit the regenerated file after a `make spelling` run changes it.
The local cache that keeps the gate usable when the authority is temporarily
unreachable is ignored by Git. Add only narrow project-specific terms and
exclusions to `typos.local.toml`; never edit generated `typos.toml` by hand.

The builder requires Python 3.14 or newer, so the Makefile passes
`--python 3.14` to `uv tool run`; keep it when the interpreter matrix changes.

Every other uv call goes through the vendored `scripts/uv_gate.py` helper
(`UV_GATE`), which `make` runs with `python3` 3.9 or newer. It finds `uv` on
`PATH` (outside `~/.lody`), uses the global uv cache and runs offline first
with at most one online attempt; there is no `UV` override. `make build` runs
`prepare`, so a stale `uv.lock` fails the build instead of being rewritten.
`scripts/uv_gate.py` is the shared-actions helper copied byte for byte: update
it by copying the canonical file, never by editing it, and it is excluded from
the Python targets and from the duplication gate. A `uv` that reports only
`Git operation failed` for a Git source missing from the cache is not retried
online by the helper: warm the cache once with `uv tool run` on that source.
The helper was verified here with uv 0.13.7, which names the offline reason for
a cold cache; an older uv needs that warm-up before the first `make` run.

[^1]: [Issue 57: remove or repair `find_target_dirs`][issue-57]

[issue-57]: https://github.com/leynos/rust-cleanup/issues/57

### Corroborating mount policy

Keep the comparison of a parsed access-time policy with the live descriptor
flags private to `atime_mounts._corroborate`. The caller still rejects
malformed tables, absent or duplicate mount IDs and overlay mounts first. Reuse
`classify_sources` for classification so a caller cannot omit those checks.

The guard mount-policy and race suites retain explicit calls to the existing
`profile_guard_support.make_profile` helper. The exact two-file duplication
exception covers their import block and that shared helper call, reported
without unit names. It does not exempt duplicated policy or a new fixture
implementation; the import-facade follow-up remains applicable.

Cargo witness fixtures use one compiler job and one owned process group per
Cargo invocation. The fixture-only `cargo_witness_process` helper resets
SIGCHLD only under the controlled default disposition, observes the exclusive
child without reaping during lock snapshots, and signals a group only while
that original child's ID is reserved. An interrupt-reaped child or unavailable
own-child evidence refuses a late signal. Bounded communication and reaping
failures, including unexpected errors and interruptions, remain visible with
the original failure; failing crate trees are retained. No arbitrary descendant
containment is claimed. Real process controls run in isolated subreaper
workers, reap their fixed orphan explicitly, and use original pidfds for final
fixture recovery. They are separate from real Cargo and from
Buildlimits-managed concurrent acceptance.

The unlocked-build gate in `held_process` retains each session leader until the
single group stop. Its private reader drains the merged stream while the gate
is held and retains at most 4096 bytes. Nested clean and build commands reuse
the crate launch environment, check the existing signal disposition, and refuse
truncated output. Each owns a separate group. A successful exit and a closed
pipe cannot establish descendant retirement. The isolated driver checks a
nested descendant that closes its pipe before teardown.

The waiting-build caller owns teardown from process creation through lock
release and communication. Its private `cargo_witness_waiting_cases` adapter
reuses the existing group driver while substituting only launch/observation
ports. The same driver also exercises the nested command. Its real harmless
pipe holders must be killed and the leader reaped before the driver's separate
original-pidfd fallback runs. A missing retirement receipt fails the witness;
outer worker reaping alone proves no nested retirement. Real Cargo remains a
separate hosted witness.

The fixed descriptor and Cargo-group OS witnesses share `bounded_worker` for
the outer multiprocessing deadline, pipe ownership and direct-child reaping. A
repository sweep found no equivalent existing helper. This test-only helper
accepts only the two trusted in-repository worker functions; those targets own
nested children and their original-handle recovery. It is not a product
supervisor or an arbitrary-descendant containment claim. Exact duplication
exceptions cover the process suites' import block and repeated calls to the
already shared stop helper, not repeated lifecycle implementations.

The exact `bounded_worker`/`cargo_witness_group_cases` duplication exception is
one syntactically identical close call on different owned types: a process
handle and an IPC connection. Their lifetimes remain explicit. A shared close
wrapper would not share a lifecycle contract or improve either guarantee.

### Unsupported fingerprint children during revalidation

A directory can appear directly inside a fingerprint after planning. Relisting
records that unsupported child without enumerating it, preserving its judged
access time. Its unknown descendants are omitted from this refused listing; the
recorded direct child guarantees a unit-kind veto and cannot produce a
CheckedGroup. Root, digest, last-use and eligibility comparisons retain their
precedence, so an actual changed plan can report revalidation-changed first.
Supported groups retain complete manifests. No unseen nested link or marker is
reported as detected.

The private `relisting_support.fingerprint_child` fixture writes exactly one
unsupported direct fingerprint-child directory and returns its old atime.
Relisting and normal removal hand-off tests share this arrangement; their
independent assertions remain local. No existing fixture provided this exact
shape. Keep this helper scoped to those refusal tests rather than introducing a
general filesystem fixture or a product adapter.

The private `_Confinement` fixture in the generated removal property observes
actual unlink parent descriptor identities and names. It creates same-basename
unlisted sentinels after the checked listing and compares their identities and
bytes independently of reported completion. Its outside-target files stay
inside the disposable fixture root. Intentional intruders touch listed members
only; directory-move and mount schedules remain directed tests with A3's stated
limits. This observation helper is scoped to that property and its positive
regressions; it is not a new product port or a second remover.

## Qualifying the installed command

The [installed recovery record](design/installed-cargo-2026-12-28.md) pins a
normal-mode run on XFS with relatime. Recheck the runtime and test trees before
carrying evidence across a merge. A changed guard, dispatcher or command
harness requires another installed run. The
[joined recovery record](design/installed-cargo-2026-12-30.md) covers the
subsequent mixed-mode candidate on both supported layouts.

The installed acceptance tests use a private directory named
`build/installed-acceptance.*` inside a clean worktree. Build one wheel in its
`wheels/` directory and install that wheel in a fresh Python 3.14 `.venv`
there. Keep the project's test runner separate. See the
[installed acceptance plan](execplans/marathon-3-2-3.md) for provisioning,
resource limits and teardown.

Set `RUST_CLEANUP_INSTALLED_STAGE` to the absolute private directory,
`RUST_CLEANUP_INSTALLED_SOURCE` to the full HEAD and
`RUST_CLEANUP_INSTALLED_SHA256` to the wheel digest. Run
`tests/test_installed_contracts.py::test_installed_wheel_identity` serially. An
unconfigured skip supplies no installation evidence. The identity check
compares the wheel's RECORD, package bytes, console scripts and isolated
imports with the pinned revision. Use the same admission check for each
installed qualification lane. Recheck the stage before each operation. Never
pass a live build tree to these helpers.

Use the criteria and environment in that plan for three independent checks.

- Run the pinned upstream witness against its twelve pristine fixtures.
- In `tests/test_installed_corpus.py` run twelve distinct installed copies and
  six fault cases. A selected fingerprint without a known output is preserved.
  Compare both the removed paths and the complete retained set.
- In `tests/test_installed_recovery.py` run the seventeen scenarios in
  `tests/features/installed_recovery.feature` one at a time. Check each
  workspace against its own fresh builds before and after cleanup. Two
  check-only cases witness the later appearance of the conditional lock.

The command port accepts only the documented, surveyed unmanaged environment.
The explicit admission flag records the survey. It cannot authorize bypassing a
supervisor. Keep the source and installed environments separate. Validate the
collected matrix and successful teardown, and keep bounded receipts outside the
fixture. A failed case remains in its stage for inspection.

## Verifying combined policy interactions

Use [the 4.2.1 plan](execplans/marathon-4-2-1.md) to qualify the command's
behaviour under interacting policy choices. Ordinary tests exercise the rows.
Two additional serial Make targets validate evidence collection. Use a private,
leased evidence directory outside the checkout. Choose a fresh child name for
each run. For example, in a clean candidate worktree run the following with
`evidence` set to a new private directory.

```sh
export MATRIX_SOURCE="${evidence:?}/source"
export MATRIX_OUTPUT="$evidence/result"
test -z "$(git status --porcelain)" || exit 1
git rev-parse HEAD HEAD:rust_cleanup HEAD:tests >"$MATRIX_SOURCE"
make verify-matrix-controls && make verify-matrix
```

Record tool versions, admission, mount, command, timing and exit separately.
Recheck the checkout and source record after the process exits. The collector
requires one successful setup, call and teardown for each exact node. The
caller links `pending` to `receipt.json` only on success. Both names refer to
one inode. Leave failed attempts private. Do not reuse an output directory or
promote pending evidence manually. These controls assume trusted test code and
an exclusively owned parent directory.

The matrix uses two independent calculations. `matrix_contract.py` builds
bounded histories. `matrix_pairs.py` checks the constraints and counts
reachable pairs. An input prepared for a stage that the command never reaches
earns no execution coverage there. The directed list in `matrix-nodes.txt` is
reviewed and pinned in `matrix_receipt.py`. Update both after reviewing each
added or removed case. Never derive the expected list from the run being
qualified.

Keep the observers in the test suite. `matrix_subject.py` checks the fixture
and the independently eligible sibling outside the scan roots.
`matrix_trace.py` and `matrix_attempts.py` record the stages reached.
`matrix_timeline.py` interleaves actual whole and group attempts with the
scripted usage readings on one logical volume. Moving a reread ahead of its
operation invalidates the row even if the values and final status agree.
`test_combined_sequence_support.py` shares the existing unit writer, removal
ordering and lock probes between the directed refusal and partial-failure
tests. Keep real Cargo, mount and concurrent admission receipts separate.

## Supervised lease integration

Keep live lock corroboration in `lease_inspection.exclusive_status`. Use it
only from the registry's exclusive path after the lock attempt. A read-only
forecast and the shared writer path have different semantics. Use the existing
descriptor release loop for every unsuccessful claim.

Run `uv run pytest tests/test_lease_custody.py` to exercise the kernel lock,
link fence and control channel. The test substitutes a scope events file for
the system manager. Joint qualification also needs the real Buildlimits adapter
and a private user-manager scope. Compare a leased tree with an unrelated tree,
cancel each participant, and check exclusive acquisition before and after
verified completion. Detached work must be refused.

The launcher sends one `BUILD_RESOURCE_LEASE_FDS=v1:7,9` offer and a
`BUILD_RESOURCE_LEASE_CONTROL=v1:10` Unix sequenced-packet endpoint. Numbers in
this example are illustrative. Legacy and neutral offers cannot coexist. Keep
environment translation inside `custody_protocol` and registry validation in
the existing lease acquisition path.

### Custody implementation boundaries

Custody start-up classifies the inherited offer at the launcher boundary and
passes that classification through preflight and custody creation. Direct
callers of `start_custodian` supply an already parsed `OfferKind`. The adapter
validates descriptor numbers before process creation. Pure custody policy
decides provenance, cardinality and uniqueness. Descriptor inheritance uses
explicit legacy-all and strict-distinct policies. The strict start helper
releases leases and reports refusal before diagnostics.

The ratified contained, uncached v1 path separates offer compatibility in
`custody_policy.py` from environment translation in `custody_protocol.py`. The
launcher composes an offer before replacing itself. Only the custodian uses
`custody_arm.py`. Its receiver consumes one message and hands the raw rights to
the caller. The validator borrows those descriptors while checking the packet
and querying the scope. `receive_scope_or_close_rights` attempts every owned
close on rejection or error, even when another close fails. A validation
failure stays primary if cleanup also fails, with a bounded note; a
cleanup-only failure propagates. A failed close is not evidence that its
descriptor closed. On success it returns the open events handle to the
custodian. `lease_custody.py` owns process supervision. `custody_scope.py`
validates and polls the original events handle, and `custody_fences.py` creates
persistent links before the `armed` acknowledgement. `custody_environment.py`
supplies kernel operations for deterministic tests. `custody_diagnostics.py`
defines the bounded diagnostic vocabulary and selects journal priority.
`custody_process.py` groups the injectable fork, session, descriptor-discovery
and diagnostic operations used by the supervisor.

Pass a `CustodyProcess` through `LaunchDependencies` to `lease_launcher.main`
to replace the reporter once. The launcher reports a failed custody start only
after releasing the leases and writing the requested refusal marker. The
custodian passes the same reporter into scope waiting and fence preparation
cleanup. Kernel operations have no separate diagnostic sink.
`CustodyProcess.notice` is the custodian-local safe reporting boundary: an
`OSError` from its reporter cannot strand verified empty-scope fences or
replace an original persistence error. It delegates to the same injected
reporter, without swallowing programmer errors or process interruption. Reuse
this boundary for custody lifecycle notices; do not create another logging
port. The receiver-local `_close_rights` helper aggregates close attempts
separately from primary validation errors; the existing fence cleanup helper
aggregates path removals and does not own received rights.

The supervisor owns placement and launch gating. The custodian owns registry
locks and fences. An uncertain read or failed acknowledgement never authorizes
launch. A populated scope retains custody. An empty scope allows removal of
only that invocation's links. The cleaner reports `lease-custody-pending` for
linked locks, including links surviving custodian loss. Operators must verify
writer exit before removing reviewed `.pending` links.

The ordinary custody suite injects cgroup reads through `CustodyEnvironment`.
It uses real sockets, registry locks and link fences. It also tests rejection
of ordinary files through the real scope validator. The real cgroup and adapter
trials require the companion Buildlimits systemd harness and must be repeated
at the pinned revisions before integration. `CustodyProcess` supplies fork,
session creation, inherited descriptor inspection and diagnostics. Kernel
failures preserve the fence and emit bounded syslog categories without paths or
descriptor numbers.

`lease_handoff.prepare_strict_descriptors` prepares one inheritable descriptor
per device and inode. Repeated descriptor numbers retain their first selection;
distinct aliases of that identity become close-on-exec. Acquisition may publish
a synced advisory sidecar before taking a lock. Its failure callback describes
publication failure while lock safety remains independent. Inspection creates
no registry, lock, marker or sidecar.

To repeat the installed launcher contract, run `make build` in both checkouts
with matching Python versions. From the rust-cleanup checkout, point
`BUILDLIMITS_CONTRACT_ROOT` at the verified companion checkout. Include the
local virtual environment's packages so pytest can load the CmdMox plugin. Use
only an isolated user manager test context.

```bash
export BUILD_LIMITS_HOST_ACCEPTANCE=1
packages=$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
export PYTHONPATH="$PWD:$PWD/tests:$packages"
"$BUILDLIMITS_CONTRACT_ROOT/.venv/bin/python" -m pytest tests/test_lease_companion_systemd.py
```

The fixture creates disposable units and a local pool. Reuse the two marked
workspaces from `test_lease_workflow` so both controls share one old activity
timestamp. The contained writer edits an existing `target/build.o` in place,
restores its old modification time and waits at a barrier. An upgraded cleaner
sweeps the pair with the real registry and ordinary deletion. The workflow's
inactive process and Cargo lock probes isolate custody as the protection under
test. The control target must disappear. The other must receive a
`lease-custody-pending` decision, and the writer must reopen its original file
with unchanged device, inode and payload after release.

Check physical exclusion on the pending links and query the registry
separately. After killing only the verified fixture custodian and supervisor,
the physical locks become available while the upgraded registry still returns
`FENCED`. In that case, retain the original scope events descriptor, match it
to the custodian's handle before signalling and wait for both writer exit
through its process descriptor and verified scope emptiness. Check each private
pending link against the original inode and its lock before removing only those
links. On normal completion the custodian retires them. In both cases require a
second sweep to reclaim the formerly protected target.

On 28 December 2026 on ibara, the installed launcher and cleaner had runtime
tree `4a80ee5ff0c405af04a5b354385e88da43bb3a95`, identical to producer
`5591bd3aec3970001877e83fd81cdf458f140aae`. The Buildlimits adapter was
`41cce933ff2d6cf107541a4a6d93c86009a7f78a`. Both matched cases passed under
CPython 3.15.2. Each sweep first scanned two targets and removed one. After
recovery it scanned and removed one. Both successful runs left no pending
links, test runtime or private work directory. The user manager showed no
remaining test units. Replacing the writer with the earlier project-only
barrier failed both payload checks. A dry sweep reported the planned deletion
but failed both checks for actual control removal.

The companion's separate `tests/test_lease_custody_systemd.py` run at those
pins passed its revision control and four scope cases against a clean checkout
of the launcher. The matched cleaner trials cover a contained uncached writer.
They give no assurance for independently detached work, a shared cache or a
legacy cleaner after both lock holders die.

The [refreshed producer receipt](design/current-producer-custody-2026-12-28.md)
supersedes that historical producer result only for its explicitly recorded
candidate. Source `16ffbd08`, runtime `2902974c`, passed both scenarios from
the checkout and installed wheel on Rohga. All case trees, worker runtimes,
twelve owned unit names and the temporary wheel stage retired. Its exact wheel
remains an owned build artefact. The reference metadata framework, consumer and
subject are pinned separately. This does not refresh the consumer's historical
assertion or qualify native Cargo, detached work or the combined successor.

Strict execution calls `prepare_strict_descriptors`. Legacy execution calls
`prepare_inherited_descriptors`. Both names identify changes to descriptor
inheritability. The existing `inherited_descriptors` name remains available for
legacy callers and also changes inheritance flags. The two named preparation
functions supply selection callbacks to the shared rollback transaction. Strict
preparation owns a fresh device/inode identity set for each offer. Its callback
selects only the first descriptor per identity. Legacy preparation selects
every descriptor without allocating that set or querying file identity.
`start_custodian` validates once and reports a `CustodianStart` endpoint or
bounded failure. Protocol constants and envelope translation belong to
`custody_protocol`. `lease_batch.acquire_all` returns an `Acquisition` with one
stored `AcquisitionOutcome` for success and refusal. Its caller reads `outcome`
and `leases` directly, without storing a second collision flag.
`lease_batch.release_all` releases held leases in reverse acquisition order,
including partial batches unwound after refusal.

`DescriptorQueries` holds the read-only half of `CustodyEnvironment`. Fence
operations extend that port with persistence and waiting. Tests use the shared
`fault_support.fail_with_os_error` injector for operating-system failures. The
`custody_support` pytest plugin shares the isolated custody target and records
forked child PIDs for packet and lifecycle tests. Each caller retains
responsibility for observing completion and reaping its recorded children.

A custodian reports nonzero child status when setup or arm fails. Successful
scope completion exits zero. The control socket still gates execution through
its existing acknowledgement. Descriptor preparation attempts to restore every
prior inheritance flag after a later preparation failure. A refused restoration
is not a restored flag. The launcher refuses the workload in either case. The
custodian records bounded offer acceptance and preparation cleanup outcomes.
Failed cleanup leaves its remaining pending links visible to the cleaner's
`lease-custody-pending` protection reason.

`lease_preflight.inspect_preflight` returns a read-only refusal decision.
`lease_launcher.main` owns marker reporting. Embedded callers and tests can
pass an explicit environment and `LaunchDependencies` through the
`dependencies` parameter. This composes independent custody supervision and
workload execution callbacks. Both strict and legacy modes use that workload.
The launcher records the classified `OfferKind` in its execution record and
binds the process into its starter. The starter consumes that kind, the
directory and lock descriptors. `lease_custody.start_custodian` accepts only an
`OfferKind`; callers decode environment fields at the protocol boundary.

`lease_strict_start.start_strict` receives `StartPorts` and returns a
`StartOutcome` containing either a channel or a refusal status. It completes
refusal and lease release before attempting diagnostic delivery. Its
`run_strict` executes only with a channel. `bind_starter` binds process effects
without importing the launcher at runtime. The launcher supplies its refusal
callback and workload starter at composition. `run_strict` receives command,
environment and marker descriptor in `StrictWorkload`, with held locks supplied
explicitly, without depending on the launcher's private execution record.
`StartPorts.workload` executes only after custody accepts the channel. The
embedding `main(dependencies=...)` workload port allows a caller to inspect
that boundary without replacing a module global. Fence preparation, removal and
scope waiting require explicit kernel and reporting dependencies.

`CustodyProcess` remains the composition bundle for custody process launch,
descriptor discovery and reporting. It carries no workload starter.
`CustodyEnvironment` already separates descriptor queries through
`DescriptorQueries` and adds durable fence operations. These bundles supply the
custodian transaction together. The fence and scope helpers receive only the
bundle and reporter they use, so another split would add wiring without
changing their ownership or lifecycle. `_run_legacy` retains its
inherited-descriptor startup. Unknown scope state retains custody until
emptiness is established.

`reclaim.lease_protection_reason` maps refused or missing leases to stable
receipt reasons for planning, reclamation and leftover cleanup. Each workflow
retains its own successful acquisition check and reporting effects. Planning
accepts an ACQUIRED observation; deletion also requires a holder before it can
proceed. An ACQUIRED status with a missing holder remains protected as unknown.

`lease_launcher` owns argument handling and preflight. `lease_launch_state`
owns resolved invocation data. `lease_launch_execution` sequences acquisition,
revalidation and release. `lease_launch_refusal` owns lease release before
refusal reporting and fallback. `lease_strict_start` and `lease_legacy_start`
own their respective handoffs. `lease_launch_dependencies` composes their
independent execution and supervision effects.

`DescriptorQueries` is the accepted port for scope identity, population and arm
validation. These queries neither publish fences nor schedule polling.
`CustodyEnvironment` composes writes and waiting for the command lifetime,
sharing the same original descriptor identities. `_watch` owns the received
scope handle and pending links through arm, durable publication,
acknowledgement and verified emptiness. Its helpers separate each step while
the orchestrator keeps the acknowledgement and failure ordering in one place.

The default installed console-registration test exercises a real custody fork,
rights transfer and acknowledgement with a synthetic scope identity and an
injected workload. The opt-in companion test exercises the installed launcher
script, real Buildlimits scope and real cleaner against equally stale writer
and control trees. It confirms writer exit before manual fence recovery and
checks that the kernel lock is free before removing persistent protection. The
companion checkout is supplied externally, so no reverse dependency pin is
introduced.

`lease_inspection.is_link_fenced` implements the shared `st_nlink > 1`
interlock. Custody population observations distinguish `UNKNOWN`, `POPULATED`
and `EMPTY`. Unknown records preserve custody and pending links until the
original scope reports verified emptiness. The custodian attempts one bounded
`scope-unknown` diagnostic per wait, and diagnostic transport failure does not
end that wait.

For an already validated original `cgroup.events` descriptor, `ENODEV` means
that its cgroup has been removed. Linux v6.12's kernfs read
iteration[^kernfs-read] returns `ENODEV` when the original node cannot acquire
an active reference. The cgroup events callback[^cgroup-events] returns the
population without another error path. Before removing the
node[^cgroup-remove], the kernel rejects populated cgroups and live children,
then marks the group offline to prevent later migration. This chain establishes
emptiness for the original handle even if the scope pathname is reused.
Injected custody adapters must preserve that errno meaning. Other read errors
propagate without removing pending links. Boundary tests cover `ENODEV`, `EIO`,
`EBADF` and `EACCES`.

### Pre-fork refusal categories

Custody startup reports bounded categories before the child is forked. An
`invalid-offer` means the inherited descriptor offer failed validation. Correct
the offer and its descriptor ownership. A `descriptor-collision` means a
control or lock descriptor conflicts with a reserved descriptor; arrange
non-colliding descriptors. A `descriptor-setup-failed` means the adapter
descriptor could not be made inheritable; investigate descriptor state and
limits. `socketpair-failed` and `fork-failed` identify failures creating the
control channel or child; inspect process and descriptor resource limits.
`unavailable` remains the bounded fallback for older or otherwise unclassified
startup failures. Diagnostics contain categories only, without paths or
descriptor numbers.

[^kernfs-read]: [Linux v6.12 kernfs read iteration](https://github.com/torvalds/linux/blob/v6.12/fs/kernfs/file.c#L146).
[^cgroup-events]: [Linux v6.12 cgroup events callback](https://github.com/torvalds/linux/blob/v6.12/kernel/cgroup/cgroup.c#L3666).
[^cgroup-remove]: [Linux v6.12 cgroup removal path](https://github.com/torvalds/linux/blob/v6.12/kernel/cgroup/cgroup.c#L5965).

The [repaired producer receipt](design/repaired-producer-custody-2026-12-28.md)
records the subsequent runtime and detailed checkout observations; the earlier
source and combined receipts remain bound to their own pins.

### Private registry fixtures for the combined matrix

Use tests/matrix_fences.py only for isolated synthetic homes where the test
owns the target and registry. The existing companion cases need a supervisor
and the lifecycle tests use injected custody packets. The matrix instead uses
the producer's hard links, releases shared descriptors and observes exclusive
refusal before removing only its own unchanged markers. Setup and teardown
probes stay outside the measured command trace. Never use this fixture to
reconcile an existing registry. The directed custody forest and turn observers
are local to the two-group replay in tests/test_custody_sequences.py. Keep CLI
origin checks separate from the finite pair count.

### Freeze selected root names

Pass only absolute canonical roots from selection to the sweep. The private
checked scan in sweep_discovery uses the existing strict resolver to check each
name around its walk. It checks the set again before aggregating results
because a later walk can invalidate an earlier root. This adds root metadata
reads and no new directory traversal. Never promote a changed target or holding
name to its replacement destination, even within another selected root.
Identification and the live scope check must retain the original name. These
checks cannot detect a swap restored between observations.

Direct callers can pass stable aliases to cleanup_scan_roots. It resolves them
once before the sweep. The CLI sets CleanupRun.roots_selected so the names
accepted before invocation locking remain authoritative. This flag only
transfers selection context and grants no removal permission.

The fallback integration cases in tests/test_combined_root_custody.py reuse the
private fence fixture and the CLI laboratory. Each conventional root gets a
whole-target veto, a distinct retained-group veto and two independent
successful removals. A fresh invocation after verified release must reclaim the
protected subjects. The expected tree covers the whole private home, including
a project outside every root. Pressure readings and process observations are
injected. Registry locks and file removals are real and confined to the fixture.

Installed-wheel verification recognizes UV's direct private-interpreter header
and its unquoted or single-quoted shell trampoline. The private predicate in
tests/installed_wheel.py constructs exact expected tokens with standard-library
shell quoting. It never evaluates a shell program. The existing script body,
RECORD, source and import checks remain required. Tests execute harmless probes
and separately reject foreign interpreters, added flags, variable expansion and
trailing shell commands. A generated property checks bounded filename fragments
against a token oracle.

## Isolated installed Cargo qualification

The `installed-cargo` workflow qualifies a wheel built from the exact candidate
commit on one fresh hosted Linux runner. It runs the existing seventeen
installed recovery cases serially, after provisioning their five pinned Cargo
versions. It remains separate from source-level witnesses and the managed
Buildlimits acceptance path. A green source suite or an uploaded artefact alone
does not satisfy this lane.

`tests/installed_qualification.py` is the Cyclopts entry point. Use the frozen
project Python 3.14 environment; its inline metadata describes the CLI rather
than a second test lock. Survey, run and publish are explicit phases. Survey
refuses inherited Cargo directories, pytest controls, managed helpers or
device, Cargo configuration and insufficient disk before native lookup. It
supplements the existing unmanaged-host port; caller environment flags confer
no grant. The workflow checks the live PR head and base before and after
qualification, and records workflow revision separately from the candidate
revision.

The helpers are qualification-only compositions, not production ports.
`installed_lane_admission` owns initial host and inherited-input checks;
`installed_lane_inputs` exports and rechecks committed build inputs;
`installed_lane_subject` composes the existing Wheel verifier and installer;
`installed_lane_run` owns the ordered qualification stages;
`installed_lane_failure` projects retained failure evidence;
`installed_lane_protocol` challenges a copy of actual native terminals through
the existing result validator. These two extracted helpers are specific to this
lane and do not become general failure or protocol facilities. The command edge
injects a small callable wall clock into admission, setup budgeting and scratch
lease creation. Execution binds the job start and clock to the existing budget
predicate, then passes that zero-argument check to the ordered qualification
stage. It must run after controls and immediately before native execution; this
callback is specific to late admission, not a general process interface. The
workflow's external survey phase maps to record_preflight, which explicitly
writes the admission receipt and never prepares a subject. Run and publish
remain separate commands. Output uses the existing Cuprum `ExecutionContext` and
`checked_run` deadline, with `installed_lane_output` supplying bounded sinks
and immutable records. `installed_lane_results` checks independently enumerated
terminal identities and actual observation streams. `installed_lane_evidence`
curates a fixed upload allowlist; `installed_lane_bundle` rechecks downloaded
bytes against independently obtained run identity, Git input hashes and runtime
tree. Do not reuse these helpers as general archive, process or cleanup
facilities.

The managed-helper veto remains at both initial lane admission and the existing
installed Cargo command edge. A considered duplication exception names those
two sites: sharing the three-name membership test through the new controller
would couple the established command port to its caller. Other duplication
thresholds and unrelated exceptions remain unchanged.

The qualification command adapter captures at most1 MiB per stdout/stderr
stream before any parsing. It reuses Cuprum's uncaptured echo path and the
existing command deadline. `installed_utf8` supplies a separate strict
incremental decoder for each pipe, avoiding Cuprum0.1's per-chunk text decode.
Line observers are refused because their partial-line buffering is unbounded.
These adapters are test-only and must not become general command facilities.

`installed_native_commands` requires the exact independent workload sequence,
fixed flags and profile arguments, three complete native programme identities
per case, and stable per-version records across cases. Cargo retains the
existing commit-prefix allowlist; rustc/rustdoc digests remain observed inputs.
The workflow filter includes every repository path because qualification binds
the complete committed export, avoiding an incomplete handwritten import list.

The opt-in `installed_lane_junit` adapter is specific to pytest9.2.0. It keeps
pytest's actual node reporters and setup/call/teardown accounting, guarding
report fields, properties, collection and internal errors before retention.
`installed_junit_budget` bounds supported field structures before
serialization; unknown property objects are refused without invoking their
string conversion. The finalizer streams through ElementTree.write and a strict
byte writer into an owned new partial file. Only complete flushed bytes on the
original parent are linked to the final name. A separate immutable completion
marker binds its hash, byte count, budget and exactly one finalization. Both
the controller and downloaded verifier require the marker. Native XML is capped
at4 MiB; controls at1 MiB. A refused or interrupted write retains partial
evidence without a successful completion marker. These are bounds on
repository-controlled capture and report construction; arbitrary pytest/plugin
allocations remain a trusted boundary, so the outer log ceiling is not an
end-to-end memory claim.

JUnit parsing uses the dev-only, explicitly pinned `defusedxml` dependency;
stdlib XML imports only construct and serialize test documents. This changes no
cleaner runtime dependency. The wheel builder records its resolved backend in
verbose preparation output; the runtime lock does not pin that backend.

Native pytest has a 180-minute deadline inside a 210-minute job. The first
workflow step reads this exact attempt's job start through the Actions API.
Before native execution, elapsed setup must be at most nineteen minutes,
leaving eleven minutes for finalization and cancellation grace. Missing, future
or stale time evidence refuses. Existing per-command and per-case limits
remain. Logs total at most 16 MiB, each receipt 1 MiB, native JUnit 4 MiB and
the curated bundle 32 MiB. Overflow fails the lane. Scratch evidence expires
for review after 48 hours; hosted artefacts are retained for fourteen days.
Build stages and pytest temporary output remain inside the owning worktree's
`build/` directory.

Only successful, still-owned stages are retired after subject revalidation and
wheel preservation. A failed BDD assertion may follow an already successful
case teardown. Failed and interrupted runs therefore report observed remaining
trees and unknown descendant retirement, preserving the stage. A generic
deadline does not prove descendant death, and hosted destruction may prevent
upload. Missing remote evidence is blocked qualification. Download the actual
artefact, verify its complete allowlist and hashes, compare independent Actions
metadata and Git inputs, then preserve a durable exact-source receipt. Ordinary
serial installed acceptance establishes no managed writer, scale, systemd,
release or deployment claim.

The lane's duplication exceptions retain import-only families and single
observation calls across independent negative histories. Each names its exact
modules and describes the matching observation calls in `pyproject.toml`.
Metadata and terminal corruptions must each reach the same downloaded verifier;
four admission refusals must each reach the same survey. Their specific
diagnostics remain distinct. Extracting pass-through wrappers would obscure
these observation points. The synthetic packet's expected pin rows are
enumerated directly, separately from the verifier's comprehension, to preserve
the independent oracle.

`installed_native_provenance` records the existing native port's resolved
Rustup and host standard-library inputs, plus the owned case's raw mount entry
and kernel flags. It reuses the established digest callback and production
mount parser/atime predicate. The port still owns admission and all commands;
the new helper grants no deletion rights. Every accepted case must retain one
matching provenance record. Synthetic parser and descriptor-lifetime tests
remain separate from the actual installed/native repeat.

Installed command capture lives in the neutral test helpers
`installed_contract`, `installed_stream` and `installed_capture`. Their reuse
scope is existing installed qualification only. They preserve the existing
exception types, byte limits, isolation and command results. Wheel verification
never imports the lane; validation imports the canonical revision data rather
than an execution test. Programme resolution happens at each command boundary.
The explicit `ensure_task` operation creates or rejoins evidence; survey
admission itself remains read-only.

The host-free failure scenario uses an owned synthetic archive and an actual
permission-denied retirement. It then runs the real publish CLI against that
failed packet, requiring nonzero status and no successful result. Its source
fixture supplies no authenticated Git or native Cargo claim. This is boundary
evidence for failure reporting; the separate hosted workflow remains the
successful full survey/run/publish witness. Bounded budget, decoder and JUnit
properties supplement deterministic controls; they are not exhaustive proofs.

The duplication exception for the three dependency controls names their exact
tests: each independently launches a fresh interpreter through the same
installed command boundary and retains a distinct script and diagnostic. The
existing observer-veto exception moves with capture into its neutral module. No
duplication threshold or unrelated exception changes.

Host-free CLI refusal fixtures copy exact helpers into an owned source root and
link its .venv to the active test interpreter. This lets ordinary and coverage
environments exercise the intended host refusal while preserving the real
locked-interpreter guard. The copied root supplies neither authenticated Git
identity nor a native admission grant. The hosted success lane still runs the
original command under its actual locked project environment.

## Compiler-free managed qualification capability

The installed-Cargo workflow has separate unmanaged and capability modes. The
default remains the existing unmanaged17-case installed recovery. A PR label
`qualification:capability-only`, or the equivalent dispatch mode after the
workflow reaches main, explicitly selects the compiler-free probe. This mode
skips toolchain provisioning and native execution on success, refusal and
cancellation. It does not enable the cleaner or install a live service.

The existing Cyclopts entry point adds `--phase capability` and
`--phase publish-capability`. These require the locked Python3.14 project
interpreter, the original hosted survey and a fresh ordinary ubuntu-24.04 VM.
Public run, attempt, PR, job and executing-workflow API records must match the
exact candidate before privileged commands. Credentials stay in the metadata
step; every fixture command applies an explicit clean environment.

The test-only helpers have deliberately narrow ownership and reuse rules:
`managed_capability_identity` owns hosted provenance and pure closed fixture
identity predicates; `managed_capability_precreation` gathers bounded source,
controller and image observations before the execution grant and rechecks the
source at dispatch and after creation; `managed_capability_budget` reads actual
disk, effective CPU and all memory ancestors; `managed_capability_commands`
constructs only fixed bounded Cuprum commands; `managed_capability_fixture`
owns a new private account's harmless sleep service and retirement observations;
`managed_capability` composes those phases. `managed_capability_packet` owns
only the separate version-one closed capability packet. These are not generic
account/service ports or optional production cleaner dependencies. They reuse
the installed survey, leased task, bounded capture, no-follow reads, immutable
records and manifest helpers, plus the existing held-cgroup population
classifier.

Exclusive successful account creation precedes ownership. Collision or lost
creation response refuses adoption. The controller stays outside the new
manager and slice. Live original PID/start/UID/invocation observations and held
pidfds/cgroup descriptors precede stopping. Actual original task exit,
held-boundary emptiness, manager stop, persisted linger absence and a final
recheck precede success. Unknown or replaced evidence fails the attempt.
Recovery commands never convert a failed attempt into a successful receipt. The
account/home is retained; cancellation may prevent export, and disposable VM
destruction ends retention. No production user manager is touched.

Capability publication uses `capability-publish/` and a separately named
Actions artefact. The existing unmanaged23-member protocol is unchanged.
Independent acceptance must join downloaded bytes and raw process/scope
observations to independently fetched run/job metadata and committed workflow
bytes, including both native steps being skipped. Synthetic fixtures and local
primitive tests are not a hosted cgroup or service witness. This probe does not
qualify managed native admission, custody/request correlation, scale, or the
installed cleaner's systemd service. M1b and M2 remain separate gates.

Qualification packet bookkeeping is shared through
`installed_lane_evidence.begin_packet` and `finish_packet`. The former permits
only the existing unmanaged and compiler-free namespace names, validates the
private task and allocates a fresh destination. The latter writes the supplied
bounded publication and existing manifest. Each consumer retains its own closed
file catalogue and semantic acceptance; this is not a plug-in interface. The
allocation/finalization extraction is an atomic refactor ahead of the
capability implementation. `installed_stubs.change_field` changes only a fixed
nested field in explicitly synthetic negative-control data. Its callers retain
independent validators and positive controls.

Capability result schema two distinguishes captured inspection output from
discarded exit-only output. Discarded streams are null, never observed empty
strings. All four inspection commands retain bounded raw streams; independent
validation rejects contradictory policies. The packet envelope and fixed
command vectors remain version one. See the
[command repair receipt](design/managed-capability-command-repair-2026-12-29.md)
for actual stream, deadline, interruption and restored-mutation controls.

### Capability execution and local test isolation

Commands starts with execution=None and refuses before command construction.
Only the admitted standalone driver enables its real bounded port after the
available pre-creation checks. It keeps that port through owned recovery and
revokes it in finally. Local tests inject fake ports. The session fixture also
selects a validated private missing launcher, while CmdMox uses its exact
absolute intercepted shim. Default denial survives collection and subprocess
imports without the pytest plug-in. The application, wheel, Cargo, mount and
user-service ports retain their own bindings.

The [containment decision](design/capability-command-containment.md) records
the stale-mock incident, pending local cleanup, original-process diagnostic
limits, fake-port verification and the narrow analysis exceptions. The two
Vulture names are actual autouse entry points, verified by the binding and
observer-restoration controls. The pinned detector's sole new file-local
exception covers independent inactive callback guards reported as unnamed
fragments. No threshold is relaxed. Diagnostic evidence never substitutes for
account ownership or actual user-manager retirement.

The current capability result is version three and its command vectors are
version two; the closed packet envelope remains one. The initial home uses an
absolute checkout-bound minimal skeleton. Independent packet verification must
receive the checkout path separately from the actual job checkout/log,
alongside the selected source and runtime pins. Do not infer it from the
downloaded packet. Inaccessible home evidence fails qualification before
ownership; this lane does not widen permissions or supply a privileged file
reader. The [containment decision](design/capability-command-containment.md)
documents the read-only prefix opener, image audit, watcher precondition,
interrupted recovery and original source/copy stability assumptions. These
qualification helpers do not relax production filesystem isolation or any Cargo
exclusion guarantee.

The existing `fault_support` module owns `replace_owned_marker`, shared by the
holding-reader and capability source/home fault cases. It substitutes only
markers created by those test-owned fixtures, including links, FIFOs,
directories, replacement bytes and absence. It supplies no runtime cleanup or
arbitrary-path deletion interface. Moving the previously local helper removes
the temporary test-to-test import without duplicating its fault behaviour.

### Podman pilot restart journal

The current compiler-free capability CLI and workflow refuse the former
bare-host execution route. The successor Podman pilot is still unqualified. Its
test-only managed_podman_contract and managed_podman_journal modules own closed
metadata and one private, bounded restart journal; they execute no engine or
account command. The future runner must derive one shared root from the main
checkout and supply fresh original-object lifecycle observations.

A controller lock grants inspection and authorized recovery. New fixture work
requires begin, which rechecks the current lease/clock and refuses unconfirmed
history. Stored retirement records are historical evidence. Every controller
starts without confirmations; fresh retirement must write a new exclusive
bounded generation successfully before admission can use it. Partial records
and generation exhaustion preserve unresolved work.

The existing installed_lane_output.record serializer accepts should_sync=True
for this journal. It flushes and synchronizes the original writing descriptor,
then closes and synchronizes the containing directory. Preserve any failure; a
later successful sync is not writeback recovery. Default packet callers keep
their existing write policy. This qualification-only enhancement introduces no
product dependency or generic container framework.

The test-only module `managed_podman_session` derives the shared recovery
parent from Git's absolute common directory. Its cooperating launchers hold a
directory lock and reserve an exclusive session marker. A live bootstrap
capability requires the original handles and successful synchronization. There
is no cold reconstruction from anchor bytes. The inventory binds registered
store directories and checks for overlaps. It assumes one trusted
administrative inventory. The current code permits one case and cannot yet
transfer custody to another case.

The companion `managed_podman_phases` module consumes each in-memory step
before the operation. It binds the resulting observation digest or full ID to
the previous receipt and journal intent. A failed step remains spent.
Rechecking a complete prefix cannot prove engine absence or retire a worker.
Only the eventual fixed pilot composition may supply those observations. These
helpers are for disposable fixture qualification only. The current CLI still
refuses to dispatch an engine.

The pilot metadata tests keep the bootstrap anchor and preallocated controller
lock pinned through the live case. Only the bootstrap creates that lock for a
session. A later pending-token inspection opens the existing lock read-only,
retains exclusion and checks both identities. It tolerates lease expiry and
exhausted confirmation slots but cannot confirm a retirement. Missing or
malformed history fails inspection. Inventory uses the coordinator's current
mount table and checks disjoint roots across the complete store list. This
observation cannot guarantee that a worker sees the same mounts. Worker
isolation and independent physical verification remain prerequisites.

The pilot's administrative provisioner must separately supply a private session
directory with a single-use file named `first-use` containing `initial` and a
newline. A coordinator consumes this grant under exclusion and synchronizes the
directory before publishing its session marker. Never replace the grant on
restart. Losing a marker cannot establish first use. Check every historical
retirement budget again immediately before recording an intent, even when the
controller is still held. An orphan retirement is invalid evidence and cannot
turn into a confirmation.
