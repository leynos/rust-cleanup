"""Disturb the profile guard while it takes its locks, and after."""

import contextlib
import errno
import fcntl
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - a child to inherit descriptors.
import sys
import typing as typ
from unittest import mock

import profile_guard_support as guarded
import pytest
import relisting_support as planning
from fault_support import open_descriptors

from rust_cleanup import anchored, atime_mounts
from rust_cleanup.artefact_vocabulary import GuardResult
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import revalidate
from rust_cleanup.profile_guard import HeldProfile, profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


# The calls an acquisition makes, each a place an interrupt can arrive.
_CALLS = (
    (os, "open"),
    (os, "fstat"),
    (os, "stat"),
    (os, "listdir"),
    (fcntl, "flock"),
    (atime_mounts, "mount_id"),
)


def _interrupter(
    calls: list[str], at: int
) -> cabc.Callable[[tuple[object, ...]], None]:
    """Raise at the ``at``-th call seen, noting each.

    Returns
    -------
    collections.abc.Callable[[tuple[object, ...]], None]
        Called with the arguments of each call.
    """

    def interrupt(args: tuple[object, ...]) -> None:
        """Note the call, and interrupt the chosen one.

        Raises
        ------
        KeyboardInterrupt
            At the chosen call.
        """
        calls.append(str(args))
        if len(calls) == at:
            raise KeyboardInterrupt

    return interrupt


def test_an_interrupt_at_any_call_of_the_acquisition_frees_everything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Interrupt the first call, then the second, until none is left."""
    profile = guarded.make_profile(tmp_path / "target")
    opened = open_descriptors()
    stops = 0
    while True:
        calls: list[str] = []

        interrupt = _interrupter(calls, stops + 1)

        acquired = False
        with monkeypatch.context() as patch, contextlib.suppress(KeyboardInterrupt):
            for where in _CALLS:
                guarded.before_call(patch, where, interrupt)
            with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
                acquired = outcome.result is GuardResult.ACQUIRED

        assert open_descriptors() == opened, f"left open at call {stops + 1}: {calls}"
        assert set(guarded.states(profile).values()) == {"free"}, f"held at {stops + 1}"
        if acquired:
            break
        stops += 1

    assert stops > 3 * len(guarded.EVERY_LOCK), f"too few calls interrupted: {stops}"


def _interrupted_block(target: Path, kept: list[HeldProfile | None]) -> None:
    """Take the guard, keep what it gave, and interrupt the block.

    Raises
    ------
    KeyboardInterrupt
        Always, from inside the block.
    """
    with profile_guard(target, guarded.DEBUG) as outcome:
        kept.append(outcome.held)
        raise KeyboardInterrupt


def test_an_exception_in_the_block_frees_everything(tmp_path: Path) -> None:
    """It passes through, and the guard is closed."""
    profile = guarded.make_profile(tmp_path / "target")
    kept = []

    with pytest.raises(KeyboardInterrupt):
        _interrupted_block(tmp_path / "target", kept)

    assert set(guarded.states(profile).values()) == {"free"}, "a lock was kept"
    assert kept[0] is not None, "the guard was not had"
    assert kept[0].closed, "the guard reads as open"


def test_a_conditional_lock_made_as_the_last_required_is_taken_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is looked for only once both required locks are held."""
    profile = guarded.make_profile(tmp_path / "target", guarded.REQUIRED)
    taken: list[object] = []

    def appear(args: tuple[object, ...]) -> None:
        """Make the conditional lock as the second required one is taken."""
        taken.append(args)
        if len(taken) == len(guarded.REQUIRED):
            (profile / guarded.CONDITIONAL).write_bytes(b"x")

    guarded.before_call(monkeypatch, (fcntl, "flock"), appear)

    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        assert guarded.states(profile)[guarded.CONDITIONAL] == "exclusive", (
            "made and not held"
        )


def test_a_conditional_lock_made_too_late_to_be_taken_keeps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A name that appears after the last look refuses the guard."""
    profile = guarded.make_profile(tmp_path / "target", guarded.REQUIRED)
    listed: list[object] = []

    def appear(args: tuple[object, ...]) -> None:
        """Make the conditional lock before the third listing."""
        listed.append(args)
        # The third listing is the one that checks what was taken.
        if len(listed) == 3:
            (profile / guarded.CONDITIONAL).write_bytes(b"x")

    guarded.before_call(monkeypatch, (os, "listdir"), appear)

    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.result is GuardResult.UNKNOWN, "acquired without it"
        assert set(guarded.states(profile).values()) == {"free"}, "a lock was kept"


def _replace(profile: Path, name: str) -> None:
    """Put a new file in a lock's place; both exist at once, so inodes differ."""
    (profile / "new").write_bytes(b"x")
    (profile / "new").replace(profile / name)


_CHANGES = {
    **{
        f"replaced{name}": lambda p, n=name: _replace(p, n)
        for name in guarded.EVERY_LOCK
    },
    **{
        f"removed{name}": lambda p, n=name: (p / n).unlink()
        for name in guarded.EVERY_LOCK
    },
    "unlisted": lambda p: (p / ".cargo-new-lock").write_bytes(b"x"),
    "linked": lambda p: (
        (p / ".cargo-lock").rename(p / "kept"),
        (p / ".cargo-lock").symlink_to("kept"),
    ),
}


@pytest.mark.parametrize("change", _CHANGES)
def test_a_changed_lock_set_is_not_current(tmp_path: Path, change: str) -> None:
    """Replaced, removed, added, or a link to the held file."""
    profile = guarded.make_profile(tmp_path / "target")

    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        _CHANGES[change](profile)

        assert not outcome.held.current(), change


@pytest.mark.parametrize("name", guarded.REQUIRED)
def test_a_lock_replaced_during_the_acquisition_keeps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """The last lock is taken after the first has lost its name."""
    profile = guarded.make_profile(tmp_path / "target")
    taken: list[object] = []

    def replace(args: tuple[object, ...]) -> None:
        """Replace the first lock as the last one is taken."""
        taken.append(args)
        if len(taken) == len(guarded.EVERY_LOCK):
            _replace(profile, name)

    guarded.before_call(monkeypatch, (fcntl, "flock"), replace)

    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.result is GuardResult.UNKNOWN, "held a file without a name"


def test_a_child_started_inside_the_guard_holds_nothing(tmp_path: Path) -> None:
    """Even one that keeps every inheritable descriptor."""
    profile = guarded.make_profile(tmp_path / "target")
    before = guarded.tree(tmp_path)

    with profile_guard(tmp_path / "target", guarded.DEBUG):
        child = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.stdin.read()"],
            stdin=subprocess.PIPE,
            close_fds=False,
        )
    with child:
        held_after = guarded.states(profile)

    assert set(held_after.values()) == {"free"}, f"the child holds: {held_after}"
    assert guarded.tree(tmp_path) == before, "the guard changed the tree"


def _moved(profile: Path) -> None:
    """Move the profile elsewhere."""
    profile.rename(profile.parent / "elsewhere")


def _replaced(profile: Path) -> None:
    """Rename the target away, and put a new one with its locks in its place."""
    target = profile.parent
    target.rename(target.parent / "old")
    guarded.make_profile(target)


def _linked(profile: Path) -> None:
    """Move the profile, and leave a link at its path."""
    _moved(profile)
    profile.symlink_to(profile.parent / "elsewhere")


@pytest.mark.parametrize("moved", [_moved, _replaced, _linked])
def test_a_profile_no_longer_at_its_path_is_not_current(
    tmp_path: Path, moved: cabc.Callable[[Path], None]
) -> None:
    """The held files are all there still, somewhere else."""
    profile = guarded.make_profile(tmp_path / "target")

    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        moved(profile)

        assert not outcome.held.current(), "current for a profile that moved"


def test_a_closed_guard_is_not_current_with_its_numbers_in_use_again(
    tmp_path: Path,
) -> None:
    """The same numbers then lead to the same files."""
    profile = guarded.make_profile(tmp_path / "target")
    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
    held = outcome.held
    numbers = {held.directory: profile} | {
        number: profile / name for name, number in held.locks.items()
    }
    for number, path in numbers.items():
        source = os.open(path, os.O_RDONLY)
        if source != number:
            os.dup2(source, number)
            os.close(source)

    try:
        assert not held.current(), "a closed guard is current"
    finally:
        for number in numbers:
            os.close(number)


def test_a_failed_read_is_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What cannot be read is neither confirmed nor called changed."""
    guarded.make_profile(tmp_path / "target")

    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        error = OSError(errno.EIO, "unreadable")
        monkeypatch.setattr(os, "listdir", mock.Mock(side_effect=error))

        with pytest.raises(OSError, match="unreadable"):
            outcome.held.current()


def test_a_name_on_another_device_is_not_the_held_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An inode number says nothing without its device."""
    target = tmp_path / "target"
    guarded.make_profile(target)
    real = anchored.stat_at

    def elsewhere(directory: int, name: str) -> os.stat_result:
        """Report a lock as on another device.

        Returns
        -------
        os.stat_result
            With the same inode.
        """
        fields = list(real(directory, name))
        fields[2] += 1
        return os.stat_result(fields)

    with profile_guard(target, guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        monkeypatch.setattr(anchored, "stat_at", elsewhere)

        assert not outcome.held.current(), "another device passed"


def test_a_guard_on_another_target_is_refused(tmp_path: Path) -> None:
    """A profile of the same name is another profile."""
    group = planning.one_legacy(tmp_path / "target")
    planning.one_legacy(tmp_path / "other")

    with (
        profile_guard(tmp_path / "other", group.profile) as other,
        pytest.raises(ValueError, match="other"),
    ):
        revalidate(typ.cast("HeldProfile", other.held), group, planning.invocation())


def test_a_profile_moved_away_is_not_revalidated(tmp_path: Path) -> None:
    """The members are unchanged, at another path."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)

    with planning.guarded(group) as held:
        (target / "debug").rename(target / "elsewhere")

        seen = revalidate(held, group, planning.invocation())

    assert seen == Reason.REVALIDATION_CHANGED, "removable where it went"


@pytest.mark.parametrize("container", ["deps", "build", "native"])
def test_a_container_linked_after_planning_refuses(
    tmp_path: Path, container: str
) -> None:
    """The group had nothing in it, and its members could now lie there unread."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    shutil.rmtree(target / "debug" / container)
    group = planning.planned(target, planning.invocation())[0]
    (target / "debug" / container).symlink_to(tmp_path)

    assert planning.checked(group) == Reason.MEMBER_LINK, container
