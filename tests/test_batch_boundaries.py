"""Challenge the dispatcher independently of selection and command reporting.

Reuse the scripted attempt world and unit fixtures from test_group_batch to
isolate lease admission, mapping, deadline and failure boundaries. The actual
dispatcher runs throughout. Cargo contention requires separate witnesses.
"""

import contextlib
import dataclasses
import typing as typ
from unittest import mock

import pytest
from attempt_support import stub
from attempt_world import FIRST, World
from hypothesis import given
from hypothesis import strategies as st
from test_group_batch import UNIT, A, B, _batch, _leases, _unit

from rust_cleanup.artefact_vocabulary import GroupState
from rust_cleanup.artefact_vocabulary import GuardResult as Guard
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_batch import run_batch
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.reclaim import BuildStatus, LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.profile_guard import GuardOutcome

    type _Row = tuple[Path, str, Path | type[LeaseIdentityError]]


def test_empty_batch_needs_no_lease() -> None:
    """No position can justify acquisition, release or recording."""
    world = World(A)
    run_batch(_batch([]), _leases(world), world.ports(), resolve=_unit)
    assert not world.calls, world.calls
    assert not world.records, world.records


def test_batch_cap_without_prior_selection() -> None:
    """Run 512 successes directly and require an untouched final position."""
    batch = _batch([(A, "debug")] * 513)
    world = World(A)
    run_batch(batch, _leases(world), world.ports(), resolve=_unit)
    assert world.calls.count("remove") == 512, "extra removal"
    assert [r.group for r in world.records] == [r.group for r in batch.records], (
        "changed positions"
    )
    *completed, last = world.records
    assert all(r.completed_members == world.removes for r in completed), completed
    assert last.reason is Reason.BATCH_GROUP_CAP, last
    assert not last.completed_members, last


@pytest.mark.parametrize("inner", [True, False])
@pytest.mark.parametrize("interrupted", [True, False])
def test_batch_release_errors(*, inner: bool, interrupted: bool) -> None:
    """A release error escapes alone and annotates an earlier interruption."""
    world = World(A)
    fault = RuntimeError("release")
    stop = KeyboardInterrupt()
    outer = mock.Mock(side_effect=None if inner else fault)
    registry = stub(
        try_exclusive=lambda _: (LeaseStatus.ACQUIRED, stub(unit=UNIT, release=outer))
    )

    @contextlib.contextmanager
    def guard(target: Path, profile: PurePosixPath) -> cabc.Generator[GuardOutcome]:
        """Inject failure after releasing the inner guard.

        Yields
        ------
        GuardOutcome
            The scripted acquisition.
        """
        try:
            with world.hold(target, profile) as result:
                yield result
        finally:
            if inner:
                raise fault

    ports = dataclasses.replace(
        world.ports(),
        guard=guard,
        running=mock.Mock(side_effect=stop) if interrupted else lambda _: False,
    )
    expected = stop if interrupted else fault
    with pytest.raises(type(expected)) as raised:
        run_batch(_batch([(A, "debug")]), registry, ports, resolve=_unit)
    assert raised.value is expected, "lost primary"
    assert world.calls.count("release") == 1, "inner release count"
    outer.assert_called_once_with()
    if interrupted:
        operation = "Profile guard" if inner else "Group lease"
        assert stop.__notes__ == [f"{operation} release also failed (RuntimeError)"], (
            "lost secondary"
        )


@pytest.mark.parametrize("change", ["stable", "moved", "unknown", "os-error"])
def test_mapping_behind_busy_profile(change: str) -> None:
    """A narrower profile veto cannot hide the target's changed mapping."""
    world = World(A, guard=(Guard.BUSY, Reason.GUARD_BUSY))
    batch = _batch([(A, "debug"), (A, "debug"), (A, "release"), (B, "debug")])
    second = {
        "stable": UNIT,
        "moved": B,
        "unknown": LeaseIdentityError,
        "os-error": OSError,
    }
    resolve = mock.Mock(side_effect=[UNIT, second[change], UNIT, UNIT])

    def guard(
        target: Path, profile: PurePosixPath
    ) -> contextlib.AbstractContextManager[GuardOutcome]:
        """Only the first guard is busy.

        Returns
        -------
        AbstractContextManager
            The normal scripted guard after the initial refusal.
        """
        if world.records:
            world.guard = Guard.ACQUIRED, None
        return world.hold(target, profile)

    run_batch(
        batch,
        _leases(world),
        dataclasses.replace(world.ports(), guard=guard),
        resolve=resolve,
    )
    expected = [Reason.GUARD_BUSY, Reason.GUARD_BUSY, None, None]
    if change != "stable":
        expected[1:3] = [Reason.LEASE_UNKNOWN] * 2
        assert not world.records[2].completed_members, "release profile was reclaimed"
    assert [result.reason for result in world.records] == expected, change
    assert world.calls.count("guard") == (3 if change == "stable" else 2), change
    assert world.records[-1].completed_members == world.removes, "sibling stopped"


def test_release_only_handle_cannot_authorize_a_group() -> None:
    """A releasable handle without its bound unit must still be returned."""
    world = World(A)
    release = mock.Mock()
    lease = stub(release=release)
    acquire = mock.Mock(return_value=(LeaseStatus.ACQUIRED, lease))
    batch = _batch()
    run_batch(batch, stub(try_exclusive=acquire), world.ports(), resolve=_unit)
    acquire.assert_called_once_with(UNIT)
    release.assert_called_once_with()
    assert not world.calls, "entered the target without a bound lease"
    assert [r.reason for r in world.records] == [Reason.LEASE_UNKNOWN] * len(
        batch.records
    ), world.records


def test_active_build_reason_survives_a_later_mapping_change() -> None:
    """A subsequent lookup cannot overwrite the first target-wide refusal."""
    world = World(A, build=BuildStatus.ACTIVE)
    batch = _batch([(A, "debug"), (A, "release"), (A, "debug")])
    resolve = mock.Mock(side_effect=[UNIT, B, UNIT])
    run_batch(batch, _leases(world), world.ports(), resolve=resolve)
    assert resolve.call_args_list == [mock.call(A)] * 3, "mapping change not observed"
    assert [r.reason for r in world.records] == [Reason.ACTIVE_BUILD] * 3, world.records
    assert world.calls.count("guard") == 1, "revived a stopped target"
    assert "remove" not in world.calls, "removed from an active target"


@pytest.mark.parametrize("interrupted", [True, False])
def test_recording_failure(*, interrupted: bool) -> None:
    """A reporting failure escapes alone but cannot replace cancellation."""
    world = World(A)
    stop = KeyboardInterrupt()
    fault = RuntimeError("private diagnostic")
    record_attempt = mock.Mock(side_effect=fault)
    running = mock.Mock(side_effect=stop) if interrupted else lambda _: False
    ports = dataclasses.replace(world.ports(), running=running, record=record_attempt)
    expected = stop if interrupted else fault
    with pytest.raises(type(expected)) as raised:
        run_batch(_batch([(A, "debug")]), _leases(world), ports, resolve=_unit)
    assert raised.value is expected, "lost primary"
    record_attempt.assert_called_once()
    record = record_attempt.call_args.args[0]
    assert world.calls.count("release") == 1, world.calls
    assert world.calls.count("outer-release") == 1, world.calls
    assert world.calls.count("remove") == int(not interrupted), world.calls
    if interrupted:
        assert record.state is GroupState.PRESERVED, record
        assert record.reason is Reason.CANCELLED, record
        assert not record.completed_members, record
        assert stop.__notes__ == ["Group recording also failed (RuntimeError)"], stop
    else:
        assert record.state is GroupState.COMPLETED, record
        assert record.reason is None, record
        assert record.completed_members == world.removes, record


@pytest.mark.parametrize("raised", [False, True])
def test_recording_after_partial_removal(*, raised: bool) -> None:
    """An uncertain final unlink cannot displace the confirmed earlier one."""
    interrupted = OSError("removal")
    world = (
        World(A, ending=interrupted)
        if raised
        else World(A, removes=(FIRST,), ending=Reason.REMOVAL_FAILED)
    )
    reporting = RuntimeError("reporting")
    sink = mock.Mock(side_effect=reporting)
    ports = dataclasses.replace(world.ports(), record=sink)
    expected = interrupted if raised else reporting
    with pytest.raises(type(expected)) as caught:
        run_batch(_batch([(A, "debug")]), _leases(world), ports, resolve=_unit)
    assert caught.value is expected, "wrong primary"
    sink.assert_called_once()
    record = sink.call_args.args[0]
    assert record.state is GroupState.FAILED, record
    assert record.reason is Reason.REMOVAL_FAILED, record
    assert record.completed_members == (FIRST,), record
    for operation in ("remove", "release", "outer-release"):
        assert world.calls.count(operation) == 1, world.calls
    if raised:
        assert interrupted.__notes__ == [
            "Group recording also failed (RuntimeError)"
        ], interrupted


@pytest.mark.parametrize(("elapsed", "expired"), [(4.999, False), (5.0, True)])
def test_mapping_time_is_charged(elapsed: float, *, expired: bool) -> None:
    """A slow resolver can exhaust the lease before even the first guard."""
    world = World(A)
    resolve = mock.Mock(return_value=UNIT)
    releases = []

    def record(result: GroupDisposition) -> None:
        """Observe lease custody at the point of reporting."""
        releases.append("outer-release" in world.calls)
        world.records.append(result)

    ports = dataclasses.replace(
        world.ports(), clock=lambda: elapsed if resolve.called else 0.0, record=record
    )
    run_batch(
        _batch([(A, "debug"), (B, "release")]), _leases(world), ports, resolve=resolve
    )
    assert resolve.call_count == (1 if expired else 2), resolve.call_args_list
    assert world.calls.count("guard") == (0 if expired else 2), world.calls
    assert releases == [expired, expired], releases
    reason = Reason.BATCH_HOLD_TIME if expired else None
    assert [r.reason for r in world.records] == [reason, reason], world.records


@given(
    rows=st.lists(
        st.tuples(
            st.sampled_from([A, B]),
            st.sampled_from(["debug", "release"]),
            st.sampled_from([UNIT, B, LeaseIdentityError]),
        ),
        min_size=1,
        max_size=24,
    ),
    mode=st.sampled_from(["free", "busy", "active"]),
)
def test_mapping_prefixes(rows: list[_Row], mode: str) -> None:
    """Project each target's history independently of intervening siblings."""
    world = World(A)
    match mode:
        case "busy":
            world.guard = Guard.BUSY, Reason.GUARD_BUSY
        case "active":
            world.build = BuildStatus.ACTIVE
    targets, profiles, outcomes = zip(*rows, strict=True)
    batch = _batch(list(zip(targets, profiles, strict=True)))
    resolve = mock.Mock(side_effect=outcomes)
    run_batch(batch, _leases(world), world.ports(), resolve=resolve)
    assert [r.group for r in world.records] == [r.group for r in batch.records], rows
    assert resolve.call_args_list == list(map(mock.call, targets)), rows
    projected = (_project(rows[:end], mode) for end in range(1, len(rows) + 1))
    reasons, tried = zip(*projected, strict=True)
    assert tuple(r.reason for r in world.records) == reasons, rows
    assert world.calls.count("guard") == sum(tried), rows


def _project(prefix: list[_Row], mode: str) -> tuple[Reason | None, bool]:
    """Read one expected outcome from just the final target's history.

    Returns
    -------
    tuple
        For example, a busy profile is tried only on its first valid visit.
    """
    target, profile, _ = prefix[-1]
    local = [(p, v) for t, p, v in prefix if t == target]
    if mode == "active" and local[0][1] == UNIT:
        return Reason.ACTIVE_BUILD, len(local) == 1
    if any(value != UNIT for _, value in local):
        return Reason.LEASE_UNKNOWN, False
    if mode == "busy":
        return Reason.GUARD_BUSY, local.count((profile, UNIT)) == 1
    return None, True
