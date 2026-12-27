"""The remover's own refusals, each held where nothing else would refuse."""

import dataclasses
import os
import typing as typ

import group_removal_support as removal
import pytest
import relisting_support as planning
from profile_guard_support import held_guard, tree

from rust_cleanup import group_removal
from rust_cleanup.artefact_collect import file_type
from rust_cleanup.artefact_contracts import Member
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import ArtefactGroup


def _member(target: Path, relative: str) -> Member:
    """Describe an entry exactly as it is now.

    Returns
    -------
    Member
        Its identity and link count.
    """
    status = (target / relative).lstat()
    return Member(
        relative,
        file_type(status.st_mode),
        status.st_dev,
        status.st_ino,
        status.st_size,
        status.st_mtime_ns,
        status.st_ctime_ns,
        nlink=status.st_nlink,
    )


def _claiming(checked: CheckedGroup, relative: str, *, root: bool) -> CheckedGroup:
    """Add one true entry to the listing, and to the roots if asked.

    Returns
    -------
    CheckedGroup
        The same group, claiming that entry too.
    """
    extra = _member(checked.held.target, relative)
    listing = dataclasses.replace(
        checked.listing, members=(*checked.listing.members, extra)
    )
    roots = (*checked.group.roots, relative) if root else checked.group.roots
    group = dataclasses.replace(checked.group, roots=roots)
    return dataclasses.replace(checked, group=group, listing=listing)


def _make(profile: Path, relative: str) -> None:
    """Write an entry below the target; one named ``pipe`` is a FIFO."""
    path = profile.parent / relative
    path.parent.mkdir(exist_ok=True)
    if path.name == "pipe":
        os.mkfifo(path)
    else:
        path.write_text("kept", "utf-8")


@pytest.mark.parametrize(
    ("made", "claim"),
    [
        ("debug/unit/.cargo-lock", None),
        ("debug/unit/pipe", None),
        ("debug/other", ("debug/other", False)),
        ("release/other", ("release/other", True)),
    ],
    ids=["lock-name", "file-type", "outside-roots", "outside-profile"],
)
def test_each_veto_refuses_alone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    made: str,
    claim: tuple[str, bool] | None,
) -> None:
    """With the members unjudged, the veto is all that stands."""
    profile = removal.make_unit(tmp_path / "target")
    _make(profile, made)
    monkeypatch.setattr(group_removal, "member_reason", lambda *_: None)

    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        if claim is not None:
            checked = _claiming(checked, claim[0], root=claim[1])
        answer, unchanged = removal.refused(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer
    assert unchanged, "something changed"


def _nothing_goes_after(
    target: Path, group: ArtefactGroup, change: cabc.Callable[[], object]
) -> None:
    """Change the target between the second look and the removal."""
    completed: list[PurePosixPath] = []
    with planning.guarded(group) as held:
        checked = planning.revalidate(held, group, planning.invocation())
        assert isinstance(checked, CheckedGroup), checked
        change()
        before = tree(target)
        reason = remove_group(checked, completed)

    assert (reason, completed) == (Reason.REVALIDATION_CHANGED, []), completed
    assert tree(target) == before, "part of the group went"


def test_every_name_of_a_link_group_is_checked_before_the_first_unlink(
    tmp_path: Path,
) -> None:
    """A second name behind a swapped directory moves nothing of the first."""
    target = tmp_path / "target"
    planning.write_unit(target, GroupLayout.LEGACY)
    unit = target / f"debug/build/p-{planning.HASH}"
    first = unit / "build-script-build"
    other = unit / f"out/deep/build_script_build-{planning.HASH}"
    other.parent.mkdir(parents=True, exist_ok=True)
    first.write_bytes(b"script")
    other.hardlink_to(first)
    fingerprint = target / f"debug/.fingerprint/p-{planning.HASH}"
    for record in fingerprint.iterdir():
        record.unlink()
    (fingerprint / "build-script-build-script-build").write_bytes(b"x")
    (group,) = planning.planned(target, planning.invocation())

    def replace_the_later_name() -> None:
        """Put another file behind a new directory."""
        other.parent.rename(tmp_path / "aside")
        other.parent.mkdir()
        other.write_bytes(b"new")

    _nothing_goes_after(target, group, replace_the_later_name)


def _twin(directory: Path, prepared: Path) -> None:
    """Make the same tree again, its outputs second links to the first's.

    A fingerprint file may have no second name, so those are left out.
    """
    for path in [directory, *sorted(directory.rglob("*"))]:
        twin = prepared / path.relative_to(directory)
        if path.is_dir():
            twin.mkdir()
        elif "fingerprint" not in path.as_posix():
            twin.hardlink_to(path)


@pytest.mark.parametrize(
    ("layout", "swapped"),
    [
        (GroupLayout.LEGACY, "debug/deps"),
        (GroupLayout.LEGACY, f"debug/build/p-{planning.HASH}"),
        (GroupLayout.PER_UNIT, "debug/build/p"),
    ],
    ids=["container", "unit-directory", "package-directory"],
)
def test_nothing_is_taken_from_a_directory_swapped_in(
    tmp_path: Path, layout: GroupLayout, swapped: str
) -> None:
    """The names match and the files are the same; the directory is not.

    The links are made before planning, as making one moves the change time.
    """
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    prepared = tmp_path / "prepared"
    _twin(target / swapped, prepared)
    (group,) = planning.planned(target, planning.invocation())

    def swap() -> None:
        """Move the directory aside and the prepared one into its place."""
        (target / swapped).rename(tmp_path / "aside")
        prepared.rename(target / swapped)

    _nothing_goes_after(target, group, swap)
