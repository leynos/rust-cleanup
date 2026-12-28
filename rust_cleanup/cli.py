"""Command-line entry point for rust-cleanup.

Configuration loading, locking, and exit statuses live here, and the grammar
lives in :mod:`rust_cleanup.cli_arguments`, so the sweep engine stays
importable without a command-line context. Rendering lives
here too: the sweep returns what it observed, and this module is the only place
that writes a human-readable line, so the library never prints.

This is also the composition root for telemetry. The run is wired with the
logging-backed emitter and one correlation token here, and both are passed into
the sweep, so the lock and invocation spans share the sweep's identifier. When
the deployment configures a StatsD endpoint, the emitter also publishes each
record there; see [ADR 003](../docs/adr-003-statsd-metrics-export.md).
"""

import dataclasses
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

    from rust_cleanup.cli_arguments import CliArguments
    from rust_cleanup.filesystem import UsageGetter
    from rust_cleanup.reclaim import ActiveBuildDetector

UNRESOLVED_PRESSURE_EXIT_STATUS = 3


@dataclasses.dataclass(frozen=True, slots=True)
class _HostPorts:
    """The host observations a caller of :func:`main` may supply."""

    usage_getter: UsageGetter | None
    active_build_detector: ActiveBuildDetector | None


def _report_error(error: object) -> None:
    """Write one error, which may name a path, on standard error."""
    print(f"Error: {render.shown(error, sys.stderr)}", file=sys.stderr)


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
        _report_error(f"invalid rust-cleanup configuration: {error}")
        return None
    except CleanupError as error:
        _report_error(error)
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
    run = dataclasses.replace(run, events=events)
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
        _report_error(error)
        return 1
    print(
        f"Scan roots scanned={len(outcome.roots) - outcome.failed_roots} "
        f"failed={outcome.failed_roots}",
        file=sys.stderr,
    )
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


def _dispatch(
    args: CliArguments, events: EventPort, correlation: str, host: _HostPorts
) -> int:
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
        return _dispatch_selection(args, events, correlation, host)
    except ScanRootError as error:
        _report_error(error)
        _report_refused_roots(len(args.paths), error, events, correlation)
        return 1


def _dispatch_selection(
    args: CliArguments, events: EventPort, correlation: str, host: _HostPorts
) -> int:
    """Validate paths before configuration and run the selected command.

    Returns
    -------
    int
        Command status. For example, an invalid configuration returns 2.
    """
    explicit = validate_explicit_roots(tuple(Path(path) for path in args.paths))
    try:
        trusted = validate_explicit_roots(
            tuple(Path(path) for path in args.trust_output)
        )
    except ScanRootError as error:
        _report_error(error)
        return 1
    if trusted:
        return _trust_output_or_conflict(args, trusted)
    from rust_cleanup.cli_arguments import loader_values

    config = _load_cli_config(args.config, loader_values(args.overrides))
    if config is None:
        return 2
    selection = _select_roots(explicit, config)
    if isinstance(selection, int):
        return selection
    origin = "config" if config.scan.roots is not None else "builtin"
    _report_selection(selection, "cli" if explicit else origin, events, correlation)
    render.render_skipped_roots(selection, verbose=args.verbose)
    if selection.inspection_failed:
        _report_error("refusing to clean up; a scan root could not be inspected")
        return 1
    run = CleanupRun(
        config=config,
        dry_run=args.dry_run,
        correlation=correlation,
        usage_getter=host.usage_getter,
        active_build_detector=host.active_build_detector,
    )
    return _run_cleanup(selection.roots, run, events, verbose=args.verbose)


def _trust_output_or_conflict(args: CliArguments, trusted: tuple[Path, ...]) -> int:
    """Record ``trusted`` or report a conflicting sweep argument.

    Parameters
    ----------
    args : CliArguments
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


def _trust_output_conflict(args: CliArguments) -> str | None:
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
    if any(value is not None for value in dataclasses.asdict(args.overrides).values()):
        return "--trust-output cannot be combined with retention overrides"
    return None


def _report_refused_roots(
    requested: int, error: ScanRootError, events: EventPort, correlation: str
) -> None:
    """Report the first bad argument without inspecting any later arguments.

    For example, one missing path among three withholds the other two.
    """
    absent = int(error.is_missing)
    invalid = 1 - absent
    events.emit(
        "root_selection",
        "finish",
        correlation=correlation,
        origin="cli",
        outcome="failed",
        requested_roots=requested,
        roots=0,
        absent_roots=absent,
        invalid_roots=invalid,
        withheld_roots=requested - 1,
    )
    print(
        f"Scan roots origin=cli requested={requested} effective=0 "
        f"absent={absent} invalid={invalid} withheld={requested - 1}",
        file=sys.stderr,
    )


def _report_selection(
    selection: RootSelection, origin: str, events: EventPort, correlation: str
) -> None:
    """Report the selection before locking, even when inspection refused it.

    For example, three aliases of one root count as two redundant entries.
    """
    effective = len(selection.roots)
    skipped = len(selection.skipped)
    absent = sum(item.reason == "missing" for item in selection.skipped)
    redundant = sum(
        item.reason in {"duplicate", "nested"} for item in selection.skipped
    )
    invalid = skipped - absent - redundant
    events.emit(
        "root_selection",
        "finish",
        correlation=correlation,
        origin=origin,
        outcome="failed" if selection.inspection_failed else "complete",
        requested_roots=effective + skipped,
        roots=effective,
        absent_roots=absent,
        invalid_roots=invalid,
        deduplicated_roots=redundant,
    )
    print(
        f"Scan roots origin={origin} requested={effective + skipped} "
        f"effective={effective} "
        f"absent={absent} invalid={invalid} deduplicated={redundant}",
        file=sys.stderr,
    )


def _select_roots(
    explicit: tuple[Path, ...],
    config: CleanupConfig,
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
        _report_error(error)
        return 2
    except (OSError, RuntimeError) as error:
        _report_error(error)
        return 1
    return selection


def main(
    argv: cabc.Sequence[str] | None = None,
    *,
    usage_getter: UsageGetter | None = None,
    active_build_detector: ActiveBuildDetector | None = None,
) -> int:
    """Run the CLI, returning a distinct status for unresolved pressure.

    Parameters
    ----------
    argv : cabc.Sequence[str] | None, default=None
        Command-line arguments to parse. ``None`` reads :data:`sys.argv`.
    usage_getter : UsageGetter | None
        Optional usage port. For example, a test can supply a half-full disk.
    active_build_detector : ActiveBuildDetector | None
        Optional process observations. The installed command inspects the host.

    Returns
    -------
    int
        The command's success, failure, configuration, or pressure status.
    """
    # Cyclopts is imported only when a command runs, so the package import used
    # by the lease launcher and by library callers does not load it.
    from rust_cleanup.cli_arguments import parse_arguments

    args = parse_arguments(argv)
    configure_logging()
    # Resolve the endpoint here, before the lock is taken: this is the one
    # place a name lookup is allowed, and it must not delay reclamation.
    events: EventPort = EventEmitter(
        sink=configured_event_sink(resolve=resolve_endpoint)
    )
    correlation = new_correlation()
    span = Span()
    events.emit("invocation", "start", correlation=correlation)
    host = _HostPorts(usage_getter, active_build_detector)
    status = _dispatch(args, events, correlation, host)
    events.emit(
        "invocation",
        "finish",
        outcome=_status_outcome(status),
        duration_ms=span.close(),
        correlation=correlation,
    )
    return status
