"""A planned group is removable only while nothing about it has changed."""

import dataclasses
import errno
import operator
import os
import shutil
import time
import typing as typ
from pathlib import Path, PurePosixPath

import artefact_trees as trees
import pytest
import relisting_support as planning
from hypothesis import given, settings
from hypothesis import strategies as st
from open_guard_support import note_opens

from rust_cleanup import anchored, atime_mounts, cargo_locks
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup, revalidate
from rust_cleanup.profile_guard import profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.profile_guard import HeldProfile

LAYOUTS = pytest.mark.parametrize("layout", list(GroupLayout))


def _one(target: Path, layout: GroupLayout) -> planning.ArtefactGroup:
    """Write one unit and give the group planning keeps of it.

    Returns
    -------
    ArtefactGroup
        The only group.
    """
    planning.write_unit(target, layout)
    (group,) = planning.planned(target, planning.invocation())
    return group


def _twisted(
    target: Path, units: list[tuple[GroupLayout, str, str]], twist: str
) -> None:
    """Add the hard link, or link the container, that the draw asks for."""
    legacy = [unit for unit in units if unit[0] is GroupLayout.LEGACY]
    if not legacy:
        return
    _, profile, unit_hash = legacy[0]
    match twist:
        case "hard-link":
            first = target / profile / f"deps/libp-{unit_hash}.rlib"
            first.with_suffix(".rmeta").hardlink_to(first)
        case "linked-container":
            shutil.rmtree(target / profile / "native")
            (target / profile / "native").symlink_to(target.parent)


def _planned_over(target: Path, units: list[tuple[GroupLayout, str, str]]) -> int:
    """Count the units planning selects: none of legacy beside a linked container.

    Returns
    -------
    int
        The expected number of groups.
    """
    return sum(
        layout is GroupLayout.PER_UNIT or not (target / profile / "native").is_symlink()
        for layout, profile, _ in units
    )


def test_an_unchanged_group_is_listed_as_planning_listed_it(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """``INV-same``, over units of both layouts in two profiles.

    Each layout, a hard link between outputs, and a linked container must have
    been drawn.
    """
    drawn: set[str] = set()
    unit = st.tuples(
        st.sampled_from(list(GroupLayout)),
        st.sampled_from(["debug", "tri/release"]),
        st.sampled_from(["0" * 16, "1" * 16]),
    )

    @settings(max_examples=40, deadline=None)
    @given(
        units=st.lists(
            unit, min_size=1, max_size=3, unique_by=operator.itemgetter(1, 2)
        ),
        twist=st.sampled_from(["plain", "hard-link", "linked-container"]),
    )
    def check(units: list[tuple[GroupLayout, str, str]], twist: str) -> None:
        """Plan what was written and revalidate each group."""
        target = tmp_path_factory.mktemp("drawn") / "target"
        for layout, profile, unit_hash in units:
            planning.write_unit(target, layout, profile, unit_hash)
            drawn.add(str(layout))
        drawn.add(twist)
        _twisted(target, units, twist)
        judged = planning.invocation()
        groups = planning.planned(target, judged)

        assert len(groups) == _planned_over(target, units), "another selection"
        for group in groups:
            seen = planning.checked(group, judged)
            assert isinstance(seen, CheckedGroup), seen
            assert seen.links == group.links, "other link groups"
            listed = {member.relative_path for member in seen.listing.members}
            assert listed == trees.independent(target, group.roots), "not every member"

    check()

    expected = {"plain", "hard-link", "linked-container", *map(str, GroupLayout)}
    assert drawn == expected, f"never drawn: {expected - drawn}"


def _rewritten(path: Path) -> None:
    """Put another file in a member's place, with its size and ``mtime``."""
    was = path.stat()
    other = path.with_name("other")
    other.write_bytes(path.read_bytes())
    os.utime(other, ns=(was.st_atime_ns, was.st_mtime_ns))
    other.replace(path)


_CHANGES: typ.Final = {
    "name": lambda path: path.rename(path.with_name("renamed")),
    "type": lambda path: (path.unlink(), path.mkdir()),
    "size": lambda path: path.write_bytes(b"longer"),
    "mtime": lambda path: os.utime(path, (1, 1)),
    # The kernel's clock for change times moves in ticks.
    "ctime": lambda path: (time.sleep(0.05), path.chmod(0o600)),
    "inode": _rewritten,
    "added": lambda path: path.with_name("more").touch(),
    "removed": Path.unlink,
    "linked": lambda path: (path.unlink(), path.symlink_to("/etc/hostname")),
}


@LAYOUTS
@pytest.mark.parametrize("change", _CHANGES)
def test_any_change_to_a_member_keeps_the_group(
    tmp_path: Path, layout: GroupLayout, change: str
) -> None:
    """The member is an output deep in a unit, which dates nothing."""
    group = _one(tmp_path / "target", layout)
    member = next((tmp_path / "target").rglob("deep/*"))

    _CHANGES[change](member)

    assert planning.checked(group) == Reason.REVALIDATION_CHANGED, change


@LAYOUTS
def test_a_moved_last_use_keeps_the_group(tmp_path: Path, layout: GroupLayout) -> None:
    """A read moves only an access time, which the digest does not hold."""
    group = _one(tmp_path / "target", layout)
    earlier = dataclasses.replace(group, last_used=group.last_used - 1)

    assert planning.checked(earlier) == Reason.REVALIDATION_CHANGED, "kept no read"


def test_a_group_no_longer_old_enough_is_kept(tmp_path: Path) -> None:
    """The age rule is asked again, at the invocation's own time."""
    group = _one(tmp_path / "target", GroupLayout.LEGACY)

    seen = planning.checked(group, planning.invocation(days_on=1))

    assert seen == Reason.REVALIDATION_CHANGED, "a recent group went through"


@pytest.mark.parametrize(
    "root",
    [
        "deps/libq-{h}.rlib",
        "q-{h}.d",
        "native/q-{h}",
        "build/q-{h}",
        ".fingerprint/q-{h}",
    ],
)
def test_a_new_root_with_the_groups_hash_keeps_it(tmp_path: Path, root: str) -> None:
    """Planning's members are all there, and there is one more."""
    group = _one(tmp_path / "target", GroupLayout.LEGACY)

    (tmp_path / "target/debug" / root.format(h=planning.HASH)).touch()

    assert planning.checked(group) == Reason.REVALIDATION_CHANGED, root


def _run_unit(debug: Path) -> None:
    """Make the unit a build script's run."""
    kind = debug / f".fingerprint/p-{planning.HASH}/lib-p"
    kind.rename(kind.with_name("run-build-script-build-script-build"))
    (kind.with_name("lib-p.json")).unlink()


@pytest.mark.parametrize(
    ("spoil", "reason"),
    [
        (_run_unit, Reason.UNWITNESSED_KIND),
        (
            lambda debug: (debug / "shared").hardlink_to(
                debug / f".fingerprint/p-{planning.HASH}/lib-p"
            ),
            Reason.SHARED_FINGERPRINT,
        ),
        (
            lambda debug: (debug / f"deps/libp-{planning.HASH}.json").hardlink_to(
                debug / f".fingerprint/p-{planning.HASH}/lib-p"
            ),
            Reason.SHARED_FINGERPRINT,
        ),
        (
            lambda debug: (
                [
                    shutil.rmtree(path) if path.is_dir() else path.unlink()
                    for path in debug.glob(f"*/*{planning.HASH}*")
                    if path.parent.name != ".fingerprint"
                ]
                + [(debug / f"p-{planning.HASH}.d").unlink()]
            ),
            Reason.NO_OUTPUT,
        ),
    ],
    ids=["run-build-script", "linked-outside", "shared-fingerprint", "no-output"],
)
def test_what_a_units_own_files_forbid_is_asked_again(
    tmp_path: Path, spoil: cabc.Callable[[Path], object], reason: Reason
) -> None:
    """Even for a record that agrees with what is there."""
    group = _one(tmp_path / "target", GroupLayout.LEGACY)
    spoil(tmp_path / "target/debug")
    assert planning.checked(planning.as_listed(group)) == reason, "removable"


def test_changed_digest_precedes_a_shared_fingerprint(tmp_path: Path) -> None:
    """Link creation can land in the same change-time tick as planning."""
    group = _one(tmp_path / "target", GroupLayout.LEGACY)
    member = tmp_path / f"target/debug/.fingerprint/p-{planning.HASH}/lib-p"
    (tmp_path / "target/debug/shared").hardlink_to(member)
    os.utime(member, ns=(member.stat().st_atime_ns, 0))
    assert planning.as_listed(group).digest != group.digest, "digest did not move"
    assert planning.checked(group) == Reason.REVALIDATION_CHANGED, "wrong veto"


@pytest.mark.parametrize(
    ("table", "reason"),
    [
        ("1 1 8:1 / {profile}/deps rw - ext4 x rw\n", Reason.MEMBER_OTHER_DEVICE),
        ("1 1 8:1 / {profile} rw - ext4 x rw\n", Reason.MEMBER_OTHER_DEVICE),
        ("cut short", Reason.INVENTORY_UNAVAILABLE),
        (None, Reason.INVENTORY_UNAVAILABLE),
    ],
    ids=["below", "at", "unparsed", "unreadable"],
)
def test_a_mount_at_or_below_the_profile_keeps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    table: str | None,
    reason: Reason,
) -> None:
    """A bind mount of the same file system shows no other device."""
    group = _one(tmp_path / "target", GroupLayout.LEGACY)
    written = tmp_path / "mountinfo"

    with planning.guarded(group) as held:
        if table is not None:
            written.write_text(table.format(profile=tmp_path / "target/debug"))
        monkeypatch.setattr(atime_mounts, "MOUNTINFO", written)
        seen = revalidate(held, group, planning.invocation())

    assert seen == reason, "removable"


@LAYOUTS
def test_revalidation_opens_no_file_and_asks_no_lock_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: GroupLayout
) -> None:
    """A read would renew a time; the probe would see the guard's own lock."""
    group = _one(tmp_path / "target", layout)
    probe = pytest.fail
    monkeypatch.setattr(cargo_locks.FileLockProbe, "holds_lock", probe)

    with planning.guarded(group) as held:
        opened = note_opens(monkeypatch, tmp_path / "target")
        seen = revalidate(held, group, planning.invocation())

    assert isinstance(seen, CheckedGroup), seen
    assert not opened, f"opened: {sorted(opened)}"


@pytest.mark.parametrize(
    ("number", "reason"),
    [
        (errno.EIO, Reason.INVENTORY_UNAVAILABLE),
        (errno.ENOENT, Reason.REVALIDATION_CHANGED),
    ],
    ids=errno.errorcode.get,
)
def test_a_listing_that_fails_keeps_the_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int, reason: Reason
) -> None:
    """An entry unread, or gone while it was being read."""
    group = _one(tmp_path / "target", GroupLayout.LEGACY)
    real = anchored.stat_at

    def fail(directory: int, name: str) -> os.stat_result:
        """Fail to interrogate the deep output.

        Returns
        -------
        os.stat_result
            For every other name.

        Raises
        ------
        OSError
            For that one.
        """
        if name == "generated":
            raise OSError(number, os.strerror(number))
        return real(directory, name)

    with planning.guarded(group) as held:
        monkeypatch.setattr(anchored, "stat_at", fail)
        seen = revalidate(held, group, planning.invocation())

    assert seen == reason, errno.errorcode[number]


@LAYOUTS
def test_a_group_gone_or_locks_gone_keeps(tmp_path: Path, layout: GroupLayout) -> None:
    """As after ``cargo clean -p``, or ``cargo clean``."""
    target = tmp_path / "target"
    group = _one(target, layout)

    with planning.guarded(group) as held:
        (target / "debug/.cargo-lock").unlink()
        unlocked = revalidate(held, group, planning.invocation())
    (target / "debug/.cargo-lock").touch()
    for root in group.roots:
        path = target / root
        shutil.rmtree(path) if path.is_dir() else path.unlink()
    gone = planning.checked(group)

    assert (unlocked, gone) == (Reason.REVALIDATION_CHANGED,) * 2, "removable"


def test_only_the_guard_of_the_groups_profile_will_do(tmp_path: Path) -> None:
    """Another profile's, or a closed one, is the caller's mistake."""
    target = tmp_path / "target"
    group = _one(target, GroupLayout.LEGACY)
    planning.write_unit(target, GroupLayout.LEGACY, "release")

    with (
        profile_guard(target, PurePosixPath("release")) as other,
        pytest.raises(ValueError, match="release"),
    ):
        revalidate(typ.cast("HeldProfile", other.held), group, planning.invocation())
    with planning.guarded(group) as held:
        pass
    with pytest.raises(RuntimeError, match="open guard"):
        revalidate(held, group, planning.invocation())


# Planning selects nothing under any of these; the check must refuse each alike.
@pytest.mark.parametrize(
    ("made", "directory"),
    [
        ((GroupLayout.LEGACY, "debug"), "debug"),
        ((GroupLayout.LEGACY, "debug"), "debug/deps"),
        ((GroupLayout.LEGACY, "tri/release"), "tri"),
        ((GroupLayout.PER_UNIT, "debug"), "debug/build"),
        ((GroupLayout.PER_UNIT, "debug"), "debug/build/p"),
    ],
)
def test_a_new_target_root_above_the_members_keeps(
    tmp_path: Path,
    made: tuple[GroupLayout, str],
    directory: str,
) -> None:
    """No member changes; the check is at least as strict as planning."""
    target = tmp_path / "target"
    planning.write_unit(target, *made)
    (group,) = planning.planned(target, planning.invocation())
    (target / directory / ".rustc_info.json").touch()

    still = bool(planning.planned(target, planning.invocation()))

    assert not still, "planning's own answer moved"
    assert planning.checked(group) == Reason.NESTED_TARGET_ROOT, directory
