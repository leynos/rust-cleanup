"""Exercise custody through injectable kernel operations.

The kernel port separates control over scope descriptors from changes to
the registry. Real links exercise identity checks and injected failures
expose the order of publication, synchronization and cleanup.
"""

import dataclasses as dc
import errno
import os
from pathlib import Path
from unittest import mock

import pytest
from fault_support import fail_with_os_error

from rust_cleanup import custody_fences, custody_scope
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_policy import ScopePopulation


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

    pending = custody_fences._fence(registry, (45,), kernel, lambda _category: None)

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


@pytest.mark.parametrize("unlink_fails", [False, True])
def test_failed_persistence_unwinds_only_prepared_fences(
    tmp_path: Path, *, unlink_fails: bool
) -> None:
    """Preparation failure precedes arm, so its own links can be unwound."""
    lock = tmp_path / "unit.lock"
    lock.touch()
    unrelated = tmp_path / "other.pending"
    unrelated.touch()

    reports: list[str] = []
    fail = fail_with_os_error("fixture sync failure")

    kernel = dc.replace(
        KERNEL,
        readlink=lambda _: lock,
        token=lambda: "prepared",
        descriptor_stat=lambda _: lock.stat(),
        sync_directory=fail,
    )
    if unlink_fails:
        kernel = dc.replace(kernel, unlink=fail)
    with pytest.raises(OSError, match="sync failure"):
        custody_fences._fence(tmp_path, (41,), kernel, reports.append)
    assert unrelated.exists(), "another invocation must remain protected"
    assert (tmp_path / "unit.prepared.pending").exists() is unlink_fails, (
        "successful unlink removes only the prepared link"
    )
    expected = (
        "preparation-cleanup-failed" if unlink_fails else "preparation-cleanup-complete"
    )
    assert reports == [expected], "report the preparation cleanup outcome without paths"


@pytest.mark.parametrize(
    ("path", "open_flags"),
    [
        (Path("/sys/fs/cgroup/service/cgroup.events"), os.O_WRONLY),
        (Path("/sys/fs/cgroup/service/events"), os.O_RDONLY),
    ],
    ids=["writable", "wrong-name"],
)
def test_scope_rejects_non_read_only_events(path: Path, open_flags: int) -> None:
    """Writable and wrongly named handles fail their independent checks."""
    calls: list[str] = []
    kernel = dc.replace(
        KERNEL,
        readlink=lambda _fd: path,
        flags=lambda _fd: calls.append("flags") or open_flags,
        read_events=lambda _fd: calls.append("events") or b"populated 1\n",
    )

    assert not custody_scope._scope(31, kernel), "scope handle is not acceptable"
    if path.name != "cgroup.events":
        assert not calls, "reject a wrong name before reading the handle"
    else:
        assert calls == ["flags"], "reject writable scope before reading it"


def test_fence_rejects_foreign_and_wrong_suffix_sources(tmp_path: Path) -> None:
    """Only a lock in the selected registry can acquire a pending link."""
    registry = tmp_path / "registry"
    registry.mkdir()
    foreign = tmp_path / "foreign.lock"
    foreign.touch()
    wrong_suffix = registry / "unit.data"
    wrong_suffix.touch()

    for source in (foreign, wrong_suffix):
        kernel = dc.replace(KERNEL, readlink=lambda _fd, source=source: source)
        with pytest.raises(OSError, match="unrecognized registry lock"):
            custody_fences._fence(registry, (45,), kernel, lambda _category: None)
        assert not list(registry.glob("*.pending")), "invalid source made a fence"


def test_fence_unwinds_a_changed_inode(tmp_path: Path) -> None:
    """An identity race cannot leave an acknowledgement-like pending link."""
    registry = tmp_path / "registry"
    registry.mkdir()
    lock = registry / "unit.lock"
    lock.touch()
    replacement = registry / "replacement"
    replacement.touch()
    kernel = dc.replace(
        KERNEL,
        readlink=lambda _fd: lock,
        token=lambda: "changed",
        descriptor_stat=lambda _fd: replacement.stat(),
    )

    with pytest.raises(OSError, match="registry lock changed"):
        custody_fences._fence(registry, (45,), kernel, lambda _category: None)
    assert not list(registry.glob("*.pending")), "changed identity retained a link"


@pytest.mark.parametrize(
    ("reading", "expected"),
    [
        (b"populated 0\n", ScopePopulation.EMPTY),
        (errno.ENODEV, ScopePopulation.EMPTY),
        (b"populated 1\n", ScopePopulation.POPULATED),
        (b"unrecognized\n", ScopePopulation.UNKNOWN),
    ],
    ids=["empty", "removed", "populated", "unknown"],
)
def test_scope_queries_never_write_or_wait(
    reading: bytes | int, expected: ScopePopulation
) -> None:
    """Population and scope identity queries cannot mutate custody state."""
    forbid = mock.Mock(side_effect=AssertionError("query attempted a custody command"))

    def read(_descriptor: int) -> bytes:
        """Return fixture population or simulate a removed original handle.

        Returns
        -------
        bytes
            The configured events record.

        Raises
        ------
        OSError
            The fixture descriptor is no longer available.
        """
        if isinstance(reading, int):
            raise OSError(reading, "fixture descriptor unavailable")
        return reading

    kernel = dc.replace(
        KERNEL,
        readlink=lambda _: Path("/sys/fs/cgroup/fixture/cgroup.events"),
        flags=lambda _: os.O_RDONLY,
        read_events=read,
        link=forbid,
        unlink=forbid,
        sleep=forbid,
        token=forbid,
        sync_directory=forbid,
    )
    assert custody_scope.read_population(31, kernel) is expected, "population query"
    assert custody_scope._scope(31, kernel) is (
        expected is ScopePopulation.POPULATED
    ), "only a populated original scope can be armed"


def test_read_only_queries_propagate_unexpected_read_errors() -> None:
    """An I/O error cannot be translated into permission to remove protection."""
    forbidden = mock.Mock(side_effect=AssertionError("query attempted a command"))
    kernel = dc.replace(
        KERNEL,
        read_events=fail_with_os_error("query failed"),
        link=forbidden,
        unlink=forbidden,
        sleep=forbidden,
        token=forbidden,
        sync_directory=forbidden,
    )
    for query in (custody_scope.read_population, custody_scope._scope):
        with pytest.raises(OSError, match="query failed"):
            query(
                31,
                dc.replace(
                    kernel,
                    readlink=lambda _: Path("/sys/fs/cgroup/fixture/cgroup.events"),
                    flags=lambda _: os.O_RDONLY,
                ),
            )
