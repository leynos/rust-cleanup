"""Command-line entry point for rust-cleanup.

The parser, configuration loading, locking, and exit statuses live here so the
sweep engine stays importable without a command-line context. Rendering lives
here too: the sweep returns what it observed, and this module is the only place
that writes a human-readable line, so the library never prints.

This is also the composition root for telemetry. The run is wired with the
logging-backed emitter and one correlation token here, and both are passed into
the sweep, so the lock and invocation spans share the sweep's identifier. When
the deployment configures a StatsD endpoint, the emitter also publishes each
record there; see [ADR 003](../docs/adr-003-statsd-metrics-export.md).
"""

import argparse
import sys
import typing as typ
from pathlib import Path

from rust_cleanup import render
from rust_cleanup.config import CleanupConfig, ConfigError
from rust_cleanup.config_loading import default_home, load_config
from rust_cleanup.errors import CleanupError
from rust_cleanup.locking import advisory_lock, lock_path
from rust_cleanup.metrics import configured_event_sink, resolve_endpoint
from rust_cleanup.observability import (
    EventEmitter,
    EventPort,
    configure_logging,
    new_correlation,
)
from rust_cleanup.roots import (
    RootSelection,
    ScanRootError,
    select_scan_roots,
    validate_explicit_roots,
)
from rust_cleanup.run import CleanupRun
from rust_cleanup.sweep import cleanup_scan_roots
from rust_cleanup.timing import Span
from rust_cleanup.trust_output import trust_output

if typ.TYPE_CHECKING:
    import collections.abc as cabc

UNRESOLVED_PRESSURE_EXIT_STATUS = 3


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser including explicit policy overrides.

    Returns
    -------
    argparse.ArgumentParser
        The configured rust-cleanup command-line parser.
    """
    parser = argparse.ArgumentParser(
        description="Clean up stale Rust target directories using filesystem pressure.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="Root directories to search; omit to use the configured defaults",
    )
    parser.add_argument(
        "--dry-run", "-n", action="store_true", help="Report without deleting"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Print per-target detail"
    )
    parser.add_argument("--config", type=Path, help="TOML configuration path")
    parser.add_argument(
        "--trust-output",
        action="append",
        metavar="PATH",
        help=(
            "Record PATH as verified Cargo output and exit without sweeping; "
            "repeat the flag for several paths. The record still requires "
            "revalidation before any deletion"
        ),
    )
    parser.add_argument(
        "--normal-stale-after",
        help="Normal-mode inactivity cutoff, for example 2h",
    )
    parser.add_argument(
        "--pressure-enter-percent",
        type=int,
        help="Used-capacity percentage that enters pressure mode",
    )
    parser.add_argument(
        "--pressure-exit-percent",
        type=int,
        help="Used-capacity percentage that recovers from pressure mode",
    )
    parser.add_argument(
        "--pressure-stale-after",
        help="Pressure-mode inactivity cutoff, for example 10m",
    )
    parser.add_argument(
        "--critical-enter-percent",
        type=int,
        help="Used-capacity percentage that enters critical mode",
    )
    parser.add_argument(
        "--critical-exit-percent",
        type=int,
        help="Used-capacity percentage that recovers from critical mode",
    )
    parser.add_argument(
        "--critical-stale-after",
        help="Critical-mode inactivity cutoff, for example 2m",
    )
    return parser


def _cli_overrides(args: argparse.Namespace) -> dict[str, object]:
    """Return the explicit policy values parsed from the command line.

    Returns
    -------
    dict[str, object]
        The recognized command-line policy override values.
    """
    return {
        name: getattr(args, name)
        for name in (
            "normal_stale_after",
            "pressure_enter_percent",
            "pressure_exit_percent",
            "pressure_stale_after",
            "critical_enter_percent",
            "critical_exit_percent",
            "critical_stale_after",
        )
    }


def _load_cli_config(
    config_path: Path | None,
    cli_overrides: cabc.Mapping[str, object],
) -> CleanupConfig | None:
    """Load CLI configuration, reporting validation errors consistently.

    Resolving the default path can fail before any file is read: an unusable
    ``HOME`` with no account entry leaves no directory to place the file in.
    That is reported like any other configuration problem rather than escaping
    as a traceback, so the same status covers both halves of the lookup.

    Returns
    -------
    CleanupConfig | None
        The effective configuration, or ``None`` after reporting an error.
    """
    try:
        return load_config(config_path, cli_overrides)
    except ConfigError as error:
        print(f"Error: invalid rust-cleanup configuration: {error}", file=sys.stderr)
        return None
    except CleanupError as error:
        print(f"Error: {error}", file=sys.stderr)
        return None


def _run_cleanup(
    roots: tuple[Path, ...], run: CleanupRun, events: EventPort, *, verbose: bool
) -> int:
    """Run one locked multi-root cleanup sweep and report its outcome.

    Returns
    -------
    int
        The CLI status for lock contention, failure, or pressure outcome.
    """
    correlation = run.correlation
    try:
        with advisory_lock(lock_path()) as acquired:
            if not acquired:
                events.emit(
                    "lock", "finish", outcome="contended", correlation=correlation
                )
                print("rust-cleanup: another invocation already holds the lock")
                return 0
            events.emit("lock", "finish", outcome="acquired", correlation=correlation)
            outcome = cleanup_scan_roots(roots, run)
    except (CleanupError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    if outcome.discovery_failed:
        print(
            "Error: refusing to clean up; the directory scan was incomplete",
            file=sys.stderr,
        )
        return 1
    render.render_outcome(run, outcome, verbose=verbose)
    return UNRESOLVED_PRESSURE_EXIT_STATUS if outcome.unresolved_pressure else 0


def _status_outcome(status: int) -> str:
    """Return the bounded telemetry outcome for one command status.

    Returns
    -------
    str
        ``unresolved`` for the pressure status, ``completed`` for success, and
        ``failed`` for every error status. Lock contention reports its own
        outcome through the ``lock`` span and completes normally.
    """
    if status == UNRESOLVED_PRESSURE_EXIT_STATUS:
        return "unresolved"
    return "completed" if status == 0 else "failed"


def _dispatch(args: argparse.Namespace, events: EventPort, correlation: str) -> int:
    """Resolve the effective roots, load configuration, and run one sweep.

    Explicit paths are validated before the lock is taken or any configuration
    is read, so an unusable argument fails the invocation without contending
    for the lock. Configuration errors keep their own status. Selection then
    applies the documented precedence: command line, then ``[scan] roots``,
    then the built-in defaults.

    Returns
    -------
    int
        The command's status for this invocation.
    """
    try:
        explicit = validate_explicit_roots(tuple(Path(path) for path in args.paths))
        trusted = validate_explicit_roots(
            tuple(Path(path) for path in args.trust_output or ())
        )
    except ScanRootError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    if trusted:
        return _trust_output_or_conflict(args, trusted)
    config = _load_cli_config(args.config, _cli_overrides(args))
    if config is None:
        return 2
    selection = _select_roots(args, explicit, config)
    if isinstance(selection, int):
        return selection
    run = CleanupRun(
        config=config,
        dry_run=args.dry_run,
        events=events,
        correlation=correlation,
    )
    return _run_cleanup(selection.roots, run, events, verbose=args.verbose)


def _trust_output_or_conflict(
    args: argparse.Namespace, trusted: tuple[Path, ...]
) -> int:
    """Record ``trusted`` or report a conflicting sweep argument.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed arguments, whose sweep options may conflict with enrolment.
    trusted : tuple[pathlib.Path, ...]
        Validated paths to record.

    Returns
    -------
    int
        The enrolment status, or ``2`` when a sweep option was also given.
    """
    conflict = _trust_output_conflict(args)
    if conflict is not None:
        print(f"Error: {conflict}", file=sys.stderr)
        return 2
    return trust_output(trusted)


def _trust_output_conflict(args: argparse.Namespace) -> str | None:
    """Return why ``--trust-output`` cannot be combined with sweep arguments.

    ``--trust-output`` records and exits without sweeping, so a positional path
    or a retention override given beside it would be silently ignored. Refusing
    the combination tells the operator instead of discarding their intent.

    Returns
    -------
    str | None
        A message naming the conflicting argument, or ``None`` when the
        invocation is a plain enrolment.
    """
    if args.paths:
        return "--trust-output cannot be combined with positional scan paths"
    if args.dry_run:
        return "--trust-output cannot be combined with --dry-run"
    if any(value is not None for value in _cli_overrides(args).values()):
        return "--trust-output cannot be combined with retention overrides"
    return None


def _select_roots(
    args: argparse.Namespace, explicit: tuple[Path, ...], config: CleanupConfig
) -> RootSelection | int:
    """Select the scan roots or report the status that stops the invocation.

    Selection reads ``[scan].roots`` from the already-loaded configuration. An
    uninspectable root ends the invocation before the lock is taken or anything
    is deleted.

    Returns
    -------
    RootSelection | int
        The selected roots, or the status the command must return.
    """
    try:
        selection = select_scan_roots(
            explicit=explicit,
            configured=config.scan.roots,
            home=default_home,
        )
    except CleanupError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    render.render_skipped_roots(selection, verbose=args.verbose)
    if selection.inspection_failed:
        # A root whose status could not be read leaves the scan incomplete;
        # treating it as merely absent would narrow the sweep without saying so.
        print(
            "Error: refusing to clean up; a scan root could not be inspected",
            file=sys.stderr,
        )
        return 1
    return selection


def main(argv: cabc.Sequence[str] | None = None) -> int:
    """Run the CLI, returning a distinct status for unresolved pressure.

    Parameters
    ----------
    argv : cabc.Sequence[str] | None, default=None
        Command-line arguments to parse. ``None`` reads :data:`sys.argv`.

    Returns
    -------
    int
        The command's success, failure, configuration, or pressure status.
    """
    args = build_parser().parse_args(argv)
    configure_logging()
    # Resolve the endpoint here, before the lock is taken: this is the one
    # place a name lookup is allowed, and it must not delay reclamation.
    events: EventPort = EventEmitter(
        sink=configured_event_sink(resolve=resolve_endpoint)
    )
    correlation = new_correlation()
    span = Span()
    events.emit("invocation", "start", correlation=correlation)
    status = _dispatch(args, events, correlation)
    events.emit(
        "invocation",
        "finish",
        outcome=_status_outcome(status),
        duration_ms=span.close(),
        correlation=correlation,
    )
    return status
