"""List one group again under its profile's guard, and compare (design §11.4).

The mount check reads the kernel's mount table and the held directory's own
path from ``/proc/self``; the rest is read through handles, by name and without
following a link. No artefact file is opened, so no access time of a file moves; no
directory's is evidence for a unit that is planned. A directory appearing as a
fingerprint child afterwards is recorded without descent, preserving its atime
and vetoing the group. Its descendants remain unknown. Nothing here removes
anything; the command does not call it yet.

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
from rust_cleanup.artefact_contracts import Member, path_order
from rust_cleanup.artefact_manifest import (
    Listing,
    group_shape,
    revalidation_verdict,
)
from rust_cleanup.artefact_vocabulary import (
    CONTAINERS,
    GroupLayout,
    PreservationReason,
    hash_of,
)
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
    guard is open, and confirms the guard and marks above the roots itself.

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
    is its unit directory. A missing observed container raises
    ``FileNotFoundError``.

    Returns
    -------
    tuple[str, ...]
        The paths, in no order.
    """
    if group.layout is GroupLayout.PER_UNIT:
        prefix = f"{group.profile.as_posix()}/"
        return tuple(root.removeprefix(prefix) for root in group.roots)
    return _legacy_roots(held, group, directories)


def _legacy_roots(
    held: HeldProfile,
    group: ArtefactGroup,
    directories: cabc.Container[PurePosixPath],
) -> tuple[str, ...]:
    """Look for a legacy hash in the profile and each shared container.

    Returns
    -------
    tuple[str, ...]
        Matching roots relative to this profile.

    Raises
    ------
    FileNotFoundError
        If a previously observed container vanished.
    """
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
            if hash_of(name) == group.hash
        )
    return tuple(found)


def _members_below(
    held: HeldProfile, root: str, fingerprints: cabc.Container[str]
) -> list[Member]:
    """Record an entry and everything beneath it.

    Links, foreign-device directories and unsupported direct fingerprint
    child directories are recorded without descent. The latter veto the group;
    their descendants remain unknown and their judged atimes stay unchanged.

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
        relative = f"{prefix}/{path}"
        found.append(record_of(relative, status))
        if not stat.S_ISDIR(status.st_mode) or status.st_dev != device:
            continue
        if relative.rpartition("/")[0] in fingerprints:
            continue
        pending.extend(f"{path}/{name}" for name in _names_below(held, path))
    return found


def _listed_members(
    held: HeldProfile, names: tuple[str, ...], fingerprints: cabc.Container[str]
) -> tuple[Member, ...]:
    """Read each root through the held directory in observation order.

    Returns
    -------
    tuple[Member, ...]
        The roots and descendants, including any link without following it.
    """
    return tuple(
        member for name in names for member in _members_below(held, name, fingerprints)
    )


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
    preliminary = group_shape(profile, group.layout, roots, ())
    members = _listed_members(held, names, preliminary.fingerprints)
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
) -> (
    tuple[Listing, cabc.Mapping[PurePosixPath, tuple[int, int]], int]
    | PreservationReason
):
    """List a group again, if the profile is still fit to be read.

    Returns
    -------
    tuple[Listing, dict[PurePosixPath, tuple[int, int]], int] | PreservationReason
        The group as it is now, the directories passed above it, and the
        profile's device, or why it could not be listed.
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
            os.fstat(held.directory).st_dev,
        )
    except FileNotFoundError:
        return PreservationReason.REVALIDATION_CHANGED
    except OSError:
        return PreservationReason.INVENTORY_UNAVAILABLE


def _require_guard(held: HeldProfile, group: ArtefactGroup) -> None:
    """Reject a closed guard or one for another profile before any reads.

    Raises
    ------
    RuntimeError
        If the guard is closed.
    ValueError
        If the guard belongs to another group location.
    """
    if held.closed:
        msg = "a group is revalidated only under an open guard"
        raise RuntimeError(msg)
    if (held.target, held.profile) != (group.target, group.profile):
        msg = f"the guard is on {held.target / held.profile}, not the group's"
        raise ValueError(msg)


def revalidate(
    held: HeldProfile, group: ArtefactGroup, invocation: Invocation
) -> CheckedGroup | PreservationReason:
    """Compare a planned group with what is there now, under its guard.

    The answer is a snapshot: a mark or mount appearing later is not seen, and
    processes are the caller's to inspect again, though never with
    ``FileLockProbe``, which would report our own lock as a build's.

    A closed guard raises ``RuntimeError``, and a mismatched location raises
    ``ValueError`` before any read.

    No ``OSError`` leaves: an entry that has gone is ``revalidation-changed``,
    and any other failure to read is ``inventory-unavailable``.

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
    """
    _require_guard(held, group)
    found = _listed(held, group)
    if isinstance(found, PreservationReason):
        return found
    listing, passed, device = found
    verdict = revalidation_verdict(group, listing, device, invocation)
    if isinstance(verdict, PreservationReason):
        return verdict
    return CheckedGroup(group, held, listing, verdict.links, passed)
