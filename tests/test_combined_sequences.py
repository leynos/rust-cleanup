"""Directed refusals and races whose effects exceed same-subject pair coverage."""

import contextlib
import dataclasses
import os
import typing as typ
from pathlib import Path

import pytest
import pytest_bdd
from attempt_support import ORDER, failing
from matrix_attempts import adapt
from profile_guard_support import CONDITIONAL, EVERY_LOCK, states
from pytest_bdd import parsers
from relisting_support import HASH
from test_combined_sequence_support import (
    Pair,
    held_guards,
    observe_executions,
    plant,
    released_guards,
    run_observed,
)
from test_group_pressure_faults import History
from test_group_survival_properties import _everything
from test_mixed_policy import NOW, Lab
from test_mixed_pressure_state import _check, _seed

from rust_cleanup import group_execution

if typ.TYPE_CHECKING:
    from pathlib import PurePosixPath

    from rust_cleanup import (
        artefact_contracts,
        artefact_inventory,
        group_relisting,
        lease_handle,
        profile_guard,
    )

from rust_cleanup.artefact_vocabulary import GroupLayout, PreservationReason
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

pytestmark = pytest.mark.usefixtures("isolate_xdg")
pytest_bdd.scenarios("features/combined_sequences.feature")


@pytest.fixture(autouse=True)
def _synthetic_processes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep executable lookup synthetic while retaining actual filesystem guards."""
    make = group_execution.AttemptPorts

    def bind(actual: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
        """Keep the original revalidation and removal callbacks.

        Returns
        -------
        group_execution.AttemptPorts
            The existing ports with only the directed observations attached.
        """
        return dataclasses.replace(actual, running=lambda _: False)

    monkeypatch.setattr(group_execution, "AttemptPorts", adapt(make, bind))


@pytest_bdd.given(
    parsers.parse(
        "an older protected {layout} group and a younger group in another unit"
    ),
    target_fixture="pair",
)
def _two_units(tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: str) -> Pair:
    """Order unrelated units by age rather than discovery order.

    Returns
    -------
    Pair
        The private command environment, including both units.
    """
    lab = Lab(tmp_path, capsys)
    _seed(lab, a="normal")
    return Pair(lab, GroupLayout(layout))


@pytest_bdd.when(
    parsers.parse(
        "a critical cleanup encounters {fault} after selection and then {result}"
    )
)
def _execute(pair: Pair, fault: str, result: str) -> None:
    """Count readings in the actual invocation and require the later result."""
    lab, first, last = pair.lab, pair.first, pair.last
    claim = LeaseRegistry.try_exclusive
    usage = History.usage
    with contextlib.ExitStack() as scope:
        patch = scope.enter_context(pytest.MonkeyPatch.context())

        def acquire(
            registry: LeaseRegistry, path: Path
        ) -> tuple[LeaseStatus, lease_handle.Lease | None]:
            """Bind the fault to the first lease request only.

            Returns
            -------
            tuple[LeaseStatus, lease_handle.Lease | None]
                The registry result after any injected contention.
            """
            if path == last:
                return claim(registry, path)
            assert path == first, path
            if fault == "unavailable lease":
                return LeaseStatus.UNKNOWN, None
            if fault == "shared lease":
                status, lease = registry.acquire_shared(path, wait=False)
                assert status is LeaseStatus.ACQUIRED, status
                assert lease is not None, "missing writer lease"
                scope.callback(lease.release)
            result = claim(registry, path)
            if fault != "shared lease":
                assert result[0] is LeaseStatus.ACQUIRED, result
                assert result[1] is not None, "missing cleaner lease"
                pair.arm(fault, scope, result[1])
            return result

        def measure(history: History, mount: Path) -> float:
            """Ensure no post-attempt read precedes the eligible remover.

            Returns
            -------
            float
                The next reading from the bounded history.
            """
            if history.reads:
                pair.check("usage reread")
            return usage(history, mount)

        patch.setattr(LeaseRegistry, "try_exclusive", acquire)
        patch.setattr(History, "usage", measure)
        end = {"recovery": 89, "loss": None}[result]
        lab.command({"a": (97, end)}, "--artefacts", status=3 if end is None else 0)
    assert lab.leased == [first, last], lab.leased


@pytest_bdd.then(
    parsers.parse("the first unit is preserved for {reason} without a reread")
)
def _protected(pair: Pair, reason: str) -> None:
    """Require a refusal with an empty prefix and no extra reading."""
    lab = pair.lab
    first, second = lab.result.group_records
    assert first.group.target == lab.leased[0], first
    assert (first.state, first.reason, first.completed_members) == (
        "preserved",
        reason,
        (),
    ), first
    assert first.group.target != second.group.target, first
    pair.check("initial refusal")
    assert set(states(first.group.target / "debug").values()) == {"free"}, first


@pytest_bdd.then(
    parsers.parse("the younger unit reclaims its group before observing {result}")
)
def _outcome(pair: Pair, result: str) -> None:
    """Loss leaves the earlier state intact after exactly one removal."""
    lab = pair.lab
    _, last = lab.result.group_records
    assert last.group.target == lab.leased[-1], last
    assert (last.state, last.reason) == ("completed", None), last
    released_guards(lab.home, pair.last)
    assert tuple(map(str, last.completed_members)) == ORDER[pair.layout], last
    pair.check("younger outcome")
    lost = result == "loss"
    assert lab.result.unresolved_pressure == lost, lab.errors
    assert [v for _, v in lab.history.reads] == [97, None if lost else 89], lab.history
    _check(lab, a="normal" if lost else "critical")


@pytest_bdd.then("a new command reclaims the original protected group after release")
def _retry(pair: Pair) -> None:
    """Prove the original group was eligible with only the refusal removed."""
    lock = "debug/.cargo-lock"
    if lock not in pair.original:
        (pair.first / lock).touch(exist_ok=False)
        pair.original[lock] = _everything(pair.first)[lock]
    pair.check("before retry")
    lab = pair.lab
    lab.command({"a": (97, 89)}, "--artefacts")
    assert lab.leased == [pair.first], lab.leased
    (record,) = lab.result.group_records
    assert record.group.target == pair.first, record
    assert (record.state, record.reason) == ("completed", None), record
    assert tuple(map(str, record.completed_members)) == ORDER[pair.layout], record
    for member in ORDER[pair.layout]:
        del pair.original[member]
    pair.check("after retry")
    released_guards(lab.home, pair.first)
    _check(lab, a="critical")


def _change(
    profile: Path,
    tmp_path: Path,
    effect: str,
    before: dict[str, tuple[int, int, bytes]],
) -> None:
    """Disturb a single checked fact without touching a foreign path."""
    child = next(profile.rglob("lib-p"))
    if effect == "conditional":
        (profile / CONDITIONAL).touch()
    if effect == "replacement":
        replacement = tmp_path / "new-lock"
        replacement.touch()
        replacement.replace(profile / ".cargo-lock")
    if effect in {"replacement", "conditional"}:
        key = "debug/.cargo-lock" if effect == "replacement" else f"debug/{CONDITIONAL}"
        injected = _everything(profile.parent)[key]
        assert before.get(key) != injected, key
        before[key] = injected
    if effect in {"atime", "mtime"}:
        prior = child.stat()
        fresh = NOW * 1_000_000_000
        times = (
            (fresh, prior.st_mtime_ns)
            if effect == "atime"
            else (prior.st_atime_ns, fresh)
        )
        os.utime(child, ns=times)
        after = child.stat()
        assert (after.st_atime_ns, after.st_mtime_ns) == times, times
    if effect == "hardlink":
        (tmp_path / "other-name").hardlink_to(child)


@pytest.fixture
def unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], layout: GroupLayout
) -> tuple[Lab, Path]:
    """Give each single-unit command its own dated target and lease registry.

    Returns
    -------
    tuple
        The isolated command environment and the retained target under test.
    """
    lab = Lab(tmp_path, capsys)
    return lab, plant(lab, layout)


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize(
    "effect", ["conditional", "replacement", "atime", "mtime", "hardlink", "positive"]
)
def test_changed_evidence_under_both_guards(
    unit: tuple[Lab, Path], layout: GroupLayout, effect: str
) -> None:
    """After both claims change one fact, preserving all original payload names."""
    lab, target = unit
    profile = target / "debug"
    conditional = profile / CONDITIONAL
    if effect == "conditional":
        conditional.unlink()
    before = _everything(target)
    entered = []

    def bind(actual: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
        """Apply one directed change on the first held revalidation.

        Returns
        -------
        group_execution.AttemptPorts
            The existing ports with only the directed observations attached.
        """

        def validate(
            held: profile_guard.HeldProfile,
            group: artefact_contracts.ArtefactGroup,
            invocation: artefact_inventory.Invocation,
        ) -> group_relisting.CheckedGroup | PreservationReason:
            """Require both real locks before changing evidence.

            Returns
            -------
            group_relisting.CheckedGroup | PreservationReason
                The revalidated group or its refusal reason.
            """
            if not entered:
                held_guards(lab.home, target, conditional=effect != "conditional")
                entered.append(group.hash)
                _change(profile, lab.home, effect, before)
            return actual.revalidate(held, group, invocation)

        return dataclasses.replace(actual, revalidate=validate)

    allowed = effect == "positive"
    run_observed(lab, bind, (97, 89) if allowed else (97,), status=0 if allowed else 3)
    assert entered == [HASH], entered
    (result,) = lab.result.group_records
    released_guards(lab.home, target)
    if allowed:
        assert tuple(map(str, result.completed_members)) == ORDER[layout], result
        assert (result.state, result.reason) == ("completed", None), result
        for name in ORDER[layout]:
            del before[name]
    else:
        assert (result.state, result.reason) == ("preserved", "revalidation-changed"), (
            result
        )
        assert not result.completed_members, result
    assert _everything(target) == before, effect


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("edge", ["before", "after", "next"])
def test_interrupt_inside_remover(
    unit: tuple[Lab, Path],
    layout: GroupLayout,
    edge: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve the exact confirmed prefix, propagate cancellation and unlock."""
    lab, target = unit
    before = _everything(target)
    interrupted = KeyboardInterrupt("directed")
    executions = observe_executions(monkeypatch)

    def bind(actual: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
        """Record delivered outcomes before the command unwinds.

        Returns
        -------
        group_execution.AttemptPorts
            The existing ports with only the directed observations attached.
        """

        def remove(
            checked: group_relisting.CheckedGroup, completed: list[PurePosixPath]
        ) -> PreservationReason | None:
            """Interrupt on the specified side of a real unlink.

            Returns
            -------
            PreservationReason | None
                The outcome from the original removal callback.
            """
            with pytest.MonkeyPatch.context() as patch:
                failing(patch, int(edge == "next"), interrupted, after=edge == "after")
                return actual.remove(checked, completed)

        return dataclasses.replace(actual, remove=remove)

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
    with pytest.raises(KeyboardInterrupt) as caught:
        run_observed(lab, bind, (82, 75))
    # Recording failures are secondary to cancellation. Assert after unwinding.
    assert len(executions) == 1, "unexpected execution count"
    [(snapshot, *claims)] = observed
    assert claims == [LeaseStatus.BUSY, dict.fromkeys(EVERY_LOCK, "free")], observed
    assert caught.value is interrupted, "cancellation replaced"
    ((record,),) = snapshot
    assert (record.group.target, record.group.layout) == (target, layout), record
    assert record.reason == "cancelled", record
    assert (
        tuple(map(str, record.completed_members))
        == ORDER[layout][: int(edge == "next")]
    ), record
    assert record.state == "failed", record
    for name in ORDER[layout][: int(edge != "before")]:
        del before[name]
    assert _everything(target) == before, record
    released_guards(lab.home, target)
    assert [v for _, v in lab.history.reads] == [82, 75], lab.history.reads
