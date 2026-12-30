"""Challenge the dispatcher independently of selection and command reporting."""

import contextlib
import dataclasses
import typing as typ
from unittest import mock

import pytest
from attempt_support import stub
from attempt_world import World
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

    from rust_cleanup.profile_guard import GuardOutcome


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


@pytest.mark.parametrize("change", ["stable", "moved", "unknown"])
def test_mapping_behind_busy_profile(change: str) -> None:
    """A narrower profile veto cannot hide the target's changed mapping."""
    world = World(A, guard=(Guard.BUSY, Reason.GUARD_BUSY))
    batch = _batch([(A, "debug"), (A, "debug"), (A, "release"), (B, "debug")])
    second = {"stable": UNIT, "moved": B, "unknown": LeaseIdentityError}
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
