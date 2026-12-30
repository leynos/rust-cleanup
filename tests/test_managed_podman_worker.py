"""Exercise real local peer identities separately from synthetic unit facts."""

import contextlib
import os
import signal
import typing as typ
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
from test_managed_podman_channel import connect_probe
from test_managed_podman_inventory import _digest
from test_managed_podman_inventory import roster as roster
from test_managed_podman_limits import _pollable
from test_managed_podman_limits import admitted as admitted
from test_managed_podman_limits import hierarchy as hierarchy
from test_managed_podman_limits import release_limits as release_limits
from test_managed_podman_phases import ORDER
from test_managed_podman_session import checkout as checkout

from rust_cleanup.custody_policy import ScopePopulation

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket
    from multiprocessing.process import BaseProcess

    from managed_podman_session import _Case

_PROCESS_FIELDS = ("pid", "uid", "start_ticks", "cgroup")
_UNIT_FIELDS = ("InvocationID", "MainPID", "directory", "effective", "exit", "empty")
_CHANGES = [*_PROCESS_FIELDS, *_UNIT_FIELDS, "lost", "cancelled"]
_INVOCATION = "d" * 32
_OBSERVATION = "e" * 64
_SNAPSHOT = (
    f"MainPID=123\nInvocationID={_INVOCATION}"
    "\nControlGroup=/fixture\nActiveState=active"
)


@contextlib.contextmanager
def _attempt(
    checkout: Path,
    roster: tuple[Path, Path, dict],
    intent: dict,
    *,
    supervised: bool = True,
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
        yield case, Chain(held, root, intent, supervised=supervised)


@pytest.mark.parametrize("phase", ORDER)
def test_admission_spent(
    checkout: Path, roster: tuple[Path, Path, dict], intent: dict, phase: str
) -> None:
    """A failed creation cannot be retried or borrow a later operation."""
    with (
        _attempt(checkout, roster, intent, supervised=False) as (case, chain),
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
            admissions[-1].begin()
            with pytest.raises(ValueError, match="outside worker dispatch"):
                worker.Admission(case, chain, intent["source"], phase).begin()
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
        mock.patch.object(
            fixture, "_process", side_effect=_pollable(process)
        ) as inspect,
        mock.patch.object(fixture, "_scope", side_effect=_pollable(scope)),
        mock.patch.object(fixture, "_poll", return_value=False) as poll,
        mock.patch.object(limits, "worker_capacity"),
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
                original.boundaries[0][1]["inode"] += 1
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
                inspect.configure_mock(
                    side_effect=_pollable(process | {change: "different"})
                )
        with pytest.raises(ValueError, match=r"pilot|worker|fixture"):
            original.verify()


def _bind(
    stack: contextlib.ExitStack, root: Path, pid: int | None, condition: str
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
    stack.enter_context(
        mock.patch.object(fixture, "_scope", side_effect=_pollable(scope))
    )
    population = stack.enter_context(
        mock.patch.object(
            fixture, "_population", return_value=ScopePopulation.POPULATED
        )
    )
    stack.enter_context(mock.patch.object(limits, "effective", return_value={}))
    if condition == "nested":
        inspect = fixture._process

        def nested(
            handles: contextlib.ExitStack,
            unit: dict,
            uid: int,
            *,
            retain: cabc.Callable[[int], None] | None = None,
        ) -> tuple[int, dict]:
            """Observe a real child in a synthetic nested service group.

            Returns
            -------
            tuple
                Actual pidfd and worker facts with a nested membership.
            """
            fd, observed = inspect(handles, unit, uid, retain=retain)
            return fd, observed | {"cgroup": membership + "/nested"}

        stack.enter_context(mock.patch.object(fixture, "_process", side_effect=nested))
    pilot = worker.Worker(stack, lambda: snapshot, companions=("/helper",))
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
    if condition == "reply":
        with pytest.raises(ValueError, match="wrong pilot packet"):
            pilot.release(channel, operation)
        child.join(10)
        assert child.exitcode == 0, "worker did not receive release"
        assert pilot.spent, "reusable release"
        assert operation.claimed, "reusable admission"
        return
    try:
        pilot.release(channel, operation)
    except ValueError:
        child.join(10)
        assert child.exitcode == 11, "released despite stale evidence"
        raise
    assert condition not in {"stale", "source", "journal", "nested", "ancestor"}, (
        "released a stale probe"
    )
    with pytest.raises(ValueError, match="spent worker"):
        pilot.release(channel, operation)
    if condition == "cancel":
        pilot.cancel()
    child.join(10)
    expected = -signal.SIGTERM if condition == "cancel" else 0
    assert child.exitcode == expected, "worker not retired"


@pytest.mark.parametrize(
    "condition",
    [
        "ok",
        "lost",
        "occupied",
        "missing",
        "subset",
        "cancel",
        "stale",
        "source",
        "journal",
        "nested",
        "digest",
        "ancestor",
        "reply",
    ],
)
def test_handover(
    checkout: Path,
    roster: tuple[Path, Path, dict],
    intent: dict,
    release_limits: tuple[str, Path],
) -> None:
    """Only acknowledged and positively retired probes may record a phase."""
    with (
        _attempt(checkout, roster, intent) as (case, chain),
        mock.patch.object(limits, "capacity"),
        contextlib.ExitStack() as stack,
    ):
        root = chain.root
        condition, group = release_limits

        def run() -> str:
            """Attempt a single probe of an ephemeral process.

            Returns
            -------
            str
                A synthetic digest, accepted only after retirement.
            """
            if condition == "digest":
                return _OBSERVATION
            operation = worker.Admission(case, chain, intent["source"], "inputs")
            operation.begin()
            if condition == "lost":
                return _OBSERVATION
            ticket = _ticket(operation, condition)
            channel, child = connect_probe(stack, ticket, condition)
            pilot, population = _bind(stack, group, child.pid, condition)
            with pytest.raises(ValueError, match="retirement unknown"):
                pilot.retired()
            if condition == "stale":
                roster[0].write_bytes(b"{}")
            _release(pilot, operation, (channel, child), condition)
            if condition == "subset":
                pilot.boundaries = pilot.boundaries[:1]
            if condition == "missing":
                pilot.boundaries = ()
            empty = ScopePopulation.EMPTY
            last = ScopePopulation.POPULATED if condition == "occupied" else empty
            population.configure_mock(side_effect=[empty, last])
            return _OBSERVATION

        if condition == "ok":
            chain.advance("inputs", run)
            assert tuple(chain.history) == ("inputs",), "missing handover"
        else:
            refusal = {
                "ancestor": "PID headroom",
                "reply": "unobserved pilot worker",
            }.get(condition, r"pilot|inventory|boundary|retirement unknown")
            with pytest.raises(ValueError, match=refusal):
                chain.advance("inputs", run)
            assert chain.spent, "reusable operation"
            assert chain.held.pending() == (chain.attempt,), "lost pending intent"
            with pytest.raises(ValueError, match="spent pilot operation"):
                chain.advance("inputs", run)
            assert not chain.history, "unexpected history"
            assert not list(root.iterdir()), "published uncertain observation"


def test_swallowed_admission(
    checkout: Path, roster: tuple[Path, Path, dict], intent: dict
) -> None:
    """A callback cannot convert a refused source into a valid observation."""
    with _attempt(checkout, roster, intent) as (case, chain):

        def swallow() -> str:
            """Return a well-formed digest even after refusing the source.

            Returns
            -------
            str
                An unearned synthetic result.
            """
            with pytest.raises(ValueError, match="different pilot source"):
                worker.Admission(case, chain, "0" * 40, "inputs").begin()
            return _OBSERVATION

        with pytest.raises(ValueError, match="missing pilot admission"):
            chain.advance("inputs", swallow)
        assert not list(chain.root.iterdir()), "published after refusal"
        assert chain.held.pending() == (chain.attempt,), "lost pending responsibility"
