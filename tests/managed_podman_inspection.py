"""Compare an exact synthetic absence packet without granting retirement.

A complete reply is a prerequisite for later live checks. Nothing in this
module can write a journal, grant a lease, start an engine or recover a case.
"""

import dataclasses
import json
import typing as typ

import managed_podman_contract as contract
import managed_podman_journal as journal
import managed_podman_worker as worker
from installed_contract import require

if typ.TYPE_CHECKING:
    import socket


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
        require(contract._hex(ticket.source, 40), "incomplete inspection source")
        require(contract._hex(ticket.attempt, 32), "incomplete inspection attempt")
        require(contract._hex(ticket.invocation, 32), "incomplete inspection worker")
        pins = (
            ticket.intent,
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

    def compare(self, channel: socket.socket, pid: int) -> None:
        """Require one exact packet from the connected worker.

        Supply the PID from the retained live handle. For example, even a
        successful existence check means the original object is still present.
        Comparing canonical bytes avoids interpreting ambiguous JSON at all.
        """
        worker._peer(channel, pid)
        expected = dataclasses.asdict(self) | {
            "kind": "synthetic-container-exists",
            "version": "5.8.9",
            "worker": pid,
            "exit": 1,
            "stdout": "",
            "stderr": "",
        }
        payload = json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
        require(len(payload) <= worker._MAX_PACKET, "oversized inspection query")
        worker._expect(channel, payload)
