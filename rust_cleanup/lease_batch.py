"""Acquire and unwind shared leases for the workload launcher.

LeaseRegistry supplies the locks. Refusals and marker collisions unwind
partial acquisition in reverse order before synchronous diagnostics. One stored
outcome feeds launcher policy and derived compatibility views.
"""

import dataclasses as dc
import enum
import typing as typ

from rust_cleanup.lease_refusal import names_a_lease
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_registry import Lease, LeaseRegistry


class AcquisitionFailure(enum.Enum):
    """Legacy refusal status retained by the derived compatibility views."""

    MARKER_COLLISION = enum.auto()


class AcquisitionOutcome(enum.Enum):
    """One stored outcome for batch success and every refusal category."""

    ACQUIRED = LeaseStatus.ACQUIRED
    BUSY = LeaseStatus.BUSY
    FENCED = LeaseStatus.FENCED
    UNKNOWN = LeaseStatus.UNKNOWN
    MARKER_COLLISION = AcquisitionFailure.MARKER_COLLISION


@dc.dataclass(frozen=True, slots=True)
class Acquisition:
    """One batch outcome with derived legacy status and unpacking views."""

    outcome: AcquisitionOutcome
    leases: list[Lease]

    @property
    def status(self) -> LeaseStatus | AcquisitionFailure:
        """The existing status view derived from the sole stored outcome.

        Returns
        -------
        LeaseStatus | AcquisitionFailure
            The legacy status corresponding to the sole stored outcome.

        Examples
        --------
        >>> Acquisition(AcquisitionOutcome.BUSY, []).status is LeaseStatus.BUSY
        True
        """
        return self.outcome.value

    def __iter__(
        self,
    ) -> cabc.Iterator[LeaseStatus | AcquisitionFailure | list[Lease] | bool]:
        """Retain the existing three-value unpacking view.

        Yields
        ------
        LeaseStatus | AcquisitionFailure | list[Lease] | bool
            Legacy status, held leases, then the derived collision indicator.

        Examples
        --------
        >>> _, held, collided = Acquisition(AcquisitionOutcome.MARKER_COLLISION, [])
        >>> held, collided
        ([], True)
        """
        yield self.status
        yield self.leases
        yield self.outcome is AcquisitionOutcome.MARKER_COLLISION


def acquire_all(
    registry: LeaseRegistry,
    units: cabc.Sequence[Path],
    *,
    wait: bool,
    marker: int | None = None,
) -> Acquisition:
    """Acquire every unit's shared lease in order, releasing partial success.

    A partial acquisition is released before its outcome is reported, so its
    descriptor identities are gone by then. The marker is therefore checked
    against each newly acquired lease while it is still open, and a collision
    releases everything and reports ``MARKER_COLLISION`` with no lease, so the caller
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
    Acquisition
        The primary outcome and held leases. Failed outcomes hold none.
        Three-value unpacking derives the existing status and collision views.
    """
    held: list[Lease] = []
    try:
        for unit in units:
            status, lease = registry.acquire_shared(unit, wait=wait)
            if status is not LeaseStatus.ACQUIRED or lease is None:
                release_all(held)
                return Acquisition(AcquisitionOutcome(status), [])
            if names_a_lease(marker, lease.descriptors):
                lease.release()
                release_all(held)
                return Acquisition(AcquisitionOutcome.MARKER_COLLISION, [])
            held.append(lease)
    except BaseException:
        release_all(held)
        raise
    return Acquisition(AcquisitionOutcome.ACQUIRED, held)


def release_all(held: cabc.Sequence[Lease]) -> None:
    """Release every lease in reverse acquisition order."""
    for lease in reversed(held):
        lease.release()
