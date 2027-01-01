"""Reject unsafe custody protocol inputs before acknowledging or fencing.

Exercise packet receipt, borrowed scope validation and descriptor cleanup
independently so a rejection cannot conceal a leaked right.
"""

import dataclasses as dc
import os
import socket
from pathlib import Path

import pytest
from test_lease_workflow_support import BARRIER_TIMEOUT

from rust_cleanup import custody_arm, lease_custody
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_policy import OfferKind


@pytest.mark.parametrize(
    "lock_descriptors",
    [(), tuple(range(3, 20)), (2,), (7, 7)],
    ids=["empty", "too-many", "reserved", "duplicate"],
)
def test_offer_bounds_and_duplicates_are_rejected(
    lock_descriptors: tuple[int, ...],
) -> None:
    """Invalid lock sets are refused before sockets or children are created."""
    result = lease_custody.start_custodian(
        OfferKind.ABSENT, Path("unused"), lock_descriptors
    )
    assert result.failure == "invalid-offer", (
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
        assert custody_arm.receive_scope_or_close_rights(control) is None, (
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
        result = custody_arm.receive_scope_or_close_rights(control, kernel)
    if result is not None:
        os.close(result)
    if flags == 0 and mode == os.O_RDONLY:
        assert result == received, "an intact arm transfers the descriptor"
    else:
        assert result is None, "unsafe scope rights cannot authorize custody"
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(received)


def test_receive_consumes_one_packet_without_validating_rights() -> None:
    """Raw receipt preserves the first payload and leaves the second queued."""
    sender, receiver = socket.socketpair(type=socket.SOCK_SEQPACKET)
    with sender, receiver:
        receiver.settimeout(BARRIER_TIMEOUT)
        socket.send_fds(sender, [b"bad"], [sender.fileno()])
        sender.sendall(b"next")
        packet, rights, flags = custody_arm._receive_arm(receiver)
        try:
            assert packet == b"bad", "return the original payload"
            assert not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC), "intact packet"
            assert len(rights) == 1, "receipt transfers the single right"
            assert os.path.samestat(os.fstat(rights[0]), os.fstat(sender.fileno())), (
                "the received descriptor remains open"
            )
            assert receiver.recv(4) == b"next", "consume exactly one packet"
        finally:
            for descriptor in rights:
                os.close(descriptor)


def test_validation_borrows_the_events_handle_even_on_failure() -> None:
    """The validator never closes its caller's descriptor."""
    from fault_support import fail_with_os_error

    kernel = dc.replace(KERNEL, readlink=fail_with_os_error("identity"))
    with socket.socket() as source:
        right = source.fileno()
        assert custody_arm._accept_arm(b"bad", [right], 0, kernel) is None, (
            "reject the envelope before reading the kernel"
        )
        with pytest.raises(OSError, match="identity"):
            custody_arm._accept_arm(b"arm", [right], 0, kernel)
        os.fstat(right)


def test_scope_query_failure_closes_the_received_right(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An exception during validation cannot leak a received right."""
    from fault_support import fail_with_os_error

    kernel = dc.replace(
        KERNEL,
        read_events=fail_with_os_error("events"),
        readlink=lambda _: Path("/sys/fs/cgroup/service/cgroup.events"),
        flags=lambda _: os.O_RDONLY,
    )
    with socket.socket() as control:
        right = os.dup(control.fileno())
        monkeypatch.setattr(custody_arm, "_receive_arm", lambda _: (b"arm", [right], 0))
        with pytest.raises(OSError, match="events"):
            custody_arm.receive_scope_or_close_rights(control, kernel)
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(right)


@pytest.mark.parametrize("failing", [0, 1], ids=["first-close", "second-close"])
def test_close_failure_does_not_strand_the_remaining_right(
    monkeypatch: pytest.MonkeyPatch, failing: int
) -> None:
    """A failed close, first or later, leaves no other right behind it."""
    with socket.socket() as control:
        held = os.dup(control.fileno())
        # Rights close in list order. A negative descriptor cannot be reused.
        rights = [held]
        rights.insert(failing, -1)
        monkeypatch.setattr(
            custody_arm, "_receive_arm", lambda _: (b"arm", list(rights), 0)
        )
        with pytest.raises(OSError, match="Bad file descriptor"):
            custody_arm.receive_scope_or_close_rights(control)
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(held)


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
        assert custody_arm.receive_scope_or_close_rights(receiver, kernel) is None, (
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
        received = custody_arm.receive_scope_or_close_rights(receiver)
        assert received is not None, "a live cgroup must be accepted"
        with os.fdopen(received, "rb") as accepted:
            assert os.path.sameopenfile(accepted.fileno(), stream.fileno()), (
                "the accepted descriptor must still identify the offered cgroup"
            )
