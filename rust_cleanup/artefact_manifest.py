"""Reduce one group's listing to what revalidation compares (design §11.4).

A group's manifest is every member and descendant with its identity. Planning
holds the results for every target at once, so it keeps only a digest of them,
with counts, a logical size, and the link groups. Removal lists the group again,
and requires an equal digest and a last use that has not moved.

The digest is over a version tag, the number of entries, and then each entry in
path order: a type byte, the path's bytes, a NUL, and five fixed-width
integers. The times take 16 bytes each, as nanoseconds since the epoch exceed 64
bits for times a file system can hold. The count comes first and no path holds a
NUL, so no two listings encode alike. It is never stored, so the tag promises no
compatibility.
"""

import dataclasses
import hashlib
import os
import struct
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup.artefact_contracts import (
    PreservedEntry,
    UseEvidence,
    is_artefact_eligible,
    path_order,
)
from rust_cleanup.artefact_kinds import unit_reason
from rust_cleanup.artefact_members import member_reason
from rust_cleanup.artefact_vocabulary import (
    FileType,
    GroupLayout,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import (
        ArtefactGroup,
        Member,
    )
    from rust_cleanup.artefact_inventory import Invocation

_TAG = b"rust-cleanup-manifest-v1\x00"
_COUNT = struct.Struct(">Q")
# Device, inode, and size, each unsigned 64-bit in a ``stat``.
_IDENTITY = struct.Struct(">QQQ")
# Seconds are a signed 64-bit number, so nanoseconds need more than that.
_TIME_BYTES = 16
_TYPE_BYTES = {
    FileType.FILE: b"f",
    FileType.DIRECTORY: b"d",
    FileType.LINK: b"l",
    FileType.OTHER: b"o",
}
_NANOSECONDS = 1e9


class GroupRoots(typ.NamedTuple):
    """One group's top-level records, before its members are judged."""

    profile: Member
    unit_hash: str
    layout: GroupLayout
    roots: list[Member]
    fingerprints: list[Member]
    own: list[Member]

    def listing(self, members: list[Member]) -> Listing:
        """Freeze the checked group, sorting only its top-level paths.

        Returns
        -------
        Listing
            Paths and records for manifest comparison.
        """
        paths = sorted((root.relative_path for root in self.roots), key=path_order)
        return Listing(
            self.profile.relative_path,
            self.unit_hash,
            self.layout,
            tuple(paths),
            tuple(members),
            tuple(m.relative_path for m in self.fingerprints),
            tuple(m.relative_path for m in self.own),
        )


class Layout(typ.NamedTuple):
    """One target's groups, and what was recognized as none."""

    listings: tuple[Listing, ...]
    preserved: tuple[PreservedEntry, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Listing:
    """One group as a planning walk, or a later listing, saw it.

    Attributes
    ----------
    profile : str
        The profile, relative to the target.
    hash : str
        The group's hash.
    layout : GroupLayout
        The Cargo layout.
    roots : tuple[str, ...]
        The top-level members, relative to the target, in path order.
    members : tuple[Member, ...]
        Roots and descendants, except beneath unsupported direct fingerprint
        child directories during revalidation. Such a recorded child vetoes
        the group; the unvisited descendants remain unknown.
    fingerprints : tuple[str, ...]
        The fingerprint directories, whose immediate children date the group.
    own : tuple[str, ...]
        The directories of this group alone, whose ``mtime`` dates it too.
    """

    profile: str
    hash: str
    layout: GroupLayout
    roots: tuple[str, ...]
    members: tuple[Member, ...]
    fingerprints: tuple[str, ...]
    own: tuple[str, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Manifest:
    """What is kept of a listing.

    Attributes
    ----------
    digest : bytes
        SHA-256 of every member's path, type, and identity.
    entries : int
        The number of members.
    logical_bytes : int
        The sizes of the regular files, each inode once: an estimate, not what
        removal would free.
    links : tuple[tuple[str, ...], ...]
        Paths that share a device and inode, in path order.
    use : UseEvidence
        The times that date the group.
    """

    digest: bytes
    entries: int
    logical_bytes: int
    links: tuple[tuple[str, ...], ...]
    use: UseEvidence


class Shape(typ.NamedTuple):
    """Which directories of a group date it, as a listing names them."""

    fingerprints: tuple[str, ...]
    own: tuple[str, ...]


def _direct_children(paths: cabc.Iterable[str], parent: str) -> tuple[str, ...]:
    """Select immediate children without changing manifest order.

    Returns
    -------
    tuple[str, ...]
        For example, a grandchild inside an output directory is excluded.
    """
    return tuple(path for path in paths if path.rpartition("/")[0] == parent)


def group_shape(
    profile: str,
    layout: GroupLayout,
    roots: tuple[str, ...],
    paths: cabc.Iterable[str],
) -> Shape:
    """Name a group's fingerprint directories and the directories it owns.

    The listing made again before a removal asks this. Planning records the same
    as it groups, and a test holds that the two date a group alike.

    Parameters
    ----------
    profile : str
        The profile, relative to the target.
    layout : GroupLayout
        The Cargo layout.
    roots : tuple[str, ...]
        The group's top-level members.
    paths : collections.abc.Iterable[str]
        Every member of the group.

    Returns
    -------
    Shape
        For the legacy layout, the roots under ``.fingerprint``, twice. For the
        per-unit layout, the unit's ``fingerprint``, and the unit with its
        immediate entries.

    Examples
    --------
    >>> unit = "debug/build/p/0123456789abcdef"
    >>> group_shape("debug", GroupLayout.PER_UNIT, (unit,), []).own
    ('debug/build/p/0123456789abcdef',)
    """
    if layout is GroupLayout.LEGACY:
        kept = f"{profile}/.fingerprint"
        found = _direct_children(roots, kept)
        return Shape(found, found)
    (unit,) = roots
    inside = _direct_children(paths, unit)
    return Shape((f"{unit}/fingerprint",), (unit, *inside))


def _ordered(members: cabc.Iterable[Member]) -> list[Member]:
    """Put members in path order, refusing a path named twice.

    Returns
    -------
    list[Member]
        The members, ordered component by component.

    Raises
    ------
    ValueError
        If two members have one path.
    """
    found = sorted(members, key=lambda member: path_order(member.relative_path))
    if len({member.relative_path for member in found}) != len(found):
        msg = "a manifest lists each member once"
        raise ValueError(msg)
    return found


def _digest(members: list[Member]) -> bytes:
    """Hash the members' paths, types, and identities.

    Returns
    -------
    bytes
        The SHA-256 digest.
    """
    state = hashlib.sha256(_TAG + _COUNT.pack(len(members)))
    for member in members:
        identity = _IDENTITY.pack(member.device, member.inode, member.size)
        identity += b"".join(
            time.to_bytes(_TIME_BYTES, "big", signed=True)
            for time in (member.mtime_ns, member.ctime_ns)
        )
        name = os.fsencode(member.relative_path)
        state.update(_TYPE_BYTES[member.file_type] + name + b"\x00" + identity)
    return state.digest()


def _use(listing: Listing) -> UseEvidence:
    """Gather the times that date a group, by ADR 001's amendment A2.

    Returns
    -------
    UseEvidence
        Each fingerprint child's times, and the own directories' ``mtime``.
    """
    fingerprints, own = set(listing.fingerprints), set(listing.own)
    return UseEvidence(
        tuple(
            (member.atime_ns / _NANOSECONDS, member.mtime_ns / _NANOSECONDS)
            for member in listing.members
            if member.relative_path.rpartition("/")[0] in fingerprints
        ),
        tuple(
            member.mtime_ns / _NANOSECONDS
            for member in listing.members
            if member.relative_path in own
        ),
    )


def manifest_of(listing: Listing) -> Manifest:
    """Reduce a listing to its digest, counts, link groups, and use evidence.

    The digest holds no access time, so whoever compares it must compare the
    last use too: both come from here.

    Parameters
    ----------
    listing : Listing
        One group's members.

    Returns
    -------
    Manifest
        What planning keeps and revalidation compares.

    Examples
    --------
    >>> from rust_cleanup.artefact_vocabulary import GroupLayout, PreservationReason
    >>> empty = Listing("debug", "0" * 16, GroupLayout.LEGACY, (), (), (), ())
    >>> manifest_of(empty).entries
    0
    """
    members = _ordered(listing.members)
    inodes: dict[tuple[int, int], list[Member]] = {}
    for member in members:
        if member.file_type is not FileType.DIRECTORY:
            inodes.setdefault((member.device, member.inode), []).append(member)
    return Manifest(
        digest=_digest(members),
        entries=len(members),
        logical_bytes=sum(
            named[0].size
            for named in inodes.values()
            if named[0].file_type is FileType.FILE
        ),
        links=tuple(
            tuple(member.relative_path for member in named)
            for named in inodes.values()
            if len(named) > 1
        ),
        use=_use(listing),
    )


def barred(member: Member, device: int, *, marked: bool) -> PreservationReason | None:
    """Say why an entry may hold no group, whatever its type.

    Planning asks this, and so does the check made again before a removal.

    Parameters
    ----------
    member : Member
        The entry.
    device : int
        The target's device.
    marked : bool
        Whether the entry holds a target root's marker of its own.

    Returns
    -------
    PreservationReason | None
        A link, another device, or a target root of its own.
    """
    if member.file_type is FileType.LINK:
        return PreservationReason.MEMBER_LINK
    if member.device != device:
        return PreservationReason.MEMBER_OTHER_DEVICE
    return PreservationReason.NESTED_TARGET_ROOT if marked else None


def revalidation_verdict(
    group: ArtefactGroup, listing: Listing, device: int, invocation: Invocation
) -> Manifest | PreservationReason:
    """Say whether a fresh listing still is what planning kept.

    Parameters
    ----------
    group : ArtefactGroup
        What planning kept.
    listing : Listing
        The group as it is now.
    device : int
        The device of its profile.
    invocation : Invocation
        The time and age limit the group was selected by.

    Returns
    -------
    Manifest | PreservationReason
        Why to keep the group, or the listing's manifest if nothing does.
    """
    if listing.roots != group.roots:
        return PreservationReason.REVALIDATION_CHANGED
    manifest = manifest_of(listing)
    seen = (manifest.digest, manifest.use.last_used)
    if seen != (group.digest, group.last_used) or not is_artefact_eligible(
        manifest.use, invocation.now, invocation.policy
    ):
        return PreservationReason.REVALIDATION_CHANGED
    tops = [m for m in listing.members if m.relative_path in listing.roots]
    reason = member_reason(device, tops, listing.members) or unit_reason(listing)
    return reason or manifest


def layout_of(listings: list[Listing], kept: dict[str, PreservationReason]) -> Layout:
    """Freeze the listings and order preserved entries by path.

    Returns
    -------
    Layout
        For example, empty inputs yield two empty tuples.
    """
    preserved = sorted(kept.items(), key=lambda item: path_order(item[0]))
    return Layout(
        tuple(listings),
        tuple(PreservedEntry(PurePosixPath(path), why) for path, why in preserved),
    )
