"""The remover's own refusals, each held where nothing else would refuse."""

import dataclasses
import os
import typing as typ
from pathlib import PurePosixPath

import group_removal_support as removal
import pytest
import relisting_support as planning
from profile_guard_support import held_guard, tree

from rust_cleanup import group_removal
from rust_cleanup.artefact_collect import file_type
from rust_cleanup.artefact_contracts import Member
from rust_cleanup.artefact_vocabulary import FileType, GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _member(target: Path, relative: str) -> Member:
    """Describe an entry exactly as it is now."""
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
    """Add one true entry to the listing, and to the roots if asked."""
    extra = _member(checked.held.target, relative)
    listing = dataclasses.replace(
        checked.listing, members=(*checked.listing.members, extra)
    )
    roots = (*checked.group.roots, relative) if root else checked.group.roots
    group = dataclasses.replace(checked.group, roots=roots)
    return dataclasses.replace(checked, group=group, listing=listing)


def _lock(profile: Path) -> None:
    (profile / "unit/.cargo-lock").touch()


def _fifo(profile: Path) -> None:
    os.mkfifo(profile / "unit/pipe")


def _beside(profile: Path) -> None:
    (profile / "other").write_text("kept", "utf-8")


def _elsewhere(profile: Path) -> None:
    (profile.parent / "release").mkdir()
    (profile.parent / "release/other").write_text("kept", "utf-8")


@pytest.mark.parametrize(
    ("made", "claimed", "root"),
    [
        (_lock, None, False),
        (_fifo, None, False),
        (_beside, "debug/other", False),
        (_elsewhere, "release/other", True),
    ],
    ids=["lock-name", "file-type", "outside-roots", "outside-profile"],
)
def test_each_veto_refuses_alone(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    made: cabc.Callable[[Path], None],
    claimed: str | None,
    root: bool,  # ruff: ignore[boolean-type-hint-positional-argument]
) -> None:
    """With the members unjudged, the veto is all that stands."""
    profile = removal.make_unit(tmp_path / "target")
    made(profile)
    monkeypatch.setattr(group_removal, "member_reason", lambda *_: None)

    with held_guard(profile.parent) as held:
        checked = removal.listed(held)
        if claimed is not None:
            checked = _claiming(checked, claimed, root=root)
        answer, unchanged = removal.refused(checked)

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer
    assert unchanged, "something changed"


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
    completed: list[PurePosixPath] = []

    with planning.guarded(group) as held:
        checked = planning.revalidate(held, group, planning.invocation())
        assert isinstance(checked, CheckedGroup), checked
        other.parent.rename(tmp_path / "aside")
        other.parent.mkdir()
        other.write_bytes(b"new")
        before = tree(target)
        reason = remove_group(checked, completed)

    assert (reason, completed) == (Reason.REVALIDATION_CHANGED, []), completed
    assert tree(target) == before, "part of the group went"
