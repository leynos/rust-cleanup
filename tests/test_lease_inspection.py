"""Contracts for read-only lease inspection and advisory sidecars.

The registry's write path is covered in :mod:`test_lease_registry`; these
cases pin the exact-path shared lease, the lock-table parser, and a non-fatal
sidecar failure.
"""

import errno
import fcntl
import os
from pathlib import Path
from unittest import mock

import pytest
from lease_support import make_unit

from rust_cleanup import lease_registry
from rust_cleanup.lease_inspection import inspect_lock, lock_table_identities
from rust_cleanup.lease_marker import MARKER_CONTENT, MARKER_NAME
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.lease_sidecar import Publication, digest, publish_unit
from rust_cleanup.reclaim import LeaseStatus


def test_a_shared_lease_keeps_the_exact_unit_after_marker_loss(
    tmp_path: Path,
) -> None:
    """The build also locks its exact output, not only the current ancestor."""
    outer = tmp_path / "cache"
    outer.mkdir()
    marker = outer / ".rustc_info.json"
    marker.write_text("{}", encoding="utf-8")
    child = outer / "build" / "target"
    child.mkdir(parents=True)
    (child / "CACHEDIR.TAG").touch()
    registry = LeaseRegistry(tmp_path / "leases")
    status, lease = registry.acquire_shared(child)
    assert status is LeaseStatus.ACQUIRED, "the shared lease was refused"
    assert lease is not None, "an acquired lease returned no holder"
    try:
        marker.unlink()
        assert registry.inspect(child) is LeaseStatus.BUSY, (
            "losing the ancestor marker exposed the exact build unit"
        )
    finally:
        lease.release()
    assert registry.inspect(child) is LeaseStatus.ACQUIRED, (
        "the exact unit stayed leased after its holder released"
    )


def test_the_lock_table_matches_an_inode_across_devices(tmp_path: Path) -> None:
    """Btrfs reports a superblock device that differs from os.stat."""
    lock = tmp_path / "entry.lock"
    lock.write_text("", encoding="utf-8")
    status = lock.stat()
    table = f"1: FLOCK ADVISORY WRITE 1 00:00:{status.st_ino} 0 EOF\n"

    with mock.patch.object(
        Path, "open", mock.mock_open(read_data=table.encode("ascii"))
    ):
        identities = lock_table_identities()

    assert identities == frozenset({str(status.st_ino)}), (
        "the parser lost the inode when the device differed"
    )
    assert inspect_lock(lock, identities) is LeaseStatus.BUSY, (
        "a held lock was missed because the device number differed"
    )
    assert inspect_lock(lock, frozenset()) is LeaseStatus.ACQUIRED, (
        "an unlisted inode was reported as held"
    )


def test_a_persistent_hard_link_is_reported_as_a_custody_fence(
    tmp_path: Path,
) -> None:
    """Extra registry links identify a fence rather than a live lock holder."""
    lock = tmp_path / "entry.lock"
    lock.touch()
    fence = tmp_path / "entry.pending"
    os.link(lock, fence)

    assert inspect_lock(lock, frozenset()) is LeaseStatus.FENCED, (
        "a persistent custody link was counted as an active lock holder"
    )


def test_a_sidecar_write_failure_is_non_fatal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed sidecar write leaves the lock usable and publishes no empty file."""
    monkeypatch.setattr(
        "rust_cleanup.lease_sidecar.write_all", lambda *_arguments: False
    )
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")

    status, lease = registry.try_exclusive(unit)
    assert status is LeaseStatus.ACQUIRED, "a sidecar failure refused the lease"
    assert lease is not None, "an acquired lease returned no holder"
    lease.release()

    assert not list(registry.directory.glob("*.unit")), (
        "an incomplete sidecar was published"
    )
    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the lock was unusable after its sidecar failed"
    )


class _CloseFailingOS:
    """Delegate every sidecar OS call except a failing ``close``."""

    def __getattr__(self, name: str) -> object:
        """Return the real ``os`` attribute ``name``.

        Returns
        -------
        object
            The delegated attribute.
        """
        return getattr(os, name)

    def close(self, descriptor: int) -> None:
        """Fail the advisory descriptor's close.

        Raises
        ------
        OSError
            Always.
        """
        del descriptor
        raise OSError(errno.EIO, "close failed")


def test_publication_below_a_missing_directory_reports_absent(
    tmp_path: Path,
) -> None:
    """A missing registry directory publishes no sidecar."""
    outcome = publish_unit(tmp_path / "missing", tmp_path / "unit")
    assert outcome is Publication.FAILED, (
        "a sidecar was published below a missing directory"
    )


def test_a_failed_sidecar_sync_reports_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed sync does not publish an incomplete sidecar."""
    directory = tmp_path / "leases"
    directory.mkdir()
    unit = make_unit(tmp_path, "build-tree")

    def fail_sync(_descriptor: int) -> None:
        """Fail the way a full disk does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EIO, "sync failed")

    monkeypatch.setattr("rust_cleanup.lease_sidecar.os.fsync", fail_sync)

    assert publish_unit(directory, unit) is Publication.FAILED, "a failed sync passed"


def test_a_failed_publication_reports_an_absent_sidecar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The advisory publication reports whether the sidecar is present."""
    monkeypatch.setattr(
        "rust_cleanup.lease_sidecar.write_all", lambda *_arguments: False
    )
    directory = tmp_path / "leases"
    directory.mkdir()
    unit = make_unit(tmp_path, "build-tree")

    assert publish_unit(directory, unit) is Publication.FAILED, "it passed"
    assert not list(directory.glob("*.unit")), "a failed write published a sidecar"


def test_a_sidecar_close_failure_is_non_fatal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A close failure cannot escape publication and refuse the lock."""
    monkeypatch.setattr("rust_cleanup.lease_sidecar.os", _CloseFailingOS())
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")

    status, lease = registry.try_exclusive(unit)
    assert status is LeaseStatus.ACQUIRED, "a close failure refused the lease"
    assert lease is not None, "an acquired lease returned no holder"
    lease.release()

    assert registry.inspect(unit) is LeaseStatus.ACQUIRED, (
        "the lock was unusable after its sidecar close failed"
    )


def test_a_stale_pid_temporary_file_does_not_block_publication(
    tmp_path: Path,
) -> None:
    """A crashed publication cannot disable the sidecar after PID reuse."""
    directory = tmp_path / "leases"
    unit = make_unit(tmp_path, "build-tree")
    directory.mkdir()
    sidecar = directory / f"{digest(unit)}.unit"
    stale = directory / f".{sidecar.name}.{os.getpid()}.tmp"
    stale.write_text("stale", encoding="utf-8")

    published = publish_unit(directory, unit)

    assert published is Publication.PUBLISHED, "publication reported no sidecar"
    assert sidecar.read_text(encoding="utf-8") == f"{unit}\n", (
        "the sidecar was not published past a stale temporary file"
    )


def test_the_planning_cache_uses_an_injected_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A planning pass re-reads the table only after the clock advances."""
    reads: list[int] = []

    def identities() -> frozenset[str]:
        """Return an empty lock table and record the read.

        Returns
        -------
        frozenset[str]
            No held inode identities.
        """
        reads.append(1)
        return frozenset()

    monkeypatch.setattr("rust_cleanup.lease_registry.lock_table_identities", identities)
    now = [0.0]
    registry = LeaseRegistry(tmp_path / "leases", monotonic=lambda: now[0])
    registry.directory.mkdir(mode=0o700)
    registry.directory.chmod(0o700)
    (registry.directory / MARKER_NAME).write_text(MARKER_CONTENT, encoding="utf-8")
    unit = make_unit(tmp_path, "build-tree")

    with registry.inspection_pass():
        registry.inspect(unit)
        registry.inspect(unit)
        assert len(reads) == 1, "the pass read the lock table more than once"
        now[0] = 2.0
        registry.inspect(unit)
        assert len(reads) == 2, "an advanced clock did not refresh the snapshot"


def _change_lock_name(name: Path, fault: str) -> None:
    """Disturb the live entry while an independent descriptor pins its inode."""
    if fault == "unlinked":
        name.unlink()
        return
    moved = name.rename(name.with_suffix(".moved"))
    if fault == "symlink":
        name.symlink_to(moved)
    else:
        name.write_bytes(b"replacement")


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("unreadable", LeaseStatus.ACQUIRED),
        ("unlinked", LeaseStatus.ACQUIRED),
        ("replaced", LeaseStatus.ACQUIRED),
        ("symlink", LeaseStatus.ACQUIRED),
        ("replaced", LeaseStatus.BUSY),
        ("symlink", LeaseStatus.BUSY),
    ],
)
def test_exclusive_claim_requires_the_live_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str, expected: LeaseStatus
) -> None:
    """Change the name only after observing the actual exclusive attempt."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path)
    name = registry.directory / f"{digest(unit)}.lock"
    claim = lease_registry._flock
    opened: list[int] = []
    initial, first = registry.try_exclusive(unit)
    assert initial is LeaseStatus.ACQUIRED, initial
    assert first is not None, "missing initial handle"
    first.release()

    def disturb(descriptor: int, operation: int, *, wait: bool) -> LeaseStatus:
        """Interpose between flock and the custody link check.

        Returns
        -------
        LeaseStatus
            The original flock result despite the changed evidence.
        """
        status = claim(descriptor, operation, wait=wait)
        assert status is expected, status
        opened.append(descriptor)
        if fault == "unreadable":
            patch.setattr(os, "fstat", mock.Mock(side_effect=OSError(errno.EIO, fault)))
        else:
            _change_lock_name(name, fault)
        return status

    with name.open("rb") as original, name.open("rb") as holder:
        assert not name.read_bytes(), "expected empty registry lock"
        if expected is LeaseStatus.BUSY:
            fcntl.flock(holder, fcntl.LOCK_SH | fcntl.LOCK_NB)
        with monkeypatch.context() as patch:
            patch.setattr(lease_registry, "_flock", disturb)
            status, lease = registry.try_exclusive(unit)
        if lease is not None:
            lease.release()
        assert not holder.read(), "original contents changed"
        holder.close()
        fcntl.flock(original, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert (status, lease) == (LeaseStatus.UNKNOWN, None), fault
    (descriptor,) = opened
    with pytest.raises(
        OSError, check=lambda error: error.errno == errno.EBADF
    ) as caught:
        os.fstat(descriptor)
    assert caught.value.errno == errno.EBADF, "an abandoned lock stayed open"
    if fault == "replaced":
        assert name.read_bytes() == b"replacement", "replacement was altered"


def test_a_fence_outlasts_a_busy_lock(tmp_path: Path) -> None:
    """Releasing a real shared writer cannot cancel an outstanding fence."""
    registry = LeaseRegistry(tmp_path / "registry")
    unit = make_unit(tmp_path)
    _, writer = registry.acquire_shared(unit)
    assert writer is not None, "writer must hold a lease"
    fence = tmp_path / "private.pending"
    try:
        name = registry.directory / f"{digest(unit)}.lock"
        assert registry.try_exclusive(unit) == (LeaseStatus.BUSY, None), (
            "shared writer must exclude"
        )
        os.link(name, fence)
        assert registry.try_exclusive(unit) == (LeaseStatus.FENCED, None), (
            "pending link outranks busy"
        )
    finally:
        writer.release()
    assert registry.try_exclusive(unit) == (LeaseStatus.FENCED, None), (
        "pending link outlives writer"
    )
    assert fence.samefile(name), "only release the original private link"
    fence.unlink()
    status, held = registry.try_exclusive(unit)
    assert status is LeaseStatus.ACQUIRED, status
    assert held is not None, "missing final handle"
    held.release()
