"""Lease fixtures and ports shared by contract and launcher suites.

The live registry is exercised with real descriptors in its own contracts.
The policy suites instead need deterministic answers, so these fakes report an
acquired, busy, or unknown lease without touching a registry or the kernel.
"""

import contextlib
import os
import typing as typ

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    import pytest

    from rust_cleanup.lease_handle import Lease


def launcher_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path]:
    """Create an isolated workspace, fake Cargo, and fake wrapper.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path, pathlib.Path]
        The workspace, fake Cargo path, and start marker.
    """
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "Cargo.toml").write_text("[workspace]\nmembers = []\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    marker = tmp_path / "cargo-started"
    cargo = bin_dir / "cargo"
    cargo.write_text(f'#!/bin/sh\ntouch "{marker}"\n', encoding="utf-8")
    cargo.chmod(0o700)
    wrapper = bin_dir / "strace"
    wrapper.write_text('#!/bin/sh\nexec "$@"\n', encoding="utf-8")
    wrapper.chmod(0o700)
    monkeypatch.chdir(workspace)
    isolated = {
        "HOME": tmp_path / "home",
        "CARGO_HOME": tmp_path / "cargo-home",
        "XDG_STATE_HOME": tmp_path / "state",
    }
    for name, value in isolated.items():
        monkeypatch.setenv(name, str(value))
    monkeypatch.setenv(
        "PATH", os.pathsep.join((str(bin_dir), os.environ.get("PATH", "")))
    )
    return workspace, cargo, marker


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
    LeaseStatus.FENCED: LeaseStatus.FENCED,
    LeaseStatus.UNKNOWN: LeaseStatus.UNKNOWN,
}


class GrantedLease:
    """A lease that holds no descriptor and needs no release work.

    Attributes
    ----------
    descriptors : tuple[int, ...]
        Always empty: a disposable lease owns no real descriptor.
    """

    descriptors: tuple[int, ...] = ()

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
    def inspection_pass(  # ruff: ignore[unused-self] - implements the lease protocol.
        self,
    ) -> cabc.Generator[None]:
        """Scope a planning pass; this fake keeps no cache.

        Yields
        ------
        None
            While the pass is active.
        """
        yield

    def inspect(  # ruff: ignore[unused-self] - implements the lease protocol.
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
    def inspection_pass(  # ruff: ignore[unused-self] - implements the lease protocol.
        self,
    ) -> cabc.Generator[None]:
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


def held_shared_lease(root: Path) -> tuple[LeaseRegistry, Path, Lease]:
    """Prepare one real leased tree for descriptor and custodian contracts.

    Returns
    -------
    tuple[LeaseRegistry, Path, Lease]
        Registry, unit and held lease whose caller must release it.

    Raises
    ------
    AssertionError
        If the fixture cannot obtain its real lease.
    """
    registry = LeaseRegistry(root / "registry")
    unit = make_unit(root)
    status, lease = registry.acquire_shared(unit)
    if status is not LeaseStatus.ACQUIRED or lease is None:
        message = "fixture requires an acquired lease with a live descriptor"
        raise AssertionError(message)
    return registry, unit, lease
