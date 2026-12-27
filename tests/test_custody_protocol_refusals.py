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


def test_receive_rejects_single_truncated_right_and_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Truncation cannot be acknowledged even with one otherwise valid fd."""
    read_fd, write_fd = os.pipe()
    monkeypatch.setattr(
        socket,
        "recv_fds",
        lambda *_args: (b"arm", [read_fd], socket.MSG_CTRUNC, None),
    )

    with socket.socket() as control:
        assert custody_protocol._received_scope(control) is None, (
            "a truncated right cannot authorize custody"
        )
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(read_fd)
    os.close(write_fd)


def test_receive_rejects_scope_that_passes_path_but_is_writable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The independent access-mode check gates the arm acknowledgement."""
    read_fd, write_fd = os.pipe()
    received = os.dup(read_fd)
    monkeypatch.setattr(
        socket,
        "recv_fds",
        lambda *_args: (b"arm", [received], 0, None),
    )
    kernel = dc.replace(
        KERNEL,
        readlink=lambda _fd: Path("/sys/fs/cgroup/service/cgroup.events"),
        flags=lambda _fd: os.O_WRONLY,
        read_events=lambda _fd: b"populated 1\n",
    )

    with socket.socket() as control:
        assert custody_protocol._received_scope(control, kernel) is None, (
            "writable events must not be acknowledged"
        )
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(received)
    os.close(read_fd)
    os.close(write_fd)
