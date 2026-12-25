"""Schedules that ADR 001 amendment A3 must answer, run one step at a time.

Plain files stand for a profile, so these need no toolchain.
"""

import contextlib
import dataclasses
import os
import typing as typ

import pytest
import removal_harness as harness

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

LOCKS = (".cargo-build-lock", ".cargo-lock")


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    """Write a profile with its lock files and one unit with one output.

    Returns
    -------
    Path
        The profile directory.
    """
    (tmp_path / "unit").mkdir()
    for name in LOCKS:
        (tmp_path / name).touch()
    (tmp_path / "unit/output").write_text("built", "utf-8")
    return tmp_path


@pytest.fixture
def unit(profile: Path) -> cabc.Generator[harness.HeldUnit]:
    """Hold the profile's locks and open its unit.

    Yields
    ------
    harness.HeldUnit
        The unit, with its lock check.
    """
    with harness.held_unit(profile, profile / "unit", LOCKS) as opened:
        yield opened


def _later_tick(path: Path, recorded: harness.Identity) -> None:
    """Wait until the filesystem stamps a later change time than ``recorded``."""
    probe = path.with_name("clock")
    probe.touch()
    while probe.stat().st_ctime_ns <= recorded.ctime_ns:
        probe.touch()


def _rewrite_in_place(output: Path, recorded: harness.Identity) -> None:
    """Rewrite a file and put its size and modification time back."""
    _later_tick(output, recorded)
    output.write_text("other", "utf-8")
    os.utime(output, ns=(recorded.mtime_ns, recorded.mtime_ns))


def test_an_open_writer_can_lose_its_output(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """Schedule (i): no check sees a writer that has changed nothing yet."""
    output = profile / "unit/output"
    opened: list[int] = []

    def intrude(stage: str, _: str) -> None:
        """Remove the locks and open the output, after the lock check."""
        if stage == "locks-checked":
            for name in LOCKS:
                (profile / name).unlink()
            opened.append(os.open(output, os.O_WRONLY))

    removed = harness.remove_members(unit, harness.manifest(unit.directory), intrude)
    written = os.write(opened[0], b"new")
    links = os.fstat(opened[0]).st_nlink
    os.close(opened[0])

    assert removed == ["output"], "the member check had nothing to see"
    assert (written, links, output.exists()) == (3, 0, False), "output not lost"
    assert not unit.locks_current(), "the next group must be refused"


def test_a_rewrite_that_restores_size_and_mtime_is_caught_by_ctime(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """Schedule (ii): every field but the change time can be put back."""
    output = profile / "unit/output"
    members = harness.manifest(unit.directory)
    recorded = members["output"]
    _rewrite_in_place(output, recorded)

    now = harness.identity("output", unit.directory)
    removed = harness.remove_members(unit, members)

    restored = dataclasses.replace(recorded, ctime_ns=now.ctime_ns)
    assert now == restored, "only the change time should differ"
    assert now != recorded, "the change time did not move"
    assert not removed, "the rewritten member was removed"
    assert output.exists(), "the rewritten member is gone"


def test_a_new_hard_link_counts_as_a_change(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """Linking a member moves its change time, which preserves it."""
    members = harness.manifest(unit.directory)
    _later_tick(profile / "unit/output", members["output"])
    os.link(profile / "unit/output", profile / "uplifted")

    assert not harness.remove_members(unit, members), "a linked member was removed"


def test_a_replacement_after_the_member_check_is_removed(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """The window that remains, between a member's check and its unlink."""
    output = profile / "unit/output"

    def replace(stage: str, name: str) -> None:
        """Replace the output just after its check."""
        if stage == "member-checked":
            (profile / "new").write_text("newer build", "utf-8")
            (profile / "new").replace(output)

    removed = harness.remove_members(unit, harness.manifest(unit.directory), replace)

    assert removed == ["output"], "the window closed; update A3"
    assert not output.exists(), "the replacement survived"


def _linked(profile: Path, unit: harness.HeldUnit) -> dict:
    """Give the output a second name in the unit, and list the unit.

    Returns
    -------
    dict
        The manifest, with the link group in it.
    """
    os.link(profile / "unit/output", profile / "unit/twin")
    return harness.manifest(unit.directory)


def test_linked_members_are_removed_together(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """The cleaner's own unlink moves the other name's change time: no intruder."""
    members = _linked(profile, unit)
    _later_tick(profile / "unit/output", members["output"])

    assert sorted(harness.remove_members(unit, members)) == ["output", "twin"], "left"


def test_a_rewritten_link_group_is_refused(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """Every name is checked in full before the first of them is unlinked."""
    output = profile / "unit/output"
    os.link(output, profile / "unit/twin")
    members = harness.manifest(unit.directory)
    recorded = members["output"]
    _rewrite_in_place(output, recorded)

    assert not harness.remove_members(unit, members), "a rewritten name was removed"


@pytest.mark.parametrize("source", ["output", "fingerprint/one"])
def test_a_shared_fingerprint_file_preserves_the_unit(
    profile: Path, unit: harness.HeldUnit, source: str
) -> None:
    """Whether it shares its inode with an output or another fingerprint file."""
    (profile / "unit/fingerprint").mkdir()
    (profile / "unit/fingerprint/one").touch()
    (profile / "unit/fingerprint/lib").hardlink_to(profile / "unit" / source)
    members = harness.manifest(unit.directory)

    removed = harness.remove_members(unit, members, fingerprint="fingerprint")

    assert not removed, "a unit with a shared fingerprint file was touched"


def test_a_lock_replaced_during_acquisition_is_seen(profile: Path) -> None:
    """The name must lead to the descriptor held, not to what is there later."""

    def replace() -> None:
        """Put another file at a lock's name once the locks are held."""
        (profile / "other").touch()
        (profile / "other").replace(profile / LOCKS[0])

    with harness.held_unit(profile, profile / "unit", LOCKS, replace) as unit:
        removed = harness.remove_members(unit, harness.manifest(unit.directory))

    assert not removed, "removed under a lock that is not at its name"


def test_locks_lost_after_the_outputs_keep_the_fingerprint(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """The locks are checked again before the first fingerprint file goes."""
    (profile / "unit/fingerprint").mkdir()
    (profile / "unit/fingerprint/lib").touch()

    def clean(stage: str, name: str) -> None:
        """Remove the locks as the last output is about to go."""
        if name == "output":
            (profile / LOCKS[0]).unlink()

    removed = harness.remove_members(
        unit, harness.manifest(unit.directory), clean, fingerprint="fingerprint"
    )

    assert removed == ["output"], "the fingerprint went under lost locks"


def test_an_outside_link_made_inside_the_window_is_not_seen(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """After the group check, later names are not held to their change time."""
    members = _linked(profile, unit)

    def uplift(stage: str, name: str) -> None:
        """Link outside after the group check, before the second name's."""
        if stage == "member-checked" and name == "output":
            os.link(profile / "unit" / name, profile / "uplifted")

    removed = harness.remove_members(unit, members, uplift)

    assert sorted(removed) == ["output", "twin"], "the window closed; update A3"


def test_a_directory_replaced_by_a_link_is_not_followed(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """A link put where the unit had a directory leads removal nowhere."""
    for directory in ("unit/sub", "outside"):
        (profile / directory).mkdir()
    (profile / "unit/sub/nested").write_text("built", "utf-8")
    # The same inode outside, linked before the manifest records the change time.
    (profile / "outside/nested").hardlink_to(profile / "unit/sub/nested")
    recorded = harness.manifest(unit.directory)["sub/nested"]
    (profile / "unit/sub").rename(profile / "moved")
    (profile / "unit/sub").symlink_to(profile / "outside")

    removed = harness.remove_members(unit, {"sub/nested": recorded})

    assert (profile / "outside/nested").exists(), "the link was followed"
    assert not removed, "a member was removed through a replaced directory"
    with pytest.raises(FileNotFoundError):
        harness.identity("sub/nested", unit.directory)


def test_a_unit_below_a_replaced_directory_is_not_opened(profile: Path) -> None:
    """A link put at a component of a per-unit path leads removal nowhere."""
    unit = profile / "build/package/hash"
    unit.mkdir(parents=True)
    (unit / "output").write_text("built", "utf-8")
    (profile / "outside/hash").mkdir(parents=True)
    (profile / "outside/hash/output").hardlink_to(unit / "output")
    with harness.held_unit(profile, unit, LOCKS) as opened:
        recorded = harness.manifest(opened.directory)
    (profile / "build/package").rename(profile / "moved")
    (profile / "build/package").symlink_to(profile / "outside")

    removed: list[str] = []
    with (
        contextlib.suppress(NotADirectoryError),
        harness.held_unit(profile, unit, LOCKS) as opened,
    ):
        removed = harness.remove_members(opened, recorded)

    assert (profile / "outside/hash/output").exists(), "the link was followed"
    assert not removed, "a member was removed through a replaced directory"


def test_members_go_in_path_order_whatever_order_they_are_listed(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """Outputs by path, then fingerprints, each link group at its first name."""
    for directory in ("unit/b", "unit/fp"):
        (profile / directory).mkdir()
    for name in ("a", "b/x", "b-c", "m", "fp/1", "fp/2"):
        (profile / "unit" / name).write_text("built", "utf-8")
    for name, first in (("z", "a"), ("n", "m")):
        (profile / "unit" / name).hardlink_to(profile / "unit" / first)
    listed = harness.manifest(unit.directory)
    del listed["output"]
    members = {name: listed[name] for name in sorted(listed, reverse=True)}

    removed = harness.remove_members(unit, members, fingerprint="fp")

    # Path order, not string order: "b/x" comes before "b-c".
    order = "a z b/x b-c m n fp/1 fp/2"
    assert removed == order.split(), "not in path order with groups together"


def test_only_changed_bytes_count_as_written(
    profile: Path, unit: harness.HeldUnit
) -> None:
    """The clean witness's premise: new times or modes are not a new file."""
    output = profile / "unit/output"
    before = harness.contents(unit.directory, ["output"])
    os.utime(output, ns=(0, 0))
    output.chmod(0o700)
    touched = harness.contents(unit.directory, ["output"])

    output.write_text("other", "utf-8")
    (profile / "unit/new").touch()
    after = harness.contents(unit.directory, ["output", "new"])

    assert not harness.written(before, touched), "times or mode counted"
    assert harness.written(before, after) == {"output", "new"}, "a write missed"
