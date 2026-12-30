"""Exercise pilot transport with real local peers and no engine command."""

import multiprocessing
import os
import signal
import socket
import typing as typ
import uuid
from unittest import mock

import managed_podman_worker as worker
import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import contextlib
    from multiprocessing.process import BaseProcess

_INVOCATION = "d" * 32
_TURN = b"t" * 16
_TICKET = worker.Ticket("a" * 40, "b" * 32, "c" * 64, "inputs", _INVOCATION)


def _client(
    address: bytes,
    controller: int,
    ticket: worker.Ticket = _TICKET,
    *,
    condition: str = "ok",
) -> None:
    """Acknowledge only the agreed packet.

    Raises
    ------
    SystemExit
        Exit with a distinct status when the channel refuses the release.
    """
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.connect(address)
        try:
            if condition == "reply":
                worker._peer(channel, controller)
                worker._send(channel, ticket.message("ready", os.getpid()))
                worker.read_release(channel, ticket)
                return
            worker.probe(channel, controller, ticket)
        except (OSError, ValueError) as exc:
            raise SystemExit(11) from exc
    if condition == "cancel":
        signal.pause()


def _reap(child: BaseProcess) -> None:
    """Reap only the test child, even when an observation fails."""
    if child.is_alive():
        child.kill()
        child.join(5)
    child.close()


def _exchange(connection: socket.socket, pid: int, change: str) -> None:
    """Send a single correct or deliberately mismatched probe frame."""
    worker._peer(connection, pid)
    if change != "peer":
        worker._expect(connection, _TICKET.message("ready", pid))
        payload = _TICKET.message("release", pid) + _TURN
        match change:
            case "closed":
                connection.shutdown(socket.SHUT_WR)
            case "truncated":
                connection.sendall(payload[:-1])
            case "extra":
                connection.sendall(payload + b"x" * 1024)
            case "replay":
                connection.sendall(_TICKET.message("ready", pid))
            case "intent":
                connection.sendall(payload.replace(b"c" * 64, b"e" * 64))
            case _:
                worker._send(connection, payload)
                worker._expect(connection, _TICKET.message("observed", pid) + _TURN)
    assert not connection.recv(1), "unexpected response"


def _depart(address: bytes, pid: int, *, release: bool = False) -> None:
    """Exit before or just after sending release without receiving a reply."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.connect(address)
        worker._peer(channel, pid)
        worker._expect(channel, _TICKET.message("ready", pid))
        if release:
            worker._send(channel, _TICKET.message("release", pid) + _TURN)
        os._exit(11)


@pytest.mark.parametrize(
    "change",
    ["none", "peer", "closed", "truncated", "extra", "replay", "intent", "death"],
)
def test_channel(change: str) -> None:
    """A fresh connection identifies the actual child, unlike a pre-fork pair."""
    address = b"\0pilot-" + uuid.uuid4().hex.encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
        server.bind(address)
        server.listen(1)
        server.settimeout(15)
        controller = os.getpid() if change != "peer" else 1
        child = multiprocessing.get_context("spawn").Process(
            target=_depart if change == "death" else _client, args=(address, controller)
        )
        child.start()
        try:
            connection, _ = server.accept()
            with connection:
                pid = child.pid
                assert pid is not None, "no worker"
                if change == "death":
                    with pytest.raises(ValueError, match="wrong pilot packet"):
                        worker.probe(connection, pid, _TICKET)
                else:
                    _exchange(connection, pid, change)
            child.join(10)
            expected = 0 if change == "none" else 11
            assert child.exitcode == expected, "wrong worker outcome"
        finally:
            _reap(child)


def test_duplicate_delays_eof() -> None:
    """A retained duplicate hides EOF but cannot turn timeout into release."""
    controller, probe = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with controller, probe, controller.dup() as copy:
        controller.close()
        with mock.patch.object(worker, "_TIMEOUT", 0.2), pytest.raises(TimeoutError):
            worker.probe(probe, os.getpid(), _TICKET)
        copy.settimeout(1)
        worker._expect(copy, _TICKET.message("ready", os.getpid()))
        assert not copy.recv(1), "a retained copy received an acknowledgement"


def test_exit_after_send() -> None:
    """Delivery precedes controller loss even when the reply cannot arrive."""
    address = b"\0sent-" + uuid.uuid4().hex.encode()
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
        server.bind(address)
        server.listen(1)
        server.settimeout(15)
        child = multiprocessing.get_context("spawn").Process(
            target=_depart, args=(address, os.getpid()), kwargs={"release": True}
        )
        child.start()
        try:
            channel, _ = server.accept()
            send = worker._send
            observed = []

            def deliver(peer: socket.socket, payload: bytes) -> None:
                """Wait for the original controller exit before replying."""
                if payload == _TICKET.message("observed", os.getpid()) + _TURN:
                    child.join(10)
                    assert child.exitcode == 11, "controller still present"
                    observed.append(payload)
                send(peer, payload)

            assert child.pid is not None, "missing controller"
            with (
                channel,
                mock.patch.object(worker, "_send", side_effect=deliver),
                pytest.raises(BrokenPipeError),
            ):
                worker.probe(channel, child.pid, _TICKET)
            assert len(observed) == 1, "missing or repeated delivery"
        finally:
            _reap(child)


def connect_probe(
    stack: contextlib.ExitStack,
    ticket: worker.Ticket,
    condition: str,
    *,
    client: cabc.Callable[..., None] = _client,
) -> tuple[socket.socket, BaseProcess]:
    """Start a scoped local worker with a single connected endpoint.

    Returns
    -------
    tuple
        A channel and child kept until the test closes its stack.
    """
    server = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET))
    address = b"\0trial-" + uuid.uuid4().hex.encode()
    server.bind(address)
    server.listen(1)
    server.settimeout(15)
    child = multiprocessing.get_context("spawn").Process(
        target=client,
        args=(address, os.getpid(), ticket),
        kwargs={"condition": condition},
    )
    child.start()
    stack.callback(_reap, child)
    return stack.enter_context(server.accept()[0]), child
