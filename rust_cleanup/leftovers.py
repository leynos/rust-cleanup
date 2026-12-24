"""Finish removals that stopped with content still held.

No build can use what a holding directory contains, so neither disk pressure
nor age is consulted: the only question is whether it is safe to delete now.
The target around it may be in use again, so the deletion runs under its
exclusive lease, after the identity and mount checks every removal makes.
Discovery finds the directories on its one walk of the scan roots.
"""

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
from rust_cleanup.holding import HELD, holding_state
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.sweep_discovery import within_roots

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.reclamation import Reclaimer


def finish_leftovers(
    holdings: cabc.Iterable[Path], reclaimer: Reclaimer
) -> LeftoverReport:
    """Delete the holding directories discovery found, where that is safe.

    Parameters
    ----------
    holdings : collections.abc.Iterable[pathlib.Path]
        Holding directories found inside the scan roots.
    reclaimer : Reclaimer
        Supplies the sweep's roots, lease, identity, mount and receipt ports.

    Returns
    -------
    LeftoverReport
        What was deleted, or would be in a dry run, and what failed.
    """
    removed: list[Path] = []
    failures: list[DeletionFailure] = []
    for holding in sorted({path.resolve(strict=False) for path in holdings}):
        if not within_roots(holding, reclaimer.roots):
            continue
        try:
            decision = _finish_one(holding, reclaimer)
        except (OSError, shutil.Error, CleanupError) as error:
            decision = DECISION_LEFTOVER_FAILED
            failures.append(DeletionFailure(holding, str(error)))
        if decision in {DECISION_LEFTOVER_DELETED, DECISION_LEFTOVER_WOULD_DELETE}:
            removed.append(holding)
        if reclaimer.receipts is not None:
            reclaimer.receipts.record(
                sweep_id=reclaimer.sweep_id,
                mode="unknown",
                decision=decision,
                path=holding,
            )
    finished = LeftoverReport(tuple(removed), tuple(failures))
    _emit(finished, reclaimer)
    return finished


def _emit(finished: LeftoverReport, reclaimer: Reclaimer) -> None:
    """Count finished removals as the deletion pass counts its own."""
    if reclaimer.dry_run or not (finished.removed or finished.failures):
        return
    reclaimer.events.emit(
        "deletion",
        "finish",
        outcome="failed" if finished.failures else "completed",
        deleted=len(finished.removed),
        failed=len(finished.failures),
        correlation=reclaimer.correlation,
    )


def _finish_one(holding: Path, reclaimer: Reclaimer) -> str:
    """Check and delete one holding directory under its target's lease.

    Returns
    -------
    str
        The receipt decision.
    """
    if reclaimer.dry_run:
        return DECISION_LEFTOVER_WOULD_DELETE
    target = holding.parent
    identity = reclaimer.path_identity(holding)
    status, lease = reclaimer.lease_guard.try_exclusive(target)
    if status is not LeaseStatus.ACQUIRED or lease is None:
        busy = status is LeaseStatus.BUSY
        return PROTECT_LEASE_HELD if busy else PROTECT_LEASE_UNKNOWN
    try:
        state = holding_state(holding)
        unchanged = identity is not None and state is not None
        if not unchanged or reclaimer.path_identity(holding) != identity:
            return PROTECT_PATH_REPLACED
        mounted = reclaimer.mount_check(target)
        if mounted is not None:
            return mounted
        # Nothing was moved behind an incomplete marker, so debris says
        # nothing about the target around it.
        if state == HELD and target not in reclaimer.roots:
            removal.finish_target(target, holding)
        else:
            removal.discard(holding)
        return DECISION_LEFTOVER_DELETED
    finally:
        lease.release()
