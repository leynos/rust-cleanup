"""Schedules that ADR 001 amendment A3 must answer, run one step at a time.

Plain files stand for a profile, so these need no toolchain. The guard, the
listing, and the remover are the production ones; a schedule acts just before
an unlink, or between the listing and the removal.
"""

import fcntl
import os
import typing as typ

import group_removal_support as removal
import pytest
from profile_guard_support import REQUIRED, before_call, held_guard

from rust_cleanup.artefact_vocabulary import GuardResult
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_removal import remove_group
from rust_cleanup.profile_guard import profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.profile_guard import HeldProfile


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    """Write a profile with its lock files and one unit with one output.

    Returns
    -------
    Path
        The profile directory.
    """
    return removal.make_unit(tmp_path / "target")


@pytest.fixture
def held(profile: Path) -> cabc.Generator[HeldProfile]:
    """Hold the profile's guard.

    Yields
    ------
    HeldProfile
        The held profile.
    """
    with held_guard(profile.parent) as opened:
        yield opened


def _before_unlink(
    monkeypatch: pytest.MonkeyPatch, name: str, act: cabc.Callable[[], object]
) -> None:
    """Act before each unlink."""
    before_call(
        monkeypatch,
        (os, "unlink"),
        lambda args: act() if args[0] == name else None,
    )


def _rewrite_in_place(output: Path) -> None:
    """Rewrite a file and put its size and modification time back."""
    was = output.stat()
    removal.later_tick(output.parents[2] / "clock", output)
    output.write_text("other", "utf-8")
    os.utime(output, ns=(was.st_atime_ns, was.st_mtime_ns))


def test_an_open_writer_can_lose_its_output(
    profile: Path, held: HeldProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Schedule (i): no check sees a writer that has changed nothing yet."""
    output = profile / "unit/output"
    opened: list[int] = []

    def intrude() -> None:
        """Remove the locks and open the output, after the lock check."""
        for name in REQUIRED:
            (profile / name).unlink()
        opened.append(os.open(output, os.O_WRONLY))

    checked = removal.listed(held)
    _before_unlink(monkeypatch, "output", intrude)
    reason, removed = removal.remove(checked)
    written = os.write(opened[0], b"new")
    links = os.fstat(opened[0]).st_nlink
    os.close(opened[0])

    assert (reason, removed) == (None, ["output"]), "the check had nothing to see"
    assert (written, links, output.exists()) == (3, 0, False), "output not lost"
    assert not held.current(), "the next group must be refused"


def test_a_rewrite_that_restores_size_and_mtime_is_caught_by_ctime(
    profile: Path, held: HeldProfile
) -> None:
    """Schedule (ii): every field but the change time can be put back."""
    output = profile / "unit/output"
    checked = removal.listed(held)
    was = output.stat()
    _rewrite_in_place(output)

    reason, removed = removal.remove(checked)

    now = output.stat()
    same = (now.st_ino, now.st_size, now.st_mtime_ns)
    assert same == (was.st_ino, was.st_size, was.st_mtime_ns), "more differs"
    assert now.st_ctime_ns != was.st_ctime_ns, "the change time did not move"
    assert (reason, removed) == (Reason.REVALIDATION_CHANGED, []), "removed"
    assert output.exists(), "the rewritten member is gone"


def test_a_new_hard_link_counts_as_a_change(profile: Path, held: HeldProfile) -> None:
    """Linking a member moves its change time, which preserves it."""
    checked = removal.listed(held)
    removal.later_tick(profile.parent / "clock", profile / "unit/output")
    (profile / "uplifted").hardlink_to(profile / "unit/output")

    assert removal.remove(checked) == (Reason.REVALIDATION_CHANGED, []), "removed"


def test_a_replacement_after_the_member_check_is_removed(
    profile: Path, held: HeldProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The window that remains, between a member's check and its unlink."""
    output = profile / "unit/output"

    def replace() -> None:
        """Replace the output just after its check."""
        (profile / "new").write_text("newer build", "utf-8")
        (profile / "new").replace(output)

    checked = removal.listed(held)
    _before_unlink(monkeypatch, "output", replace)

    assert removal.remove(checked) == (None, ["output"]), "the window closed; update A3"
    assert not output.exists(), "the replacement survived"


def test_a_later_name_replaced_after_the_first_unlink_stays(
    profile: Path, held: HeldProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each later name of a link group is checked again before it goes."""
    (profile / "unit/twin").hardlink_to(profile / "unit/output")
    checked = removal.listed(held)

    def replace() -> None:
        """Replace the second name after the group was checked."""
        (profile / "new").write_text("newer build", "utf-8")
        (profile / "new").replace(profile / "unit/twin")

    _before_unlink(monkeypatch, "output", replace)

    answer = removal.remove(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, ["output"]), answer
    assert (profile / "unit/twin").read_text("utf-8") == "newer build", "unlisted"


def test_a_directory_swapped_for_another_stays(
    profile: Path, held: HeldProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A listed directory is compared before its ``rmdir``, empty or not."""
    (profile / "unit/first").mkdir()
    (profile / "unit/second").mkdir()
    checked = removal.listed(held)

    def swap(arguments: tuple[object, ...]) -> None:
        """Swap the second directory as the first is removed."""
        if arguments[0] == "first":
            (profile / "unit/second").rename(profile / "aside")
            (profile / "unit/second").mkdir()

    before_call(monkeypatch, (os, "rmdir"), swap)

    answer = removal.remove(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, ["output", "first"]), answer
    assert (profile / "unit/second").is_dir(), "another directory was removed"


def test_linked_members_are_removed_together(profile: Path, held: HeldProfile) -> None:
    """The cleaner's own unlink moves the other name's change time: no intruder."""
    (profile / "unit/twin").hardlink_to(profile / "unit/output")
    checked = removal.listed(held)
    removal.later_tick(profile.parent / "clock", profile / "unit/output")

    assert removal.remove(checked) == (None, ["output", "twin"]), "left"


def test_a_rewritten_link_group_is_refused(profile: Path, held: HeldProfile) -> None:
    """Every name is checked in full before the first of them is unlinked."""
    (profile / "unit/twin").hardlink_to(profile / "unit/output")
    checked = removal.listed(held)
    _rewrite_in_place(profile / "unit/output")

    assert removal.remove(checked) == (Reason.REVALIDATION_CHANGED, []), "removed"


@pytest.mark.parametrize("source", ["output", "fingerprint/one"])
def test_a_shared_fingerprint_file_preserves_the_unit(
    profile: Path, held: HeldProfile, source: str
) -> None:
    """Whether it shares its inode with an output or another fingerprint file."""
    (profile / "unit/fingerprint").mkdir()
    (profile / "unit/fingerprint/one").touch()
    (profile / "unit/fingerprint/lib").hardlink_to(profile / "unit" / source)

    answer = removal.remove(removal.listed(held))

    assert answer == (Reason.SHARED_FINGERPRINT, []), "the unit was touched"


def test_a_lock_replaced_during_acquisition_is_seen(
    profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The name must lead to the descriptor held, so there is nothing to remove."""
    taken: list[object] = []

    def replace(args: tuple[object, ...]) -> None:
        """Put another file at the first lock's name as the second is taken."""
        taken.append(args)
        if len(taken) == len(REQUIRED):
            (profile / "other").touch()
            (profile / "other").replace(profile / REQUIRED[0])

    before_call(monkeypatch, (fcntl, "flock"), replace)

    with profile_guard(profile.parent, removal.DEBUG) as outcome:
        assert outcome.result is GuardResult.UNKNOWN, "held a file without a name"
        assert outcome.held is None, "there is a guard to remove under"


def test_locks_lost_after_the_outputs_keep_the_fingerprint(
    profile: Path, held: HeldProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As when ``cargo clean`` takes the locks while the outputs are going.

    No fingerprint entry goes after that; outputs still as listed may.
    """
    (profile / "unit/fingerprint").mkdir()
    (profile / "unit/fingerprint/lib").touch()
    (profile / "unit/second").touch()
    checked = removal.listed(held)

    def clean() -> None:
        """Remove every required lock file."""
        for name in REQUIRED:
            (profile / name).unlink(missing_ok=True)

    _before_unlink(monkeypatch, "output", clean)

    answer = removal.remove(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, ["output", "second"]), answer
    assert (profile / "unit/fingerprint/lib").exists(), "gone under lost locks"


def test_an_outside_link_made_inside_the_window_is_not_seen(
    profile: Path, held: HeldProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the group check, later names are not held to their change time."""
    (profile / "unit/twin").hardlink_to(profile / "unit/output")
    checked = removal.listed(held)
    _before_unlink(
        monkeypatch,
        "output",
        lambda: (profile / "uplifted").hardlink_to(profile / "unit/output"),
    )

    assert removal.remove(checked) == (None, ["output", "twin"]), (
        "window closed; update A3"
    )


def test_a_directory_replaced_by_a_link_is_not_followed(
    profile: Path, held: HeldProfile
) -> None:
    """A link put where the unit had a directory leads removal nowhere."""
    for directory in ("unit/sub", "outside"):
        (profile / directory).mkdir()
    (profile / "unit/sub/nested").write_text("built", "utf-8")
    # The same inode outside, linked before the listing records the change time.
    (profile / "outside/nested").hardlink_to(profile / "unit/sub/nested")
    checked = removal.listed(held)
    (profile / "unit/sub").rename(profile / "moved")
    (profile / "unit/sub").symlink_to(profile / "outside")

    answer = removal.remove(checked)

    assert (profile / "outside/nested").exists(), "the link was followed"
    assert answer == (Reason.REVALIDATION_CHANGED, []), answer


def test_a_unit_below_a_replaced_directory_is_not_opened(
    profile: Path, held: HeldProfile
) -> None:
    """A link put at a component of a per-unit path leads removal nowhere."""
    unit = profile / "build/package/hash"
    unit.mkdir(parents=True)
    (unit / "output").write_text("built", "utf-8")
    (profile / "outside/hash").mkdir(parents=True)
    (profile / "outside/hash/output").hardlink_to(unit / "output")
    checked = removal.listed(held, "build/package/hash")
    (profile / "build/package").rename(profile / "moved")
    (profile / "build/package").symlink_to(profile / "outside")
    completed: list[PurePosixPath] = []

    reason = remove_group(checked, completed)

    assert (profile / "outside/hash/output").exists(), "the link was followed"
    assert (reason, completed) == (Reason.REVALIDATION_CHANGED, []), reason


def test_members_go_in_path_order_whatever_order_they_are_listed(
    profile: Path, held: HeldProfile
) -> None:
    """Outputs by path, then fingerprints, each link group at its first name."""
    for directory in ("unit/b", "unit/fingerprint"):
        (profile / directory).mkdir()
    (profile / "unit/output").unlink()
    for name in ("a", "b/x", "b-c", "m", "fingerprint/1", "fingerprint/2"):
        (profile / "unit" / name).write_text("built", "utf-8")
    for name, first in (("z", "a"), ("n", "m")):
        (profile / "unit" / name).hardlink_to(profile / "unit" / first)
    checked = removal.listed(held)
    backwards = checked.listing.members[::-1]
    listing = checked.listing.__replace__(members=backwards)

    reason, removed = removal.remove(checked.__replace__(listing=listing))

    # Path order, not string order: "b/x" comes before "b-c". Directories last,
    # the deepest first.
    order = "a z b/x b-c m n fingerprint/1 fingerprint/2 b fingerprint"
    assert (reason, removed) == (None, order.split()), "not in path order"


def test_only_changed_bytes_count_as_written(profile: Path, held: HeldProfile) -> None:
    """The clean witness's premise: new times or modes are not a new file."""
    output = profile / "unit/output"
    before = removal.contents(held.directory, ["unit/output"])
    os.utime(output, ns=(0, 0))
    output.chmod(0o700)
    touched = removal.contents(held.directory, ["unit/output"])

    output.write_text("other", "utf-8")
    (profile / "unit/new").touch()
    after = removal.contents(held.directory, ["unit/output", "unit/new"])

    assert not removal.written(before, touched), "times or mode counted"
    assert removal.written(before, after) == {"unit/output", "unit/new"}, "missed"
