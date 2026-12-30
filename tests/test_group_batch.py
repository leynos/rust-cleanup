"""A unit's lease, fixed positions and stops across interleaved group attempts.

Exercise run_batch with scripted attempts and real registry controls. Supply
the fixed rows and recording lease used in test_batch_boundaries.
"""

import dataclasses
import typing as typ
from pathlib import Path

import pytest
from attempt_support import stub
from attempt_world import IDENTITY, World
from hypothesis import given
from hypothesis import strategies as st
from relisting_support import invocation
from test_artefact_selection import _group

from rust_cleanup.artefact_contracts import GroupCounts, TargetInventory
from rust_cleanup.artefact_selection import UnitCandidates, planned
from rust_cleanup.artefact_vocabulary import GroupState as State
from rust_cleanup.artefact_vocabulary import GuardResult as Guard
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_batch import UnitBatch, run_batch
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.pressure import FilesystemIdentity
from rust_cleanup.reclaim import BuildStatus, FileIdentity, LeaseStatus, TargetCandidate

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.reclaim import LeaseGuard

UNIT = Path("/w/target")
A = UNIT / "one/target"
B = UNIT / "two/target"
DISK = FilesystemIdentity(Path("/w"), IDENTITY.device)
ROWS = ((A, "debug"), (B, "debug"), (A, "release"), (A, "debug"), (B, "debug"))


def _batch(rows: cabc.Sequence[tuple[Path, str]] = ROWS) -> UnitBatch:
    """Plan the rows in increasing last-use order.

    Returns
    -------
    UnitBatch
        The fixed positions and candidates.
    """
    records = planned(
        _group(str(i), float(i), str(target), profile=profile)
        for i, (target, profile) in enumerate(rows)
    )
    targets = {path: TargetCandidate(path, DISK, 0.0, IDENTITY) for path, _ in rows}
    return UnitBatch(DISK, UNIT, records, targets)


def _leases(
    world: World, status: LeaseStatus = LeaseStatus.ACQUIRED, held: Path | None = UNIT
) -> LeaseGuard:
    """Report the actual unit held, independent of what a path lookup says.

    Returns
    -------
    LeaseGuard
        A port recording both ends of the outer lease.
    """

    def acquire(unit: Path) -> tuple[LeaseStatus, object | None]:
        """Record the acquisition.

        Returns
        -------
        tuple
            The scripted status and handle.
        """
        world.calls.append(str(unit))
        if held is None:
            return status, None
        return status, stub(
            unit=held, release=lambda: world.calls.append("outer-release")
        )

    return stub(try_exclusive=acquire)


def _unit(_path: Path) -> Path:
    """Resolve both targets to the same unit.

    Returns
    -------
    Path
        The planned unit.
    """
    return UNIT


@pytest.mark.parametrize(
    ("status", "held", "reason"),
    [
        (LeaseStatus.BUSY, None, Reason.LEASE_HELD),
        (LeaseStatus.UNKNOWN, None, Reason.LEASE_UNKNOWN),
        (LeaseStatus.ACQUIRED, None, Reason.LEASE_UNKNOWN),
        (LeaseStatus.ACQUIRED, Path("/wrong"), Reason.LEASE_UNKNOWN),
    ],
)
def test_a_refusal_or_wrong_acquisition_stops_the_unit(
    status: LeaseStatus, held: Path | None, reason: Reason
) -> None:
    """Matching planned and live paths cannot redeem a lease on another unit."""
    world = World(A)
    run_batch(_batch(), _leases(world, status, held), world.ports(), resolve=_unit)
    expected = [str(UNIT)] + (["outer-release"] if held else [])
    assert world.calls == expected, "retried, leaked or entered the target"
    assert [r.reason for r in world.records] == [reason] * len(ROWS), "wrong refusal"


@pytest.mark.parametrize(
    ("fault", "completed"),
    [
        ("busy", ["1", "2", "4"]),
        ("missing", ["1", "2", "4"]),
        ("active", ["1", "4"]),
        ("partial", ["1", "2", "4"]),
        ("local", ["1", "2", "3", "4"]),
    ],
)
def test_a_stop_is_scoped_across_interleaved_groups(
    fault: str, completed: list[str]
) -> None:
    """Two removals report the same reason but only partial progress stops a profile."""
    world = World(A)
    world.guard = {
        "busy": (Guard.BUSY, Reason.GUARD_BUSY),
        "missing": (Guard.UNSUPPORTED, Reason.GUARD_LOCK_MISSING),
    }.get(fault, world.guard)
    if fault in {"partial", "local"}:
        world.ending = Reason.REMOVAL_FAILED
        if fault == "local":
            world.removes = ()

    def record(result: GroupDisposition) -> None:
        """Clear the injected failure after the first attempt."""
        world.records.append(result)
        world.guard = Guard.ACQUIRED, None
        world.ending = None
        world.removes = World(A).removes

    def detect(_target: Path) -> BuildStatus:
        """Ask the first attempt to stop its target when a build appears.

        Returns
        -------
        BuildStatus
            Only the first attempt may encounter a build.
        """
        busy = fault == "active" and not world.records
        return BuildStatus.ACTIVE if busy else BuildStatus.FREE

    ports = world.ports()
    checks = dataclasses.replace(
        ports.checks, detector_factory=lambda: stub(detect=detect)
    )
    ports = dataclasses.replace(
        ports, checks=checks, record=record, invocation=invocation()
    )
    run_batch(_batch(), _leases(world), ports, resolve=_unit)
    assert [
        r.group.hash for r in world.records if r.state is State.COMPLETED
    ] == completed, fault
    assert world.calls.count("guard") == 1 + len(completed), "attempted a stopped group"
    assert world.calls.count("release") == 1 + len(completed), "guard leaked"
    assert world.calls[0] == str(UNIT), "outer lease not first"
    assert world.calls[-1] == "outer-release", "outer lease released early"
    assert world.calls.count(str(UNIT)) == 1, "more than one lease"
    assert world.records[3].reason == world.records[0].reason or fault == "local", fault
    assert len(world.records) == len(ROWS), "lost position"
    assert GroupCounts.from_dispositions(world.records).failed == int(
        fault == "partial"
    ), fault


@pytest.mark.parametrize(("elapsed", "count"), [(4.999, 2), (5.0, 1), (5.001, 1)])
def test_the_batch_clock_is_checked_between_attempts(
    elapsed: float, count: int
) -> None:
    """A started attempt finishes, even when it takes the batch past its deadline."""
    world = World(A)
    ports = dataclasses.replace(
        world.ports(), clock=lambda: elapsed if world.records else 0.0
    )
    run_batch(_batch(ROWS[:2]), _leases(world), ports, resolve=_unit)
    assert world.calls.count("guard") == count, "wrong side of the deadline"
    assert world.records[0].state is State.COMPLETED, "interrupted a removal"
    expected = Reason.BATCH_HOLD_TIME if count == 1 else None
    assert world.records[1].reason == expected, "second slot"


def test_a_failed_usage_read_stops_all_remaining_groups() -> None:
    """A stop after one success reaches every target in the unit."""
    world = World(A)
    run_batch(
        _batch(),
        _leases(world),
        world.ports(),
        resolve=_unit,
        should_stop=lambda: bool(world.records),
    )
    assert [r.reason for r in world.records] == [None] + [
        Reason.INVENTORY_UNAVAILABLE
    ] * 4, "usage"
    assert world.calls.count("guard") == 1, "continued after losing usage"


def test_512_busy_profiles_do_not_buy_an_extra_slot() -> None:
    """A planning shortfall uses no slot, but each later refusal uses one."""
    world = World(A, guard=(Guard.BUSY, Reason.GUARD_BUSY))
    batch = _batch([(A, f"p{i}") for i in range(513)])
    groups = tuple(record.group for record in batch.records)
    unit = UnitCandidates()
    unit.add(
        TargetInventory(
            A, 0.0, groups=groups, preserved_groups=((Reason.GUARD_LOCK_MISSING, 1),)
        )
    )
    settled = unit.settle(None)
    assert settled.preserved == {
        Reason.BATCH_GROUP_CAP: 1,
        Reason.GUARD_LOCK_MISSING: 1,
    }, "planning"
    assert settled.candidates == groups[:512], "wrong cut"
    fixed = dataclasses.replace(batch, records=planned(settled.candidates))
    run_batch(fixed, _leases(world), world.ports(), resolve=_unit)
    assert world.calls.count("guard") == 512, "wrong number of slots"
    assert [r.reason for r in world.records] == [Reason.GUARD_BUSY] * 512, "refusals"


@pytest.mark.parametrize(
    "fault", ["absent", "unknown", "moved", "wrong-device", "other-plan", "wrong-path"]
)
def test_a_target_must_still_match_its_plan(fault: str) -> None:
    """A missing identity can never be supplied by a fresh stat."""
    world = World(A)
    batch = _batch()
    original = batch.targets[A]
    targets = dict(batch.targets)
    if fault == "absent":
        del targets[A]
    else:
        targets[A] = {
            "unknown": dataclasses.replace(original, identity=None),
            "moved": dataclasses.replace(original, identity=FileIdentity(1, 42)),
            "wrong-device": dataclasses.replace(original, identity=FileIdentity(2, 2)),
            "other-plan": dataclasses.replace(
                original, filesystem=FilesystemIdentity(B, 1)
            ),
            "wrong-path": dataclasses.replace(original, path=B),
        }[fault]
    run_batch(
        dataclasses.replace(batch, targets=targets),
        _leases(world),
        world.ports(),
        resolve=_unit,
    )
    if fault == "wrong-device":
        assert world.records[0].reason is Reason.MEMBER_OTHER_DEVICE, fault
    assert world.calls.count("guard") == 2, "checked the wrong target"
    completed = [r.group.target for r in world.records if r.state is State.COMPLETED]
    assert completed == [B, B], fault


@pytest.mark.parametrize("failure", ["moved", "unknown"])
def test_a_second_mapping_can_stop_a_target(failure: str) -> None:
    """After a change, even a return to the original unit cannot admit a group."""
    world = World(A)

    def resolve(path: Path) -> Path:
        """Move one target between its first two attempts.

        Returns
        -------
        Path
            The unit now.

        Raises
        ------
        LeaseIdentityError
            For an unreadable mapping.
        """
        if path == A and len(world.records) == 2:
            if failure == "unknown":
                raise LeaseIdentityError
            return B
        return UNIT

    run_batch(_batch(), _leases(world), world.ports(), resolve=resolve)
    withheld = Reason.LEASE_UNKNOWN
    assert [r.reason for r in world.records] == [
        None,
        None,
        withheld,
        withheld,
        None,
    ], failure


@given(rows=st.lists(st.sampled_from(ROWS), min_size=1, max_size=24))
def test_busy_profiles_are_tried_only_once(rows: list[tuple[Path, str]]) -> None:
    """Each unique pair reaches a guard, no matter how many stops intervene."""
    world = World(A, guard=(Guard.BUSY, Reason.GUARD_BUSY))
    batch = _batch(rows)
    run_batch(batch, _leases(world), world.ports(), resolve=_unit)
    assert world.calls.count("guard") == len(set(rows)), "profile revisited or missed"
    assert [r.group for r in world.records] == [r.group for r in batch.records], (
        "reordered"
    )


def test_a_real_outer_lease_survives_until_interrupt_unwinding(tmp_path: Path) -> None:
    """Try a shared claim during the attempt and again after cancellation."""
    target = tmp_path / "target"
    target.mkdir()
    registry = LeaseRegistry(tmp_path / "leases")
    world = World(target)

    def interrupt(path: Path) -> bool:
        """Check the real lease during process inspection and cancel.

        Raises
        ------
        KeyboardInterrupt
            To test both layers' release paths.
        """
        status, lease = registry.acquire_shared(path, wait=False)
        if lease is not None:
            lease.release()
        assert status is LeaseStatus.BUSY, "writer admitted"
        raise KeyboardInterrupt

    batch = dataclasses.replace(_batch([(target, "debug")] * 2), unit=target)
    ports = dataclasses.replace(world.ports(), running=interrupt)
    with pytest.raises(KeyboardInterrupt):
        run_batch(batch, registry, ports)
    assert world.calls[-1] == "release", "inner guard leaked"
    assert [r.reason for r in world.records] == [Reason.CANCELLED], "duplicate record"
    status, lease = registry.acquire_shared(target, wait=False)
    assert status is LeaseStatus.ACQUIRED, "still excluded"
    assert lease is not None, "no handle"
    lease.release()


def test_lost_usage_prevents_the_next_units_acquisition() -> None:
    """The previous batch lost the filesystem reading."""
    world = World(A)
    run_batch(_batch(), _leases(world), world.ports(), should_stop=lambda: True)
    assert not world.calls, "tried a lease after losing usage"
    assert [r.reason for r in world.records] == [Reason.INVENTORY_UNAVAILABLE] * len(
        ROWS
    ), "suffix"


@pytest.mark.parametrize(
    ("elapsed", "reason", "checks"),
    [(6.0, Reason.BATCH_HOLD_TIME, (1, 1)), (1.0, None, (2, 0))],
)
def test_repeated_oldest_check_limits_younger_progress(
    elapsed: float, reason: Reason | None, checks: tuple[int, int]
) -> None:
    """Characterize two sweeps of one profile with only its oldest check slow."""
    batch = _batch(((A, "debug"), (A, "debug")))
    oldest, younger = batch.records
    assert oldest.group.last_used < younger.group.last_used, "wrong fixture order"
    remaining = batch.records
    state = State.PRESERVED if reason else State.COMPLETED
    for expected in checks:
        world = World(A)
        ports = dataclasses.replace(
            world.ports(),
            clock=lambda current=world: (
                elapsed if "revalidate" in current.calls else 0.0
            ),
        )
        run_batch(
            dataclasses.replace(batch, records=remaining),
            _leases(world),
            ports,
            resolve=_unit,
        )
        assert world.calls.count("revalidate") == expected, "wrong checks"
        assert world.calls.count("outer-release") == int(bool(remaining)), world.calls
        assert world.calls.count("remove") == (0 if reason else expected), world.calls
        for item, result in zip(remaining, world.records, strict=True):
            assert result.group == item.group, "unexpected order"
            assert (result.state, result.reason) == (state, reason), result
        remaining = tuple(
            item
            for item, result in zip(remaining, world.records, strict=True)
            if result.state is State.PRESERVED
        )
