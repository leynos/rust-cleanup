"""What a removal the remover refused stops: the group alone, or the profile.

A group refused for good must not keep the rest of its profile from ever being
cleaned: the oldest group is attempted first, on every run. Every expected value
is written by hand from Table 2 of the 3.1.2 plan.
"""

import os
import typing as typ

import pytest
import relisting_support as planning
from attempt_support import Disturbed, attempt
from attempt_world import FIRST, IDENTITY, PROFILE, World

from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import GroupState as State
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_attempt import Stops, attempt_group

if typ.TYPE_CHECKING:
    from pathlib import Path

_OLDEST, _NEXT = "0" * 16, "1" * 16


@pytest.mark.skipif(os.geteuid() == 0, reason="root unlinks from any directory")
def test_a_group_refused_for_good_lets_the_next_one_go(tmp_path: Path) -> None:
    """The remover cannot unlink the oldest group's first output, ever."""
    target = tmp_path / "target"
    for unit in (_OLDEST, _NEXT):
        planning.write_unit(target, GroupLayout.LEGACY, unit_hash=unit)
    stuck = target / f"debug/build/p-{_OLDEST}/out/deep"
    stuck.chmod(0o500)
    found = planning.planned(target, planning.invocation())
    oldest, following = sorted(found, key=lambda group: group.hash)
    reached: list[typ.Any] = []

    try:
        first = attempt(oldest, reached, Disturbed(remove_for_real=True))
        second = attempt(following, reached, Disturbed(remove_for_real=True))
    finally:
        stuck.chmod(0o700)

    assert first == (Reason.REMOVAL_FAILED, Stops.NOTHING), "the profile stopped"
    assert not reached[0].completed_members, "something of the refused group went"
    assert second == (None, Stops.NOTHING), "the next group was not removed"
    assert not (target / f"debug/deps/libp-{_NEXT}.rlib").exists(), "left behind"


# What differs from a refusal that leaves the group as checked, and what stops.
_REFUSALS: dict[str, tuple[dict[str, typ.Any], Stops]] = {
    "unchanged": ({}, Stops.NOTHING),
    "failing": ({"ending": Reason.REMOVAL_FAILED}, Stops.NOTHING),
    "found-changed": ({"later": Reason.REVALIDATION_CHANGED}, Stops.PROFILE),
    "locks-lost": ({"locks_current": False}, Stops.PROFILE),
    "after-a-removal": ({"removes": (FIRST,)}, Stops.PROFILE),
}


@pytest.mark.parametrize("name", _REFUSALS)
def test_what_a_refusal_stops(name: str, tmp_path: Path) -> None:
    """Only one that took nothing and finds nothing changed is the group's own."""
    changes, stops = _REFUSALS[name]
    refused: dict[str, typ.Any] = {
        "removes": (),
        "ending": Reason.REVALIDATION_CHANGED,
    }
    world = World(tmp_path, **refused | changes)
    group = ArtefactGroup(tmp_path, PROFILE, _OLDEST, GroupLayout.LEGACY, 1.0)

    found = attempt_group(
        GroupDisposition(group, State.PLANNED), IDENTITY, world.ports()
    )

    assert found.stops is stops, name
    assert found.record.reason is world.ending, "not the remover's reason"
