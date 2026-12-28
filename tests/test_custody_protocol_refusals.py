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


def test_real_receiver_closes_the_rejected_copy(tmp_path: Path) -> None:
    """Observe the received right before the kernel adapter rejects its path."""
    observed: list[int] = []

    def observe_path(descriptor: int) -> Path:
        """Record the actual received number without changing its path.

        Returns
        -------
        pathlib.Path
            The link that the production validator would see.
        """
        observed.append(descriptor)
        return KERNEL.readlink(descriptor)

    events = tmp_path / "cgroup.events"
    events.write_bytes(b"populated 1\n")
    kernel = dc.replace(KERNEL, readlink=observe_path)
    sender, receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
    with sender, receiver, events.open("rb") as stream:
        socket.send_fds(sender, [b"arm"], [stream.fileno()])
        assert custody_protocol._received_scope(receiver, kernel) is None, (
            "a populated ordinary file cannot stand in for the cgroup"
        )
        (received,) = observed
        assert received != stream.fileno(), "SCM_RIGHTS creates a distinct copy"
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(received)
        assert stream.read() == b"populated 1\n", "the sender still owns its copy"


def test_real_receiver_accepts_its_own_populated_cgroup() -> None:
    """A genuine v2 events file passes the unchanged scope checks."""
    entries = Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines()
    paths = [Path(line[3:]) for line in entries if line.startswith("0::/")]
    if not paths or ".." in paths[0].parts:
        pytest.skip("the process has no visible unified cgroup")
    events = Path("/sys/fs/cgroup") / paths[0].relative_to("/") / "cgroup.events"
    if not os.access(events, os.R_OK):
        pytest.skip("the current cgroup has no readable events file")
    sender, receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
    with sender, receiver, events.open("rb") as stream:
        socket.send_fds(sender, [b"arm"], [stream.fileno()])
        received = custody_protocol._received_scope(receiver)
        assert received is not None, "a live cgroup must be accepted"
        with os.fdopen(received, "rb") as accepted:
            assert os.path.sameopenfile(accepted.fileno(), stream.fileno()), (
                "the accepted descriptor must still identify the offered cgroup"
            )
