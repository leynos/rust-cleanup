"""Private two-unit fixtures and live lock probes for directed pressure runs."""

import dataclasses
import fcntl
import os
import typing as typ

import pytest
from attempt_support import ORDER
from matrix_attempts import adapt
from profile_guard_support import EVERY_LOCK, REQUIRED, states
from relisting_support import write_unit
from test_group_pressure_faults import History
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW

from rust_cleanup import group_execution, profile_guard
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import contextlib
    from pathlib import Path

    from test_mixed_policy import Lab, Readings

    from rust_cleanup import artefact_vocabulary, lease_handle
    from rust_cleanup.artefact_contracts import GroupDisposition


def plant(
    lab: Lab,
    layout: artefact_vocabulary.GroupLayout,
    name: str = "first",
    days: int = 5,
) -> Path:
    """Use the existing dual-layout fixture under an independently recent target.

    Returns
    -------
    Path
        The retained target holding this layout.
    """
    target = lab.target(name)
    write_unit(target, layout)
    for path in (target / "debug").rglob("*"):
        os.utime(path, (NOW - days * DAY, NOW - days * DAY))
    return target


def _late_lock(fault: str, lock: Path, scope: contextlib.ExitStack) -> None:
    """Induce a guard failure inside the already acquired outer lease."""
    match fault:
        case "missing lock":
            lock.unlink()
        case "occupied lock":
            holder = scope.enter_context(lock.open("rb"))
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        case _:
            assert fault == "unreadable names", fault
            names = profile_guard._lock_names

            def refuse(fd: int) -> frozenset[str]:
                """Make just this profile's locks unreadable.

                Returns
                -------
                frozenset[str]
                    The names from the original listing on an independent profile.

                Raises
                ------
                OSError
                    If the directory belongs to the protected unit.
                """
                if os.path.samestat(lock.parent.stat(), os.fstat(fd)):
                    msg = "cannot enumerate locks"
                    raise OSError(msg)
                return names(fd)

            scope.enter_context(pytest.MonkeyPatch.context()).setattr(
                profile_guard, "_lock_names", refuse
            )


@dataclasses.dataclass(slots=True)
class Pair:
    """Judge both units against their own untouched payload and order oracle."""

    lab: Lab
    layout: artefact_vocabulary.GroupLayout
    first: Path = dataclasses.field(init=False)
    last: Path = dataclasses.field(init=False)
    original: dict[str, tuple[int, int, bytes]] = dataclasses.field(init=False)
    retained: dict[str, tuple[int, int, bytes]] = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Repeat one hash in independent targets with different use dates."""
        self.first = plant(self.lab, self.layout)
        self.last = plant(self.lab, self.layout, "last", 4)
        self.original = _everything(self.first)
        self.retained = _everything(self.last)
        for member in ORDER[self.layout]:
            del self.retained[member]

    def arm(
        self, fault: str, scope: contextlib.ExitStack, lease: lease_handle.Lease
    ) -> None:
        """Return the outer claim on a setup exception before handing it over."""
        lock = "debug/.cargo-lock"
        try:
            _late_lock(fault, self.first / lock, scope)
            if fault == "missing lock":
                del self.original[lock]
        except BaseException:
            lease.release()
            raise

    def check(self, stage: str) -> None:
        """Compare both trees to the expected entries for this step."""
        assert _everything(self.first) == self.original, (stage, self.first)
        assert _everything(self.last) == self.retained, (stage, self.last)


def held_guards(home: Path, target: Path, *, conditional: bool) -> None:
    """Require refusal of a separate non-blocking writer during revalidation."""
    status, lease = LeaseRegistry(home / "leases").acquire_shared(target, wait=False)
    if lease:
        lease.release()
    assert (status, lease) == (LeaseStatus.BUSY, None), status
    locks = EVERY_LOCK if conditional else REQUIRED
    assert states(target / "debug") == dict.fromkeys(locks, "exclusive"), target


def released_guards(home: Path, target: Path) -> None:
    """Rule out leaked shared or exclusive holders with a new claim."""
    assert states(target / "debug") == dict.fromkeys(EVERY_LOCK, "free"), target
    status, lease = LeaseRegistry(home / "leases").try_exclusive(target)
    if lease:
        lease.release()
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, status


def run_observed(
    lab: Lab,
    bind: cabc.Callable[[group_execution.AttemptPorts], group_execution.AttemptPorts],
    readings: Readings,
    *,
    status: int = 0,
) -> None:
    """Scope one attempt observer to a directed command, even on cancellation.

    For example, a refusal consumes only (97,) and must return status 3.
    """
    with pytest.MonkeyPatch.context() as patch:
        observed = adapt(group_execution.AttemptPorts, bind)
        patch.setattr(group_execution, "AttemptPorts", observed)
        lab.command({"a": readings}, "--artefacts", status=status)


def observe_executions(
    monkeypatch: pytest.MonkeyPatch,
) -> list[group_execution.GroupExecution]:
    """Expose production sinks for sampling during an interrupted sweep.

    Returns
    -------
    list[GroupExecution]
        The live objects constructed while the patch is active.
    """
    executions = []

    def capture(live: group_execution.GroupExecution) -> group_execution.GroupExecution:
        """Retain the actual sink for the exceptional measurement.

        Returns
        -------
        GroupExecution
            The original execution with its unmodified record callback.
        """
        executions.append(live)
        return live

    factory = adapt(group_execution.GroupExecution, capture)
    monkeypatch.setattr(group_execution, "GroupExecution", factory)
    return executions


def sample_reread(
    monkeypatch: pytest.MonkeyPatch,
    lab: Lab,
    target: Path,
    executions: list[group_execution.GroupExecution],
) -> list[tuple[tuple[tuple[GroupDisposition, ...], ...], LeaseStatus, dict[str, str]]]:
    """Freeze the records and both lock observations during each usage reread.

    Returns
    -------
    list
        Samples captured before command unwinding can change the record list.
    """
    usage = History.usage
    observed = []

    def measure(history: History, mount: Path) -> float:
        """Sample both claims when the interrupted attempt consumes its reading.

        Returns
        -------
        float
            The original scripted reading, including the initial observation.
        """
        if history.reads:
            status, lease = LeaseRegistry(lab.home / "leases").acquire_shared(
                target, wait=False
            )
            if lease:
                lease.release()
            records = tuple(tuple(e.records) for e in executions)
            observed.append((records, status, states(target / "debug")))
        return usage(history, mount)

    monkeypatch.setattr(History, "usage", measure)
    return observed
