"""One attempt on one group: each check alone, what it records and what it stops.

Every expected value is written by hand from Table 2 of the 3.1.2 plan.
"""

import dataclasses
import errno
import typing as typ
from unittest import mock

import pytest
from attempt_world import FIRST, IDENTITY, PROFILE, SECOND, World

from rust_cleanup import anchored
from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import GroupState as State
from rust_cleanup.artefact_vocabulary import GuardResult as Guard
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import AttemptPorts, Stops, attempt_group
from rust_cleanup.reclaim import BuildStatus, FileIdentity, ScopeStatus
from rust_cleanup.running_programs import Observation

if typ.TYPE_CHECKING:
    from pathlib import Path, PurePosixPath


def _planned(target: Path) -> GroupDisposition:
    """Give a planned group with a known estimate.

    Returns
    -------
    GroupDisposition
        In the ``planned`` state.
    """
    group = ArtefactGroup(target, PROFILE, "0" * 16, GroupLayout.LEGACY, 1.0)
    return GroupDisposition(group, State.PLANNED, estimated_bytes=7)


def _attempt(
    world: World,
) -> tuple[State, Reason | None, tuple[PurePosixPath, ...], Stops]:
    """Attempt the group once.

    Returns
    -------
    tuple
        The state, reason and members recorded, and what the attempt stops.
    """
    result = attempt_group(_planned(world.target), IDENTITY, world.ports())
    assert world.records == [result.record], "recorded other than once"
    assert result.record.estimated_bytes == 7, "the estimate was lost"
    record = result.record
    return record.state, record.reason, record.completed_members, result.stops


def _kept(reason: Reason, stops: Stops) -> tuple[object, ...]:
    """Write one preserved row.

    Returns
    -------
    tuple
        As :func:`_attempt` gives it.
    """
    return State.PRESERVED, reason, (), stops


def _failed(reason: Reason) -> tuple[object, ...]:
    """Write one row that failed after its first member.

    Returns
    -------
    tuple
        As :func:`_attempt` gives it.
    """
    return State.FAILED, reason, (FIRST,), Stops.PROFILE


BEFORE_REMOVAL: dict[str, tuple[dict[str, typ.Any], Reason, Stops]] = {
    "target-replaced": (
        {"identity": FileIdentity(1, 3)},
        Reason.REVALIDATION_CHANGED,
        Stops.TARGET,
    ),
    "out-of-scope": (
        {"scope": ScopeStatus.LINK},
        Reason.REVALIDATION_CHANGED,
        Stops.TARGET,
    ),
    "evidence-gone": (
        {"declined": "no-evidence"},
        Reason.REVALIDATION_CHANGED,
        Stops.TARGET,
    ),
    "mount-on-target": (
        {"mount": "mount-point"},
        Reason.MEMBER_OTHER_DEVICE,
        Stops.TARGET,
    ),
    "mounts-unknown": (
        {"mount": "mount-unknown"},
        Reason.INVENTORY_UNAVAILABLE,
        Stops.TARGET,
    ),
    "no-access-times": (
        {"atime": Reason.ATIME_DISABLED},
        Reason.ATIME_DISABLED,
        Stops.TARGET,
    ),
    "guard-busy": (
        {"guard": (Guard.BUSY, Reason.GUARD_BUSY)},
        Reason.GUARD_BUSY,
        Stops.PROFILE,
    ),
    "guard-unsupported": (
        {"guard": (Guard.UNSUPPORTED, Reason.GUARD_LOCK_MISSING)},
        Reason.GUARD_LOCK_MISSING,
        Stops.PROFILE,
    ),
    "guard-unknown": (
        {"guard": (Guard.UNKNOWN, Reason.GUARD_UNKNOWN)},
        Reason.GUARD_UNKNOWN,
        Stops.PROFILE,
    ),
    "build-active": (
        {"build": BuildStatus.ACTIVE},
        Reason.ACTIVE_BUILD,
        Stops.TARGET,
    ),
    "build-uncertain": (
        {"build": BuildStatus.UNCERTAIN},
        Reason.ACTIVE_BUILD,
        Stops.TARGET,
    ),
    "program-running": ({"running": True}, Reason.ACTIVE_BUILD, Stops.TARGET),
    "locks-changed": (
        {"checked": Reason.REVALIDATION_CHANGED, "locks_current": False},
        Reason.REVALIDATION_CHANGED,
        Stops.PROFILE,
    ),
    "locks-unread": (
        {
            "checked": Reason.REVALIDATION_CHANGED,
            "locks_current": OSError(errno.EIO, "no"),
        },
        Reason.REVALIDATION_CHANGED,
        Stops.PROFILE,
    ),
    "too-slow": ({"seconds": 5.5}, Reason.BATCH_HOLD_TIME, Stops.PROFILE),
    # The hold runs from the guard's acquisition, not from the second listing.
    "slow-inspection": (
        {"inspect_seconds": 5.5},
        Reason.BATCH_HOLD_TIME,
        Stops.PROFILE,
    ),
}


@pytest.mark.parametrize("name", BEFORE_REMOVAL)
def test_a_check_that_fails_keeps_the_group(name: str, tmp_path: Path) -> None:
    """One thing is disturbed; the remover is not reached."""
    changes, reason, stops = BEFORE_REMOVAL[name]
    world = World(tmp_path, **changes)

    assert _attempt(world) == _kept(reason, stops), "recorded otherwise"
    assert "remove" not in world.calls, "removal was reached"
    assert world.calls.count("guard") == world.calls.count("release"), "still held"


# What each reason stops when the second listing gives it and the locks hold.
# Every reason is named, so that a new one has to be placed.
LISTING_STOPS = dict.fromkeys(Reason, Stops.NOTHING) | {
    Reason.MEMBER_OTHER_DEVICE: Stops.PROFILE,
}
PLACED = """
active-build lease-held lease-unknown whole-target-in-unit batch-group-cap
batch-hold-time cancelled guard-busy guard-lock-missing guard-lock-unlisted
guard-unknown guard-filesystem-unsupported atime-disabled atime-mount-unmatched
atime-overlay atime-sources-disagree atime-unreadable atime-evidence-read-refused
fingerprint-unknown revalidation-changed removal-failed inventory-unavailable
orphan-entry unrecognized-name ambiguous-build-entry unrecognized-unit-entry
unsupported-layout nested-target-root member-link member-other-device
unwitnessed-kind no-output shared-fingerprint run-group-cap
""".split()  # ruff: ignore[split-static-string] - a list would treble it.


def test_every_reason_has_a_place() -> None:
    """A new reason must be added here, with a decision about what it stops."""
    assert sorted(Reason) == sorted(PLACED), "a reason has no place in the division"


@pytest.mark.parametrize("reason", PLACED)
def test_a_reason_from_the_second_listing(reason: str, tmp_path: Path) -> None:
    """Only a mount reaches past the group."""
    world = World(tmp_path, checked=Reason(reason))

    found = _attempt(world)

    assert found == _kept(Reason(reason), LISTING_STOPS[Reason(reason)]), reason


ENDINGS: dict[str, tuple[dict[str, typ.Any], tuple[object, ...]]] = {
    "removed": ({}, (State.COMPLETED, None, (FIRST, SECOND), Stops.NOTHING)),
    "changed-after-one": (
        {"removes": (FIRST,), "ending": Reason.REVALIDATION_CHANGED},
        _failed(Reason.REVALIDATION_CHANGED),
    ),
    "failed-after-one": (
        {"removes": (FIRST,), "ending": Reason.REMOVAL_FAILED},
        _failed(Reason.REMOVAL_FAILED),
    ),
    "exactly-at-the-limit": (
        {"seconds": 5.0},
        (State.COMPLETED, None, (FIRST, SECOND), Stops.NOTHING),
    ),
}


@pytest.mark.parametrize("name", ENDINGS)
def test_what_the_remover_answers_is_recorded(name: str, tmp_path: Path) -> None:
    """A removal that stopped is ``failed`` only if something went."""
    changes, expected = ENDINGS[name]

    assert _attempt(World(tmp_path, **changes)) == expected, name


ORDER = [
    "identity",
    "scope",
    "evidence",
    "mount",
    "atime",
    "guard",
    "inspect",
    "running",
    "revalidate",
    "remove",
    "release",
]


def test_the_order_of_one_attempt(tmp_path: Path) -> None:
    """The guard is held from before the inspection until after the removal."""
    world = World(tmp_path)

    _attempt(world)

    assert world.calls == ORDER, "asked in another order"


def test_what_each_look_is_asked_of(tmp_path: Path) -> None:
    """Processes and programs of the whole target, access times of the profile."""
    world = World(tmp_path)

    _attempt(world)

    asked = {name: world.asked[name] for name in ("inspect", "running", "atime")}
    assert asked == {
        "inspect": (tmp_path,),
        "running": (tmp_path,),
        "atime": (tmp_path / "debug",),
    }, "asked of another directory"


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (State.PRESERVED, Reason.BATCH_GROUP_CAP),
        (State.COMPLETED, None),
        (State.FAILED, Reason.REMOVAL_FAILED),
    ],
)
def test_only_a_planned_group_is_attempted(
    state: State, reason: Reason | None, tmp_path: Path
) -> None:
    """Anything else is refused before a port is asked, and records nothing."""
    world = World(tmp_path)
    disposition = dataclasses.replace(_planned(tmp_path), state=state, reason=reason)

    with pytest.raises(ValueError, match="planned"):
        attempt_group(disposition, IDENTITY, world.ports())

    assert (world.calls, world.records) == ([], []), "something was asked"


# Names listed by the remover, those really gone, and what may be recorded: a
# record after entry is failed even if no member can be confirmed.
INTERRUPTED = [
    ((), (), ()),
    ((FIRST,), (), ()),
    ((FIRST,), (FIRST,), ()),
    ((FIRST, SECOND), (FIRST,), (FIRST,)),
    ((FIRST, SECOND), (FIRST, SECOND), (FIRST,)),
]


@pytest.mark.parametrize("row", INTERRUPTED)
@pytest.mark.parametrize(
    "raised",
    [(KeyboardInterrupt, Reason.CANCELLED), (ValueError, Reason.REMOVAL_FAILED)],
    ids=["interrupt", "error"],
)
def test_an_exception_is_recorded_and_goes_on(
    tmp_path: Path,
    row: tuple[tuple[PurePosixPath, ...], ...],
    raised: tuple[type[BaseException], Reason],
) -> None:
    """No member still on disk is called removed."""
    (listed, gone, members), (error, reason) = row, raised
    state = State.FAILED
    (tmp_path / "debug/deps").mkdir(parents=True)
    for name in {FIRST, SECOND}.difference(gone):
        (tmp_path / name).touch()
    world = World(tmp_path, removes=listed, ending=error())

    with pytest.raises(error):
        attempt_group(_planned(tmp_path), IDENTITY, world.ports())

    [record] = world.records
    assert (record.state, record.reason, record.completed_members) == (
        state,
        reason,
        members,
    ), "the confirmed prefix is wrong"
    assert world.calls[-1] == "release", "the guard was not let go"


def test_an_exception_before_removal_keeps_the_group(tmp_path: Path) -> None:
    """A port that raises is recorded and not swallowed."""

    def broken(_directory: Path) -> bool:
        """Fail as no port should.

        Raises
        ------
        ValueError
            Always.
        """
        raise ValueError

    world = World(tmp_path)

    with pytest.raises(ValueError):  # ruff: ignore[pytest-raises-too-broad] - raised bare by the port above.
        attempt_group(
            _planned(tmp_path),
            IDENTITY,
            dataclasses.replace(world.ports(), running=broken),
        )

    [record] = world.records
    found = record.state, record.reason

    assert found == (State.PRESERVED, Reason.REMOVAL_FAILED), "not recorded"
    assert world.calls[-1] == "release", "the guard was not let go"


def test_a_later_attempt_counts_only_what_it_removed(tmp_path: Path) -> None:
    """What went in a removal that stopped halfway is not counted again."""
    halfway = World(tmp_path, removes=(FIRST,), ending=Reason.REMOVAL_FAILED)
    later = World(tmp_path, removes=(SECOND,), ending=Reason.REMOVAL_FAILED)

    assert _attempt(halfway) == _failed(Reason.REMOVAL_FAILED), "not failed"
    assert _attempt(later)[2] == (SECOND,), "an earlier attempt's entry was counted"


def test_an_entry_that_cannot_be_told_is_not_called_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The exception path never reopens an uncertain name."""
    world = World(tmp_path, ending=KeyboardInterrupt())

    failing = mock.Mock(side_effect=OSError(errno.EIO, "input/output error"))
    monkeypatch.setattr(anchored, "open_below", failing)

    with pytest.raises(KeyboardInterrupt):
        attempt_group(_planned(tmp_path), IDENTITY, world.ports())

    [record] = world.records
    assert record.completed_members == (FIRST,), "called gone without knowing"
    failing.assert_not_called()


@pytest.mark.parametrize("answer", list(Observation))
def test_default_program_veto(tmp_path: Path, answer: Observation) -> None:
    """Only a completed negative observation reaches the second listing."""
    world = World(tmp_path)
    ports = world.ports()
    default = AttemptPorts(ports.checks, ports.invocation, ports.record)
    actual = dataclasses.replace(ports, running=default.running)
    with mock.patch(
        "rust_cleanup.group_attempt.runs_within", return_value=answer
    ) as read:
        result = attempt_group(_planned(tmp_path), IDENTITY, actual)
    read.assert_called_once_with(tmp_path)
    clear = answer is Observation.NO_MATCH
    assert ("revalidate" in world.calls) is clear, world.calls
    assert ("remove" in world.calls) is clear, world.calls
    assert result.stops is (Stops.NOTHING if clear else Stops.TARGET), answer
    assert result.record.reason is (None if clear else Reason.ACTIVE_BUILD), answer
