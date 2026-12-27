"""Ask again about the directories a group's members lie in (design §11.4).

A group's members show nothing of what has happened above them, so the second
look and the remover ask here. Names are read through held handles, following
no link; no file is opened.
"""

import os
import stat
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup import anchored, lease_lock
from rust_cleanup.artefact_collect import file_type
from rust_cleanup.artefact_contracts import Member
from rust_cleanup.artefact_manifest import barred
from rust_cleanup.artefact_members import ROOT_MARKER, marks_a_target
from rust_cleanup.artefact_vocabulary import (
    CACHEDIR_TAG,
    CONTAINERS,
    HOLDING_PREFIX,
    GroupLayout,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.profile_guard import HeldProfile

# What makes a directory a profile, or may: planning then looks no deeper.
_LAYOUT = frozenset({".fingerprint", "build"})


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


def barred_above(
    held: HeldProfile,
    group: ArtefactGroup,
    directories: dict[PurePosixPath, tuple[int, int]] | None = None,
) -> PreservationReason | None:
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
    directories : dict[pathlib.PurePosixPath, tuple[int, int]] | None
        Receives the device and inode of each directory passed, by its path
        below the target.

    Returns
    -------
    PreservationReason | None
        The first reason found, from the top down.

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
    try:
        top = anchored.open_directory(held.target, opened)
        for path in sorted(above, key=lambda path: path.parts):
            reason, identity = _asked(top, path, group, opened)
            if reason:
                return reason
            if identity and directories is not None:
                directories[path] = identity
        return None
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
    if path.name not in anchored.names_at(parent):
        return None, None
    device = os.fstat(top).st_dev
    status = anchored.stat_at(parent, path.name)
    entry = record_of(path.as_posix(), status)
    if reason := barred(entry, device, marked=False):
        return reason, None
    if not stat.S_ISDIR(status.st_mode):
        return None, None
    inside = anchored.open_below(top, path, opened)
    # What is recorded is the directory whose marks are asked.
    status = os.fstat(inside)
    entry = record_of(path.as_posix(), status)
    if path == group.profile.parent and _LAYOUT & anchored.names_at(inside):
        return PreservationReason.REVALIDATION_CHANGED, None
    container = path.parent == group.profile and path.name in CONTAINERS
    reason = barred(entry, device, marked=_is_marked(inside, container=container))
    return reason, (status.st_dev, status.st_ino)


def _is_marked(directory: int, *, container: bool) -> bool:
    """Ask planning's question of a directory's entries.

    A directory above a profile, where Cargo writes its cache marker, is a
    target of its own only with a root marker. A container is barred by any mark
    that would keep a member. Only names that could be one are interrogated.

    Returns
    -------
    bool
        Whether an entry marks a target, or a removal from one.
    """
    names = anchored.names_at(directory)
    if not container:
        return ROOT_MARKER in names
    return any(
        marks_a_target(record_of(name, anchored.stat_at(directory, name)))
        for name in names
        if name in {ROOT_MARKER, CACHEDIR_TAG} or name.startswith(HOLDING_PREFIX)
    )
