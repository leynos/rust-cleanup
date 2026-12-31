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

from rust_cleanup.artefact_contracts import PreservedEntry, UseEvidence, path_order
from rust_cleanup.artefact_vocabulary import FileType

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import Member
    from rust_cleanup.artefact_vocabulary import GroupLayout, PreservationReason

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
        Those and everything below them.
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
