"""Reject unsafe custody protocol inputs before acknowledging or fencing."""

import dataclasses as dc
import os
import socket
from pathlib import Path

import pytest

from rust_cleanup import custody_protocol
from rust_cleanup.custody_environment import KERNEL


@pytest.mark.parametrize(
    "lock_descriptors",
    [(), tuple(range(3, 20)), (2,), (7, 7)],
    ids=["empty", "too-many", "reserved", "duplicate"],
)
def test_offer_bounds_and_duplicates_are_rejected(
    lock_descriptors: tuple[int, ...],
) -> None:
    """Invalid lock sets are refused before sockets or children are created."""
    assert not custody_protocol.offer_is_locally_valid({}, lock_descriptors), (
        "offer bounds must be rejected before creating custody"
    )


@pytest.mark.parametrize("flags", [0, socket.MSG_TRUNC, socket.MSG_CTRUNC])
def test_receive_rejects_multiple_or_truncated_rights_and_closes_them(
    monkeypatch: pytest.MonkeyPatch, flags: int
) -> None:
    """Every rejected received descriptor is closed before return."""
    first, second = os.pipe()
    monkeypatch.setattr(
        socket,
        "recv_fds",
        lambda *_args: (b"arm", [first, second], flags, None),
    )

    with socket.socket() as control:
        assert custody_protocol._received_scope(control) is None, (
            "multiple rights or truncated packets must be refused"
        )
    for descriptor in (first, second):
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)


@pytest.mark.parametrize(
    ("flags", "mode"),
    [
        (0, os.O_RDONLY),
        (socket.MSG_TRUNC, os.O_RDONLY),
        (socket.MSG_CTRUNC, os.O_RDONLY),
        (0, os.O_WRONLY),
    ],
    ids=["valid", "truncated-packet", "truncated-control", "writable"],
)
def test_single_scope_right(
    monkeypatch: pytest.MonkeyPatch, flags: int, mode: int
) -> None:
    """Only an intact read-only right may identify a populated scope."""
    kernel = dc.replace(
        KERNEL,
        readlink=lambda _fd: Path("/sys/fs/cgroup/service/cgroup.events"),
        flags=lambda _fd: mode,
        read_events=lambda _fd: b"populated 1\n",
    )
    with socket.socket() as control:
        received = os.dup(control.fileno())
        monkeypatch.setattr(
            socket, "recv_fds", lambda *_args: (b"arm", [received], flags, None)
        )
        result = custody_protocol._received_scope(control, kernel)
    if result is not None:
        os.close(result)
    if flags == 0 and mode == os.O_RDONLY:
        assert result == received, "an intact arm transfers the descriptor"
    else:
        assert result is None, "unsafe scope rights cannot authorize custody"
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(received)
