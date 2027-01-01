"""Acquire and unwind shared leases for the workload launcher.

LeaseRegistry supplies the locks. Refused and rejected leases unwind partial
acquisition in reverse order before synchronous diagnostics. The caller decides
which leases it cannot accept, such as one that aliases a descriptor it must
still write to.
"""

import dataclasses as dc
import typing as typ

from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_registry import Lease, LeaseRegistry


@dc.dataclass(frozen=True, slots=True)
class Acquisition:
    """The registry's status and the leases a successful batch retains."""

    status: LeaseStatus
    leases: list[Lease]


@dc.dataclass(frozen=True, slots=True)
class RejectedLease:
    """The caller rejected a granted lease, so the batch holds none."""


def acquire_all(
    registry: LeaseRegistry,
    units: cabc.Sequence[Path],
    *,
    wait: bool,
    rejects: cabc.Callable[[Lease], bool] | None = None,
) -> Acquisition | RejectedLease:
    """Acquire every unit's shared lease in order, releasing partial success.

    A partial acquisition is released before its outcome is returned, so its
    descriptor identities are gone by then. ``rejects`` is therefore asked about
    each newly acquired lease while it and every earlier one are still open.
    Shared acquisition does not check persistent custody fences. FENCED is
    reported only by exclusive acquisition, which protects cleanup while a
    prior writer may still be alive.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry the leases are taken from.
    units : collections.abc.Sequence[pathlib.Path]
        Managed units in acquisition order.
    wait : bool
        Whether to wait for an exclusive holder instead of refusing.
    rejects : collections.abc.Callable[[Lease], bool] | None, default=None
        Whether the caller cannot accept a newly acquired lease.

    Returns
    -------
    Acquisition | RejectedLease
        The registry status and held leases, where a refusal holds none, or the
        caller's rejection.
    """
    held: list[Lease] = []
    try:
        for unit in units:
            status, lease = registry.acquire_shared(unit, wait=wait)
            if status is not LeaseStatus.ACQUIRED or lease is None:
                release_all(held)
                return Acquisition(status, [])
            # Held before it is screened, so that a raising screen releases it.
            held.append(lease)
            if rejects is not None and rejects(lease):
                release_all(held)
                return RejectedLease()
    except BaseException:
        release_all(held)
        raise
    return Acquisition(LeaseStatus.ACQUIRED, held)


def release_all(held: cabc.Sequence[Lease]) -> None:
    """Release every lease in reverse acquisition order."""
    for lease in reversed(held):
        lease.release()
