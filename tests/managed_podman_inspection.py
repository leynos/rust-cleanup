"""Compare an exact synthetic absence packet without granting retirement.

A complete reply is a prerequisite for later live checks. Nothing in this
module can write a journal, grant a lease, start an engine or recover a case.
"""

import dataclasses
import hashlib
import json
import socket

import managed_podman_contract as contract
import managed_podman_journal as journal
import managed_podman_phases as phases
import managed_podman_worker as worker
from installed_contract import require


def _reply(channel: socket.socket, pid: int, value: object, turn: bytes) -> str:
    """Reject a second packet, including an empty one before a later reply.

    Returns
    -------
    str
        Digest of the exact bytes compared on this connection.
    """
    worker._peer(channel, pid)
    require(len(turn) == worker._TURN_SIZE, "invalid pilot release identifier")
    expected = json.dumps(value, sort_keys=True, separators=(",", ":")).encode() + turn
    require(len(expected) <= worker._MAX_PACKET, "oversized pilot reply")
    worker._expect(channel, expected)
    # On Linux an empty sequence packet looks like EOF. Ask for credentials
    # with no ancillary space so even that packet signals truncation.
    channel.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    data, control, flags, _ = channel.recvmsg(1)
    require(not (data or control or flags), "trailing pilot reply")
    return hashlib.sha256(expected).hexdigest()


def _check_ticket(ticket: worker.Ticket) -> None:
    """Check the common identity before either comparison reads the channel."""
    require(contract._hex(ticket.source, 40), "incomplete inspection source")
    require(contract._hex(ticket.attempt, 32), "incomplete inspection attempt")
    require(contract._hex(ticket.invocation, 32), "incomplete inspection worker")
    require(contract._hex(ticket.intent, 64), "incomplete inspection pin")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Query:
    """Independent input pins for one inspection of an original container."""

    ticket: worker.Ticket
    previous: str
    engine: str
    store: str
    image: str
    container: str
    generation: int

    def __post_init__(self) -> None:
        """Refuse incomplete identities and generations outside the journal."""
        ticket = self.ticket
        require(ticket.phase == "inspection", "wrong inspection phase")
        _check_ticket(ticket)
        pins = (
            self.previous,
            self.engine,
            self.store,
            self.image,
            self.container,
        )
        require(
            all(contract._hex(pin, 64) for pin in pins), "incomplete inspection pin"
        )
        require(
            type(self.generation) is int
            and 0 <= self.generation < len(journal._RETIREMENTS),
            "invalid inspection generation",
        )

    def compare(self, channel: socket.socket, pid: int, turn: bytes) -> None:
        """Require one exact packet from the connected worker.

        Supply the PID from the retained live handle. For example, even a
        successful existence check means the original object is still present.
        Comparing canonical bytes avoids interpreting ambiguous JSON at all.
        """
        expected = dataclasses.asdict(self) | {
            "kind": "synthetic-container-exists",
            "version": "5.8.9",
            "worker": pid,
            "exit": 1,
            "stdout": "",
            "stderr": "",
        }
        _reply(channel, pid, expected, turn)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Outputs:
    """Full identities obtained separately from the worker under test.

    The dynamic configuration, package and repository pins describe normalized
    manifests. Never infer the resulting image from its recipe alone.
    """

    base_image: str
    image: str
    configuration: str
    packages: str
    repositories: str
    container: str

    def __post_init__(self) -> None:
        """Keep a short identifier out of the synthetic reinspection oracle."""
        require(
            all(contract._hex(pin, 64) for pin in dataclasses.astuple(self)),
            "incomplete observed identity",
        )


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Independent administrative and source pins for the synthetic pilot."""

    executable: str
    configuration: str
    store: str
    uid: int
    base: str
    recipe: str
    context: str

    def __post_init__(self) -> None:
        """Require exact executable, private store and build input identities."""
        require(
            type(self.uid) is int and 0 < self.uid < 2**32 - 1,
            "invalid engine owner",
        )
        pins = dataclasses.asdict(self)
        del pins["uid"]
        require(
            all(contract._hex(pin, 64) for pin in pins.values()),
            "incomplete engine or image input",
        )

    def facts(self, phase: str, attempt: str, observed: Outputs) -> dict:
        """Project only the independent facts needed at this phase.

        Returns
        -------
        dict
            For example, creation binds the observed image, not just its tag.
        """
        require(phase in phases._PHASES, "unknown observation phase")
        require(contract._hex(attempt, 32), "different pilot label")
        if phase == "inputs":
            return {
                "executable": self.executable,
                "configuration": self.configuration,
                "store": self.store,
                "uid": self.uid,
                "rootless": True,
                "local": True,
                "version": "5.8.9",
                "runtime": "crun",
                "cgroup": "cgroupfs",
                "driver": "overlay",
            }
        if phase == "base":
            return {
                "platform": "linux/amd64",
                "base": self.base,
                "base_image": observed.base_image,
            }
        if phase == "derived":
            return {
                "base_image": observed.base_image,
                "recipe": self.recipe,
                "context": self.context,
                "image": observed.image,
                "configuration": observed.configuration,
                "packages": observed.packages,
                "repositories": observed.repositories,
                "volumes": [],
            }
        isolation = {
            "attempt": attempt,
            "name": "rc-pilot-" + attempt,
            "image": observed.image,
            "container": observed.container,
            "network": "none",
            "mounts": [],
            "privileged": False,
            "added_capabilities": [],
            "namespaces": ["cgroup", "ipc", "network", "pid", "user", "uts"],
        }
        if phase == "created":
            return isolation
        return isolation | {"pid1": "systemd", "exit": 0}


@dataclasses.dataclass(frozen=True, slots=True)
class Phase:
    """Bind one normalized reply to its controller ticket and exact prefix."""

    ticket: worker.Ticket
    previous: str

    def compare(
        self, channel: socket.socket, pid: int, facts: dict, turn: bytes
    ) -> str:
        """Check a fresh report against controller-owned expectations.

        For example, a valid phase with an earlier receipt cannot be replayed.
        Only the supervised composition establishes the source of these facts.

        Returns
        -------
        str
            Digest of the complete matching report.
        """
        _check_ticket(self.ticket)
        require(self.ticket.phase in phases._PHASES, "wrong pilot phase")
        require(contract._hex(self.previous, 64), "invalid previous receipt")
        binding = json.loads(self.ticket.message("facts", pid))
        return _reply(channel, pid, [binding, self.previous, facts], turn)
