"""Parse the ``rust-cleanup`` command line with Cyclopts.

This module owns the grammar and nothing else: it turns an argument vector into
a :class:`CliArguments` value, or ends the invocation the way a command line
should - help on standard output with status 0, a usage error on standard error
with status 2. Everything the arguments mean (configuration, scan roots, the
sweep) stays in :mod:`rust_cleanup.cli`, which imports this module only when it
runs a command, so importing the package for its library API or for the lease
launcher does not pay for Cyclopts.

The grammar follows the one argparse offered, apart from the deliberate changes
ADR 005 lists: the same option names and short forms, positional paths, ``--``
ending the options, ``--name=value``, bundled short flags, a repeated scalar
option keeping its last value (numbers, flags and the artefact age checked
at every occurrence), and
repeated ``--trust-output`` keeping every path. Cyclopts' own additions that
would add to that grammar are switched off: there is no ``--version`` flag, no
``--no-<flag>`` negation, and no environment-variable configuration.
``--no-artefacts`` is an option of its own, not a generated negation.
Configuration files are read by
:mod:`rust_cleanup.config_loading`, not by Cyclopts.
"""

import dataclasses
import sys
import typing as typ
from pathlib import Path  # ruff: ignore[typing-only-standard-library-import] - Cyclopts reads the annotations at run time.

import cyclopts
from cyclopts import App, Parameter

from rust_cleanup.cli_converters import ArtefactAge, Percent, Switch  # ruff: ignore[typing-only-first-party-import] - Cyclopts reads the annotations at run time.

USAGE_ERROR_STATUS = 2

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@Parameter(name="*")
@dataclasses.dataclass(frozen=True, slots=True)
class InvocationOptions:
    """The options that are not retention policy.

    Attributes
    ----------
    dry_run : bool
        Whether to report without deleting.
    verbose : bool
        Whether to print per-target detail.
    config : pathlib.Path | None
        TOML configuration path, or ``None`` for the XDG default.
    trust_output : list[str] | None
        Paths to record as verified Cargo output instead of sweeping.
    """

    dry_run: typ.Annotated[
        bool,
        Parameter(
            name=("--dry-run", "-n"), negative=(), help="Report without deleting"
        ),
    ] = False
    verbose: typ.Annotated[
        bool,
        Parameter(
            name=("--verbose", "-v"), negative=(), help="Print per-target detail"
        ),
    ] = False
    config: typ.Annotated[
        Path | None, Parameter(help="TOML configuration path", metavar="PATH")
    ] = None
    trust_output: typ.Annotated[
        list[str] | None,
        Parameter(
            help=(
                "Record PATH as verified Cargo output and exit without "
                "sweeping; repeat the flag for several paths. The record still "
                "requires revalidation before any deletion"
            ),
            metavar="PATH",
            negative=(),
            show_default=False,
        ),
    ] = None


@Parameter(name="*")
@dataclasses.dataclass(frozen=True, slots=True)
class PolicyOverrides:
    """Retention-policy and artefact values given on the command line.

    Each field is the option of the same name with hyphens, and ``None`` means
    the option was not given.

    Attributes
    ----------
    normal_stale_after : str | None
        Normal-mode inactivity cutoff, for example ``2h``.
    pressure_enter_percent : int | None
        Used-capacity percentage that enters pressure mode.
    pressure_exit_percent : int | None
        Used-capacity percentage that recovers from pressure mode.
    pressure_stale_after : str | None
        Pressure-mode inactivity cutoff, for example ``10m``.
    critical_enter_percent : int | None
        Used-capacity percentage that enters critical mode.
    critical_exit_percent : int | None
        Used-capacity percentage that recovers from critical mode.
    critical_stale_after : str | None
        Critical-mode inactivity cutoff, for example ``2m``.
    artefacts : list[bool] | None
        One value for each ``--artefacts``. The switches are lists because
        Cyclopts keeps only the last occurrence of a plain flag, which would
        hide an earlier ``=false``.
    no_artefacts : list[bool] | None
        One value for each ``--no-artefacts``.
    artefact_stale_after : str | None
        Artefact age limit in whole days, for example ``7d``.
    """

    normal_stale_after: typ.Annotated[
        str | None,
        Parameter(
            help="Normal-mode inactivity cutoff, for example 2h", metavar="DURATION"
        ),
    ] = None
    pressure_enter_percent: typ.Annotated[
        Percent,
        Parameter(help="Used-capacity percentage that enters pressure mode"),
    ] = None
    pressure_exit_percent: typ.Annotated[
        Percent,
        Parameter(help="Used-capacity percentage that recovers from pressure mode"),
    ] = None
    pressure_stale_after: typ.Annotated[
        str | None,
        Parameter(
            help="Pressure-mode inactivity cutoff, for example 10m", metavar="DURATION"
        ),
    ] = None
    critical_enter_percent: typ.Annotated[
        Percent,
        Parameter(help="Used-capacity percentage that enters critical mode"),
    ] = None
    critical_exit_percent: typ.Annotated[
        Percent,
        Parameter(help="Used-capacity percentage that recovers from critical mode"),
    ] = None
    critical_stale_after: typ.Annotated[
        str | None,
        Parameter(
            help="Critical-mode inactivity cutoff, for example 2m", metavar="DURATION"
        ),
    ] = None
    artefacts: typ.Annotated[
        Switch,
        Parameter(
            help=(
                "Allow removal of old build artefacts from targets that are kept "
                "(default). No effect yet in this release"
            )
        ),
    ] = None
    no_artefacts: typ.Annotated[
        Switch,
        Parameter(
            help=(
                "Remove only whole targets; overrides the configuration file. "
                "No effect yet in this release"
            )
        ),
    ] = None
    artefact_stale_after: typ.Annotated[
        ArtefactAge,
        Parameter(
            help=(
                "Whole days after which a build artefact counts as old, for "
                "example 7d. No effect yet in this release"
            )
        ),
    ] = None


def loader_values(overrides: PolicyOverrides) -> dict[str, object]:
    """Give the policy options as the configuration loader takes them.

    Parameters
    ----------
    overrides : PolicyOverrides
        The options as parsed.

    Returns
    -------
    dict[str, object]
        Every field by name, a given switch as ``True``.

    Examples
    --------
    >>> loader_values(PolicyOverrides(artefacts=[True, True]))["artefacts"]
    True
    """
    values = dataclasses.asdict(overrides)
    for name in ("artefacts", "no_artefacts"):
        values[name] = True if values[name] else None
    return values


@dataclasses.dataclass(frozen=True, slots=True)
class CliArguments:
    """Everything the command line asked for.

    Attributes
    ----------
    paths : tuple[pathlib.Path, ...]
        Root directories to search; empty means use the configured defaults.
    dry_run : bool
        Whether to report without deleting.
    verbose : bool
        Whether to print per-target detail.
    config : pathlib.Path | None
        TOML configuration path, or ``None`` for the XDG default.
    trust_output : tuple[str, ...]
        Paths to record as verified Cargo output instead of sweeping; empty
        when the option was not given.
    overrides : PolicyOverrides
        Policy values given as options.
    """

    paths: tuple[Path, ...]
    dry_run: bool
    verbose: bool
    config: Path | None
    trust_output: tuple[str, ...]
    overrides: PolicyOverrides


_app = App(
    name="rust-cleanup",
    help="Clean up stale Rust target directories using filesystem pressure.",
    usage="Usage: rust-cleanup [OPTIONS] [PATH ...]",
    version_flags=[],
    help_formatter="plain",
    exit_on_error=False,
    print_error=False,
    result_action="return_value",
    # argparse kept the last of a repeated scalar option, so scripts that append
    # overrides to a base command line keep working. A list option collects.
    default_parameter=Parameter(allow_repeating=True),
)


@_app.default
def _collect(
    *paths: typ.Annotated[
        Path,
        Parameter(
            help="Root directories to search; omit to use the configured defaults",
            # Cyclopts would decode a value shaped like a JSON list into several
            # paths, so a directory named ``["other"]`` would scan ``other``.
            json_list=False,
        ),
    ],
    options: InvocationOptions | None = None,
    overrides: PolicyOverrides | None = None,
) -> CliArguments:
    """Gather the parsed command line; Cyclopts calls this once per invocation.

    Returns
    -------
    CliArguments
        The validated arguments.
    """
    chosen = InvocationOptions() if options is None else options
    return CliArguments(
        paths=paths,
        dry_run=chosen.dry_run,
        verbose=chosen.verbose,
        config=chosen.config,
        trust_output=tuple(chosen.trust_output or ()),
        overrides=PolicyOverrides() if overrides is None else overrides,
    )


def _switch_error(overrides: PolicyOverrides) -> str | None:
    """Return why the artefact switches cannot be read, if they cannot.

    ``--artefacts=false`` could mean "off" or "not given", and the two switches
    together ask for both, so neither is guessed at.

    Returns
    -------
    str | None
        The usage error, or ``None`` when the switches are clear.

    Examples
    --------
    >>> _switch_error(PolicyOverrides(artefacts=[True], no_artefacts=[True]))
    '--artefacts and --no-artefacts cannot be used together'
    """
    switches = (overrides.artefacts, overrides.no_artefacts)
    if any(False in (given or ()) for given in switches):
        return "--artefacts and --no-artefacts take no value; give the switch alone"
    if all(switches):
        return "--artefacts and --no-artefacts cannot be used together"
    return None


def parse_arguments(argv: cabc.Sequence[str] | None = None) -> CliArguments:
    """Parse ``argv``, or end the invocation for help or a usage error.

    Parameters
    ----------
    argv : collections.abc.Sequence[str] | None, default=None
        Arguments after the program name; ``None`` reads :data:`sys.argv`.

    Returns
    -------
    CliArguments
        The parsed arguments.

    Raises
    ------
    SystemExit
        With status 0 after printing help, or status 2 after a usage error was
        reported on standard error.

    Examples
    --------
    >>> parse_arguments(["-n", "--", "-dash"]).paths
    (PosixPath('-dash'),)
    """
    try:
        # Cyclopts would read ``sys.argv`` itself, but it warns when it does so
        # under a test runner, so the tokens are always passed explicitly.
        parsed = _app(sys.argv[1:] if argv is None else list(argv))
    except cyclopts.CycloptsError as error:
        print(f"rust-cleanup: error: {error}", file=sys.stderr)
        raise SystemExit(USAGE_ERROR_STATUS) from None
    if parsed is None:
        # Only the help command returns nothing; it has already printed.
        raise SystemExit(0)
    arguments = typ.cast("CliArguments", parsed)
    if error_text := _switch_error(arguments.overrides):
        print(f"rust-cleanup: error: {error_text}", file=sys.stderr)
        raise SystemExit(USAGE_ERROR_STATUS)
    return arguments
