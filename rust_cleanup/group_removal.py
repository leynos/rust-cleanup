"""Remove a checked group's members, as ADR 001's amendment A3 describes.

Only what the :class:`~rust_cleanup.group_relisting.CheckedGroup` lists is
removed, each member by name in its parent's handle and only while it is still
what was listed. Outputs go before the fingerprint, so that a removal stopped
part way leaves what a later build recovers from; directories follow the files.
Only the guarded group path may invoke it.

The guarantee is A3's and no more: nothing excludes a process that takes no
lock between a member's check and its unlink.

A directory of the group that such a process moves during a removal, out of the
target too, is followed, as members are unlinked by handle: only the group's own
unchanged files go, but at the new place, and the list names the old path.
"""

import errno
import os
import stat
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup import anchored, lease_lock
from rust_cleanup.artefact_collect import file_type
from rust_cleanup.artefact_contracts import path_order
from rust_cleanup.artefact_members import is_lock_name, member_reason
from rust_cleanup.artefact_vocabulary import FileType, PreservationReason
from rust_cleanup.group_surroundings import barred_above

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import Member
    from rust_cleanup.group_relisting import CheckedGroup

# Where a member is: its parent's handle and its final name.
type _Place = tuple[int, str]


class _StoppedError(Exception):
    """A check or a removal failed; carries the reason."""

    def __init__(self, reason: PreservationReason) -> None:
        """Keep the reason to be returned."""
        super().__init__(reason)
        self.reason = reason


def _may_go(checked: CheckedGroup, member: Member) -> bool:
    """Say whether a listed member is one removal may ever touch.

    Whatever the listing says, a member is a file or directory at or below one
    of the group's roots, inside the held profile, and no lock file.

    Returns
    -------
    bool
        ``False`` for anything else.
    """
    path = PurePosixPath(member.relative_path)
    profile = checked.held.profile
    roots = {PurePosixPath(root) for root in checked.group.roots}
    return (
        member.file_type in {FileType.FILE, FileType.DIRECTORY}
        and path.is_relative_to(profile)
        and not roots.isdisjoint((path, *path.parents))
        and not any(map(is_lock_name, path.parts))
    )


def _is_fingerprint(checked: CheckedGroup, member: Member) -> bool:
    """Say whether a member lies in a fingerprint directory.

    Returns
    -------
    bool
        Whether it goes after the outputs.
    """
    inside = tuple(f"{directory}/" for directory in checked.listing.fingerprints)
    return member.relative_path.startswith(inside)


def _link_groups(checked: CheckedGroup) -> list[list[Member]]:
    """Group the files by inode, in removal order.

    Outputs come first, each part in path order, and a group stands at the place
    of its first name.

    Returns
    -------
    list[list[Member]]
        The groups.
    """
    files = sorted(
        (m for m in checked.listing.members if m.file_type is FileType.FILE),
        key=lambda m: (_is_fingerprint(checked, m), path_order(m.relative_path)),
    )
    groups: dict[tuple[int, int], list[Member]] = {}
    for member in files:
        groups.setdefault((member.device, member.inode), []).append(member)
    return list(groups.values())


def _refuse_shared_fingerprint(
    checked: CheckedGroup, groups: list[list[Member]]
) -> None:
    """Keep a unit whole when a fingerprint file of it shares its inode.

    Raises
    ------
    _StoppedError
        ``shared-fingerprint``.
    """
    for names in groups:
        if len(names) > 1 and any(_is_fingerprint(checked, m) for m in names):
            raise _StoppedError(PreservationReason.SHARED_FINGERPRINT)


def _handle(
    directory: PurePosixPath,
    parents: dict[PurePosixPath, int],
    seen: cabc.Mapping[PurePosixPath, tuple[int, int]],
    opened: list[int],
) -> int:
    """Open a directory from its parent's handle, keeping each only once.

    A name is not the directory: each one opened has the device and inode the
    second look saw there.

    Returns
    -------
    int
        Its handle; ``parents`` holds those opened so far.

    Raises
    ------
    _StoppedError
        If another directory is there.
    """  # ruff: ignore[extraneous-docstring-exception] - raised by _require.
    for step in (*reversed(directory.parents), directory):
        if step not in parents:
            name = PurePosixPath(step.name)
            parents[step] = anchored.open_below(parents[step.parent], name, opened)
            status = os.fstat(parents[step])
            _require(holds=(status.st_dev, status.st_ino) == seen.get(step))
    return parents[directory]


def _places(checked: CheckedGroup, opened: list[int]) -> dict[str, _Place]:
    """Open every member's parent before anything is removed.

    One handle stays open for each directory on the way, so a group with more
    directories than the process may open is kept. Cargo writes none such of an
    eligible kind.

    Returns
    -------
    dict[str, tuple[int, str]]
        Each member's parent handle and name, by its path.

    Raises
    ------
    _StoppedError
        If a member may not go, or a directory on the way is not what it was.
    """
    held = checked.held
    parents = {PurePosixPath(): held.directory}
    places = {}
    members, device = checked.listing.members, os.fstat(held.directory).st_dev
    tops = [m for m in members if m.relative_path in checked.group.roots]
    _require(holds=member_reason(device, tops, members) is None)
    # Listed directories by their records; a container is not a member.
    seen = dict(checked.passed)
    seen |= {
        PurePosixPath(m.relative_path): (m.device, m.inode)
        for m in members
        if m.file_type is FileType.DIRECTORY
    }
    below = {
        path.relative_to(held.profile): identity
        for path, identity in seen.items()
        if path.is_relative_to(held.profile)
    }
    for member in members:
        if not _may_go(checked, member):
            raise _StoppedError(PreservationReason.REVALIDATION_CHANGED)
        path = PurePosixPath(member.relative_path).relative_to(held.profile)
        places[member.relative_path] = (
            _handle(path.parent, parents, below, opened),
            path.name,
        )
    return places


def _unchanged(place: _Place, member: Member, *, ctime: bool = True) -> bool:
    """Say whether a member is still as it was listed.

    A directory is compared by type, device, and inode alone, since removing
    what it held moves its times.

    Returns
    -------
    bool
        ``False`` when it differs.
    """
    now = anchored.stat_at(*place)
    listed = (member.file_type, member.device, member.inode)
    seen = (file_type(now.st_mode), now.st_dev, now.st_ino)
    if stat.S_ISDIR(now.st_mode):
        return seen == listed
    changed_at = now.st_ctime_ns if ctime else member.ctime_ns
    return (*seen, now.st_size, now.st_mtime_ns, changed_at) == (
        *listed,
        member.size,
        member.mtime_ns,
        member.ctime_ns,
    )


def _require(*, holds: bool) -> None:
    """Stop unless a check holds.

    Raises
    ------
    _StoppedError
        ``revalidation-changed``.
    """
    if not holds:
        raise _StoppedError(PreservationReason.REVALIDATION_CHANGED)


def _take(
    remove: cabc.Callable[..., None],
    place: _Place,
    member: Member,
    completed: list[PurePosixPath],
) -> None:
    """Remove one member, naming it in the caller's list first.

    The list is never behind what was removed. An interrupt between the two can
    leave it one name ahead.

    Raises
    ------
    OSError
        If the removal fails; the name is then taken off the list again.
    """
    completed.append(PurePosixPath(member.relative_path))
    try:
        remove(place[1], dir_fd=place[0])
    except OSError:
        completed.pop()
        raise


def _remove_link_group(
    names: list[Member],
    places: dict[str, _Place],
    completed: list[PurePosixPath],
) -> None:
    """Check every name of a link group, then remove them in turn.

    The first unlink moves the others' change time, so they are checked again
    without it.

    Raises
    ------
    _StoppedError
        If a name is not what it was, or cannot be removed.
    """
    _require(holds=all(_unchanged(places[m.relative_path], m) for m in names))
    for position, member in enumerate(names):
        place = places[member.relative_path]
        if position:
            _require(holds=_unchanged(place, member, ctime=False))
        try:
            _take(os.unlink, place, member, completed)
        except OSError as error:
            raise _StoppedError(PreservationReason.REMOVAL_FAILED) from error


def _remove_files(
    checked: CheckedGroup, places: dict[str, _Place], completed: list[PurePosixPath]
) -> None:
    """Refuse shared fingerprints before any unlink, then remove outputs first."""
    groups = _link_groups(checked)
    _refuse_shared_fingerprint(checked, groups)
    for names in groups:
        if _is_fingerprint(checked, names[0]):
            _require(holds=checked.held.current())
        _remove_link_group(names, places, completed)


def _remove_directories(
    checked: CheckedGroup,
    places: dict[str, _Place],
    completed: list[PurePosixPath],
) -> None:
    """Remove the listed directories that are now empty, the deepest first.

    All of them are the group's own: a container, and a per-unit package
    directory, is not a member. One that still holds something unlisted stays.

    Raises
    ------
    _StoppedError
        If a directory is not the one listed, or cannot be removed.
    """
    directories = sorted(
        (m for m in checked.listing.members if m.file_type is FileType.DIRECTORY),
        key=lambda m: (-m.relative_path.count("/"), path_order(m.relative_path)),
    )
    for member in directories:
        place = places[member.relative_path]
        _require(holds=_unchanged(place, member))
        try:
            _take(os.rmdir, place, member, completed)
        except OSError as error:
            if error.errno not in {errno.ENOTEMPTY, errno.EEXIST}:
                raise _StoppedError(PreservationReason.REMOVAL_FAILED) from error


def remove_group(
    checked: CheckedGroup, completed: list[PurePosixPath]
) -> PreservationReason | None:
    """Remove a checked group while every check still passes.

    The held locks are compared with their names, and the places above the
    members asked about, before the group; the locks again before each link
    group of its fingerprint; and each member with its record immediately
    before it goes. The first failed check ends the work.

    Parameters
    ----------
    checked : CheckedGroup
        What ``revalidate`` found unchanged, under a guard still open.
    completed : list[pathlib.PurePosixPath]
        The caller's list, filled with the target-relative files and
        directories as they go. Empty afterwards means nothing was removed. On
        a normal return every entry was removed; when an exception passes
        through, every entry but the last was, and the last may not have been.

    Returns
    -------
    PreservationReason | None
        ``None`` when every listed file is gone, else
        ``revalidation-changed``, ``shared-fingerprint``, ``removal-failed``,
        or ``inventory-unavailable`` when something could not be read.

    Raises
    ------
    RuntimeError
        If the guard is closed.
    """
    if checked.held.closed:
        msg = "a group is removed only under the guard it was checked under"
        raise RuntimeError(msg)
    opened: list[int] = []
    try:
        _require(holds=checked.held.current())
        # A change above the members moves none of them, so it is asked here.
        _require(holds=barred_above(checked.held, checked.group).reason is None)
        places = _places(checked, opened)
        _remove_files(checked, places, completed)
        _remove_directories(checked, places, completed)
    except _StoppedError as stopped:
        return stopped.reason
    except OSError as error:
        # Gone or swapped is a change; else something could not be read.
        if error.errno in {errno.ENOENT, errno.ENOTDIR, errno.ELOOP}:
            return PreservationReason.REVALIDATION_CHANGED
        return PreservationReason.INVENTORY_UNAVAILABLE
    finally:
        lease_lock.close_all(opened)
    return None
