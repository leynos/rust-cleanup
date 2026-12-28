"""Ask again about the directories a group's members lie in (design §11.4).

A group's members show nothing of what has happened above them, so the second
look and the remover ask here. Names are read through held handles, following
no link; no artefact file is opened.
"""

import dataclasses
import os
import stat
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup import anchored, lease_lock
from rust_cleanup.artefact_collect import file_type
from rust_cleanup.artefact_contracts import Member
from rust_cleanup.artefact_manifest import barred
from rust_cleanup.artefact_members import (
    ABOVE_MARKS,
    marks_a_target,
    may_mark_a_target,
)
from rust_cleanup.artefact_vocabulary import (
    CONTAINERS,
    PROFILE_ENTRIES,
    GroupLayout,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.profile_guard import HeldProfile


def record_of(path: str, status: os.stat_result) -> Member:
    """Make the record planning would make of one entry.

    Parameters
    ----------
    path : str
        The entry's path below the target.
    status : os.stat_result
        What it is, read without following a link.

    Returns
    -------
    Member
        Its path, type, identity, and access time.
    """
    return Member(
        path,
        file_type(status.st_mode),
        status.st_dev,
        status.st_ino,
        status.st_size,
        status.st_mtime_ns,
        status.st_ctime_ns,
        status.st_atime_ns,
        status.st_nlink,
    )


def _status_of(directory: int, name: str) -> os.stat_result | None:
    """Ask for one name of an open directory, without listing the others.

    Returns
    -------
    os.stat_result | None
        Its status, or ``None`` when there is no such name.
    """
    try:
        return anchored.stat_at(directory, name)
    except FileNotFoundError:
        return None


@dataclasses.dataclass(frozen=True, slots=True)
class Surroundings:
    """What was found above a group's members.

    Attributes
    ----------
    reason : PreservationReason | None
        The first reason to keep the group, from the top down.
    directories : collections.abc.Mapping[pathlib.PurePosixPath, tuple[int, int]]
        The device and inode of each directory passed, by its path below the
        target.
    """

    reason: PreservationReason | None
    directories: cabc.Mapping[PurePosixPath, tuple[int, int]]


def barred_above(held: HeldProfile, group: ArtefactGroup) -> Surroundings:
    """Ask planning's question of every place a group's members can lie.

    Each directory from below the target down to the roots, and each container
    of a legacy profile, may have become a link, a mount, or a target of its
    own, which no member's identity shows. The directory above a nested profile
    may have become a profile, and planning would then look no further.

    Parameters
    ----------
    held : HeldProfile
        The guard on the group's profile.
    group : ArtefactGroup
        What planning kept.

    Returns
    -------
    Surroundings
        The first reason found, and the directories passed on the way to it.

    Raises
    ------
    OSError
        If a directory cannot be read.
    """  # ruff: ignore[extraneous-docstring-exception] - the handle reads raise it.
    above = {
        parent
        for root in group.roots
        for parent in PurePosixPath(root).parents
        if parent.parts
    }
    if group.layout is GroupLayout.LEGACY:
        above |= {group.profile / name for name in CONTAINERS}
    opened: list[int] = []
    directories: dict[PurePosixPath, tuple[int, int]] = {}
    try:
        top = anchored.open_directory(held.target, opened)
        for path in sorted(above, key=lambda path: path.parts):
            reason, identity = _asked(top, path, group, opened)
            if reason:
                return Surroundings(reason, directories)
            if identity:
                directories[path] = identity
        return Surroundings(None, directories)
    finally:
        lease_lock.close_all(opened)


def _asked(
    top: int, path: PurePosixPath, group: ArtefactGroup, opened: list[int]
) -> tuple[PreservationReason | None, tuple[int, int] | None]:
    """Ask about one place above a group's members.

    Parameters
    ----------
    top : int
        The open target.
    path : pathlib.PurePosixPath
        The place, below the target.
    group : ArtefactGroup
        What planning kept.
    opened : list[int]
        Receives every descriptor opened, for the caller to close.

    Returns
    -------
    tuple[PreservationReason | None, tuple[int, int] | None]
        Why to keep the group, and the device and inode of a directory passed.
    """
    parent = top
    if path.parent.parts:
        parent = anchored.open_below(top, path.parent, opened)
    status = _status_of(parent, path.name)
    if status is None:
        return None, None
    device = os.fstat(top).st_dev
    entry = record_of(path.as_posix(), status)
    if reason := barred(entry, device, marked=False):
        return reason, None
    if not stat.S_ISDIR(status.st_mode):
        return None, None
    inside = anchored.open_below(top, path, opened)
    # What is recorded is the directory whose marks are asked.
    status = os.fstat(inside)
    entry = record_of(path.as_posix(), status)
    # Deliberately shallower than planning, which asks what is under them.
    above = path == group.profile.parent
    if above and not anchored.names_at(inside).isdisjoint(PROFILE_ENTRIES):
        return PreservationReason.REVALIDATION_CHANGED, None
    # A per-unit package below build is itself a container of units.
    container = group.profile in path.parents
    marked = _marked_container if container else _marked_above
    reason = barred(entry, device, marked=marked(inside))
    return reason, (status.st_dev, status.st_ino)


def _marked_above(directory: int) -> bool:
    """Ask whether a directory above a profile is a target of its own.

    Cargo writes its cache marker there, so only a root marker makes it one.

    Returns
    -------
    bool
        Whether it holds a root marker.
    """
    return any(_status_of(directory, name) is not None for name in ABOVE_MARKS)


def _marked_container(directory: int) -> bool:
    """Ask planning's question of a container's entries.

    A container is barred by any mark that would keep a member. Only names that
    could be one are interrogated.

    Returns
    -------
    bool
        Whether an entry marks a target, or a removal from one.
    """
    return any(
        marks_a_target(record_of(name, anchored.stat_at(directory, name)))
        for name in anchored.names_at(directory)
        if may_mark_a_target(name)
    )
