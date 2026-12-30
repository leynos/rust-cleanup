"""List units by hand under a real guard, to show what the remover does."""

import contextlib
import dataclasses
import os
import typing as typ
from pathlib import Path, PurePosixPath

from profile_guard_support import REQUIRED, tree

from rust_cleanup.artefact_contracts import ArtefactGroup
from rust_cleanup.artefact_manifest import manifest_of
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_relisting import CheckedGroup, relist
from rust_cleanup.group_removal import remove_group
from rust_cleanup.group_surroundings import barred_above

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.profile_guard import HeldProfile

DEBUG = PurePosixPath("debug")
HASH = "0123456789abcdef"


def make_unit(target: Path) -> Path:
    """Write a profile with its required locks and one unit with one output.

    Returns
    -------
    Path
        The profile directory.
    """
    profile = target / "debug"
    (profile / "unit").mkdir(parents=True)
    for name in REQUIRED:
        (profile / name).touch()
    (profile / "unit/output").write_text("built", "utf-8")
    return profile


def listed(
    held: HeldProfile,
    root: str = "unit",
    layout: GroupLayout = GroupLayout.PER_UNIT,
    unit_hash: str = HASH,
) -> CheckedGroup:
    """List a unit and call it checked, whatever planning would say of it.

    A per-unit unit is its directory ``root`` below the profile; a legacy one
    is whatever carries the hash.

    Returns
    -------
    CheckedGroup
        As the unit is now.
    """
    roots = (f"{held.profile.as_posix()}/{root}",)
    stub = ArtefactGroup(held.target, held.profile, unit_hash, layout, 0.0, roots)
    listing = relist(held, stub, frozenset())
    group = dataclasses.replace(stub, roots=listing.roots)
    passed = barred_above(held, group).directories
    return CheckedGroup(group, held, listing, manifest_of(listing).links, passed)


def gone(completed: list[PurePosixPath], root: str = "debug/unit") -> list[str]:
    """Name what was removed below a unit, the unit directory left out.

    Returns
    -------
    list[str]
        Paths relative to the unit, in the order they went.
    """
    return [
        path.relative_to(root).as_posix()
        for path in completed
        if path.as_posix() != root
    ]


def remove(checked: CheckedGroup) -> tuple[Reason | None, list[str]]:
    """Remove, and name what went below the unit.

    Returns
    -------
    tuple[Reason | None, list[str]]
        The answer and the names.
    """
    completed: list[PurePosixPath] = []
    reason = remove_group(checked, completed)
    return reason, gone(completed)


def refused(checked: CheckedGroup) -> tuple[tuple[Reason | None, list[str]], bool]:
    """Try to remove, and say whether the target is as it was.

    Returns
    -------
    tuple[tuple[Reason | None, list[str]], bool]
        The answer and the names that went, and whether nothing changed.
    """
    before = tree(checked.held.target)
    answer = remove(checked)
    return answer, tree(checked.held.target) == before


def contents(directory: int, names: cabc.Iterable[str]) -> dict[str, bytes]:
    """Read the files still named below a directory handle, following no link.

    Returns
    -------
    dict[str, bytes]
        The bytes of each name that is there.
    """
    found = {}
    for name in names:
        with contextlib.suppress(FileNotFoundError, NotADirectoryError):
            handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
            with os.fdopen(handle, "rb") as file:
                found[name] = file.read()
    return found


def written(before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    """Name the files whose bytes are not what they were, new ones included.

    Returns
    -------
    set[str]
        The names a build wrote; a change of time or mode alone names nothing.
    """
    return {name for name, held in after.items() if before.get(name) != held}


def later_tick(probe: Path, path: Path) -> None:
    """Wait until the file system stamps a later change time than ``path``'s."""
    was = path.stat().st_ctime_ns
    probe.touch()
    while probe.stat().st_ctime_ns <= was:
        probe.touch()
