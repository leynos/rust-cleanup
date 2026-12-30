"""Bind a single harmless pilot handshake to original controller observations.

The connected Linux sockets and process observations share one PID and UID
namespace. No command, path or executable is selected by a packet. The only
worker action here is to acknowledge one matching release and exit.
"""

import contextlib
import dataclasses
import json
import os
import select
import signal
import socket
import struct
import typing as typ
from pathlib import Path

import managed_capability_fixture as fixture
import managed_podman_inventory as inventory
import managed_podman_journal as journal
import managed_podman_limits as limits
import managed_podman_phases as phases
from installed_contract import require

from rust_cleanup.custody_policy import ScopePopulation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from managed_podman_session import _Case

_MAX_PACKET = 1024
_TURN_SIZE = 16
_PEER = struct.Struct("iII")
_TIMEOUT = 5.0


def _peer(channel: socket.socket, pid: int) -> None:
    """Require kernel credentials captured at connect, never a claimed PID."""
    require(
        channel.family == socket.AF_UNIX and channel.type == socket.SOCK_SEQPACKET,
        "wrong pilot channel",
    )
    actual = channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
    require(
        _PEER.unpack(actual) == (pid, os.geteuid(), os.getegid()),
        "different pilot peer",
    )
    require(not channel.get_inheritable(), "inherited pilot channel")
    channel.settimeout(_TIMEOUT)


def _expect(channel: socket.socket, payload: bytes) -> None:
    """Reject truncation, ancillary data, stale phases and controller EOF."""
    require(_packet(channel) == payload, "wrong pilot packet")


def _packet(channel: socket.socket) -> bytes:
    """Receive one complete frame without accepting ancillary information.

    Returns
    -------
    bytes
        The frame, including any release identifier.
    """
    packet, ancillary, flags, _ = channel.recvmsg(_MAX_PACKET)
    require(not flags and not ancillary, "wrong pilot packet")
    return packet


def _send(channel: socket.socket, payload: bytes) -> None:
    """Use one bounded packet; never retry a possibly delivered release."""
    require(len(payload) <= _MAX_PACKET, "oversized pilot packet")
    require(channel.send(payload) == len(payload), "incomplete pilot packet")


@dataclasses.dataclass(frozen=True, slots=True)
class Ticket:
    """Bind an intent and phase to a fresh, single-use service invocation."""

    source: str
    attempt: str
    intent: str
    phase: str
    invocation: str

    def message(self, operation: str, worker: int) -> bytes:
        """Include both ends' agreed worker identity in every direction.

        Returns
        -------
        bytes
            A deterministic packet, for example the worker's ready message.
        """
        return json.dumps(
            [operation, worker, *dataclasses.astuple(self)], separators=(",", ":")
        ).encode("ascii")


def read_release(channel: socket.socket, ticket: Ticket) -> bytes:
    """Read a release addressed to this process only.

    Returns
    -------
    bytes
        The controller's fixed-width identifier for this one release.
    """
    data = _packet(channel)
    require(
        data[:-_TURN_SIZE] == ticket.message("release", os.getpid()),
        "wrong pilot packet",
    )
    return data[-_TURN_SIZE:]


def probe(channel: socket.socket, controller: int, ticket: Ticket) -> bytes:
    """Acknowledge a matching release exactly once and close the connection.

    Returns
    -------
    bytes
        The same release identifier required for the subsequent report.
    """
    with channel:
        _peer(channel, controller)
        worker = os.getpid()
        _send(channel, ticket.message("ready", worker))
        turn = read_release(channel, ticket)
        _send(channel, ticket.message("observed", worker) + turn)
        return turn


@dataclasses.dataclass(slots=True)
class Admission:
    """Bind the original active case to one spent chain operation."""

    case: _Case
    chain: phases.Chain
    source: str
    phase: str

    claimed: bool = dataclasses.field(default=False, init=False)

    observed: Worker | None = dataclasses.field(default=None, init=False)
    creation: phases.Creation | None = dataclasses.field(default=None, init=False)

    def finish(self) -> None:
        """Prevent receipt publication before positive original retirement.

        Raises
        ------
        ValueError
            No confirmed release is bound to this attempt.
        """
        if self.observed is None:
            message = "unobserved pilot worker"
            raise ValueError(message)
        self.observed.retired()
        require(not self.observed.cancelled, "cancelled pilot worker")
        self.verify()

    def begin(self) -> None:
        """Consume the dispatch before checking capacity or starting a worker.

        An initial refusal leaves the phase spent and no current admission.
        Restoring a resource later cannot revive that dispatch.
        """
        require(self.chain.dispatching == self.phase, "outside worker dispatch")
        self.chain.dispatching = None
        self._validate()
        self.chain.current_worker = self

    def verify(self) -> None:
        """Recheck a live admission before release.

        Reading the journal remembers observed names in memory so that a
        later check can reject a missing record. It grants no new dispatch.
        """
        require(self.chain.current_worker is self, "expired worker dispatch")
        self._validate()

    def _validate(self) -> None:
        """Recheck journal, source, capacity and the current case authority.

        Raises
        ------
        TypeError
            The case lacks a live coordinating grant.
        """
        owner = self.case.owner
        if not isinstance(owner, inventory._Coordinator):
            message = "unbound pilot coordinator"
            raise TypeError(message)
        held = self.chain.held
        require(
            self.chain.spent and held.directory == self.case.verify_anchor(),
            "unbound pilot attempt",
        )
        if self.phase == "inspection":
            require(
                tuple(self.chain.history) == phases._PHASES, "incomplete pilot history"
            )
        else:
            phases.require_next(tuple(self.chain.history), self.phase)
        self.chain._check(held)
        value, digest = held._read_intent(self.chain.attempt)
        require(
            value["source"] == self.source and digest == self.chain.digest,
            "different pilot source",
        )
        journal._lease(held.root, owner.clock(), recovery=False)
        held.pending()
        held.require_capacity(held.expected)
        roots = owner.cases[self.case.folder.path.parent]
        limits.capacity(
            owner.grant.pin[0],
            (*roots, held.root, self.chain.root, owner.directory.path),
        )
        self.case.verify_anchor()


class Worker:
    """Acquire the poller and handles for a process and its service boundary."""

    def __init__(
        self,
        stack: contextlib.ExitStack,
        snapshot: cabc.Callable[[], str],
        *,
        companions: tuple[str, ...] = (),
    ) -> None:
        """Bind the already started worker without inferring engine authority."""
        self._poller = stack.enter_context(select.epoll())
        self._lost = False
        self._handles: list[int] = []

        def retain(descriptor: int) -> None:
            """Register before observing a new handle or delegating cleanup."""
            try:
                self._poller.register(descriptor, select.EPOLLIN)
            except BaseException:
                self._lost = True
                os.close(descriptor)
                raise
            stack.callback(self._close, descriptor)
            self._handles.append(descriptor)

        self.cancelled = False
        self.snapshot = snapshot
        self.spent = False
        values = fixture.properties(snapshot())
        self.pidfd, self.process = fixture._process(
            stack, values, os.geteuid(), retain=retain
        )
        events, original = fixture._scope(stack, values["ControlGroup"], retain=retain)
        self.boundaries: tuple[tuple[int, dict], ...] = (
            (events, original),
            *(fixture._scope(stack, name, retain=retain) for name in companions),
        )
        self._original = self.boundaries
        self.applied = limits.effective(Path(original["path"]))

    def _refresh_registration(self, descriptor: int) -> None:
        """Refresh only a retained slot, permanently recording any loss.

        Raises
        ------
        ValueError
            The descriptor no longer names the registered open description.
        """
        try:
            self._poller.modify(descriptor, select.EPOLLIN)
        except (OSError, ValueError) as error:
            self._lost = True
            message = "lost pilot handle"
            raise ValueError(message) from error

    def _close(self, descriptor: int) -> None:
        """Release each surviving original even if a different slot was lost."""
        try:
            self._refresh_registration(descriptor)
        except ValueError:
            return
        os.close(descriptor)

    def _check_handles(self) -> None:
        """Latch any observed loss, including reordered or omitted slots."""
        current = [self.pidfd, *(fd for fd, _ in self.boundaries)]
        if current != self._handles or self.boundaries is not self._original:
            self._lost = True
        require(not self._lost, "lost pilot handle")
        for descriptor in current:
            self._refresh_registration(descriptor)

    def _refresh_and_poll(self) -> bool:
        """Latch registration loss before polling the original worker.

        Returns
        -------
        bool
            Whether the worker has exited. A lost registration raises before
            the poll and permanently disqualifies this worker.
        """
        self._check_handles()
        return fixture._poll(self.pidfd)

    def verify(self) -> None:
        """Refresh registrations before polling the original process and unit.

        Any detected registration loss stays latched. Even restoration of
        the original handle cannot make the worker releasable again.
        """
        require(not self._refresh_and_poll(), "pilot worker already exited")
        values = fixture.properties(self.snapshot())
        require(values == self.process["unit"], "different pilot invocation")
        with contextlib.ExitStack() as temporary:
            _, live = fixture._process(temporary, values, os.geteuid())
            for key in ("pid", "start_ticks", "uid", "cgroup"):
                require(live[key] == self.process[key], "different pilot worker")
        require(self.boundaries is self._original, "missing pilot boundary")
        require(
            self.process["cgroup"] == values["ControlGroup"], "nested pilot membership"
        )
        limits.worker_capacity(Path(self.boundaries[0][1]["path"]), self.process["pid"])
        for events, scope in self.boundaries:
            fixture._same_scope(scope)
            require(
                fixture._population(events, scope) is ScopePopulation.POPULATED,
                "unpopulated pilot boundary",
            )
            require(
                limits.effective(Path(scope["path"])) == self.applied,
                "changed worker limits",
            )
        require(not self._refresh_and_poll(), "pilot worker already exited")
        require(not self.cancelled, "cancelled pilot worker")

    def release(self, channel: socket.socket, operation: Admission) -> bytes:
        """Consume this attempt even if observation is lost after packet delivery.

        Returns
        -------
        bytes
            Fresh identifier for matching the report on this connection.
        """
        require(
            not self.cancelled and not self.spent and not operation.claimed,
            "spent worker",
        )
        operation.claimed = True
        self.spent = True
        ticket = Ticket(
            operation.source,
            operation.chain.attempt,
            operation.chain.digest,
            operation.phase,
            self.process["unit"]["InvocationID"],
        )
        pid = self.process["pid"]
        with channel:
            _peer(channel, pid)
            _expect(channel, ticket.message("ready", pid))
            operation.verify()
            self.verify()
            self._check_handles()
            turn = os.urandom(_TURN_SIZE)
            _send(channel, ticket.message("release", pid) + turn)
            _expect(channel, ticket.message("observed", pid) + turn)
            operation.observed = self
            return turn

    def cancel(self) -> None:
        """Request cancellation only through this worker's retained pidfd."""
        self.cancelled = True
        if not self._refresh_and_poll():
            self._check_handles()
            signal.pidfd_send_signal(self.pidfd, signal.SIGTERM)

    def retired(self) -> None:
        """Require positive exit and every original boundary empty, even on error."""
        require(self._refresh_and_poll(), "worker retirement unknown")
        fixture._empty(list(self.boundaries))
        self._check_handles()
