"""Fault-injection contracts for registry, marker, and launcher faults.

These cases exercise inaccessible registries, unsupported descriptor state,
marker-read failures, partial acquisitions, and identity inspection errors.
"""

import errno
import fcntl
import hashlib
import os
from pathlib import Path

import pytest

from rust_cleanup import lease_marker, lease_registry
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_marker import MARKER_NAME, create_marker, read_marker
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

_NO_HOME = "no home"


def _unit(tmp_path: Path) -> Path:
    """Create one plain unit directory.

    Returns
    -------
    pathlib.Path
        The resolved unit.
    """
    unit = tmp_path / "target"
    unit.mkdir()
    return unit.resolve()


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

    assert _registry(tmp_path).probe(_unit(tmp_path)) is LeaseStatus.UNKNOWN, (
        "a symlinked registry directory was accepted"
    )


def test_a_permissive_directory_that_cannot_be_tightened_is_unusable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory that stays group-accessible is refused."""
    registry = _registry(tmp_path)
    registry.directory.mkdir(mode=0o777)
    registry.directory.chmod(0o777)

    def refuse_chmod(*_arguments: object, **_keywords: object) -> None:
        """Fail the way a read-only parent does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EACCES, "cannot chmod")

    monkeypatch.setattr(Path, "chmod", refuse_chmod)

    assert registry.probe(_unit(tmp_path)) is LeaseStatus.UNKNOWN, (
        "a permissive directory was accepted"
    )


def test_a_context_managed_lease_releases_once(tmp_path: Path) -> None:
    """The lease context manager closes its descriptor idempotently."""
    registry = _registry(tmp_path)
    unit = _unit(tmp_path)
    status, lease = registry.acquire_shared(unit)
    assert status is LeaseStatus.ACQUIRED, "a context-managed acquisition failed"
    assert lease is not None, "an acquired lease returned no holder"

    with lease as held:
        assert held is lease, "the context returned a different lease"

    lease.release()
    assert registry.probe(unit) is LeaseStatus.ACQUIRED, (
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

    assert registry.probe(_unit(tmp_path)) is LeaseStatus.UNKNOWN, (
        "a lock without a usable descriptor was accepted"
    )


def test_an_interrupted_lock_closes_its_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cancellation while waiting does not leak the in-flight descriptor."""
    registry = _registry(tmp_path)
    unit = _unit(tmp_path)

    def interrupt(*_arguments: object, **_keywords: object) -> None:
        """Interrupt the lock request.

        Raises
        ------
        KeyboardInterrupt
            Always.
        """
        raise KeyboardInterrupt

    monkeypatch.setattr(lease_registry, "_flock", interrupt)

    with pytest.raises(KeyboardInterrupt):
        registry.acquire_shared(unit)

    monkeypatch.undo()
    assert registry.probe(unit) is LeaseStatus.ACQUIRED, (
        "the interrupted acquisition left the lock held"
    )


def test_a_fifo_lock_entry_is_unknown(tmp_path: Path) -> None:
    """A special file where the lock belongs cannot be locked."""
    registry = _registry(tmp_path)
    registry.directory.mkdir()
    (registry.directory / MARKER_NAME).write_text(
        "rust-cleanup lease registry version 1\n", encoding="utf-8"
    )
    unit = _unit(tmp_path)
    digest = hashlib.sha256(os.fsencode(str(unit))).hexdigest()
    os.mkfifo(registry.directory / f"{digest}.lock")

    assert registry.probe(unit) is LeaseStatus.UNKNOWN, "a FIFO lock entry was accepted"


def test_a_permission_failure_on_the_lock_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A descriptor that cannot be secured is not treated as a lease."""
    registry = _registry(tmp_path)
    unit = _unit(tmp_path)
    assert registry.probe(unit) is LeaseStatus.ACQUIRED, (
        "the lock stayed held after an interruption"
    )

    def refuse_fchmod(*_arguments: object, **_keywords: object) -> None:
        """Fail the way an immutable descriptor does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EPERM, "cannot chmod")

    monkeypatch.setattr(os, "fchmod", refuse_fchmod)

    assert registry.probe(unit) is LeaseStatus.UNKNOWN, (
        "a permission failure was reported as a lease"
    )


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

    status, lease = registry.acquire_shared(_unit(tmp_path), wait=False)

    assert status is LeaseStatus.BUSY, "a non-waiting interrupt was not busy"
    assert lease is None, "a busy acquisition returned a lease"


def test_a_symlinked_marker_is_unreadable(tmp_path: Path) -> None:
    """A marker link is not followed."""
    marker = tmp_path / MARKER_NAME
    marker.symlink_to(tmp_path / "elsewhere")

    assert read_marker(marker) is None, "a symlinked marker was read"


def test_an_invalid_utf8_marker_is_unusable(tmp_path: Path) -> None:
    """Marker bytes that are not UTF-8 do not supply a version."""
    marker = tmp_path / MARKER_NAME
    marker.write_bytes(b"\xff\xfe")

    assert read_marker(marker) is None, "invalid UTF-8 marker was read"


def test_a_marker_read_error_is_unusable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An I/O failure while reading the marker is unknown, not absent."""
    marker = tmp_path / MARKER_NAME
    marker.write_text("content", encoding="utf-8")

    def refuse_read(*_arguments: object, **_keywords: object) -> bytes:
        """Fail the way an unreadable descriptor does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EIO, "read failed")

    monkeypatch.setattr(os, "read", refuse_read)

    assert read_marker(marker) is None, "a marker read error was treated as content"


def test_a_marker_creation_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A temporary-file failure publishes no marker."""
    monkeypatch.setattr(
        lease_marker.tempfile,
        "mkstemp",
        lambda **_kwargs: (_ for _ in ()).throw(OSError(errno.EIO, "no temp")),
    )

    assert not create_marker(tmp_path / MARKER_NAME), (
        "a marker with a failed temp file was accepted"
    )


def test_a_marker_write_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed fsync publishes no marker."""
    monkeypatch.setattr(
        lease_marker.os,
        "fsync",
        lambda _descriptor: (_ for _ in ()).throw(OSError(errno.EIO, "fsync")),
    )

    assert not create_marker(tmp_path / MARKER_NAME), (
        "a marker with a failed write was accepted"
    )


def test_a_marker_link_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A link failure other than an existing marker publishes nothing."""
    monkeypatch.setattr(
        lease_marker.os,
        "link",
        lambda *_arguments: (_ for _ in ()).throw(OSError(errno.EIO, "link")),
    )

    assert not create_marker(tmp_path / MARKER_NAME), (
        "a marker with a failed link was accepted"
    )


def test_a_lease_descriptor_that_cannot_be_inherited_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A workload is not started when its lease cannot be handed over."""
    from rust_cleanup.lease_launcher import EXIT_REFUSED, _run

    registry = _registry(tmp_path)
    status, lease = registry.acquire_shared(_unit(tmp_path))
    assert status is LeaseStatus.ACQUIRED, "the first acquisition was not shared"
    assert lease is not None, "an acquired lease returned no holder"

    def refuse(*_arguments: object, **_keywords: object) -> None:
        """Fail the way a closed descriptor hand-off does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EBADF, "not inheritable")

    monkeypatch.setattr(os, "set_inheritable", refuse)

    assert _run(["true"], [lease]) == EXIT_REFUSED, (
        "a failed descriptor hand-off was not refused"
    )


def test_a_later_acquisition_failure_releases_earlier_leases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial acquisition is unwound before the exception escapes."""
    from lease_support import GrantedLease

    from rust_cleanup.lease_launcher import _acquire_all

    class TrackedLease(GrantedLease):
        """A lease that records its release."""

        def __init__(self) -> None:
            """Start unreleased."""
            self.released = False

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
        _acquire_all(registry, units, wait=True)

    assert first.released, "the first lease survived a later failure"
