"""List one group again under its profile's guard, and compare (design §11.4).

Everything is read through the held profile directory, by name and without
following a link. No file is opened, so no access time moves. Nothing here
removes anything; the command does not call it yet.

The listing is compared with what planning kept: the top-level members, the
digest of every member's identity, and the last use, which the digest does not
hold. An equal digest speaks for the members only. What planning asked of the
directories above them is asked again here; the plan lists where each of its
other reasons is asked, the mount's access time class being the caller's.
"""

import dataclasses
import os
import stat
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup import anchored, atime_mounts, lease_lock, mount_table
from rust_cleanup.artefact_collect import CONTAINERS, HASHED, file_type
from rust_cleanup.artefact_contracts import Member, is_artefact_eligible, path_order
from rust_cleanup.artefact_kinds import unit_reason
from rust_cleanup.artefact_manifest import (
    Listing,
    barred,
    group_shape,
    manifest_of,
)
from rust_cleanup.artefact_members import ROOT_MARKER, member_reason
from rust_cleanup.artefact_vocabulary import FileType, GroupLayout, PreservationReason

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.artefact_inventory import Invocation
    from rust_cleanup.profile_guard import HeldProfile


@dataclasses.dataclass(frozen=True, slots=True)
class CheckedGroup:
    """A group found unchanged under a held guard.

    Only this is accepted for removal, and only while its guard is open.

    Attributes
    ----------
    group : ArtefactGroup
        What planning kept.
    held : HeldProfile
        The guard it was checked under.
    listing : Listing
        Every member as it is now.
    links : tuple[tuple[str, ...], ...]
        Members that share a file, in path order.
    """

    group: ArtefactGroup
    held: HeldProfile
    listing: Listing
    links: tuple[tuple[str, ...], ...]


def _record(path: str, status: os.stat_result) -> Member:
    """Make the record planning would make of one entry.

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
    )


def _names_below(held: HeldProfile, directory: str) -> frozenset[str]:
    """List a directory below the profile, leaving nothing open.

    Returns
    -------
    frozenset[str]
        Its names; those of the profile itself for ``""``.
    """
    if not directory:
        return anchored.names_at(held.directory)
    opened: list[int] = []
    try:
        below = anchored.open_below(held.directory, PurePosixPath(directory), opened)
        return anchored.names_at(below)
    finally:
        lease_lock.close_all(opened)


def _status_below(held: HeldProfile, path: str) -> os.stat_result:
    """Interrogate an entry below the profile, following no link on the way.

    Returns
    -------
    os.stat_result
        What the entry is now.
    """
    parent, _, name = path.rpartition("/")
    if not parent:
        return anchored.stat_at(held.directory, name)
    opened: list[int] = []
    try:
        below = anchored.open_below(held.directory, PurePosixPath(parent), opened)
        return anchored.stat_at(below, name)
    finally:
        lease_lock.close_all(opened)


def _root_names(held: HeldProfile, group: ArtefactGroup) -> tuple[str, ...]:
    """Find the top-level members a group has now, relative to the profile.

    A legacy group's are whatever carries its hash in the profile and its
    containers, each of which ``barred_above`` has passed. A per-unit group's
    is its unit directory.

    Returns
    -------
    tuple[str, ...]
        The paths, in no order.
    """
    if group.layout is GroupLayout.PER_UNIT:
        prefix = f"{group.profile.as_posix()}/"
        return tuple(root.removeprefix(prefix) for root in group.roots)
    found = []
    for container in ("", *CONTAINERS):
        try:
            names = _names_below(held, container)
        except FileNotFoundError, NotADirectoryError:
            continue
        found.extend(
            f"{container}/{name}" if container else name
            for name in names
            if (match := HASHED.fullmatch(name)) and match[1] == group.hash
        )
    return tuple(found)


def _members_below(held: HeldProfile, root: str) -> list[Member]:
    """Record an entry and everything beneath it.

    A link is recorded and not followed; a directory on another device is
    recorded and not entered.

    Returns
    -------
    list[Member]
        Records with paths relative to the target.
    """
    prefix = held.profile.as_posix()
    device = os.fstat(held.directory).st_dev
    found, pending = [], [root]
    while pending:
        path = pending.pop()
        status = _status_below(held, path)
        found.append(_record(f"{prefix}/{path}", status))
        if stat.S_ISDIR(status.st_mode) and status.st_dev == device:
            pending.extend(f"{path}/{name}" for name in _names_below(held, path))
    return found


def relist(held: HeldProfile, group: ArtefactGroup) -> Listing:
    """List a group again from the held profile.

    Parameters
    ----------
    held : HeldProfile
        The guard on the group's profile.
    group : ArtefactGroup
        What planning kept.

    Returns
    -------
    Listing
        The group as it is now.

    Raises
    ------
    OSError
        If an entry cannot be read, or has gone since it was listed.
    """  # ruff: ignore[extraneous-docstring-exception] - the handle reads raise it.
    profile = group.profile.as_posix()
    names = _root_names(held, group)
    roots = tuple(sorted((f"{profile}/{name}" for name in names), key=path_order))
    members = tuple(member for name in names for member in _members_below(held, name))
    paths = (member.relative_path for member in members)
    shape = group_shape(profile, group.layout, roots, paths)
    return Listing(
        profile,
        group.hash,
        group.layout,
        roots,
        members,
        shape.fingerprints,
        shape.own,
    )


def _mount_reason(held: HeldProfile) -> PreservationReason | None:
    """Say why the mounts at or below the profile keep its groups.

    A bind mount of the same file system shows no other device, so the mount
    table is asked too.

    Returns
    -------
    PreservationReason | None
        ``member-other-device`` for a mount, ``inventory-unavailable`` when the
        table cannot be read, else ``None``.
    """
    try:
        table = atime_mounts.MOUNTINFO.read_bytes()
        where = os.fsencode(os.readlink(f"/proc/self/fd/{held.directory}"))  # ruff: ignore[os-readlink] - the bytes of the kernel's own path.
    except OSError:
        return PreservationReason.INVENTORY_UNAVAILABLE
    points = mount_table.parse_mount_points(table)
    if points is None:
        return PreservationReason.INVENTORY_UNAVAILABLE
    if mount_table.has_mount_at_or_below(points, where):
        return PreservationReason.MEMBER_OTHER_DEVICE
    return None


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


def barred_above(held: HeldProfile, group: ArtefactGroup) -> PreservationReason | None:
    """Ask planning's question of every place a group's members can lie.

    Each directory from below the target down to the roots, and each container
    of a legacy profile, may have become a link, a mount, or a target of its
    own, which no member's identity shows.

    Parameters
    ----------
    held : HeldProfile
        The guard on the group's profile.
    group : ArtefactGroup
        What planning kept.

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
        device = os.fstat(top).st_dev
        for path in sorted(above, key=lambda path: path.parts):
            parent = top
            if path.parent.parts:
                parent = anchored.open_below(top, path.parent, opened)
            status = _status_of(parent, path.name)
            if status is None:
                continue
            entry = _record(path.as_posix(), status)
            if reason := barred(entry, device, marked=False):
                return reason
            if not stat.S_ISDIR(status.st_mode):
                continue
            inside = anchored.open_below(top, path, opened)
            marked = _status_of(inside, ROOT_MARKER) is not None
            if reason := barred(entry, device, marked=marked):
                return reason
        return None
    finally:
        lease_lock.close_all(opened)


def _linked_reason(held: HeldProfile, listing: Listing) -> PreservationReason | None:
    """Keep a group whose fingerprint file has a second name, wherever it is.

    Returns
    -------
    PreservationReason | None
        ``shared-fingerprint``, as the digest holds no link count.
    """
    inside = tuple(f"{directory}/" for directory in listing.fingerprints)
    prefix = f"{held.profile.as_posix()}/"
    try:
        linked = any(
            _status_below(held, member.relative_path.removeprefix(prefix)).st_nlink > 1
            for member in listing.members
            if member.file_type is FileType.FILE
            and member.relative_path.startswith(inside)
        )
    except OSError:
        return PreservationReason.INVENTORY_UNAVAILABLE
    return PreservationReason.SHARED_FINGERPRINT if linked else None


def _listed(held: HeldProfile, group: ArtefactGroup) -> Listing | PreservationReason:
    """List a group again, if the profile is still fit to be read.

    Returns
    -------
    Listing | PreservationReason
        The group as it is now, or why it could not be listed.
    """
    if not held.current():
        return PreservationReason.REVALIDATION_CHANGED
    if reason := _mount_reason(held):
        return reason
    try:
        return barred_above(held, group) or relist(held, group)
    except FileNotFoundError:
        return PreservationReason.REVALIDATION_CHANGED
    except OSError:
        return PreservationReason.INVENTORY_UNAVAILABLE


def revalidate(
    held: HeldProfile, group: ArtefactGroup, invocation: Invocation
) -> CheckedGroup | PreservationReason:
    """Say whether a planned group may still be removed, under its guard.

    Process inspection is the caller's to repeat; ``FileLockProbe`` must not be
    called here, for it would report our own lock as a build's.

    Parameters
    ----------
    held : HeldProfile
        The guard on the group's profile.
    group : ArtefactGroup
        What planning kept.
    invocation : Invocation
        The time and age limit the group was selected by.

    Returns
    -------
    CheckedGroup | PreservationReason
        The group with its fresh listing, or why to keep it.

    Raises
    ------
    RuntimeError
        If the guard is closed.
    ValueError
        If the guard is on another profile than the group's.
    """
    if held.closed:
        msg = "a group is revalidated only under an open guard"
        raise RuntimeError(msg)
    if (held.target, held.profile) != (group.target, group.profile):
        msg = f"the guard is on {held.target / held.profile}, not the group's"
        raise ValueError(msg)
    listing = _listed(held, group)
    if isinstance(listing, PreservationReason):
        return listing
    if listing.roots != group.roots:
        return PreservationReason.REVALIDATION_CHANGED
    manifest = manifest_of(listing)
    seen = (manifest.digest, manifest.use.last_used)
    if seen != (group.digest, group.last_used) or not is_artefact_eligible(
        manifest.use, invocation.now, invocation.policy
    ):
        return PreservationReason.REVALIDATION_CHANGED
    device = os.fstat(held.directory).st_dev
    tops = [m for m in listing.members if m.relative_path in listing.roots]
    reason = (
        member_reason(device, tops, listing.members)
        or unit_reason(listing, manifest.links)
        or _linked_reason(held, listing)
    )
    return reason or CheckedGroup(group, held, listing, manifest.links)
