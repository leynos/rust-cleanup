"""Fault-injection contracts for registry, marker, and launcher faults.

These cases exercise inaccessible registries, unsupported descriptor state,
marker-read failures, partial acquisitions, and identity inspection errors.
"""

import errno
import fcntl
import hashlib
import os
import stat
import typing as typ
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace
from fault_support import refuse_set_inheritable
from lease_support import make_unit
from test_lease_workflow_support import launcher_environment

from rust_cleanup import lease_registry
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_marker import (
    MARKER_CONTENT,
    MARKER_NAME,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.private_directory import prepare_private_directory
from rust_cleanup.reclaim import LeaseStatus


def _usable_registry(tmp_path: Path) -> LeaseRegistry:
    """Return a private, versioned registry for corrupt-entry cases.

    Returns
    -------
    LeaseRegistry
        A registry whose directory is mode 0700 and carries the marker.
    """
    registry = _registry(tmp_path)
    registry.directory.mkdir(mode=0o700)
    registry.directory.chmod(0o700)
    (registry.directory / MARKER_NAME).write_text(MARKER_CONTENT, encoding="utf-8")
    return registry


def _registry(tmp_path: Path) -> LeaseRegistry:
    """Return a registry rooted below ``tmp_path``.

    Returns
    -------
    LeaseRegistry
        A registry that is not yet initialized.
    """
    return LeaseRegistry(tmp_path / "leases")


def test_a_symlinked_registry_directory_is_unusable(tmp_path: Path) -> None:
    """A link is not a private registry directory."""
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "leases"
    link.symlink_to(real, target_is_directory=True)

    assert _registry(tmp_path).inspect(make_unit(tmp_path)) is LeaseStatus.UNKNOWN, (
        "a symlinked registry directory was accepted"
    )


def test_a_symlinked_private_directory_is_not_chmodded(tmp_path: Path) -> None:
    """A link is refused without changing its target's mode."""
    target = tmp_path / "target"
    target.mkdir()
    target.chmod(0o755)
    link = tmp_path / "leases"
    link.symlink_to(target, target_is_directory=True)

    assert not prepare_private_directory(link), "a symlinked directory was accepted"
    assert stat.S_IMODE(target.stat().st_mode) == 0o755, (
        "the link target's mode was changed"
    )


def test_a_permissive_directory_that_cannot_be_tightened_is_unusable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory that stays group-accessible is refused."""
    directory = tmp_path / "leases"
    directory.mkdir(mode=0o777)
    directory.chmod(0o777)
    attempted: list[Path] = []

    def refuse_chmod(self: Path, *_arguments: object, **_keywords: object) -> None:
        """Fail the way a read-only parent does.

        Raises
        ------
        OSError
            Always.
        """
        attempted.append(self)
        raise OSError(errno.EACCES, "cannot chmod")

    monkeypatch.setattr(Path, "chmod", refuse_chmod)

    assert not prepare_private_directory(directory), (
        "a permissive directory was accepted"
    )
    assert attempted == [directory], "the preparation never attempted to tighten it"


def test_a_context_managed_lease_releases_once(tmp_path: Path) -> None:
    """The lease context manager closes its descriptor idempotently."""
    registry = _registry(tmp_path)
    unit = make_unit(tmp_path)
    status, lease = registry.acquire_shared(unit)
    assert status is LeaseStatus.ACQUIRED, "a context-managed acquisition failed"
    assert lease is not None, "an acquired lease returned no holder"

    with lease as held:
        assert held is lease, "the context returned a different lease"

    lease.release()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "a double release affected another holder"
    )


def test_a_cleanup_error_from_identity_resolution_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An identity failure is preserved rather than raised."""
    registry = _registry(tmp_path)

    def refuse(_path: Path) -> Path:
        """Fail the way an unresolved identity does.

        Raises
        ------
        CleanupError
            Always.
        """
        raise CleanupError("unresolved")

    monkeypatch.setattr(lease_registry, "reclaim_unit", refuse)

    assert registry.inspect(make_unit(tmp_path)) is LeaseStatus.UNKNOWN, (
        "a lock without a usable descriptor was accepted"
    )


def test_an_interrupted_lock_closes_its_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cancellation while waiting does not leak the in-flight descriptor."""
    registry = _registry(tmp_path)
    unit = make_unit(tmp_path)

    opened: list[int] = []

    def interrupt(descriptor: int, *_arguments: object, **_keywords: object) -> None:
        """Interrupt the lock request.

        Raises
        ------
        KeyboardInterrupt
            Always.
        """
        opened.append(descriptor)
        raise KeyboardInterrupt

    monkeypatch.setattr(lease_registry, "_flock", interrupt)

    with pytest.raises(KeyboardInterrupt):
        registry.acquire_shared(unit)

    assert opened, "the lock request received no descriptor"
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(opened[0])
    monkeypatch.undo()
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the interrupted acquisition left the lock held"
    )


def test_a_fifo_lock_entry_is_unknown(tmp_path: Path) -> None:
    """A special file where the lock belongs cannot be locked."""
    registry = _usable_registry(tmp_path)
    unit = make_unit(tmp_path)
    digest = hashlib.sha256(os.fsencode(str(unit))).hexdigest()
    os.mkfifo(registry.directory / f"{digest}.lock")

    assert registry.inspect(unit) is LeaseStatus.UNKNOWN, (
        "a FIFO lock entry was accepted"
    )


def test_a_permission_failure_on_the_lock_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A descriptor that cannot be secured is not treated as a lease."""
    registry = _registry(tmp_path)
    unit = make_unit(tmp_path)
    status, lease = registry.try_exclusive(unit)
    assert status is LeaseStatus.ACQUIRED, "the fixture could not create the lock"
    assert lease is not None, "an acquired lease returned no holder"
    lease.release()

    def refuse_fchmod(*_arguments: object, **_keywords: object) -> None:
        """Fail the way an immutable descriptor does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EPERM, "cannot chmod")

    monkeypatch.setattr(os, "fchmod", refuse_fchmod)

    status, lease = registry.try_exclusive(unit)
    assert status is LeaseStatus.UNKNOWN, "a permission failure was reported as a lease"
    assert lease is None, "an unusable descriptor returned a lease"


def test_a_non_waiting_interrupt_is_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A non-blocking acquisition maps an interruption to busy."""
    registry = _registry(tmp_path)

    def interrupt(*_arguments: object, **_keywords: object) -> None:
        """Interrupt the non-blocking request.

        Raises
        ------
        InterruptedError
            Always.
        """
        raise InterruptedError

    monkeypatch.setattr(fcntl, "flock", interrupt)

    status, lease = registry.acquire_shared(make_unit(tmp_path), wait=False)

    assert status is LeaseStatus.BUSY, "a non-waiting interrupt was not busy"
    assert lease is None, "a busy acquisition returned a lease"


def test_a_lease_descriptor_that_cannot_be_inherited_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A workload is not started when its lease cannot be handed over."""
    from rust_cleanup.lease_launcher import EXIT_REFUSED, main

    registry = _registry(tmp_path)
    workspace = make_workspace(tmp_path / "workspace")
    monkeypatch.chdir(workspace)
    unit = workspace / "target"
    environment = launcher_environment(tmp_path, workspace)
    monkeypatch.setattr(os, "set_inheritable", refuse_set_inheritable)

    status = main(
        ["--", "cargo", "build"],
        lease_registry=registry,
        environment=environment,
    )
    assert status == EXIT_REFUSED, "a failed descriptor hand-off was not refused"
    assert "cannot pass the build-tree lease" in capsys.readouterr().err, (
        "the public launcher must reach descriptor preparation"
    )
    exclusive_status, exclusive = registry.try_exclusive(unit)
    assert exclusive_status is LeaseStatus.ACQUIRED, "refusal releases its lease"
    assert exclusive is not None, "the released tree is available to the cleaner"
    exclusive.release()


def test_a_later_acquisition_failure_releases_earlier_leases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial acquisition is unwound before the exception escapes."""
    from lease_support import GrantedLease

    from rust_cleanup.lease_batch import acquire_all

    class TrackedLease(GrantedLease):
        """A lease that records its release."""

        def __init__(self) -> None:
            """Start unreleased."""
            self.released = False

        @typ.override
        def release(self) -> None:
            """Record the release."""
            self.released = True

    registry = _registry(tmp_path)
    first = TrackedLease()
    calls = {"count": 0}

    def acquire(
        self: LeaseRegistry, _unit: Path, *, wait: bool = True
    ) -> tuple[LeaseStatus, GrantedLease]:
        """Grant once, then raise.

        Returns
        -------
        tuple[LeaseStatus, GrantedLease]
            The first held lease.

        Raises
        ------
        KeyboardInterrupt
            On the second acquisition.
        """
        del self, wait
        calls["count"] += 1
        if calls["count"] == 2:
            raise KeyboardInterrupt
        return LeaseStatus.ACQUIRED, first

    monkeypatch.setattr(LeaseRegistry, "acquire_shared", acquire)
    units = (tmp_path / "a", tmp_path / "b")

    with pytest.raises(KeyboardInterrupt):
        acquire_all(registry, units, wait=True)

    assert first.released, "the first lease survived a later failure"


def test_an_interrupted_second_lock_releases_the_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lock taken for one target is released when opening the next raises."""
    unit = make_unit(tmp_path)
    nested = unit / "debug"
    nested.mkdir(exist_ok=True)
    registry = _registry(tmp_path)
    real_open = LeaseRegistry._open_lock
    opened: list[int | None] = []

    def open_once(target: Path, directory_fd: int) -> int | None:
        """Open the first lock, then raise as an interrupt would.

        Returns
        -------
        int | None
            The first target's descriptor.

        Raises
        ------
        KeyboardInterrupt
            On the second call.
        """
        if opened:
            raise KeyboardInterrupt
        opened.append(real_open(target, directory_fd))
        return opened[0]

    monkeypatch.setattr(LeaseRegistry, "_open_lock", staticmethod(open_once))
    with pytest.raises(KeyboardInterrupt):
        registry.acquire_shared(nested)
    monkeypatch.undo()

    status, exclusive = registry.try_exclusive(unit)
    assert status is LeaseStatus.ACQUIRED, "the first target's lock survived"
    assert exclusive is not None, "the released tree is available to the cleaner"
    exclusive.release()
