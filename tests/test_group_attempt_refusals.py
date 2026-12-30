"""What a removal the remover refused stops: the group alone, or the profile.

A group refused for good must not keep the rest of its profile from ever being
cleaned: the oldest group is attempted first, on every run. Every expected value
is written by hand from Table 2 of the 3.1.2 plan.
"""

import contextlib
import errno
import os
import resource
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
    import collections.abc as cabc
    from pathlib import Path

_OLDEST, _NEXT = "0" * 16, "1" * 16
# More directories than the handles the process is left may open.
_DIRECTORIES, _SPARE_HANDLES = 80, 30


class _Units(typ.NamedTuple):
    """A target with two planned units, in the order they are attempted."""

    target: Path
    oldest: ArtefactGroup
    following: ArtefactGroup


def _two_units(tmp_path: Path, spoil: cabc.Callable[[Path], None]) -> _Units:
    """Write two units, spoil the oldest's build output, then plan both.

    Returns
    -------
    _Units
        The target and its groups.
    """
    target = tmp_path / "target"
    for unit in (_OLDEST, _NEXT):
        planning.write_unit(target, GroupLayout.LEGACY, unit_hash=unit)
    spoil(target / f"debug/build/p-{_OLDEST}/out")
    found = planning.planned(target, planning.invocation())
    oldest, following = sorted(found, key=lambda group: group.hash)
    return _Units(target, oldest, following)


def _many_directories(out: Path) -> None:
    """Give a build output more directories than the handles left."""
    for number in range(_DIRECTORIES):
        (out / str(number)).mkdir()
        (out / str(number) / "made").write_text("by a build script")


@contextlib.contextmanager
def _few_handles() -> cabc.Generator[None]:
    """Leave the process only a few descriptors more than it has."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    highest = max(map(int, os.listdir("/proc/self/fd")))  # ruff: ignore[os-listdir] - descriptor numbers.
    resource.setrlimit(resource.RLIMIT_NOFILE, (highest + _SPARE_HANDLES, hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


@pytest.mark.skipif(os.geteuid() == 0, reason="root unlinks from any directory")
def test_a_group_refused_for_good_lets_the_next_one_go(tmp_path: Path) -> None:
    """The remover cannot unlink the oldest group's first output, ever."""
    target, oldest, following = _two_units(
        tmp_path, lambda out: (out / "deep").chmod(0o500)
    )
    stuck = target / f"debug/build/p-{_OLDEST}/out/deep"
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


def test_a_group_too_wide_for_the_handles_lets_the_next_one_go(
    tmp_path: Path,
) -> None:
    """The remover cannot open the oldest group's directories at once, ever."""
    _, oldest, following = _two_units(tmp_path, _many_directories)
    reached: list[typ.Any] = []

    with _few_handles():
        first = attempt(oldest, reached, Disturbed(remove_for_real=True))
        second = attempt(following, reached, Disturbed(remove_for_real=True))

    assert first == (Reason.INVENTORY_UNAVAILABLE, Stops.NOTHING), "profile stopped"
    assert not reached[0].completed_members, "something of the refused group went"
    assert second == (None, Stops.NOTHING), "the next group was not removed"


# What differs from a refusal that leaves the group as checked, and what stops.
_REFUSALS: dict[str, tuple[dict[str, typ.Any], Stops]] = {
    "unchanged": ({}, Stops.NOTHING),
    "failing": ({"ending": Reason.REMOVAL_FAILED}, Stops.NOTHING),
    "found-changed": ({"later": Reason.REVALIDATION_CHANGED}, Stops.PROFILE),
    "locks-lost": ({"locks_current": False}, Stops.PROFILE),
    "after-a-removal": ({"removes": (FIRST,)}, Stops.PROFILE),
    "locks-unread": ({"locks_current": OSError(errno.EIO, "no")}, Stops.PROFILE),
    "unread": ({"ending": Reason.INVENTORY_UNAVAILABLE}, Stops.NOTHING),
    "still-unread": (
        {
            "ending": Reason.INVENTORY_UNAVAILABLE,
            "later": Reason.INVENTORY_UNAVAILABLE,
        },
        Stops.PROFILE,
    ),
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

    assert "remove" in world.calls, "the remover was not reached"
    assert found.stops is stops, name
    assert found.record.reason is world.ending, "not the remover's reason"
