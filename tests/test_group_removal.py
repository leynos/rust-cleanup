"""The remover takes what is listed, stops at what is not, and says how far."""

import dataclasses
import errno
import os
import typing as typ
from pathlib import Path, PurePosixPath
from unittest import mock

import group_removal_support as removal
import pytest
from profile_guard_support import REQUIRED, before_call, held_guard, moved_away, tree

from rust_cleanup.artefact_vocabulary import FileType
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.group_relisting import CheckedGroup

FILES = ("out/a", "out/b", "fingerprint/lib", "fingerprint/lib.json")
# The order in which a full removal of those takes files, then directories.
ORDER = [
    "out/a",
    "out/b",
    "output",
    "fingerprint/lib",
    "fingerprint/lib.json",
    "fingerprint",
    "out",
]


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    """Write a unit with outputs and a fingerprint.

    Returns
    -------
    Path
        The profile directory.
    """
    profile = removal.make_unit(tmp_path / "target")
    for name in FILES:
        (profile / "unit" / name).parent.mkdir(exist_ok=True)
        (profile / "unit" / name).write_text("built", "utf-8")
    return profile


def test_a_whole_unit_goes_and_nothing_else(profile: Path) -> None:
    """Containers, the profile, and the lock files stay."""
    target = profile.parent

    with held_guard(target) as held:
        completed: list[PurePosixPath] = []
        reason = remove_group(removal.listed(held), completed)

    assert reason is None, reason
    assert removal.gone(completed) == ORDER, completed
    assert completed[-1] == PurePosixPath("debug/unit"), "the unit directory last"
    assert set(tree(target)) == {"debug", *(f"debug/{name}" for name in REQUIRED)}, (
        completed
    )


def test_the_directories_above_the_unit_stay_when_emptied(profile: Path) -> None:
    """A package directory and a container are not the group's."""
    (profile / "build/p").mkdir(parents=True)
    (profile / "unit").rename(profile / "build/p/unit")

    with held_guard(profile.parent) as held:
        reason = remove_group(removal.listed(held, "build/p/unit"), [])

    assert reason is None, reason
    assert not (profile / "build/p/unit").exists(), "the unit stayed"
    assert (profile / "build/p").is_dir(), "removal climbed past the unit"


@pytest.mark.parametrize("victim", ORDER[:5])
def test_a_changed_member_stops_the_removal(profile: Path, victim: str) -> None:
    """What went before it is named, and it and everything after it stays."""
    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        os.utime(profile / "unit" / victim, (1, 1))

        reason, removed = removal.remove(checked)

    assert reason is Reason.REVALIDATION_CHANGED, reason
    assert removed == ORDER[: ORDER.index(victim)], removed
    left = {name for name in ORDER[:5] if (profile / "unit" / name).exists()}
    assert left == set(ORDER[ORDER.index(victim) : 5]), "not what was listed"


def test_an_unlisted_file_survives_with_its_directory(profile: Path) -> None:
    """A new build's file is never touched, and is no failure."""
    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        (profile / "unit/out/new").touch()

        reason, removed = removal.remove(checked)

    assert reason is None, reason
    assert removed == [name for name in ORDER if name != "out"], removed
    assert (profile / "unit/out/new").exists(), "an unlisted file went"


def test_locks_gone_before_the_group_keep_it_all(profile: Path) -> None:
    """As after a full ``cargo clean``."""
    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        (profile / REQUIRED[1]).unlink()

        answer = removal.remove(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (errno.EIO, Reason.INVENTORY_UNAVAILABLE),
        (errno.EACCES, Reason.INVENTORY_UNAVAILABLE),
        (errno.ENOENT, Reason.REVALIDATION_CHANGED),
        (errno.ENOTDIR, Reason.REVALIDATION_CHANGED),
        (errno.ELOOP, Reason.REVALIDATION_CHANGED),
    ],
)
def test_a_profile_that_cannot_be_read_keeps_it_all(
    profile: Path, monkeypatch: pytest.MonkeyPatch, code: int, reason: Reason
) -> None:
    """Gone or swapped is a change; anything else leaves it unanswered."""
    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        monkeypatch.setattr(os, "listdir", mock.Mock(side_effect=OSError(code, "no")))

        answer = removal.remove(checked)

    assert answer == (reason, []), answer


def _marked(profile: Path) -> None:
    """Make the profile a target of its own."""
    (profile / ".rustc_info.json").touch()


@pytest.mark.parametrize("change", [_marked, moved_away])
def test_a_change_above_the_members_keeps_them_all(
    profile: Path, change: cabc.Callable[[Path], None]
) -> None:
    """Made between the check and the removal, it changes no member."""
    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        change(profile)

        answer = removal.remove(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer


def _as_listed(checked: CheckedGroup, **changes: object) -> CheckedGroup:
    """Claim one more member, a copy of the first file with ``changes``.

    Returns
    -------
    CheckedGroup
        The same group with a listing that says more than it should.
    """
    first = next(m for m in checked.listing.members if m.file_type is FileType.FILE)
    extra = dataclasses.replace(first, **changes)
    members = (*checked.listing.members, extra)
    listing = dataclasses.replace(checked.listing, members=members)
    return dataclasses.replace(checked, listing=listing)


@pytest.mark.parametrize(
    "changes",
    [
        {"relative_path": "debug/.cargo-lock"},
        {"relative_path": "debug/unit/.cargo-lock"},
        {"relative_path": "debug/other"},
        {"relative_path": "release/unit/output"},
        {"relative_path": "debug"},
        {"file_type": FileType.LINK},
    ],
    ids=["lock", "lock-inside", "outside-roots", "outside-profile", "above", "link"],
)
def test_whatever_the_listing_says_some_things_never_go(
    profile: Path, changes: dict[str, object]
) -> None:
    """The whole group is refused before anything is removed."""
    with held_guard(profile.parent) as held:
        answer, unchanged = removal.refused(_as_listed(removal.listed(held), **changes))

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer
    assert unchanged, "something changed"


def test_a_closed_guard_removes_nothing(profile: Path) -> None:
    """It is the caller's mistake."""
    with held_guard(profile.parent) as held:
        checked = removal.listed(held)

    with pytest.raises(RuntimeError, match="guard"):
        remove_group(checked, [])
    assert (profile / "unit/output").exists(), "removed without a guard"


@pytest.mark.parametrize("call", ["unlink", "rmdir"])
@pytest.mark.parametrize("number", [errno.EACCES, errno.EIO], ids=["eacces", "eio"])
def test_a_removal_that_fails_is_not_counted(
    profile: Path, monkeypatch: pytest.MonkeyPatch, call: str, number: int
) -> None:
    """The names before it are listed, its own is not, and the work ends."""
    calls: list[object] = []

    def fail(args: tuple[object, ...]) -> None:
        """Fail the second call.

        Raises
        ------
        OSError
            With the error number of the case.
        """
        calls.append(args)
        if len(calls) == 2:
            raise OSError(number, os.strerror(number))

    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        before_call(monkeypatch, (os, call), fail)

        reason, removed = removal.remove(checked)

    done = 1 if call == "unlink" else ORDER.index("fingerprint") + 1
    assert reason is Reason.REMOVAL_FAILED, reason
    assert removed == ORDER[:done], removed
    assert len(calls) == 2, "the work went on"


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("call", ["unlink", "rmdir"])
def test_an_interrupt_leaves_the_list_at_most_one_name_ahead(
    profile: Path, monkeypatch: pytest.MonkeyPatch, call: str, when: str
) -> None:
    """Before the call the last name is still there; after it, it has gone."""
    real = getattr(os, call)
    calls: list[object] = []
    completed: list[PurePosixPath] = []

    def interrupted(*args: str, **named: int) -> None:
        """Interrupt the second call, before or after it acts.

        Raises
        ------
        KeyboardInterrupt
            At the second call.
        """
        calls.append(args)
        if len(calls) == 2 and when == "before":
            raise KeyboardInterrupt
        real(*args, **named)
        if len(calls) == 2:
            raise KeyboardInterrupt

    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        monkeypatch.setattr(os, call, interrupted)
        with pytest.raises(KeyboardInterrupt):
            remove_group(checked, completed)

    there = [(profile.parent / path).exists() for path in completed]
    assert not any(there[:-1]), "a name in the list was not removed"
    assert there[-1] is (when == "before"), there
    missing = [name for name in ORDER if not (profile / "unit" / name).exists()]
    assert set(missing) <= set(removal.gone(completed)), "removed and not listed"
