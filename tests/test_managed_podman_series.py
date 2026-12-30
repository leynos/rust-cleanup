"""Exercise live phase receipts with actual children and synthetic stores."""

import contextlib
import dataclasses
import json
import typing as typ
from unittest import mock

import managed_capability_fixture as fixture
import managed_podman_inspection as inspection
import managed_podman_limits as limits
import managed_podman_phases as phases
import managed_podman_series as series
import managed_podman_worker as worker
import pytest
import test_managed_podman_worker as peers
from matrix_contract import digest
from test_managed_podman import intent as intent
from test_managed_podman import task as task
from test_managed_podman_channel import connect_probe
from test_managed_podman_exchange import Sender, refuse_substitution
from test_managed_podman_inspection import _INPUTS, _OUTPUTS, _REPORTS
from test_managed_podman_inventory import roster as roster
from test_managed_podman_limits import admitted as admitted
from test_managed_podman_limits import hierarchy as hierarchy
from test_managed_podman_limits import release_limits as release_limits
from test_managed_podman_phases import check_creation
from test_managed_podman_session import checkout as checkout

from rust_cleanup.custody_policy import ScopePopulation

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket
    from pathlib import Path


class Crew:
    """Hold separate simulated service scopes until the final recheck."""

    def __init__(
        self, stack: contextlib.ExitStack, group: Path, trial: series.Series
    ) -> None:
        """Retain every owned pidfd while any observation is active."""
        self.stack = stack
        self.group = group
        self.trial = trial
        self.workers: dict[int, worker.Worker] = {}
        self.started: list[str] = []

    def population(self, _descriptor: int, scope: dict) -> ScopePopulation:
        """Tie the simulated boundary to its original real child.

        Returns
        -------
        ScopePopulation
            Empty only after that child has exited.
        """
        if fixture._poll(self.workers[id(scope)].pidfd):
            return ScopePopulation.EMPTY
        return ScopePopulation.POPULATED

    def report(self, name: str, previous: str) -> dict:
        """Supply separate examples for the reporting child.

        Returns
        -------
        dict
            A concrete report matching the live private inventory.
        """
        chain = self.trial.chain
        if name == "inspection":
            return {
                "kind": "synthetic-container-exists",
                "version": "5.8.9",
                "previous": previous,
                "engine": self.trial.expected.pins()["engine"],
                "store": digest(self.trial.case.owner.inventory),
                "image": "2" * 64,
                "container": "3" * 64,
                "generation": 0,
                "exit": 1,
                "stdout": "",
                "stderr": "",
            }
        facts = dict(_REPORTS[name])
        if name == "inputs":
            facts["store"] = digest(self.trial.case.owner.inventory)
        if name in {"created", "lifecycle"}:
            facts.update(attempt=chain.attempt, name="rc-pilot-" + chain.attempt)
        return facts

    def start(self, name: str) -> tuple[worker.Worker, socket.socket]:
        """Connect one fresh sender using independently prepared report data.

        Returns
        -------
        tuple
            Original child owner and controller endpoint.
        """
        self.started.append(name)
        invocation = f"{len(self.started):032x}"
        chain = self.trial.chain
        ticket = worker.Ticket(
            self.trial.expected.source, chain.attempt, chain.digest, name, invocation
        )
        previous = next(reversed(chain.history.values()), chain.digest)
        sender = Sender(previous, self.report(name, previous))
        pair, child = connect_probe(self.stack, ticket, "ok", client=sender)
        snapshot = peers._SNAPSHOT.replace(peers._INVOCATION, invocation)
        with mock.patch.object(peers, "_SNAPSHOT", snapshot):
            pilot, population = peers._bind(self.stack, self.group, child.pid, "ok")
        for _, scope in pilot.boundaries:
            self.workers[id(scope)] = pilot
        population.configure_mock(side_effect=self.population)
        return pilot, pair


@pytest.fixture
def running(
    checkout: Path,
    roster: tuple[Path, Path, dict],
    intent: dict,
    release_limits: tuple[str, Path],
) -> cabc.Generator[tuple[str, Crew]]:
    """Keep the live exclusion and original descriptors until all checks end.

    Yields
    ------
    tuple
        One directed condition and the retained test crew.
    """
    condition, group = release_limits
    inputs = dataclasses.replace(_INPUTS, store=digest(roster[2]["inventory"]))
    facts = series.Evidence(intent["source"], inputs, _OUTPUTS)
    with (
        peers._attempt(checkout, roster, intent | facts.pins()) as (case, chain),
        mock.patch.object(limits, "capacity"),
        contextlib.ExitStack() as stack,
    ):
        trial = series.Series(case, chain, lambda: facts)
        crew = Crew(stack, group, trial)
        yield condition, crew


@pytest.mark.parametrize(
    "condition", ["ok", *phases._PHASES, "creation", "before-created"]
)
def test_publication(running: tuple[str, Crew]) -> None:
    """Each failed durable write leaves its full prefix pending and spent."""
    condition, crew = running
    trial = crew.trial
    chain = trial.chain
    with contextlib.ExitStack() as stack:
        write = phases.record
        before = condition == "before-created"

        def publish(path: Path, value: dict, *, should_sync: bool = False) -> None:
            """Interrupt after writing the selected transition.

            Raises
            ------
            InterruptedError
                Publication returned but the caller lost its outcome.
            """
            if before and path.stem == "created":
                raise InterruptedError
            write(path, value, should_sync=should_sync)
            if path.stem == condition:
                raise InterruptedError

        publisher = phases.journal if condition == "creation" else phases
        before_receipt = condition in {"creation", "before-created"}
        condition = {"creation": "created", "before-created": "created"}.get(
            condition, condition
        )
        stack.enter_context(mock.patch.object(publisher, "record", side_effect=publish))
        for phase in phases._PHASES:
            if phase == condition:
                _failed_publication(crew, phase, before_receipt=before_receipt)
                break
            trial.advance(phase, crew.start)
        else:
            chain.verify(chain.held)
            assert len(crew.workers) == 10, "lost an original boundary"
            trial.advance("inspection", crew.start)
            assert len(crew.workers) == 12, "lost inspection worker"
            with pytest.raises(ValueError, match="spent pilot series"):
                trial.advance("inspection", crew.start)
            assert len(crew.started) == 6, "repeated inspection"
            assert chain.held.expected[chain.attempt].isdisjoint(
                phases.journal._RETIREMENTS
            ), "physical handover"
        assert chain.held.pending() == (chain.attempt,), "lost responsibility"


@pytest.mark.parametrize(
    "condition", ["missing", "cancelled", "reused", "earlier", "inspector", "changed"]
)
def test_confirmation(running: tuple[str, Crew]) -> None:
    """The inspector cannot stand in for earlier workers or a changed context."""
    condition, crew = running
    trial = crew.trial
    for name in phases._PHASES:
        trial.advance(name, crew.start)
    first = trial.workers["inputs"].pilot
    original = crew.population
    faults = []

    def late(descriptor: int, scope: dict) -> ScopePopulation:
        """Introduce delayed work only after the inspection peer exits.

        Returns
        -------
        ScopePopulation
            A positive empty report except on the selected companion.
        """
        result = original(descriptor, scope)
        current = crew.workers[id(scope)]
        inspector = list(crew.workers.values())[-1]
        if descriptor == current.boundaries[-1][0] and fixture._poll(inspector.pidfd):
            target = first if condition == "earlier" else inspector
            if current is target:
                faults.append(condition)
                return ScopePopulation.POPULATED
        return result

    _disturb(crew, condition, late)
    with pytest.raises(ValueError, match=r"pilot|boundary not retired"):
        trial.advance("inspection", crew.start)
    if condition in {"earlier", "inspector"}:
        assert faults == [condition], "failed before apparent absence"
    assert trial.chain.held.pending() == (trial.chain.attempt,), "lost pending pilot"
    with pytest.raises(ValueError, match="spent pilot series"):
        trial.advance("inspection", crew.start)


def _disturb(
    crew: Crew, condition: str, late: cabc.Callable[[int, dict], ScopePopulation]
) -> None:
    """Change one independent custody input before a final inspection."""
    first = crew.trial.workers["inputs"].pilot
    match condition:
        case "missing":
            first.boundaries = first.boundaries[:1]
        case "cancelled":
            first.cancelled = True
        case "reused":
            crew.started.clear()
        case "changed":
            crew.trial.read = lambda: dataclasses.replace(
                crew.trial.expected, source="0" * 40
            )
        case _:
            crew.stack.enter_context(mock.patch.object(crew, "population", late))


@pytest.mark.parametrize("condition", ["omitted", "skipped", "reconstructed"])
def test_missing_progress(running: tuple[str, Crew]) -> None:
    """A fresh controller cannot inherit even a previously successful phase."""
    condition, crew = running
    trial = crew.trial
    if condition == "reconstructed":
        trial.advance("inputs", crew.start)
        with pytest.raises(ValueError, match="nonempty"):
            series.Series(trial.case, trial.chain, trial.read)
        return
    if condition == "omitted":
        with pytest.raises(ValueError, match="incomplete pilot"):
            trial.advance("inspection", crew.start)
    else:
        with pytest.raises(ValueError, match="wrong pilot phase"):
            trial.advance("derived", crew.start)
    assert not crew.started, "dispatched an out-of-order worker"


@pytest.mark.parametrize("condition", ["earlier"])
def test_spent_history(running: tuple[str, Crew]) -> None:
    """An earlier confirmed history must retain capacity at every release."""
    _, crew = running
    trial = crew.trial
    held = trial.chain.held
    earlier = "0" * 32
    directory = held.root / earlier
    directory.mkdir(mode=0o700)
    initial, _ = held._read_intent(trial.chain.attempt)
    previous = initial | {"attempt": earlier, "name": "rc-pilot-" + earlier}
    phases.record(directory / "intent.json", previous)
    held.created(earlier, "f" * 64)
    for _name in phases.journal._RETIREMENTS:
        held.retired(earlier, "f" * 64, absent=True, quiescent=True)
    assert held.pending() == (trial.chain.attempt,), "wrong fixture history"
    with pytest.raises(ValueError, match="generations exhausted"):
        trial.advance("inputs", crew.start)
    assert not crew.started, "started despite exhausted history"


@pytest.mark.parametrize("condition", ["inputs", "inspection"])
def test_refused_start_stays_pending(running: tuple[str, Crew]) -> None:
    """Neither a phase nor final inspection starts after admission refusal."""
    name, crew = running
    trial = crew.trial
    chain = trial.chain
    if name == "inspection":
        for step in phases._PHASES:
            trial.advance(step, crew.start)
    before = list(crew.started)
    files = {path: path.read_bytes() for path in chain.root.iterdir()}
    with (
        mock.patch.object(limits, "capacity", side_effect=ValueError("shortfall")),
        pytest.raises(ValueError, match="shortfall"),
    ):
        trial.advance(name, crew.start)
    with pytest.raises(ValueError, match="spent pilot series"):
        trial.advance(name, crew.start)
    assert crew.started == before, "started after admission refusal"
    assert chain.spent, "revived a refused dispatch"
    assert trial.spent, "revived a refused series"
    assert chain.current_worker is None, "retained an invalid admission"
    assert chain.held.pending() == (chain.attempt,), "lost pending intent"
    assert {path: path.read_bytes() for path in chain.root.iterdir()} == files, (
        "refusal changed durable receipts"
    )


@pytest.mark.parametrize("condition", ["bound"])
def test_creation_packet_reaches_lifecycle(
    running: tuple[str, Crew], tmp_path: Path
) -> None:
    """Check the full ID and the packet independently of the series callback."""
    _, crew = running
    chain = crew.trial.chain
    compare = inspection.Phase.compare
    packets = []

    def observe(
        phase: inspection.Phase,
        *exchange: *tuple[socket.socket, int, dict, bytes],
    ) -> str:
        """Capture the compared bytes for an independent receipt oracle.

        Returns
        -------
        str
            The actual phase response.
        """
        result = compare(phase, *exchange)
        _, pid, facts, turn = exchange
        if phase.ticket.phase == "created":
            binding = json.loads(phase.ticket.message("facts", pid))
            data = json.dumps(
                [binding, phase.previous, facts], sort_keys=True, separators=(",", ":")
            ).encode()
            packets.append((data, turn))
        return result

    with mock.patch.object(inspection.Phase, "compare", observe):
        for name in phases._PHASES:
            crew.trial.advance(name, crew.start)
    [packet] = packets
    check_creation(chain, tmp_path, packet, _OUTPUTS.container)


def _failed_publication(crew: Crew, phase: str, *, before_receipt: bool) -> None:
    """Distinguish journal and phase writes while requiring a spent attempt."""
    trial = crew.trial
    chain = trial.chain
    with pytest.raises(InterruptedError):
        trial.advance(phase, crew.start)
    with pytest.raises(ValueError, match="spent pilot series"):
        trial.advance(phase, crew.start)
    assert crew.started.count(phase) == 1, "repeated release"
    assert phase not in chain.history, "interrupted phase accepted"
    assert chain.spent, "chain was rearmed"
    assert trial.spent, "series was rearmed"
    with pytest.raises(ValueError, match="spent pilot series"):
        trial.advance("lifecycle", crew.start)
    assert chain.held.expected[chain.attempt].isdisjoint(phases.journal._RETIREMENTS), (
        "unexpected retirement"
    )
    if before_receipt:
        created = chain.held.root / chain.attempt / "created.json"
        assert created.is_file(), "creation never became durable"
        assert not (chain.root / "created.json").exists(), "unexpected receipt"
    else:
        assert (chain.root / f"{phase}.json").is_file(), "missing receipt"


@pytest.mark.parametrize("condition", ["bound"])
def test_substituted_creation_stays_pending(running: tuple[str, Crew]) -> None:
    """An altered exchange result cannot publish, retry or dispatch lifecycle."""
    _, crew = running
    for name in ("inputs", "base", "derived"):
        crew.trial.advance(name, crew.start)
    refuse_substitution(crew.trial, crew.start)
    assert crew.started == ["inputs", "base", "derived", "created"], crew.started
