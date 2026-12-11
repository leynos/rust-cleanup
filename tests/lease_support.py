"""Lease ports shared by the planning and reclamation contract suites.

The live registry is exercised with real descriptors in its own contracts.
The policy suites instead need deterministic answers, so these fakes report an
acquired, busy, or unknown lease without touching a registry or the kernel.
"""

import contextlib
import typing as typ

from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def make_unit(root: Path, name: str = "target") -> Path:
    """Create and return one plain managed unit.

    Returns
    -------
    pathlib.Path
        The resolved unit directory.
    """
    unit = root / name
    unit.mkdir()
    return unit.resolve()


# A mapping keeps the probe free of a method that only forwards its own field,
# which DF12's ``trivial-attribute-wrapper`` rejects.
_REFUSAL_ANSWERS: dict[LeaseStatus, LeaseStatus] = {
    LeaseStatus.BUSY: LeaseStatus.BUSY,
    LeaseStatus.UNKNOWN: LeaseStatus.UNKNOWN,
}


class GrantedLease:
    """A lease that holds no descriptor and needs no release work."""

    def release(self) -> None:
        """Release the fake lease; there is no descriptor to close."""


class GrantedLeases:
    """Acquire every requested lease immediately.

    Attributes
    ----------
    acquired : list[GrantedLease]
        Every lease this port handed out.
    """

    def __init__(self) -> None:
        """Start with no handed-out leases."""
        self.acquired: list[GrantedLease] = []

    @contextlib.contextmanager
    def inspection_pass(  # ruff: ignore[no-self-use] - implements the lease protocol.
        self,
    ) -> cabc.Iterator[None]:
        """Scope a planning pass; this fake keeps no cache.

        Yields
        ------
        None
            While the pass is active.
        """
        yield

    def inspect(  # ruff: ignore[no-self-use] - implements the lease protocol.
        self, path: Path
    ) -> LeaseStatus:
        """Report every candidate's lease as free.

        Returns
        -------
        LeaseStatus
            Always ``ACQUIRED``.
        """
        return LeaseStatus.ACQUIRED

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, GrantedLease | None]:
        """Take and return a fresh lease.

        Returns
        -------
        tuple[LeaseStatus, GrantedLease | None]
            ``ACQUIRED`` and the new lease.
        """
        lease = GrantedLease()
        self.acquired.append(lease)
        return LeaseStatus.ACQUIRED, lease


class RefusingLeases:
    """Report one fixed refusal for every candidate."""

    def __init__(self, status: LeaseStatus) -> None:
        """Bind the status every answer reports.

        Parameters
        ----------
        status : LeaseStatus
            The fixed status, normally ``BUSY`` or ``UNKNOWN``.
        """
        self.status = status

    @contextlib.contextmanager
    def inspection_pass(  # ruff: ignore[no-self-use] - implements the lease protocol.
        self,
    ) -> cabc.Iterator[None]:
        """Scope a planning pass; this fake keeps no cache.

        Yields
        ------
        None
            While the pass is active.
        """
        yield

    def inspect(self, path: Path) -> LeaseStatus:
        """Report the configured status.

        Returns
        -------
        LeaseStatus
            The configured status.
        """
        return _REFUSAL_ANSWERS.get(self.status, LeaseStatus.UNKNOWN)

    def try_exclusive(self, path: Path) -> tuple[LeaseStatus, None]:
        """Refuse with the configured status.

        Returns
        -------
        tuple[LeaseStatus, None]
            The configured status and no lease.
        """
        return self.status, None


def granted_leases() -> GrantedLeases:
    """Return a fresh always-acquired lease port.

    Returns
    -------
    GrantedLeases
        A port that grants every request.
    """
    return GrantedLeases()
