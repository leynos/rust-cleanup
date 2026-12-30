"""Connect synthetic worker reports to the original live pilot chain.

The sole result is a tested transition, never a reusable admission token.
Independent fixture observations stand in for unavailable native inspection.
"""

import dataclasses
import typing as typ

import managed_podman_exchange as exchange
import managed_podman_inspection as inspection
import managed_podman_journal as journal
import managed_podman_phases as phases
import managed_podman_worker as worker
from installed_contract import require
from matrix_contract import digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket

    from managed_podman_session import _Case


@dataclasses.dataclass(frozen=True, slots=True)
class Evidence:
    """Independent observations for the synthetic reader, never worker input."""

    source: str
    inputs: inspection.Inputs
    outputs: inspection.Outputs

    def pins(self) -> dict[str, str]:
        """Separate immutable inputs from later measurements.

        Returns
        -------
        dict
            Engine and build hashes plus the exact source pin.
        """
        data = self.inputs
        engine = data.facts("inputs", "0" * 32, self.outputs)
        return {
            "engine": digest(engine),
            "image": digest([data.base, data.recipe, data.context]),
            "source": self.source,
        }


@dataclasses.dataclass(frozen=True, slots=True)
class Original:
    """Retain each worker and its exact original process and scope references."""

    pilot: worker.Worker
    invocation: str
    descriptor: int
    boundaries: tuple[tuple[int, dict], ...]

    def retired(self) -> None:
        """Check even earlier workers after the inspection peer has gone."""
        pilot = self.pilot
        require(
            pilot.spent
            and not pilot.cancelled
            and pilot.pidfd == self.descriptor
            and pilot.boundaries is self.boundaries
            and pilot.process["unit"]["InvocationID"] == self.invocation,
            "different original pilot worker",
        )
        pilot.retired()


class Series:
    """One synthetic progression under a live, supervised journal grant."""

    def __init__(
        self, case: _Case, chain: phases.Chain, read: cabc.Callable[[], Evidence]
    ) -> None:
        """Refuse previous progress, including a copied completed lifecycle."""
        require(
            chain._supervised
            and not chain.history
            and not chain.spent
            and chain.object_id is None,
            "nonempty or unsupervised pilot chain",
        )
        self.case = case
        self.chain = chain
        self.read = read
        self.expected = read()
        self.workers: dict[str, Original] = {}
        self.receipts: dict[str, str] = {}
        self.spent = True
        self._check()
        self.spent = False

    def _check(self) -> None:
        """Recheck the live grant, inputs, complete history and every worker."""
        chain = self.chain
        held = chain.held
        require(held.directory == self.case.verify_anchor(), "changed pilot grant")
        chain._check(held)
        pending = held.pending()
        require(pending == (chain.attempt,), "missing pending pilot")
        held.require_capacity(held.expected)
        intent, _ = held._read_intent(chain.attempt)
        require(self.read() == self.expected, "changed independent pilot facts")
        for key, value in self.expected.pins().items():
            require(intent[key] == value, "different pilot input")
        store = self.case.owner.inventory
        require(self.expected.inputs.store == digest(store), "different pilot store")
        require(chain.history == self.receipts, "changed pilot prefix")
        require(tuple(self.workers) == tuple(self.receipts), "missing pilot handle")
        for item in self.workers.values():
            item.retired()

    def _retain(self, name: str, pilot: worker.Worker) -> Original:
        """Identify a new invocation before an irreversible release.

        Returns
        -------
        Original
            The retained worker for a previously unused invocation.
        """
        invocation = pilot.process["unit"]["InvocationID"]
        require(
            all(item.invocation != invocation for item in self.workers.values())
            and name not in self.workers,
            "reused pilot invocation",
        )
        return Original(pilot, invocation, pilot.pidfd, pilot.boundaries)

    def advance(
        self,
        name: str,
        start: cabc.Callable[[str], tuple[worker.Worker, socket.socket]],
    ) -> None:
        """Run one fresh peer. Only a matched report can supply a result."""
        require(not self.spent and not self.chain.spent, "spent pilot series")
        self.spent = True
        self._check()
        if name == "inspection":
            self._inspect(start)
            return
        chain = self.chain
        observed: list[Original] = []

        def run() -> str | phases.Creation:
            """Derive the receipt from the actual channel, never a callback hash.

            Returns
            -------
            str | phases.Creation
                Matched packet digest, paired with the full ID for creation.
            """
            evidence = self.expected
            operation = worker.Admission(self.case, chain, evidence.source, name)
            operation.begin()
            pilot, channel = start(name)
            with channel:
                original = self._retain(name, pilot)
                self._check()
                facts = evidence.inputs.facts(name, chain.attempt, evidence.outputs)
                result = exchange.receive(pilot, channel, operation, facts)
            original.retired()
            self._check()
            observed.append(original)
            if name == "created":
                return phases.Creation(evidence.outputs.container, result)
            return result

        chain.advance(name, run)
        (self.workers[name],) = observed
        self.receipts[name] = chain.history[name]
        self._check()
        self.spent = False

    def _inspect(
        self,
        start: cabc.Callable[[str], tuple[worker.Worker, socket.socket]],
    ) -> None:
        """Check the first fresh absence report without granting retirement.

        The complete in-memory attempt has never published a retirement.
        Even a valid existing generation would imply another controller.
        """
        self.chain.verify(self.chain.held)
        chain = self.chain
        chain.spent = True
        chain.dispatching = "inspection"
        try:
            operation = worker.Admission(
                self.case, chain, self.expected.source, "inspection"
            )
            operation.begin()
            pilot, channel = start("inspection")
            with channel:
                original = self._retain("inspection", pilot)
                self._check()
                query = self._query(original.invocation)
                exchange.receive(pilot, channel, operation, query)
            operation.finish()
            self._check()
            require(query == self._query(original.invocation), "changed inspection")
            original.retired()
        finally:
            chain.current_worker = None
            chain.dispatching = None

    def _query(self, invocation: str) -> inspection.Query:
        """Require the original lifecycle and unused retirement slots.

        Returns
        -------
        inspection.Query
            A first and only synthetic query on this live attempt.
        """
        chain = self.chain
        data = self.expected
        require(tuple(chain.history) == phases._PHASES, "incomplete pilot chain")
        require(chain.object_id == data.outputs.container, "different pilot container")
        used = chain.held.expected[chain.attempt]
        require(used.isdisjoint(journal._RETIREMENTS), "unexpected pilot retirement")
        return inspection.Query(
            ticket=worker.Ticket(
                data.source, chain.attempt, chain.digest, "inspection", invocation
            ),
            previous=self.receipts["lifecycle"],
            engine=data.pins()["engine"],
            store=data.inputs.store,
            image=data.outputs.image,
            container=data.outputs.container,
            generation=0,
        )
