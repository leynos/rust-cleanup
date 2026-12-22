"""Arrangements shared by the launcher and refusal-marker contract suites.

Three suites need the same setup: a real exclusive holder on a managed tree, a
disposable lease that grants while Cargo's output is redirected, and an
incompatible registry. Keeping them here means the "fixture could not lease the
tree" precondition and the redirection race have one definition.
"""

import contextlib
import fcntl
import os
import typing as typ
from pathlib import Path

import pytest
from lease_support import GrantedLease
from test_lease_workflow_support import wait_for

from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_marker import MARKER_NAME
from rust_cleanup.lease_registry import LOCK_SUFFIX, LeaseRegistry
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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
def exclusive_tree(registry: LeaseRegistry, target: Path) -> cabc.Generator[Lease]:
    """Hold one exclusive lease on ``target`` for the duration of the block.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry the exclusive lease is taken from.
    target : pathlib.Path
        Candidate whose managed unit is held.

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


def launcher_registry(tmp_path: Path) -> LeaseRegistry:
    """Return the registry a launcher derives from the isolated state home.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Test directory whose ``state`` child is the launcher's state home.

    Returns
    -------
    LeaseRegistry
        The registry at the launcher's default location.
    """
    return LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")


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


def wait_until_blocked(registry: LeaseRegistry, target: Path, pid: int) -> None:
    """Wait until ``pid`` is queued behind the held lease on ``target``.

    The kernel lists a blocked ``flock`` request in ``/proc/locks`` with a
    ``->`` marker, the waiting process's PID, and the lock's full device and
    inode. Matching all three proves the launcher, and no other waiter, has
    already captured its working directory.

    Parameters
    ----------
    registry : LeaseRegistry
        Registry whose lock file the waiter blocks on.
    target : pathlib.Path
        Candidate whose managed unit is held.
    pid : int
        Launcher process expected to be blocked.
    """
    wait_for(
        lambda: _has_blocked_waiter(registry, target, pid),
        "the launcher never blocked on the held lease",
    )


def _has_blocked_waiter(registry: LeaseRegistry, target: Path, pid: int) -> bool:
    """Report whether ``pid`` is blocked on ``target``'s lease lock.

    Returns
    -------
    bool
        Whether ``/proc/locks`` lists a waiting request by ``pid`` for the
        unit's complete device-and-inode identity.
    """
    lock = registry.directory / f"{digest(reclaim_unit(target))}{LOCK_SUFFIX}"
    try:
        status = lock.stat()
        table = Path("/proc/locks").read_text(encoding="ascii", errors="replace")
    except OSError:
        return False
    major, minor = os.major(status.st_dev), os.minor(status.st_dev)
    identity = f"{major:02x}:{minor:02x}:{status.st_ino}"
    return any(_is_waiter(line, pid, identity) for line in table.splitlines())


def _is_waiter(line: str, pid: int, identity: str) -> bool:
    """Report whether one ``/proc/locks`` line is ``pid`` waiting for ``identity``.

    Returns
    -------
    bool
        Whether the line holds the ``->`` marker, ``pid``, and the identity.
    """
    fields = line.split()
    if "->" not in fields:
        return False
    return str(pid) in fields and identity in fields


def exclusive_is_refused(lock: Path) -> bool:
    """Try the cleaner's lock from an independent descriptor, then drop it.

    Parameters
    ----------
    lock : pathlib.Path
        Lock file, created if nothing has yet.

    Returns
    -------
    bool
        Whether another holder stands in the way.
    """
    descriptor = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    else:
        return False
    finally:
        os.close(descriptor)
