"""Arrangements shared by the launcher and refusal-marker contract suites.

Three suites need the same setup: a real exclusive holder on a managed tree, a
disposable lease that grants while Cargo's output is redirected, and an
incompatible registry. Keeping them here means the "fixture could not lease the
tree" precondition and the redirection race have one definition.
"""

import contextlib
import typing as typ

import pytest
from lease_support import GrantedLease

from rust_cleanup.lease_marker import MARKER_NAME
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_registry import Lease

# Another release's marker content: present, readable, and not this version's.
_INCOMPATIBLE_MARKER = "another version\n"


def hold_exclusive(registry: LeaseRegistry, target: Path) -> Lease:
    """Take one exclusive lease on ``target`` or fail the calling test.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry the exclusive lease is taken from.
    target : pathlib.Path
        Candidate whose managed unit is held.

    Returns
    -------
    Lease
        The held exclusive lease, which the caller must release.
    """
    status, lease = registry.try_exclusive(target)
    if status is not LeaseStatus.ACQUIRED or lease is None:
        pytest.fail("the fixture could not lease the tree", pytrace=False)
    return lease


@contextlib.contextmanager
def exclusive_tree(registry: LeaseRegistry, target: Path) -> cabc.Iterator[Lease]:
    """Hold one exclusive lease on ``target`` for the duration of the block.

    Yields
    ------
    Lease
        The held exclusive lease, released when the block ends.
    """
    lease = hold_exclusive(registry, target)
    try:
        yield lease
    finally:
        lease.release()


def incompatible_registry(tmp_path: Path) -> LeaseRegistry:
    """Create a registry whose version marker another release wrote.

    Returns
    -------
    LeaseRegistry
        The registry at the launcher's default location for this ``tmp_path``.
    """
    directory = tmp_path / "state" / "rust-cleanup" / "leases"
    directory.mkdir(parents=True)
    (directory / MARKER_NAME).write_text(_INCOMPATIBLE_MARKER, encoding="utf-8")
    return LeaseRegistry(directory)


def redirect_output_on_acquisition(
    monkeypatch: pytest.MonkeyPatch, config_dir: Path
) -> None:
    """Make the registry's first shared acquisition redirect Cargo's output.

    A launcher that waits for a cleaner can see Cargo configuration change
    during the wait. This arranges that race deterministically: the first
    ``acquire_shared`` writes a redirecting ``.cargo/config.toml`` and grants a
    disposable lease, so the launcher's own re-check refuses the start.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture used to replace the registry's acquisition.
    config_dir : pathlib.Path
        ``.cargo`` directory the redirecting configuration is written to.
    """

    def acquire(
        self: LeaseRegistry, unit: Path, *, wait: bool = True
    ) -> tuple[LeaseStatus, GrantedLease]:
        """Redirect Cargo once, then grant every lease.

        Returns
        -------
        tuple[LeaseStatus, GrantedLease]
            An acquired disposable lease.
        """
        del self, unit, wait
        config_dir.mkdir(exist_ok=True)
        (config_dir / "config.toml").write_text(
            '[build]\ntarget-dir = "changed"\n', encoding="utf-8"
        )
        return LeaseStatus.ACQUIRED, GrantedLease()

    monkeypatch.setattr(LeaseRegistry, "acquire_shared", acquire)
