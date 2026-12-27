"""List one group again under its profile's guard, and compare (design §11.4).

Everything is read through the held profile directory, by name and without
following a link. No file is opened, so no access time of a file moves; no
directory's is evidence for a unit that is planned. Nothing here
removes anything; the command does not call it yet.

It is compared with what planning kept: the roots, the digest of every member,
and the last use. An equal digest speaks for the members only, so planning's
questions about the directories above them are asked again; the plan lists where
each other reason is asked, the mount's access time class being the caller's.
"""

import dataclasses
import os
import stat
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup import anchored, atime_mounts, lease_lock, mount_table
from rust_cleanup.artefact_collect import CONTAINERS, HASHED
from rust_cleanup.artefact_contracts import Member, is_artefact_eligible, path_order
from rust_cleanup.artefact_kinds import unit_reason
from rust_cleanup.artefact_manifest import Listing, group_shape, manifest_of
from rust_cleanup.artefact_members import member_reason
from rust_cleanup.artefact_vocabulary import GroupLayout, PreservationReason
from rust_cleanup.group_surroundings import barred_above, record_of

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.artefact_inventory import Invocation
    from rust_cleanup.profile_guard import HeldProfile


@dataclasses.dataclass(frozen=True, slots=True)
class CheckedGroup:
    """A snapshot of a group found unchanged under a held guard, not a permission.

    It does not see a mark or a mount that appears after the listing, and
    processes are the caller's to ask again. A remover takes it only while its
    guard is open, and confirms the guard and the marks itself.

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
    passed : collections.abc.Mapping[pathlib.PurePosixPath, tuple[int, int]]
        The device and inode of each directory above the members, by its path
        below the target.
    """

    group: ArtefactGroup
    held: HeldProfile
    listing: Listing
    links: tuple[tuple[str, ...], ...]
    passed: cabc.Mapping[PurePosixPath, tuple[int, int]]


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


def _root_names(
    held: HeldProfile,
    group: ArtefactGroup,
    directories: cabc.Container[PurePosixPath],
) -> tuple[str, ...]:
    """Find the top-level members a group has now, relative to the profile.

    A legacy group's are whatever carries its hash in the profile and its
    containers, each of which ``barred_above`` has passed. A per-unit group's
    is its unit directory.

    Returns
    -------
    tuple[str, ...]
        The paths, in no order.

    Raises
    ------
    FileNotFoundError
        If a container that was among ``directories`` is one no longer.
    """
    if group.layout is GroupLayout.PER_UNIT:
        prefix = f"{group.profile.as_posix()}/"
        return tuple(root.removeprefix(prefix) for root in group.roots)
    found = []
    for container in ("", *CONTAINERS):
        try:
            names = _names_below(held, container)
        except FileNotFoundError, NotADirectoryError:
            if group.profile / container in directories:
                raise FileNotFoundError(container) from None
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
        found.append(record_of(f"{prefix}/{path}", status))
        if stat.S_ISDIR(status.st_mode) and status.st_dev == device:
            pending.extend(f"{path}/{name}" for name in _names_below(held, path))
    return found


def relist(
    held: HeldProfile,
    group: ArtefactGroup,
    directories: cabc.Container[PurePosixPath],
) -> Listing:
    """List a group again from the held profile.

    Parameters
    ----------
    held : HeldProfile
        The guard on the group's profile.
    group : ArtefactGroup
        What planning kept.
    directories : collections.abc.Container[pathlib.PurePosixPath]
        The directories seen above the members; a container among them must
        still be one.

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
    names = _root_names(held, group, directories)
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


def _listed(
    held: HeldProfile, group: ArtefactGroup
) -> tuple[Listing, cabc.Mapping[PurePosixPath, tuple[int, int]]] | PreservationReason:
    """List a group again, if the profile is still fit to be read.

    Returns
    -------
    tuple[Listing, dict[pathlib.PurePosixPath, tuple[int, int]]] | PreservationReason
        The group as it is now with the directories passed above it, or why it
        could not be listed.
    """
    try:
        if not held.current():
            return PreservationReason.REVALIDATION_CHANGED
        if reason := _mount_reason(held):
            return reason
        above = barred_above(held, group)
        return above.reason or (
            relist(held, group, above.directories),
            above.directories,
        )
    except FileNotFoundError:
        return PreservationReason.REVALIDATION_CHANGED
    except OSError:
        return PreservationReason.INVENTORY_UNAVAILABLE


def revalidate(
    held: HeldProfile, group: ArtefactGroup, invocation: Invocation
) -> CheckedGroup | PreservationReason:
    """Compare a planned group with what is there now, under its guard.

    The answer is a snapshot: a mark or mount appearing later is not seen, and
    processes are the caller's to inspect again, though never with
    ``FileLockProbe``, which would report our own lock as a build's.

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
    found = _listed(held, group)
    if isinstance(found, PreservationReason):
        return found
    listing, passed = found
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
    reason = member_reason(device, tops, listing.members) or unit_reason(listing)
    return reason or CheckedGroup(group, held, listing, manifest.links, passed)
