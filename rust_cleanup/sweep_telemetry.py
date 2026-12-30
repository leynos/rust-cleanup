"""Recorded steps of one cleanup sweep.

Each step of a sweep that an operator can observe - loading and saving
persisted modes, scanning the roots, and abandoning an incomplete scan - emits
one start and one finish event and nothing else. Keeping those recordings
together, over one :class:`SweepTrace`, leaves :mod:`rust_cleanup.sweep` to
sequence discovery, planning, and reclamation without also carrying the shape
of every telemetry span.

Nothing here deletes, plans, or decides: an abandoned sweep is a value this
module returns, and the caller stops.
"""

import dataclasses
import logging
import typing as typ

from rust_cleanup import discovery, sweep_discovery
from rust_cleanup.diagnostics import (
    PROTECT_MOUNT_POINT,
    PROTECT_MOUNT_UNKNOWN,
    CleanupOutcome,
)
from rust_cleanup.receipts import (
    DECISION_DELETION_FAILED,
    DECISION_TARGET_UNRESOLVED,
    DECISION_WOULD_DELETE,
    LocalReceipts,
)
from rust_cleanup.timing import Monotonic, Span

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.diagnostics import FilesystemDiagnostics
    from rust_cleanup.observability import EventPort
    from rust_cleanup.receipts import ReceiptPort
    from rust_cleanup.reclaim import MountCheck
    from rust_cleanup.state import StateStore
    from rust_cleanup.sweep_discovery import UnresolvedTarget

_LOGGER = logging.getLogger(__name__)
_MOUNT_REASONS = frozenset({PROTECT_MOUNT_POINT, PROTECT_MOUNT_UNKNOWN})


def log_warning(message: str) -> None:
    """Log one bounded warning, for example a failed usage reread."""
    _LOGGER.warning("%s", message)


@dataclasses.dataclass(frozen=True, slots=True)
class SweepTrace:
    """Telemetry ports and fixed fields shared by every recorded step.

    Attributes
    ----------
    events : EventPort
        Sink every step records its start and finish through.
    correlation : str
        Per-run token attached to each recorded event.
    monotonic : Monotonic
        Clock the recorded durations are measured with.
    dry_run : bool
        Whether the sweep plans rather than deletes, as reported to telemetry.
    """

    events: EventPort
    correlation: str
    monotonic: Monotonic
    dry_run: bool

    def span(self) -> Span:
        """Open a duration measurement over this trace's clock.

        Returns
        -------
        Span
            An open span closed by the step that opened it.
        """
        return Span(self.monotonic)

    def finish(self, outcome: CleanupOutcome, span: Span, unidentified: int) -> None:
        """Close a completed sweep, including one with unresolved pressure."""
        self.events.emit(
            "sweep",
            "finish",
            outcome="unresolved" if outcome.unresolved_pressure else "completed",
            dry_run=self.dry_run,
            duration_ms=span.close(),
            scanned=outcome.scanned,
            deleted=outcome.deleted,
            filesystems=len(outcome.filesystems),
            unidentified=unidentified,
            omitted=outcome.omitted,
            roots=len(outcome.roots),
            correlation=self.correlation,
        )


def load_state(store: StateStore, trace: SweepTrace) -> None:
    """Load persisted modes, recording their outcome.

    Parameters
    ----------
    store : StateStore
        Persisted-mode store whose load is recorded.
    trace : SweepTrace
        Telemetry ports the load is recorded through.
    """
    span = trace.span()
    trace.events.emit("state_load", "start", correlation=trace.correlation)
    warnings: list[str] = []
    result = store.load(warnings.append)
    for message in warnings:
        _LOGGER.warning("%s", message)
    trace.events.emit(
        "state_load",
        "finish",
        outcome=result.value,
        duration_ms=span.close(),
        correlation=trace.correlation,
    )


def save_state(store: StateStore, trace: SweepTrace) -> None:
    """Persist selected modes, recording the bounded outcome.

    Parameters
    ----------
    store : StateStore
        Persisted-mode store whose save is recorded.
    trace : SweepTrace
        Telemetry ports the save is recorded through.

    Raises
    ------
    OSError
        If the persisted modes cannot be written.
    """
    span = trace.span()
    trace.events.emit("state_save", "start", correlation=trace.correlation)
    outcome = "saved"
    try:
        store.save()
    except OSError:
        outcome = "failed"
        raise
    finally:
        trace.events.emit(
            "state_save",
            "finish",
            outcome=outcome,
            duration_ms=span.close(),
            correlation=trace.correlation,
        )


def record_receipts(
    receipts: ReceiptPort | None,
    diagnostics: FilesystemDiagnostics,
    *,
    sweep_id: str,
    dry_run: bool,
) -> None:
    """Record one bounded local receipt for every candidate decision.

    The exported telemetry records counters; this is the local counterpart
    that lets an operator resolve which candidate was preserved or deleted.
    Protected candidates are recorded first, then the planned or completed
    deletions, so the receipt reads in decision order without carrying any
    command line, environment value, or raw error text.

    Parameters
    ----------
    receipts : ReceiptPort | None
        Receipt sink, or ``None`` when the run cannot anchor a receipt
        directory.
    diagnostics : FilesystemDiagnostics
        Completed per-filesystem record whose decisions are recorded.
    sweep_id : str
        Bounded per-invocation token tying the entries to one sweep.
    dry_run : bool
        Whether the run only planned its deletions.
    """
    if receipts is None:
        return
    mode = diagnostics.selected_mode.value
    for detail in diagnostics.protected_details:
        receipts.record(
            sweep_id=sweep_id, mode=mode, decision=detail.reason, path=detail.path
        )
    if dry_run:
        # A dry run has no reclamation pass, so no candidate is left
        # unprocessed; the ordered plan is the complete decision set.
        for path in diagnostics.planned_deletions:
            receipts.record(
                sweep_id=sweep_id,
                mode=mode,
                decision=DECISION_WOULD_DELETE,
                path=path,
            )
        return
    for failure in diagnostics.deletion_failures:
        receipts.record(
            sweep_id=sweep_id,
            mode=mode,
            decision=DECISION_DELETION_FAILED,
            path=failure.path,
        )
    for target in diagnostics.unprocessed:
        receipts.record(
            sweep_id=sweep_id,
            mode=mode,
            decision=target.decision,
            path=target.path,
        )


def close_receipts(receipts: ReceiptPort | None, *, owned: bool) -> None:
    """Close the receipt sink only when the sweep created it.

    Only :class:`~rust_cleanup.receipts.LocalReceipts` owns a descriptor, and
    the receipt port has no ``close`` contract. A sink the caller injected
    remains with its owner even when it is concrete.

    Parameters
    ----------
    receipts : ReceiptPort | None
        Receipt sink, or ``None`` when the run cannot anchor one.
    owned : bool
        Whether this sweep created ``receipts`` and must close it.
    """
    if owned and isinstance(receipts, LocalReceipts):
        receipts.close()


def record_unresolved_receipts(
    receipts: ReceiptPort | None,
    unresolved: cabc.Iterable[UnresolvedTarget],
    *,
    sweep_id: str,
) -> None:
    """Record one bounded receipt for each target that was never identified.

    These targets never reach a filesystem plan, so their mode is recorded as
    ``unknown`` rather than borrowing a policy that was never selected.

    Parameters
    ----------
    receipts : ReceiptPort | None
        Receipt sink, or ``None`` when the run cannot anchor one.
    unresolved : collections.abc.Iterable[UnresolvedTarget]
        Discovered targets preserved before planning.
    sweep_id : str
        Bounded per-invocation token tying the entries to one sweep.
    """
    if receipts is None:
        return
    for target in unresolved:
        receipts.record(
            sweep_id=sweep_id,
            mode="unknown",
            decision=DECISION_TARGET_UNRESOLVED,
            path=target.path,
        )


def record_mount_receipts(
    receipts: ReceiptPort | None,
    omissions: cabc.Iterable[discovery.Omission],
    *,
    sweep_id: str,
) -> None:
    """Record one receipt for each target discovery kept because of a mount.

    Discovery had already accepted these as Cargo output, so they are protected
    targets; what it declined for any other reason was never accepted. They
    reach no filesystem plan, so their mode is ``unknown``.

    Parameters
    ----------
    receipts : ReceiptPort | None
        Receipt sink, or ``None`` when the run cannot anchor one.
    omissions : collections.abc.Iterable[discovery.Omission]
        Everything discovery declined.
    sweep_id : str
        Bounded per-invocation token tying the entries to one sweep.
    """
    if receipts is None:
        return
    for omission in omissions:
        if omission.reason in _MOUNT_REASONS:
            receipts.record(
                sweep_id=sweep_id,
                mode="unknown",
                decision=omission.reason,
                path=omission.path,
            )


def scan_every_root(
    roots: cabc.Sequence[Path],
    trace: SweepTrace,
    fallback_check: discovery.FallbackChecker | None = None,
    *,
    mount_check: MountCheck,
) -> discovery.DiscoveryScan:
    """Scan every effective root, recording how complete the result is.

    Parameters
    ----------
    roots : collections.abc.Sequence[pathlib.Path]
        Effective scan roots to walk.
    trace : SweepTrace
        Telemetry ports the scan is recorded through.
    fallback_check : discovery.FallbackChecker | None, default=None
        Independent-evidence fallback for base-declined candidates, or ``None``
        to apply the base rule alone.
    mount_check : MountCheck
        Answers whether anything is mounted at or below an accepted directory.

    Returns
    -------
    discovery.DiscoveryScan
        The discovered targets and how many inspections failed.
    """
    span = trace.span()
    combined = sweep_discovery.scan_roots(
        roots, fallback_check, mount_check=mount_check
    )
    trace.events.emit(
        "discovery",
        "finish",
        outcome="complete" if combined.complete else "incomplete",
        scanned=len(combined.targets),
        failed=combined.failures,
        failed_roots=combined.failed_roots,
        scanned_roots=combined.scanned_roots,
        omitted=len(combined.omissions),
        roots=len(roots),
        duration_ms=span.close(),
        correlation=trace.correlation,
    )
    return combined


def abandon_sweep(
    roots: cabc.Sequence[Path],
    scan: discovery.DiscoveryScan,
    trace: SweepTrace,
    span: Span,
) -> CleanupOutcome:
    """Return an unresolved outcome for a scan that could not be completed.

    Parameters
    ----------
    roots : collections.abc.Sequence[pathlib.Path]
        Effective roots the abandoned sweep was asked to walk.
    scan : discovery.DiscoveryScan
        Incomplete scan whose discovered targets are reported.
    trace : SweepTrace
        Telemetry ports the abandonment is recorded through.
    span : Span
        Open sweep span this outcome closes with its duration.

    Returns
    -------
    CleanupOutcome
        An unresolved outcome that reports the incomplete discovery.
    """
    outcome = CleanupOutcome(
        scanned=len(scan.targets),
        deleted=0,
        unresolved_pressure=True,
        filesystems=(),
        discovery_failed=True,
        failed_roots=scan.failed_roots,
        scanned_roots=scan.scanned_roots,
        roots=tuple(roots),
        omissions=scan.omissions,
    )
    trace.events.emit(
        "sweep",
        "finish",
        outcome="failed",
        dry_run=trace.dry_run,
        duration_ms=span.close(),
        scanned=outcome.scanned,
        deleted=0,
        filesystems=0,
        omitted=outcome.omitted,
        roots=len(roots),
        correlation=trace.correlation,
    )
    return outcome
