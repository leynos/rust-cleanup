"""A mark in a container keeps the legacy groups of its profile, at either look."""

import typing as typ

import pytest
import relisting_support as planning

from rust_cleanup import group_relisting
from rust_cleanup.artefact_vocabulary import HOLDING_PREFIX, GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.artefact_manifest import Listing
    from rust_cleanup.profile_guard import HeldProfile


def _tagged(container: Path) -> None:
    """Mark a container as a cache of its own."""
    (container / "CACHEDIR.TAG").touch()


def _held(container: Path) -> None:
    """Put in it a directory a removal holds things in."""
    (container / f"{HOLDING_PREFIX}x").mkdir()


@pytest.mark.parametrize("mark", [_tagged, _held])
@pytest.mark.parametrize("container", ["deps", "build", "native", ".fingerprint"])
def test_any_mark_in_a_container_keeps(
    tmp_path: Path, container: str, mark: cabc.Callable[[Path], None]
) -> None:
    """Planning bars a container that holds one, so the check does too."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    mark(target / "debug" / container)

    assert not planning.planned(target, planning.invocation()), "planning kept it"
    assert planning.checked(group) == Reason.NESTED_TARGET_ROOT, container


@pytest.mark.parametrize(
    ("name", "marks"), [("CACHEDIR.TAG", True), (f"{HOLDING_PREFIX}x", False)]
)
def test_a_file_named_like_a_holding_directory_marks_only_as_planning_says(
    tmp_path: Path,
    name: str,
    *,
    marks: bool,
) -> None:
    """A tag marks; a plain file with the holding prefix does not."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    (target / "debug/deps" / name).touch()

    selected = bool(planning.planned(target, planning.invocation()))
    refused = planning.checked(group) == Reason.NESTED_TARGET_ROOT

    assert selected is not marks, "what planning says"
    assert refused is marks, "what the second look says"


def _without_native(target: Path) -> None:
    """Write a legacy unit that has nothing in ``native``, which stays."""
    planning.write_unit(target, GroupLayout.LEGACY)
    (target / f"debug/native/p-{planning.HASH}").unlink()


def _replace(container: Path, instead: str) -> None:
    """Remove a container, and leave a link, a file, or nothing in its place."""
    container.rmdir()
    match instead:
        case "link":
            container.symlink_to("deps")
        case "file":
            container.touch()


@pytest.mark.parametrize("instead", ["nothing", "link", "file"])
def test_a_container_that_stops_being_one_before_it_is_listed_keeps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    instead: str,
) -> None:
    """It was a directory at the look above the members, a moment earlier."""
    target = tmp_path / "target"
    _without_native(target)
    (group,) = planning.planned(target, planning.invocation())
    listing = group_relisting.relist

    def changed_first(
        held: HeldProfile,
        group: ArtefactGroup,
        directories: cabc.Container[PurePosixPath],
    ) -> Listing:
        """Change the container, then list.

        Returns
        -------
        Listing
            What the listing gives.
        """
        _replace(target / "debug/native", instead)
        return listing(held, group, directories)

    monkeypatch.setattr(group_relisting, "relist", changed_first)

    answer = planning.checked(group)

    assert answer == Reason.REVALIDATION_CHANGED, answer


@pytest.mark.parametrize("instead", ["nothing", "file"])
def test_a_container_that_was_never_one_does_not_keep(
    tmp_path: Path, instead: str
) -> None:
    """Absent or a plain file at both looks, as planning allows."""
    target = tmp_path / "target"
    _without_native(target)
    _replace(target / "debug/native", instead)
    (group,) = planning.planned(target, planning.invocation())

    answer = planning.checked(group)

    assert isinstance(answer, CheckedGroup), answer
