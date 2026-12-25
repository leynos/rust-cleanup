"""Finish removals that stopped with content still held.

No build can use what a holding directory contains, so neither disk pressure
nor age is consulted: the only question is whether it is safe to delete now.
The target around it may be in use again, so the deletion runs under its
exclusive lease, after the identity and mount checks every removal makes.
Discovery finds the directories on its one walk of the scan roots.
"""

import dataclasses
import shutil
import typing as typ

from rust_cleanup import removal
from rust_cleanup.diagnostics import (
    DECISION_LEFTOVER_DELETED,
    DECISION_LEFTOVER_FAILED,
    DECISION_LEFTOVER_WOULD_DELETE,
    PROTECT_LEASE_HELD,
    PROTECT_LEASE_UNKNOWN,
    PROTECT_PATH_REPLACED,
    DeletionFailure,
    LeftoverReport,
)
from rust_cleanup.errors import CleanupError
from rust_cleanup.holding import is_holding
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.sweep_discovery import within_roots

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup import filesystem, receipts, reclaim, reclamation, run


@dataclasses.dataclass(frozen=True, slots=True)
class LeftoverRequest:
    """What finishing stopped removals needs, and nothing more.

    Attributes
    ----------
    holdings : tuple[pathlib.Path, ...]
        Holding directories found inside the scan roots.
    roots : tuple[pathlib.Path, ...]
        Canonical effective scan roots.
    dry_run : bool
        Whether deletion is only reported.
    lease_guard : LeaseGuard
        Takes the target's exclusive lease without waiting.
    path_identity : FileIdentityGetter
        Re-reads a holding directory's device and inode under the lease.
    mount_check : MountCheck
        Answers whether anything is mounted at or below a target.
    receipts : ReceiptPort | None
        Records each decision.
    sweep_id : str
        Token tying the receipts to their sweep.
    delete : LeftoverDeleter
        Deletes a holding directory that passed every check.
    """

    holdings: tuple[Path, ...]
    roots: tuple[Path, ...]
    dry_run: bool
    lease_guard: reclaim.LeaseGuard
    path_identity: reclaim.FileIdentityGetter
    mount_check: reclaim.MountCheck
    receipts: receipts.ReceiptPort | None
    sweep_id: str
    delete: filesystem.LeftoverDeleter


def leftover_deleter(options: run.CleanupRun) -> filesystem.LeftoverDeleter | None:
    """Choose the port that finishes stopped removals for ``run``.

    Parameters
    ----------
    options : CleanupRun
        The sweep's injected ports.

    Returns
    -------
    LeftoverDeleter | None
        The injected port, else the default, else ``None``: a caller who
        replaced ``delete_directory`` alone gets no other deletion.

    Examples
    --------
    >>> from rust_cleanup.run import CleanupRun
    >>> leftover_deleter(CleanupRun(delete_directory=lambda _: True)) is None
    True
    """
    if options.delete_leftover is not None:
        return options.delete_leftover
    return removal.delete_leftover if options.delete_directory is None else None


def may_take_emptied_target(target: Path, roots: tuple[Path, ...]) -> bool:
    """Return whether an emptied target goes with its leftover.

    A scan root is never removed, even when it is itself a build output.

    Parameters
    ----------
    target : pathlib.Path
        Canonical parent of a holding directory.
    roots : tuple[pathlib.Path, ...]
        Canonical effective scan roots.

    Returns
    -------
    bool
        Whether it lies below them rather than being one.

    Examples
    --------
    >>> from pathlib import Path
    >>> may_take_emptied_target(Path("/work"), (Path("/work"),))
    False
    """
    return target not in roots


def sweep_leftovers(
    reclaimer: reclamation.Reclaimer,
    holdings: tuple[Path, ...],
    delete: filesystem.LeftoverDeleter | None,
) -> LeftoverReport:
    """Finish the leftovers a sweep found, and count them in its telemetry.

    Parameters
    ----------
    reclaimer : Reclaimer
        Supplies the sweep's ports.
    holdings : tuple[pathlib.Path, ...]
        Holding directories discovery found.
    delete : LeftoverDeleter | None
        Deletes them, or ``None`` to leave them alone.

    Returns
    -------
    LeftoverReport
        As :func:`finish_leftovers`, or empty when they are left alone.
    """
    if delete is None:
        return LeftoverReport((), ())
    finished = finish_leftovers(
        LeftoverRequest(
            holdings=holdings,
            roots=reclaimer.roots,
            dry_run=reclaimer.dry_run,
            lease_guard=reclaimer.lease_guard,
            path_identity=reclaimer.path_identity,
            mount_check=reclaimer.mount_check,
            receipts=reclaimer.receipts,
            sweep_id=reclaimer.sweep_id,
            delete=delete,
        )
    )
    counted = finished.removed or finished.failures
    if counted and not reclaimer.dry_run:
        reclaimer.events.emit(
            "deletion",
            "finish",
            outcome="failed" if finished.failures else "completed",
            deleted=len(finished.removed),
            failed=len(finished.failures),
            correlation=reclaimer.correlation,
        )
    return finished


def finish_leftovers(request: LeftoverRequest) -> LeftoverReport:
    """Delete the holding directories discovery found, where that is safe.

    Parameters
    ----------
    request : LeftoverRequest
        The directories and the ports to check them with.

    Returns
    -------
    LeftoverReport
        What was deleted, or would be in a dry run, and what failed.
    """
    removed: list[Path] = []
    failures: list[DeletionFailure] = []
    for holding in sorted({path.resolve(strict=False) for path in request.holdings}):
        if not within_roots(holding, request.roots):
            continue
        try:
            decision = _finish_one(holding, request)
        except (OSError, shutil.Error, CleanupError) as error:
            decision = DECISION_LEFTOVER_FAILED
            failures.append(DeletionFailure(holding, str(error)))
        if decision in {DECISION_LEFTOVER_DELETED, DECISION_LEFTOVER_WOULD_DELETE}:
            removed.append(holding)
        if request.receipts is not None:
            request.receipts.record(
                sweep_id=request.sweep_id,
                mode="unknown",
                decision=decision,
                path=holding,
            )
    return LeftoverReport(tuple(removed), tuple(failures))


def _finish_one(holding: Path, request: LeftoverRequest) -> str:
    """Check and delete one holding directory under its target's lease.

    Returns
    -------
    str
        The receipt decision.
    """
    if request.dry_run:
        return DECISION_LEFTOVER_WOULD_DELETE
    target = holding.parent
    identity = request.path_identity(holding)
    status, lease = request.lease_guard.try_exclusive(target)
    if status is not LeaseStatus.ACQUIRED or lease is None:
        busy = status is LeaseStatus.BUSY
        return PROTECT_LEASE_HELD if busy else PROTECT_LEASE_UNKNOWN
    try:
        unchanged = identity is not None and is_holding(holding)
        if not unchanged or request.path_identity(holding) != identity:
            return PROTECT_PATH_REPLACED
        mounted = request.mount_check(target)
        if mounted is not None:
            return mounted
        take_target = may_take_emptied_target(target, request.roots)
        request.delete(holding, take_target=take_target)
        return DECISION_LEFTOVER_DELETED
    finally:
        lease.release()
