"""Exercise real local peer identities separately from synthetic unit facts."""

import contextlib
import multiprocessing
import os
import signal
import socket
import typing as typ
import uuid
from pathlib import Path
from unittest import mock

import managed_capability_fixture as fixture
import managed_podman_limits as limits
import managed_podman_worker as worker
import pytest
from installed_lane_output import record
from managed_podman_inventory import coordinate
from managed_podman_phases import Chain
from test_managed_podman import _now
from test_managed_podman import intent as intent
from test_managed_podman import task as task
from test_managed_podman_inventory import _digest
from test_managed_podman_inventory import roster as roster
from test_managed_podman_phases import ORDER
from test_managed_podman_session import checkout as checkout

from rust_cleanup.custody_policy import ScopePopulation

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from multiprocessing.process import BaseProcess

    from managed_podman_session import _Case

_PROCESS_FIELDS = ("pid", "uid", "start_ticks", "cgroup")
_UNIT_FIELDS = ("InvocationID", "MainPID", "directory", "effective", "exit", "empty")
_CHANGES = [*_PROCESS_FIELDS, *_UNIT_FIELDS, "lost", "cancelled"]
_INVOCATION = "d" * 32
_SNAPSHOT = (
    f"MainPID=123\nInvocationID={_INVOCATION}"
    "\nControlGroup=/fixture\nActiveState=active"
)
_TICKET = worker.Ticket("a" * 40, "b" * 32, "c" * 64, "inputs", _INVOCATION)


def _client(
    address: bytes,
    controller: int,
    ticket: worker.Ticket = _TICKET,
    *,
    linger: bool = False,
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
            worker.probe(channel, controller, ticket)
        except (OSError, ValueError) as exc:
            raise SystemExit(11) from exc
    if linger:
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
        payload = _TICKET.message("release", pid)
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
                worker._expect(connection, _TICKET.message("observed", pid))
    assert not connection.recv(1), "unexpected response"


def _depart(address: bytes, pid: int) -> None:
    """Exit the controller process with a ready peer but no release packet."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.connect(address)
        worker._peer(channel, pid)
        worker._expect(channel, _TICKET.message("ready", pid))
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


@contextlib.contextmanager
def _attempt(
    checkout: Path, roster: tuple[Path, Path, dict], intent: dict
) -> cabc.Generator[tuple[_Case, Chain]]:
    """Keep the actual coordinating grant open for one synthetic phase.

    Yields
    ------
    tuple
        An admitted case and its new, live receipt chain.
    """
    path, _, value = roster
    record(path, value)
    pin = _digest(path)
    root = checkout / "observations"
    root.mkdir(mode=0o700)
    with (
        coordinate(checkout, lambda: (checkout, pin), _now) as owner,
        owner.provision(checkout) as case,
        case.open() as held,
    ):
        yield case, Chain(held, root, intent)


@pytest.mark.parametrize("phase", ORDER)
def test_admission_spent(
    checkout: Path, roster: tuple[Path, Path, dict], intent: dict, phase: str
) -> None:
    """A failed creation cannot be retried or borrow a later operation."""
    with (
        _attempt(checkout, roster, intent) as (case, chain),
        mock.patch.object(limits, "capacity") as capacity,
    ):
        for name in ORDER[: ORDER.index(phase)]:
            chain.advance(name, lambda: "c" * 64)
        admissions = []

        def create() -> str:
            """Represent uncertain creation after observing actual admission.

            Raises
            ------
            TimeoutError
                The simulated start reply was lost.
            """
            admissions.append(worker.Admission(case, chain, intent["source"], phase))
            with pytest.raises(ValueError, match="outside worker dispatch"):
                worker.Admission(case, chain, intent["source"], phase)
            raise TimeoutError

        with pytest.raises(TimeoutError):
            chain.advance(phase, create)
        capacity.assert_called_once()
        with pytest.raises(ValueError, match="expired worker dispatch"):
            admissions[0].verify()
        with pytest.raises(ValueError, match="spent"):
            chain.advance(phase, create)
        assert chain.held.pending() == (chain.attempt,), "lost uncertain creation"


@pytest.mark.parametrize("change", _CHANGES)
def test_recheck(tmp_path: Path, change: str) -> None:
    """Every fresh observation must still agree with the original binding."""
    values = fixture.properties(_SNAPSHOT)
    process = {
        "pid": 123,
        "uid": os.geteuid(),
        "start_ticks": "2",
        "cgroup": "/fixture",
        "unit": values,
    }
    info = tmp_path.stat()
    scope = {"path": str(tmp_path), "device": info.st_dev, "inode": info.st_ino}
    with (
        contextlib.ExitStack() as stack,
        mock.patch.object(fixture, "_process", return_value=(12, process)) as inspect,
        mock.patch.object(fixture, "_scope", return_value=(13, scope)),
        mock.patch.object(fixture, "_poll", return_value=False) as poll,
        mock.patch.object(
            fixture, "_population", return_value=ScopePopulation.POPULATED
        ) as population,
        mock.patch.object(
            limits, "effective", return_value={"pids.max": "256"}
        ) as applied,
    ):
        snapshot = mock.Mock(return_value=_SNAPSHOT)
        original = worker.Worker(stack, snapshot)
        original.verify()
        match change:
            case "InvocationID" | "MainPID":
                snapshot.return_value = _SNAPSHOT.replace(values[change], "1234")
            case "directory":
                scope["inode"] += 1
            case "effective":
                applied.return_value = {"pids.max": "300"}
            case "exit":
                poll.return_value = True
            case "lost":
                original.boundaries = ()
            case "cancelled":
                original.cancelled = True
            case "empty":
                population.return_value = ScopePopulation.EMPTY
            case _:
                inspect.return_value = (14, process | {change: "different"})
        with pytest.raises(ValueError, match=r"pilot|worker|fixture"):
            original.verify()


def _bind(
    stack: contextlib.ExitStack, root: Path, pid: int | None
) -> tuple[worker.Worker, mock.Mock]:
    """Use the actual child process with a synthetic service boundary.

    Returns
    -------
    tuple
        The original worker and controllable population reader.
    """
    raw = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8")
    membership = raw.strip().removeprefix("0::")
    snapshot = _SNAPSHOT.replace("/fixture", membership).replace(
        "MainPID=123", f"MainPID={pid}"
    )
    info = root.stat()
    scope = {"path": str(root), "device": info.st_dev, "inode": info.st_ino}
    stack.enter_context(mock.patch.object(fixture, "_scope", return_value=(17, scope)))
    population = stack.enter_context(
        mock.patch.object(
            fixture, "_population", return_value=ScopePopulation.POPULATED
        )
    )
    stack.enter_context(mock.patch.object(limits, "effective", return_value={}))
    pilot = worker.Worker(stack, lambda: snapshot)
    pilot.boundaries = (*pilot.boundaries, (18, scope))
    return pilot, population


def _ticket(operation: worker.Admission, condition: str) -> worker.Ticket:
    """Bind a probe even to a stale source, so the controller must refuse it.

    Returns
    -------
    worker.Ticket
        The agreed frame identity before inspecting current evidence.
    """
    if condition == "source":
        operation.source = "0" * 40
    if condition == "journal":
        operation.chain.digest = "0" * 64
    return worker.Ticket(
        operation.source,
        operation.chain.attempt,
        operation.chain.digest,
        "inputs",
        _INVOCATION,
    )


def _release(
    pilot: worker.Worker,
    operation: worker.Admission,
    peer: tuple[socket.socket, BaseProcess],
    condition: str,
) -> None:
    """Check the actual outcome, including refusal before delivery.

    Raises
    ------
    ValueError
        Propagate refused observations after confirming the worker outcome.
    """
    channel, child = peer
    try:
        pilot.release(channel, operation)
    except ValueError:
        child.join(10)
        assert child.exitcode == 11, "released despite stale evidence"
        raise
    assert condition not in {"stale", "source", "journal"}, "released a stale probe"
    with pytest.raises(ValueError, match="spent worker"):
        pilot.release(channel, operation)
    if condition == "cancel":
        pilot.cancel()
    child.join(10)
    expected = -signal.SIGTERM if condition == "cancel" else 0
    assert child.exitcode == expected, "worker not retired"


@pytest.mark.parametrize(
    "condition",
    ["ok", "lost", "occupied", "missing", "cancel", "stale", "source", "journal"],
)
def test_handover(
    checkout: Path, roster: tuple[Path, Path, dict], intent: dict, condition: str
) -> None:
    """Only acknowledged and positively retired probes may record a phase."""
    with (
        _attempt(checkout, roster, intent) as (case, chain),
        mock.patch.object(limits, "capacity"),
        contextlib.ExitStack() as stack,
    ):
        root = chain.root

        def run() -> str:
            """Attempt a single probe of an ephemeral process.

            Returns
            -------
            str
                A synthetic digest, accepted only after retirement.
            """
            operation = worker.Admission(case, chain, intent["source"], "inputs")
            if condition == "lost":
                return "e" * 64
            ticket = _ticket(operation, condition)
            server = stack.enter_context(
                socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            )
            address = b"\0trial-" + uuid.uuid4().hex.encode()
            server.bind(address)
            server.listen(1)
            server.settimeout(15)
            child = multiprocessing.get_context("spawn").Process(
                target=_client,
                args=(address, os.getpid(), ticket),
                kwargs={"linger": condition == "cancel"},
            )
            child.start()
            try:
                channel = stack.enter_context(server.accept()[0])
                pilot, population = _bind(stack, root, child.pid)
                with pytest.raises(ValueError, match="retirement unknown"):
                    pilot.retired()
                if condition == "stale":
                    roster[0].write_bytes(b"{}")
                _release(pilot, operation, (channel, child), condition)
                if condition == "missing":
                    pilot.boundaries = ()
                empty = ScopePopulation.EMPTY
                last = ScopePopulation.POPULATED if condition == "occupied" else empty
                population.configure_mock(side_effect=[empty, last])
                return "e" * 64
            finally:
                _reap(child)

        if condition == "ok":
            chain.advance("inputs", run)
            assert tuple(chain.history) == ("inputs",), "missing handover"
        else:
            refusal = r"pilot|inventory|boundary|retirement unknown"
            with pytest.raises(ValueError, match=refusal):
                chain.advance("inputs", run)
            assert chain.spent, "reusable operation"
            assert not chain.history, "unexpected history"
            assert not list(root.iterdir()), "published uncertain observation"
