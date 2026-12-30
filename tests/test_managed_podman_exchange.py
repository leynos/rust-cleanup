"""Check that only a released synthetic worker can supply its own report."""

import contextlib
import dataclasses
import json
import os
import signal
import socket
import typing as typ
from unittest import mock

import managed_podman_exchange as exchange
import managed_podman_limits as limits
import managed_podman_worker as worker
import pytest
from test_managed_podman import intent as intent
from test_managed_podman import task as task
from test_managed_podman_channel import connect_probe
from test_managed_podman_inspection import _REPORTS
from test_managed_podman_inventory import roster as roster
from test_managed_podman_limits import admitted as admitted
from test_managed_podman_limits import hierarchy as hierarchy
from test_managed_podman_limits import release_limits as release_limits
from test_managed_podman_session import checkout as checkout
from test_managed_podman_worker import _attempt, _bind, _ticket

from rust_cleanup.custody_policy import ScopePopulation

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from managed_podman_phases import Chain
    from managed_podman_series import Series


@dataclasses.dataclass(frozen=True, slots=True)
class Sender:
    """An independent report producer with no controller or journal access."""

    previous: str
    facts: dict

    def __call__(
        self, address: bytes, controller: int, ticket: worker.Ticket, *, condition: str
    ) -> None:
        """Use the normal handshake and preserve one endpoint until reporting."""
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
            channel.connect(address)
            binding = json.loads(ticket.message("facts", os.getpid()))
            data = json.dumps(
                self.facts
                | {"ticket": dataclasses.asdict(ticket), "worker": os.getpid()}
                if ticket.phase == "inspection"
                else [binding, self.previous, self.facts],
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            if condition == "early":
                worker._peer(channel, controller)
                worker._send(channel, ticket.message("ready", os.getpid()))
                worker._send(channel, ticket.message("observed", os.getpid()))
                worker._send(channel, data)
                worker.read_release(channel, ticket)
                return
            turn = worker.probe(channel.dup(), controller, ticket)
            if condition == "wrong-turn":
                turn = bytes([turn[0] ^ 1]) + turn[1:]
            if condition != "unbound":
                data += turn
            _report(channel, data, condition)
            if condition == "signalled":
                signal.raise_signal(signal.SIGTERM)


def _report(channel: socket.socket, data: bytes, condition: str) -> None:
    """Emit a report or inject one selected fault after the real release."""
    if condition in {"missing", "swallowed"}:
        return
    if condition == "empty":
        channel.send(b"")
    if condition == "truncated":
        data = data[:-1]
    if condition == "ancillary":
        socket.send_fds(channel, [data], [channel.fileno()])
        return
    channel.sendall(data)
    if condition == "duplicate":
        channel.sendall(data)
    if condition == "held":
        signal.pause()
    if condition == "failed":
        os._exit(4)


@pytest.mark.parametrize(
    "condition",
    [
        "ok",
        "early",
        "unbound",
        "wrong-turn",
        "lost-before-wait",
        "missing",
        "swallowed",
        "empty",
        "truncated",
        "duplicate",
        "ancillary",
        "held",
        "failed",
        "signalled",
        "previous",
        "engine",
    ],
)
def test_live_report(
    checkout: Path,
    roster: tuple[Path, Path, dict],
    intent: dict,
    release_limits: tuple[str, Path],
) -> None:
    """A released child must finish its report, close its endpoint and exit."""
    condition, group = release_limits
    with (
        _attempt(checkout, roster, intent) as (case, chain),
        mock.patch.object(limits, "capacity"),
        contextlib.ExitStack() as stack,
    ):

        def run() -> str:
            """Observe the first worker through its actual socket and pidfd.

            Returns
            -------
            str
                Digest of the matching report on successful retirement.

            Raises
            ------
            ValueError
                A report failed verification outside the swallowed-error control.
            """
            operation = worker.Admission(case, chain, intent["source"], "inputs")
            operation.begin()
            ticket = _ticket(operation, condition)
            facts = _REPORTS["inputs"]
            previous = "0" * 64 if condition == "previous" else chain.digest
            sender = Sender(
                previous, facts | {"local": False} if condition == "engine" else facts
            )
            pair, child = connect_probe(stack, ticket, condition, client=sender)
            pilot, population = _bind(stack, group, child.pid, condition)
            population.configure_mock(
                side_effect=[
                    ScopePopulation.POPULATED,
                    ScopePopulation.POPULATED,
                    ScopePopulation.EMPTY,
                    ScopePopulation.EMPTY,
                ]
            )
            _arrange(stack, pilot, condition)
            try:
                return exchange.receive(pilot, pair, operation, facts)
            except ValueError:
                if condition in {"signalled", "early", "swallowed"}:
                    child.join(5)
                if condition == "signalled":
                    assert child.exitcode == -signal.SIGTERM, "missing signal exit"
                if condition == "early":
                    assert child.exitcode == 0, "peer missed the release packet"
                if condition == "swallowed":
                    assert child.exitcode == 0, "missing positive child exit"
                    return "f" * 64
                raise

        if condition == "ok":
            chain.advance("inputs", run)
            assert tuple(chain.history) == ("inputs",), "missing phase"
        else:
            error = TimeoutError if condition == "held" else ValueError
            expected = {"signalled": "^failed pilot child$"}.get(
                condition, "pilot|timed out"
            )
            with pytest.raises(error, match=expected):
                chain.advance("inputs", run)
            _refused(chain)
        assert chain.held.pending() == (chain.attempt,), "lost pending attempt"


def _refused(chain: Chain) -> None:
    """Require the initial exchange to remain spent without publication."""
    assert chain.spent, "reusable partial operation"
    assert not chain.history, "accepted partial worker"
    assert not os.path.lexists(chain.root / "inputs.json"), "unexpected receipt"
    retry = mock.Mock(side_effect=AssertionError("retried refused exchange"))
    with pytest.raises(ValueError, match="spent pilot operation"):
        chain.advance("inputs", retry)
    retry.assert_not_called()


def _lose_registration(stack: contextlib.ExitStack, pilot: worker.Worker) -> None:
    """Withdraw the original registration only after positive exit readiness."""
    poll = exchange.fixture._poll

    def withdraw(
        descriptor: int, milliseconds: int = 0, *, evidence: dict | None = None
    ) -> bool:
        """Disallow consuming status through a handle with lost evidence.

        Returns
        -------
        bool
            The actual kernel readiness result.
        """
        ready = poll(descriptor, milliseconds, evidence=evidence)
        if ready and milliseconds:
            assert descriptor == pilot.pidfd, "unexpected process poll"
            pilot._poller.unregister(descriptor)
            stack.callback(os.close, descriptor)
            stack.enter_context(
                mock.patch.object(
                    os,
                    "waitid",
                    side_effect=AssertionError("wait with lost registration"),
                )
            )
        return ready

    stack.enter_context(mock.patch.object(exchange.fixture, "_poll", withdraw))


def _await_early_peer(stack: contextlib.ExitStack, pilot: worker.Worker) -> None:
    """Leave status unconsumed while waiting for all preliminary packets."""
    send = worker._send

    def delivered(channel: socket.socket, packet: bytes) -> None:
        """Require a clean peer exit before reading its early reply."""
        send(channel, packet)
        assert exchange.fixture._poll(pilot.pidfd, 5000), "peer still running"

    stack.enter_context(mock.patch.object(worker, "_send", delivered))


def _arrange(stack: contextlib.ExitStack, pilot: worker.Worker, condition: str) -> None:
    """Install only the requested controller-side intervention."""
    if condition == "early":
        _await_early_peer(stack, pilot)
    if condition == "lost-before-wait":
        _lose_registration(stack, pilot)
    if condition == "held":
        stack.enter_context(mock.patch.object(worker, "_TIMEOUT", 0.5))


def refuse_substitution(
    trial: Series, start: cabc.Callable[[str], tuple[worker.Worker, socket.socket]]
) -> None:
    """Substitute the result only after the original peer has completed."""
    receive = exchange.receive

    def altered(
        *args: *tuple[worker.Worker, socket.socket, worker.Admission, dict],
    ) -> str:
        """Change one digit without changing the admitted result.

        Returns
        -------
        str
            A different, well-formed creation report.
        """
        report = receive(*args)
        return ("1" if report[0] == "0" else "0") + report[1:]

    chain = trial.chain
    with (
        mock.patch.object(exchange, "receive", altered),
        pytest.raises(ValueError, match="wrong creation report"),
    ):
        trial.advance("created", start)
    assert chain.spent, "restored the phase chain"
    assert trial.spent, "restored the series"
    assert chain.held.pending() == (chain.attempt,), "lost pending intent"
    assert chain.object_id is None, "accepted the object"
    assert "created" not in chain.history, "accepted the phase"
    for directory in (chain.root, chain.held.root / chain.attempt):
        assert not os.path.lexists(directory / "created.json"), directory
    for phase in ("created", "lifecycle"):
        with pytest.raises(ValueError, match="spent pilot series"):
            trial.advance(phase, start)
