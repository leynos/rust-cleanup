"""Contracts for the process-lifetime lease registry.

The interface under test is the kernel's advisory lock, so these contracts
use real descriptors and real child processes rather than mocked ``flock``
calls. A mock would prove only that this module calls itself; a second open
file description and a child that outlives its parent prove the property the
cleaner relies on.
"""

import errno
import fcntl
import hashlib
import os
import stat
import subprocess  # ruff: ignore[suspicious-subprocess-import] - real child processes prove lock lifetime.
import sys
import typing as typ

import pytest
from fault_support import fail_with_os_error
from lease_support import make_unit
from test_lease_workflow_support import ChildBarrier, run_blocked_child

from rust_cleanup.lease_registry import (
    MARKER_CONTENT,
    MARKER_NAME,
    Lease,
    LeaseRegistry,
    default_registry_path,
)
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

_INHERITABLE = True


def _usable_registry(tmp_path: Path) -> LeaseRegistry:
    """Return a private, versioned registry for corrupt-entry cases.

    Returns
    -------
    LeaseRegistry
        A registry whose directory is mode 0700 and carries the marker.
    """
    registry = LeaseRegistry(tmp_path / "leases")
    registry.directory.mkdir(mode=0o700)
    registry.directory.chmod(0o700)
    (registry.directory / MARKER_NAME).write_text(MARKER_CONTENT, encoding="utf-8")
    return registry


def _lock_path(registry: LeaseRegistry, unit: Path) -> Path:
    """Return the lock file path the registry uses for ``unit``.

    Returns
    -------
    pathlib.Path
        The persistent lock file path.
    """
    digest = hashlib.sha256(os.fsencode(str(unit.resolve()))).hexdigest()
    return registry.directory / f"{digest}.lock"


def _lease(
    registry: LeaseRegistry,
    unit: Path,
    *,
    exclusive: bool = False,
    wait: bool = True,
) -> Lease:
    """Acquire one lease and return it, failing if it was refused.

    Returns
    -------
    Lease
        The held lease.
    """
    if exclusive:
        status, lease = registry.try_exclusive(unit)
    else:
        status, lease = registry.acquire_shared(unit, wait=wait)
    assert status is LeaseStatus.ACQUIRED, "the lease was refused"
    assert lease is not None, "an acquired lease returned no holder"
    return lease


def test_shared_leases_coexist_and_block_the_exclusive_lease(
    tmp_path: Path,
) -> None:
    """Several builds share a tree; cleanup cannot take it meanwhile."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")

    first = _lease(registry, unit)
    second = _lease(registry, unit)
    try:
        assert registry.inspect(unit) is LeaseStatus.BUSY, (
            "cleanup was offered a tree two builds still hold"
        )
    finally:
        first.release()
        second.release()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the tree stayed leased after every holder released it"
    )


def test_one_released_shared_holder_does_not_release_another(
    tmp_path: Path,
) -> None:
    """Closing one holder's descriptor leaves the other holder protected."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    first = _lease(registry, unit)
    second = _lease(registry, unit)

    first.release()

    assert registry.inspect(unit) is LeaseStatus.BUSY, (
        "one holder's release removed another holder's protection"
    )
    second.release()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the tree stayed leased after the last holder released it"
    )


def test_an_exclusive_lease_is_busy_until_its_holder_releases_it(
    tmp_path: Path,
) -> None:
    """The cleaner's own exclusive lease excludes every other acquisition."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")

    lease = _lease(registry, unit, exclusive=True)
    assert registry.inspect(unit) is LeaseStatus.BUSY, (
        "a probe took a lease already held exclusively"
    )
    assert registry.acquire_shared(unit, wait=False)[0] is LeaseStatus.BUSY, (
        "a build started on a tree being deleted"
    )
    lease.release()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the exclusive lease was not released"
    )


def test_lock_files_are_not_rotated_or_replaced(tmp_path: Path) -> None:
    """A lock inode stays in place across acquisitions and a deleted tree."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    _lease(registry, unit).release()
    lock = _lock_path(registry, unit)
    before = lock.stat()

    unit.rmdir()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "a free lock was reported as held for a tree that does not exist yet"
    )
    _lease(registry, unit).release()
    after = lock.stat()

    assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino), (
        "the lock file was replaced instead of reused"
    )
    sidecar = lock.with_suffix(".unit")
    assert sidecar.read_text(encoding="utf-8") == f"{unit}\n", (
        "the operator-resolvable unit sidecar was not written once"
    )


def test_inspection_creates_no_registry_state(tmp_path: Path) -> None:
    """The planning query creates no directory, marker, lock, or sidecar."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")

    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "an absent registry was not reported as free"
    )
    assert not registry.directory.exists(), "inspection created registry state"


def test_acquisition_prepares_the_registry_and_marker(tmp_path: Path) -> None:
    """Only the acquisition path creates and tightens the registry."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")

    _lease(registry, unit).release()

    assert stat.S_IMODE(registry.directory.stat().st_mode) == 0o700, (
        "the registry directory was not made private"
    )
    marker = registry.directory / MARKER_NAME
    assert marker.read_text(encoding="utf-8") == MARKER_CONTENT, (
        "the acquisition path did not create the version marker"
    )
    lock = _lock_path(registry, unit)
    assert lock.exists(), "the lock file was not created"
    assert lock.with_suffix(".unit").exists(), "the sidecar was not published"


def test_a_symlinked_lock_file_is_reported_as_unknown(tmp_path: Path) -> None:
    """A link cannot redirect the registry onto another file."""
    registry = _usable_registry(tmp_path)
    unit = make_unit(tmp_path, "build-tree")
    victim = tmp_path / "victim"
    victim.write_text("unchanged", encoding="utf-8")
    _lock_path(registry, unit).symlink_to(victim)

    assert registry.inspect(unit) is LeaseStatus.UNKNOWN, (
        "a symlinked lock file was followed"
    )
    assert victim.read_text(encoding="utf-8") == "unchanged", (
        "the linked lock file was modified"
    )
    status, lease = registry.acquire_shared(unit)
    assert status is LeaseStatus.UNKNOWN, "a symlinked lock was acquired"
    assert lease is None, "a refused acquisition returned a lease"


def test_a_non_regular_lock_refuses_acquisition(tmp_path: Path) -> None:
    """A FIFO cannot stand in for the persistent lock file."""
    registry = _usable_registry(tmp_path)
    unit = make_unit(tmp_path, "build-tree")
    os.mkfifo(_lock_path(registry, unit))

    status, lease = registry.acquire_shared(unit)

    assert status is LeaseStatus.UNKNOWN, "a FIFO lock was acquired"
    assert lease is None, "a refused acquisition returned a lease"


def test_a_registry_inside_a_deletion_candidate_is_refused(
    tmp_path: Path,
) -> None:
    """Deleting the candidate would remove the lock the cleaner holds."""
    unit = make_unit(tmp_path, "build-tree")
    registry = LeaseRegistry(unit / "leases")

    status, lease = registry.try_exclusive(unit)
    assert status is LeaseStatus.UNKNOWN, (
        "a registry inside its own deletion candidate was accepted"
    )
    assert lease is None, "a refused deletion candidate returned a lease"


def test_an_incompatible_registry_marker_is_unknown(tmp_path: Path) -> None:
    """Participants with different registry versions must not interoperate."""
    registry = LeaseRegistry(tmp_path / "leases")
    registry.directory.mkdir(mode=0o700)
    registry.directory.chmod(0o700)
    (registry.directory / MARKER_NAME).write_text("another version\n", encoding="utf-8")
    unit = make_unit(tmp_path, "build-tree")

    assert registry.inspect(unit) is LeaseStatus.UNKNOWN, (
        "an incompatible registry was accepted"
    )
    status, lease = registry.acquire_shared(unit)
    assert status is LeaseStatus.UNKNOWN, (
        "an acquisition ignored the incompatible marker"
    )
    assert lease is None, "a refused acquisition returned a lease"


@pytest.mark.parametrize(
    ("error_number", "message"),
    [
        pytest.param(errno.ENOTSUP, "locking not supported", id="unsupported"),
        pytest.param(errno.ENOLCK, "no locks available", id="exhausted"),
    ],
)
def test_an_unanswerable_lock_capability_is_unknown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error_number: int,
    message: str,
) -> None:
    """A mount that cannot lock, or a full lock table, is never free."""
    registry = LeaseRegistry(tmp_path / "leases")

    monkeypatch.setattr("fcntl.flock", fail_with_os_error(message, error_number))

    status, lease = registry.try_exclusive(make_unit(tmp_path, "build-tree"))
    assert status is LeaseStatus.UNKNOWN, (
        "an unanswerable lock capability was reported as free"
    )
    assert lease is None, "an unanswerable lock returned a lease"


def test_a_signal_interrupting_a_waiting_lock_is_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A blocking acquisition retries rather than reporting a busy tree."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    real_flock = fcntl.flock
    calls = {"count": 0}

    def interrupted_once(descriptor: int, operation: int) -> None:
        """Interrupt the first attempt, then perform the real lock.

        Raises
        ------
        InterruptedError
            When the first attempt is deliberately interrupted.
        """
        calls["count"] += 1
        if calls["count"] == 1:
            raise InterruptedError
        real_flock(descriptor, operation)

    monkeypatch.setattr("fcntl.flock", interrupted_once)

    lease = _lease(registry, unit, wait=True)

    assert calls["count"] == 2, "the interrupted lock was not retried exactly once"
    lease.release()


def test_a_child_process_can_wait_for_the_cleaner_to_finish(
    tmp_path: Path,
) -> None:
    """A managed builder blocks on the exclusive lease, then proceeds."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    marker = tmp_path / "child-ran"
    started = tmp_path / "child-started"
    lease = _lease(registry, unit, exclusive=True)
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        "from rust_cleanup.lease_registry import LeaseRegistry\n"
        "from rust_cleanup.reclaim import LeaseStatus\n"
        "registry = LeaseRegistry(Path(sys.argv[1]))\n"
        "contended, _ = registry.acquire_shared(Path(sys.argv[2]), wait=False)\n"
        "assert contended is LeaseStatus.BUSY, contended\n"
        "Path(sys.argv[4]).write_text('started', encoding='utf-8')\n"
        "status, held = registry.acquire_shared(Path(sys.argv[2]), wait=True)\n"
        "assert status is LeaseStatus.ACQUIRED, status\n"
        "Path(sys.argv[3]).write_text('ran', encoding='utf-8')\n"
        "held.release()\n"
    )
    run_blocked_child(
        [
            sys.executable,
            "-c",
            script,
            str(registry.directory),
            str(unit),
            str(marker),
            str(started),
        ],
        ChildBarrier(marker, started),
        lease,
    )


def test_an_inherited_descriptor_keeps_protection_after_the_parent_releases(
    tmp_path: Path,
) -> None:
    """The lease survives until the last process holding it exits."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    lease = _lease(registry, unit)
    descriptor = lease.descriptor
    os.set_inheritable(descriptor, _INHERITABLE)
    with subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdin.readline()"],
        stdin=subprocess.PIPE,
        pass_fds=(descriptor,),
    ) as child:
        try:
            lease.release()
            assert registry.inspect(unit) is LeaseStatus.BUSY, (
                "the lease was released while a supervised child still held it"
            )
        finally:
            assert child.stdin is not None, "the child exposes no stdin"
            child.stdin.write(b"\n")
            child.stdin.close()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the lease outlived the last process holding it"
    )


def test_the_default_registry_lives_beside_the_cleanup_state() -> None:
    """The registry is private state, not a path inside a reclaimable tree."""
    assert default_registry_path().name == "leases", "the registry has the wrong name"
    assert default_registry_path().parent.name == "rust-cleanup", (
        "the registry is not beside the cleanup state"
    )
