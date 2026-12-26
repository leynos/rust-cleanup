"""Acquire and unwind an ordered set of build-side shared leases."""

import typing as typ

from rust_cleanup.lease_refusal import names_a_lease
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_registry import Lease, LeaseRegistry


def acquire_all(
    registry: LeaseRegistry,
    units: cabc.Sequence[Path],
    *,
    wait: bool,
    marker: int | None = None,
) -> tuple[LeaseStatus, list[Lease], bool]:
    """Acquire every unit's shared lease in order, releasing partial success.

    A partial acquisition is released before its outcome is reported, so its
    descriptor identities are gone by then. The marker is therefore checked
    against each newly acquired lease while it is still open, and a collision
    releases everything and reports ``ACQUIRED`` with no lease, so the caller
    refuses without writing into a lock file.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry the leases are taken from.
    units : collections.abc.Sequence[pathlib.Path]
        Managed units in acquisition order.
    wait : bool
        Whether to wait for an exclusive holder instead of refusing.
    marker : int | None, default=None
        Refusal-marker descriptor to check against each acquired lease.

    Returns
    -------
    tuple[LeaseStatus, list[Lease], bool]
        The outcome, the held leases, and whether the marker named a lease. A
        failed or colliding outcome holds none.
    """
    held: list[Lease] = []
    try:
        for unit in units:
            status, lease = registry.acquire_shared(unit, wait=wait)
            if status is not LeaseStatus.ACQUIRED or lease is None:
                release_all(held)
                return status, [], False
            if names_a_lease(marker, lease.descriptors):
                lease.release()
                release_all(held)
                return LeaseStatus.ACQUIRED, [], True
            held.append(lease)
    except BaseException:
        release_all(held)
        raise
    return LeaseStatus.ACQUIRED, held, False


def release_all(held: cabc.Sequence[Lease]) -> None:
    """Release every lease in reverse acquisition order."""
    for lease in reversed(held):
        lease.release()
