# Architectural decision record (ADR) 005: Cyclopts for the cleaner's command line

## Status

Accepted, 2026-12-16. The `rust-cleanup` command parses its arguments with
Cyclopts, which becomes the package's first runtime dependency. The lease
launcher stays on argparse.

## Date

2026-12-16.

## Context and problem statement

The project's direction is to use Cyclopts for command-line interfaces and the
XDG configuration directory for configuration. The XDG half already exists:
`$XDG_CONFIG_HOME/rust-cleanup/config.toml`, falling back to the home
directory. The cleaner's command line was still argparse, and the package had
no runtime dependencies at all.

The package ships two commands. `rust-cleanup` runs from a timer and from an
operator's shell. `rust-cleanup-lease` wraps every Cargo invocation of a
managed build, so its start-up cost is paid on each of those invocations, and
it has no configuration.

## Decision drivers

- One command-line framework across the owner's projects.
- Keep the operator-visible interface: option names, short forms, positional
  paths, exit statuses, error placement, and the precedence of command line,
  then configuration file, then defaults.
- Keep the configuration file's strict validation and error messages.
- Do not slow the lease launcher, or let a parser library into library users'
  import path.

## Options considered

| Option                                               | Consequence                                                                                 |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| Keep argparse for both commands.                     | No new dependency, but the owner's instruction is not met.                                  |
| Move both commands to Cyclopts.                      | Adds Cyclopts and Rich to the launcher's start-up path for a command with no configuration. |
| Move the cleaner only, importing Cyclopts lazily.    | Meets the instruction where configuration lives and leaves the launcher's start-up alone.   |
| Also replace the configuration loader with Cyclopts. | Loses strict key validation, duration parsing, scan-root expressions, and error messages.   |

## Decision outcome

Move the cleaner only. `rust_cleanup/cli_arguments.py` owns the grammar and
returns a typed `CliArguments`; `rust_cleanup/cli.py` keeps everything the
arguments mean and imports the parser module only when `main` runs, so
`import rust_cleanup` and the launcher never load Cyclopts.

- Cyclopts is declared as `cyclopts>=5.9,<6` under `dependencies`, and the
  lockfile records it. Its runtime closure is `attrs`, `docstring-parser`,
  `rich`, `rich-rst`, `markdown-it-py`, `mdurl` and `pygments`, all under
  permissive licences (MIT, BSD-2-Clause and Apache-2.0 for Cyclopts itself),
  compatible with the project's ISC licence. `make audit` covers them.
- The existing loader in `config_loading.py` stays. Cyclopts' TOML support
  would supply parameter defaults per command, but this file has nested policy
  tables, a `[scan]` section with root expressions, unknown-key rejection,
  duration strings, and error text that operators and tests already depend on.
  It also owns the command-line-over-file precedence. Replacing it would weaken
  validation for no gain.
- Cyclopts reads no environment variables. The one environment setting the
  cleaner has, `RUST_CLEANUP_STATSD_ENDPOINT` from
  [ADR 003](adr-003-statsd-metrics-export.md), is still read by the metrics
  code, not by the command-line parser.
- Cyclopts' additions that would change the interface are disabled: there is no
  `--version` and no `--no-<flag>` negation. A repeated scalar option keeps its
  last value, and repeated `--trust-output` keeps every path, both as before.
  Percentages keep Python's `int` strictness through a converter, because
  Cyclopts' default would round `1.5` and accept `0x10`. The converter sees
  every occurrence of a percentage option, so an earlier bad value is refused
  even when a later one is good; Cyclopts would otherwise drop it unread.
- Usage errors are reported on standard error as `rust-cleanup: error: ...` and
  exit 2; help goes to standard output and exits 0. Both end as `SystemExit`,
  as before.

### Deliberate changes

- Long-option abbreviations such as `--dry` are no longer accepted. The error
  suggests the full name.
- `--dry-run=VALUE` and `--verbose=VALUE` are accepted with a boolean value.
- Paths may follow options, so `PATH --dry-run PATH` works.
- Message wording for usage errors and the layout of `--help` differ.
- `rust_cleanup.cleanup.build_parser` and `rust_cleanup.cli.build_parser` are
  removed: Cyclopts has no parser object to return.

## Consequences

Cyclopts is the first direct runtime dependency the package has had. Two
earlier accepted decisions leaned on an empty dependency set and are not
rewritten. [ADR 003](adr-003-statsd-metrics-export.md) chose StatsD partly
because it adds no dependency; that choice still stands on its other grounds
(no resident process, a bounded wire format, and an opt-in export that cannot
fail a cleanup), and the StatsD sink itself still uses only the standard
library. [ADR 004](adr-004-conservative-partial-output-evidence.md) keeps its
own change free of new dependencies, which remains true of that change. What
changed is the package as a whole, not either decision.

Installing the package now resolves Cyclopts and its runtime dependencies
(including `attrs`, `rich`, and `pygments`) as well as the package itself. A
deployment that copies the source and runs `uv tool install` resolves them
afresh from the `cyclopts>=5.9,<6` range in `pyproject.toml`: `uv tool install`
does not read the source project's `uv.lock`. Checked with uv 0.13.7 offline: a
copy of this project whose `uv.lock` pinned Cyclopts to a nonexistent `0.0.1`
installed Cyclopts 5.9.0 from the range. A deployment that must use the tested
versions exports the lock as constraints and passes them:
`uv export --locked --no-dev --no-emit-project --no-hashes -o constraints.txt`,
then `uv tool install --constraints constraints.txt .`. The exported file holds
no hashes (`--no-hashes`), so it pins versions without verifying that each
wheel is the one that was tested. An offline or air-gapped host needs those
wheels in a local index or cache first.
