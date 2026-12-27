"""Exercise rejected arm packets through a real custodian process.

The receiver admits one descriptor. A packet with two rights must fail on
``MSG_CTRUNC``; the exact-count check remains defence in depth.
"""

import dataclasses as dc
import os
import socket
import typing as typ
from pathlib import Path

import pytest

from rust_cleanup import lease_custody
from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


class EventStream(typ.Protocol):
    """The two operations used on an opened descriptor stream."""

    def fileno(self) -> int:
        """Return the operating system descriptor number."""

    def close(self) -> None:
        """Close the parent process stream."""


def _opened_events(
    temporary: Path,
    filenames: tuple[str, ...],
    contents: tuple[bytes, ...],
    access: int,
) -> list[EventStream]:
    """Open fixture events files with the requested inherited access mode.

    Returns
    -------
    list[object]
        Open binary streams kept across the child fork.
    """
    streams: list[EventStream] = []
    for filename, content in zip(filenames, contents, strict=True):
        path = temporary / filename
        path.write_bytes(content)
        mode = "r+b" if access == os.O_RDWR else "rb"
        streams.append(path.open(mode))
    return streams


def _tracking_process(kernel: CustodyEnvironment) -> tuple[CustodyProcess, list[int]]:
    """Return a real process adapter and a parent-side child PID receipt.

    Returns
    -------
    tuple[CustodyProcess, list[int]]
        Adapter and PIDs forked by its parent process.
    """
    child_pids: list[int] = []

    def fork_and_record() -> int:
        """Fork and retain the child's PID in the parent.

        Returns
        -------
        int
            Zero in the child or the child PID in the parent.
        """
        child = os.fork()
        if child:
            child_pids.append(child)
        return child

    return dc.replace(
        PROCESS, kernel=kernel, fork=fork_and_record, report=lambda _: None
    ), child_pids


def _fixture_kernel(temporary: Path) -> CustodyEnvironment:
    """Map temporary event files to the cgroup path checked by custody.

    Returns
    -------
    CustodyEnvironment
        Default kernel operations with the fixture path resolver.
    """

    def map_fixture(descriptor: int) -> Path:
        """Return a cgroup-like path for the real received descriptor.

        Returns
        -------
        pathlib.Path
            Controlled path with the descriptor's real basename.
        """
        actual = Path(f"/proc/self/fd/{descriptor}").readlink()
        if actual.parent == temporary:
            return Path("/sys/fs/cgroup/fixture") / actual.name
        return actual

    return dc.replace(KERNEL, readlink=map_fixture)


def _assert_refused(registry: LeaseRegistry, tree: Path, child_pid: int) -> None:
    """Check rejected custody exits, creates no fence and restores cleanup."""
    waited, status = os.waitpid(child_pid, 0)
    assert waited == child_pid, "wait for the one custodian child"
    assert os.WIFEXITED(status), "custodian exits normally on rejection"
    assert os.waitstatus_to_exitcode(status) != 0, "rejected scope reports failure"
    assert not list(registry.directory.glob("*.pending")), "refusal left a pending link"
    assert registry.inspect(tree) is LeaseStatus.ACQUIRED, "refusal retained the lease"
    acquired, cleaner = registry.try_exclusive(tree)
    assert acquired is LeaseStatus.ACQUIRED, "cleaner sees a released lease"
    assert cleaner is not None, "cleaner obtains exclusive access"
    cleaner.release()


def _rejected_arm(
    tmp_path: Path,
    *,
    filenames: tuple[str, ...],
    contents: tuple[bytes, ...],
    access: int,
) -> None:
    """Send real SCM_RIGHTS handles and require a clean refusal outcome."""
    registry = LeaseRegistry(tmp_path / "registry")
    tree = tmp_path / "target"
    _, lease = registry.acquire_shared(tree)
    assert lease is not None, "the fixture needs an offered lock"
    streams = _opened_events(tmp_path, filenames, contents, access)
    process, child_pids = _tracking_process(_fixture_kernel(tmp_path))
    started = lease_custody.start_custodian(
        {}, registry.directory, lease.descriptors, process=process
    )
    peer = started.channel
    assert peer is not None, "custodian starts"
    assert started.failure is None, "successful start has no refusal category"
    peer.settimeout(3)

    try:
        with peer:
            socket.send_fds(peer, [b"arm"], [stream.fileno() for stream in streams])
            assert peer.recv(10) == b"", "a rejected scope must not be acknowledged"
    finally:
        for stream in streams:
            stream.close()
        lease.release()

    assert len(child_pids) == 1, "one real custodian was forked"
    _assert_refused(registry, tree, child_pids[0])


@pytest.mark.parametrize(
    ("filename", "content", "access"),
    [
        ("cgroup.events", b"populated 1\n", os.O_RDWR),
        ("cgroup.events", b"populated 0\n", os.O_RDONLY),
        ("events", b"populated 1\n", os.O_RDONLY),
    ],
    ids=["writable", "empty", "wrong-basename"],
)
def test_rejected_real_scope_handle_creates_no_fence(
    tmp_path: Path, filename: str, content: bytes, access: int
) -> None:
    """Writable, empty, and wrongly named scopes fail before acknowledgement."""
    _rejected_arm(
        tmp_path,
        filenames=(filename,),
        contents=(content,),
        access=access,
    )


def test_two_received_scope_descriptors_are_rejected(tmp_path: Path) -> None:
    """Two actual descriptor rights cannot authorize the arm packet."""
    _rejected_arm(
        tmp_path,
        filenames=("cgroup.events", "other.events"),
        contents=(b"populated 1\n", b"populated 1\n"),
        access=os.O_RDONLY,
    )
