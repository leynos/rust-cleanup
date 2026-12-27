"""Exercise custody through injectable kernel operations."""

import dataclasses as dc
import os
from pathlib import Path

import pytest
from fault_support import fail_with_os_error

from rust_cleanup import custody_fences, custody_scope
from rust_cleanup.custody_environment import KERNEL


def test_scope_uses_original_handle_and_rejects_non_cgroup_path() -> None:
    """The supervisor handle must identify a populated read-only cgroup file."""
    calls: list[str] = []
    kernel = dc.replace(
        KERNEL,
        readlink=lambda _fd: Path("untrusted") / "cgroup.events",
        flags=lambda _fd: calls.append("flags") or os.O_RDONLY,
        read_events=lambda _fd: calls.append("events") or b"populated 1\n",
    )

    assert not custody_scope._scope(31, kernel), "a lookalike path is untrusted"
    assert not calls, "validate identity before querying the descriptor"


def test_scope_propagates_descriptor_read_errors() -> None:
    """A closed or unreadable descriptor remains an explicit failure."""

    def fail(_descriptor: int) -> Path:
        """Inject a descriptor lookup failure.

        Raises
        ------
        OSError
            The fixture lookup failure.
        """
        raise OSError(5, "descriptor disappeared")

    kernel = dc.replace(KERNEL, readlink=fail)
    with pytest.raises(OSError, match="disappeared"):
        custody_scope._scope(31, kernel)


def test_fence_persists_identity_checked_links_before_return(tmp_path: Path) -> None:
    """The acknowledgement boundary follows link identity and directory sync."""
    registry = tmp_path / "registry"
    registry.mkdir()
    lock = registry / "unit.lock"
    lock.touch()
    calls: list[str] = []
    kernel = dc.replace(
        KERNEL,
        readlink=lambda _fd: lock,
        token=lambda: "opaque",
        link=lambda source, target: (os.link(source, target), calls.append("link")),
        stat=lambda path: path.lstat(),
        descriptor_stat=lambda _fd: lock.stat(),
        sync_directory=lambda _path: calls.append("sync"),
    )

    pending = custody_fences._fence(registry, (45,), kernel)

    assert [path.name for path in pending] == ["unit.opaque.pending"], (
        "the fence name is scoped to this invocation"
    )
    assert lock.stat().st_ino == pending[0].stat().st_ino, (
        "the fence must retain the offered inode"
    )
    assert calls == ["link", "sync"], "durability follows publication"
    custody_fences._remove_fences(
        pending,
        dc.replace(kernel, unlink=lambda path: (path.unlink(), calls.append("unlink"))),
    )
    assert calls[-1] == "unlink", "removal must follow verified completion"
    assert not pending[0].exists(), "the completed fence must be removed"


def test_failed_persistence_unwinds_only_prepared_fences(tmp_path: Path) -> None:
    """Preparation failure precedes arm, so its own links can be unwound."""
    lock = tmp_path / "unit.lock"
    lock.touch()
    unrelated = tmp_path / "other.pending"
    unrelated.touch()

    fail = fail_with_os_error("fixture sync failure")

    kernel = dc.replace(
        KERNEL,
        readlink=lambda _: lock,
        token=lambda: "prepared",
        descriptor_stat=lambda _: lock.stat(),
        sync_directory=fail,
    )
    with pytest.raises(OSError, match="sync failure"):
        custody_fences._fence(tmp_path, (41,), kernel)
    assert unrelated.exists(), "another invocation must remain protected"
    assert not (tmp_path / "unit.prepared.pending").exists(), "unarmed links unwind"
