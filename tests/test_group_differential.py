"""Whatever the second look accepts, a fresh walk lists too.

Each case changes a target after planning, one for each kind of refusal that
planning has, and compares the two.
"""

import errno
import os
import shutil
import time
import typing as typ
from unittest import mock

import pytest
import relisting_support as planning

from rust_cleanup import group_relisting
from rust_cleanup.artefact_manifest import unit_reason
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _nothing(profile: Path) -> None:
    """Change nothing at all."""


def _another_unit(profile: Path) -> None:
    """Build a second unit beside the first."""
    target = profile.parents[1] if profile.parent.name == "tri" else profile.parent
    relative = profile.relative_to(target).as_posix()
    planning.write_unit(target, GroupLayout.LEGACY, relative, "f" * 16)


def _nested_parent_is_a_profile(profile: Path) -> None:
    """Make the directory above the profile one of the earlier layout."""
    (profile.parent / ".fingerprint").mkdir()


def _nested_parent_has_units(profile: Path) -> None:
    """Make the directory above the profile one of the later layout."""
    unit = profile.parent / f"build/q/{planning.HASH}/fingerprint"
    unit.mkdir(parents=True)
    (unit / "lib-q").write_bytes(b"x")


def _touched(name: str) -> cabc.Callable[[Path], None]:
    """Give the change that makes an empty file at a place in the profile.

    Returns
    -------
    collections.abc.Callable[[pathlib.Path], None]
        Called with the profile.
    """
    return lambda profile: (profile / name).touch()


def _linked_container(profile: Path) -> None:
    """Move a container aside and leave a link to it."""
    (profile / "deps").rename(profile / "aside")
    (profile / "deps").symlink_to("aside")


def _linked_member(profile: Path) -> None:
    """Put a link inside the unit."""
    (profile / f"build/p-{planning.HASH}/out/link").symlink_to("deep")


def _no_fingerprint(profile: Path) -> None:
    """Lose what makes the directory a profile."""
    shutil.rmtree(profile / ".fingerprint")


def _empty_fingerprint(profile: Path) -> None:
    """Empty the unit's fingerprint directory."""
    for record in (profile / f".fingerprint/p-{planning.HASH}").iterdir():
        record.unlink()


def _no_output(profile: Path) -> None:
    """Take every output away."""
    for found in (
        profile / f"deps/libp-{planning.HASH}.rlib",
        profile / f"native/p-{planning.HASH}",
    ):
        found.unlink()
    (profile / f"p-{planning.HASH}.d").unlink()
    shutil.rmtree(profile / f"build/p-{planning.HASH}")


def _shared_fingerprint(profile: Path) -> None:
    """Give a fingerprint file a second name."""
    os.link(profile / f".fingerprint/p-{planning.HASH}/lib-p", profile / "kept")


def _used(profile: Path) -> None:
    """Read a fingerprint file now."""
    record = profile / f".fingerprint/p-{planning.HASH}/lib-p"
    os.utime(record, ns=(2**62, record.stat().st_mtime_ns))


def _directory_in_fingerprint(profile: Path) -> None:
    """Put a directory beside the fingerprint's files."""
    (profile / f".fingerprint/p-{planning.HASH}/inside").mkdir()


CASES: tuple[tuple[str, cabc.Callable[[Path], None], bool], ...] = (
    ("nothing", _nothing, True),
    ("another-unit", _another_unit, True),
    ("parent-is-a-profile", _nested_parent_is_a_profile, False),
    ("parent-has-units", _nested_parent_has_units, False),
    ("marked-above", _touched(".rustc_info.json"), False),
    ("marked-container", _touched("deps/CACHEDIR.TAG"), False),
    ("linked-container", _linked_container, False),
    ("linked-member", _linked_member, False),
    ("foreign-name", _touched("deps/notes"), True),
    ("no-fingerprint", _no_fingerprint, False),
    ("empty-fingerprint", _empty_fingerprint, False),
    ("split-debug", _touched(f"deps/p-{planning.HASH}.dwo"), False),
    ("no-output", _no_output, False),
    ("shared-fingerprint", _shared_fingerprint, False),
    ("used", _used, False),
    ("directory-in-fingerprint", _directory_in_fingerprint, False),
)


@pytest.mark.parametrize(
    ("change", "accepted"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_what_is_accepted_is_still_planned(
    tmp_path: Path,
    change: cabc.Callable[[Path], None],
    *,
    accepted: bool,
) -> None:
    """A nested profile, so that the directory above it can change too."""
    target = tmp_path / "target"
    planning.write_unit(target, GroupLayout.LEGACY, "tri/release")
    (group,) = planning.planned(target, planning.invocation())
    change(target / "tri/release")

    answer = planning.checked(group)
    fresh = {
        (found.profile, found.hash): (found.roots, found.digest)
        for found in planning.planned(target, planning.invocation())
    }

    if change is _another_unit:
        beside = {unit for profile, unit in fresh if profile == group.profile}
        assert beside == {group.hash, "f" * 16}, "the second unit is not beside"
    assert isinstance(answer, CheckedGroup) is accepted, answer
    if accepted:
        listed = fresh.get((group.profile, group.hash))
        assert listed == (group.roots, group.digest), listed


# Each layout's fingerprint directory, below the target.
_FINGERPRINTS = {
    GroupLayout.LEGACY: f"debug/.fingerprint/p-{planning.HASH}",
    GroupLayout.PER_UNIT: f"debug/build/p/{planning.HASH}/fingerprint",
}


@pytest.mark.parametrize("files", ["kept", "gone"])
@pytest.mark.parametrize("entry", ["directory", "link"])
@pytest.mark.parametrize("layout", list(GroupLayout))
def test_anything_but_files_in_a_fingerprint_directory_keeps(
    tmp_path: Path, layout: GroupLayout, entry: str, files: str
) -> None:
    """No witness covers one, and its access time would count as use."""
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    (group,) = planning.planned(target, planning.invocation())
    fingerprint = target / _FINGERPRINTS[layout]
    if files == "gone":
        for record in fingerprint.iterdir():
            record.unlink()
    match entry:
        case "directory":
            (fingerprint / "inside").mkdir()
        case "link":
            (fingerprint / "inside").symlink_to("elsewhere")
    # Read after written, so that no listing moves the access time again.
    now = time.time()
    os.utime(fingerprint / "inside", (now, now - 100), follow_symlinks=False)

    assert not planning.planned(target, planning.invocation()), "planning kept it"
    answer = planning.checked(planning.as_listed(group))

    # Directory enumeration can renew atime on strictatime mounts before
    # the second manifest comparison. Check structural refusal separately.
    with planning.guarded(group) as held:
        listing = group_relisting.relist(held, group, frozenset())
    assert unit_reason(listing) in {Reason.UNWITNESSED_KIND, Reason.MEMBER_LINK}, (
        listing
    )
    assert answer in {
        Reason.UNWITNESSED_KIND,
        Reason.MEMBER_LINK,
        Reason.REVALIDATION_CHANGED,
    }, answer


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_a_read_of_a_fingerprint_file_keeps_the_group(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Only its access time moves, which the digest does not hold."""
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    old = time.time() - 30 * 86400
    for path in target.rglob("*"):
        os.utime(path, (old, old))
    (group,) = planning.planned(target, planning.invocation())
    fingerprint = next(target.rglob("lib-p"))

    fingerprint.read_bytes()

    if fingerprint.stat().st_atime < old + 86400:
        # A hosted runner's mount moves access times, so there it must not skip.
        assert os.environ.get("GITHUB_ACTIONS") != "true", "no access time moved"
        pytest.skip("this mount does not move access times")
    now = planning.as_listed(group)
    assert now.digest == group.digest, "a read changed the digest"
    assert now.last_used > group.last_used, "the read was not seen"
    answer = planning.checked(group)

    assert answer == Reason.REVALIDATION_CHANGED, answer


@pytest.mark.parametrize("read", ["listdir", "fstat"])
def test_a_profile_that_cannot_be_read_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, read: str
) -> None:
    """In the listing, or at the last read after it, which confirms nothing."""
    target = tmp_path / "target"
    planning.write_unit(target, GroupLayout.LEGACY)
    (group,) = planning.planned(target, planning.invocation())
    listing = group_relisting.relist
    unreadable = mock.Mock(side_effect=OSError(errno.EIO, "unreadable"))

    # Undone before the runner reads its own captured output.
    with monkeypatch.context() as patch, planning.guarded(group) as held:

        def then_unreadable(*asked: typ.Any) -> object:  # ruff: ignore[any-type] - relist's.
            """List, and fail every later ``fstat``.

            Returns
            -------
            object
                What the listing gives.
            """
            found = listing(*asked)
            patch.setattr(os, "fstat", unreadable)
            return found

        if read == "fstat":
            patch.setattr(group_relisting, "relist", then_unreadable)
        else:
            patch.setattr(os, "listdir", unreadable)
        answer = planning.revalidate(held, group, planning.invocation())

    assert answer == Reason.INVENTORY_UNAVAILABLE, answer


@pytest.mark.parametrize("profile", ["debug", "tri/debug"])
@pytest.mark.parametrize("layout", list(GroupLayout))
def test_unsupported_fingerprint_directory_is_recorded_without_enumeration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: GroupLayout, profile: str
) -> None:
    """A directory veto must not enumerate the very child whose atime is judged."""
    target = tmp_path / "target"
    planning.write_unit(target, layout, profile)
    (group,) = planning.planned(target, planning.invocation())
    positive = planning.checked(group)
    assert isinstance(positive, CheckedGroup), positive
    expected = {
        path.relative_to(target).as_posix()
        for root in group.roots
        for path in (target / root, *(target / root).rglob("*"))
    }
    assert {m.relative_path for m in positive.listing.members} == expected, (
        "supported positive lost part of its complete manifest"
    )
    inside = (
        target / profile / str(_FINGERPRINTS[layout]).removeprefix("debug/") / "inside"
    )
    before = planning.fingerprint_child(inside)
    names = group_relisting._names_below

    def refuse_enumeration(
        held: planning.HeldProfile, directory: str
    ) -> frozenset[str]:
        """Trap this unsupported child's enumeration, preserving all other reads.

        Returns
        -------
        frozenset[str]
            Actual names for supported directories.
        """
        assert directory != str(inside.relative_to(target / group.profile)), (
            "enumerated an unsupported fingerprint child"
        )
        return names(held, directory)

    monkeypatch.setattr(group_relisting, "_names_below", refuse_enumeration)
    assert planning.checked(group) is Reason.REVALIDATION_CHANGED, (
        "a changed original plan bypassed comparison precedence"
    )
    with planning.guarded(group) as held:
        listing = group_relisting.relist(held, group, frozenset())
    relative = inside.relative_to(target).as_posix()
    assert relative in {m.relative_path for m in listing.members}, "veto node omitted"
    assert not any(
        m.relative_path.startswith(relative + "/") for m in listing.members
    ), "unsupported descendants were presented as observed"
    answer = planning.checked(planning.as_listed(group))
    assert answer is Reason.UNWITNESSED_KIND, answer
    assert inside.stat().st_atime_ns == before, "the judged atime was refreshed"
    assert (inside / "unowned").read_bytes() == b"preserve", "unknown content changed"
