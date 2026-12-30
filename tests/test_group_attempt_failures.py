"""A removal that fails at each step, and what a later sweep makes of the rest.

The production guard, listing and remover are used over a built unit. The order
of removal and every later answer are written by hand.
"""

import errno
import os
import typing as typ
from pathlib import PurePosixPath

import pytest
import relisting_support as planning
from attempt_support import ORDER, Disturbed
from attempt_support import attempt as _attempt
from test_group_survival_properties import _everything

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import TargetInventory
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import Stops

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import GroupDisposition

LEGACY, PER_UNIT = GroupLayout.LEGACY, GroupLayout.PER_UNIT
OUTPUTS: typ.Final = {LEGACY: 4, PER_UNIT: 2}
FILES: typ.Final = {LEGACY: 6, PER_UNIT: 3}


NEIGHBOUR = "f" * 16
type Candidate = tuple[PurePosixPath, GroupLayout, str]
type Counts = tuple[tuple[Reason, int], ...]


class Sweep(typ.NamedTuple):
    """What a later sweep makes of the target: candidates and reasons kept."""

    candidates: tuple[Candidate, ...]
    groups: Counts = ()
    entries: Counts = ()


def _later(target: Path) -> Sweep:
    """Walk the target again, long enough after for anything to be old.

    Returns
    -------
    Sweep
        The candidates, and the reasons of groups and entries kept.
    """
    collector = ArtefactCollector(target)
    found = inventory_target(target, collector)
    bare = TargetInventory(
        target, found.newest_mtime, unavailable=Reason.INVENTORY_UNAVAILABLE
    )
    read = inventories.assemble(bare, collector, planning.invocation(20), renewed=False)
    assert read.unavailable is None, read
    assert all(group.target == target for group in read.groups), read
    candidates = tuple(sorted((g.profile, g.layout, g.hash) for g in read.groups))
    return Sweep(candidates, read.preserved_groups, read.preserved_entries)


# Legacy retains the empty fingerprint and build roots until the fingerprint
# root goes. A per-unit root counts once, even when no profile is recognized.
LEGACY_REMAINS: typ.Final = {
    6: (Reason.FINGERPRINT_UNKNOWN, 2),
    7: (Reason.FINGERPRINT_UNKNOWN, 2),
    8: (Reason.FINGERPRINT_UNKNOWN, 2),
    9: (Reason.ORPHAN_ENTRY, 1),
}


def _expected_later(layout: GroupLayout, removed: int, *, beside: bool) -> Sweep:
    """Say by hand what a later sweep finds after so many names have gone.

    Returns
    -------
    Sweep
        Table 3 of the plan; a whole neighbour stays a candidate in every case.
    """
    profile = PurePosixPath("debug")
    others = ((profile, layout, NEIGHBOUR),) if beside else ()
    if removed == len(ORDER[layout]):
        # The last per-unit removal leaves the unrecognized debug container.
        if layout is PER_UNIT and not beside:
            return Sweep((), entries=((Reason.UNSUPPORTED_LAYOUT, 1),))
        return Sweep(others)
    if removed < OUTPUTS[layout]:
        return Sweep(((profile, layout, planning.HASH), *others))
    if removed < FILES[layout]:
        return Sweep(others, groups=((Reason.NO_OUTPUT, 1),))
    if layout is LEGACY:
        return Sweep(others, entries=(LEGACY_REMAINS[removed],))
    why = Reason.FINGERPRINT_UNKNOWN if beside else Reason.UNSUPPORTED_LAYOUT
    return Sweep(others, entries=((why, 1),))


def _failing(
    monkeypatch: pytest.MonkeyPatch, step: int, error: BaseException, *, after: bool
) -> None:
    """Make the ``step``-th unlink or ``rmdir`` raise, before or after it acts."""
    calls: list[str] = []

    def patched(real: cabc.Callable[..., None]) -> cabc.Callable[..., None]:
        """Count one kind of removal among both.

        Returns
        -------
        collections.abc.Callable
            The call, failing at its turn.
        """

        def call(name: str, *, dir_fd: int) -> None:
            """Remove, or raise at the chosen turn."""
            calls.append(name)
            if len(calls) - 1 != step:
                real(name, dir_fd=dir_fd)
                return
            if after:
                real(name, dir_fd=dir_fd)
            raise error

        return call

    monkeypatch.setattr(os, "unlink", patched(os.unlink))
    monkeypatch.setattr(os, "rmdir", patched(os.rmdir))


class Ran(typ.NamedTuple):
    """One attempt on a fresh unit with one removal failing."""

    target: Path
    before: dict[str, tuple[int, int, bytes]]
    records: list[GroupDisposition]
    answer: tuple[Reason | None, Stops] | None


def _run(
    tmp_path: Path,
    layout: GroupLayout,
    fault: tuple[int, BaseException, bool],
    *,
    beside: bool = False,
) -> Ran:
    """Plan a unit, fail one removal, and attempt it.

    Returns
    -------
    Ran
        The target, its snapshot, the records and the answer, or ``None``.

    Raises
    ------
    KeyboardInterrupt
        If an interrupt other than the injected one reaches the caller.
    """
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    if beside:
        planning.write_unit(target, layout, "debug", NEIGHBOUR)
    (group,) = (
        found
        for found in planning.planned(target, planning.invocation())
        if found.hash == planning.HASH
    )
    records: list[GroupDisposition] = []
    before = _everything(target)
    step, error, after = fault
    disturbed = Disturbed(remove_for_real=True, kept=records.append)
    with pytest.MonkeyPatch.context() as patch:
        _failing(patch, step, error, after=after)
        try:
            answer = _attempt(group, [], disturbed)
        except KeyboardInterrupt as raised:
            if raised is not error:
                raise
            answer = None
    return Ran(target, before, records, answer)


def _says_what_went(ran: Ran, layout: GroupLayout, confirmed: int, gone: int) -> None:
    """Check the confirmed prefix independently of the actual disk prefix."""
    (record,) = ran.records
    group = record.group
    assert (group.target, group.profile, group.layout, group.hash) == (
        ran.target,
        PurePosixPath("debug"),
        layout,
        planning.HASH,
    ), group
    removed = [PurePosixPath(name) for name in ORDER[layout][:confirmed]]
    assert list(record.completed_members) == removed, "members"
    missing = set(ORDER[layout][:gone])
    assert set(ORDER[layout]) <= ran.before.keys(), "incomplete fixture"
    expected = {k: v for k, v in ran.before.items() if k not in missing}
    assert _everything(ran.target) == expected, "changed surviving tree"


EVERY_STEP = [
    (layout, step) for layout, names in ORDER.items() for step in range(len(names))
]


@pytest.mark.parametrize("beside", [False, True], ids=["alone", "beside"])
@pytest.mark.parametrize(("layout", "step"), EVERY_STEP)
def test_an_error_at_any_step_stops_there(
    layout: GroupLayout, step: int, *, beside: bool, tmp_path: Path
) -> None:
    """The record names what went and nothing else, and the rest is untouched."""
    error = OSError(errno.EACCES, "refused")

    ran = _run(tmp_path, layout, (step, error, False), beside=beside)

    # A refusal that took nothing is the group's own; after that, the profile's.
    stops = Stops.PROFILE if step else Stops.NOTHING
    assert ran.answer == (Reason.REMOVAL_FAILED, stops), "not stopped"
    state = GroupState.FAILED if step else GroupState.PRESERVED
    _says_what_went(ran, layout, step, step)
    assert ran.records[0].state is state, "refusal state"
    assert ran.records[0].reason is Reason.REMOVAL_FAILED, "recorded reason"
    later = _expected_later(layout, step, beside=beside)
    assert _later(ran.target) == later, "later sweep"


@pytest.mark.parametrize("beside", [False, True], ids=["alone", "beside"])
@pytest.mark.parametrize("after", [False, True], ids=["before", "after"])
@pytest.mark.parametrize(
    "operation",
    [
        pytest.param((layout, step), id=f"{layout}-{step}")
        for layout, step in EVERY_STEP
    ],
)
def test_an_interrupt_confirms_only_calls_before_the_interrupted_one(
    operation: tuple[GroupLayout, int], *, after: bool, beside: bool, tmp_path: Path
) -> None:
    """The last syscall may have acted even though its result was never confirmed."""
    layout, step = operation
    ran = _run(tmp_path, layout, (step, KeyboardInterrupt(), after), beside=beside)

    gone = step + after
    assert ran.answer is None, "the interrupt was swallowed"
    _says_what_went(ran, layout, step, gone)
    assert ran.records[0].state is GroupState.FAILED, "interrupted state"
    assert ran.records[0].reason is Reason.CANCELLED, "reason"
    assert _later(ran.target) == _expected_later(layout, gone, beside=beside), (
        "later sweep"
    )
