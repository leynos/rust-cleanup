"""Find profiles and fingerprint groups in one target's entries (design §11.2).

A pure function of the records a walk collected: nothing here reads a
filesystem. What does not fit a recognized position is preserved, with its
reason, and never grouped by guesswork.
"""

import re
import typing as typ
from pathlib import PurePosixPath

from rust_cleanup.artefact_contracts import PreservedEntry, path_order
from rust_cleanup.artefact_manifest import Layout, Listing
from rust_cleanup.artefact_members import (
    ROOT_MARKER,
    marks_a_target,
    member_reason,
    name_of,
)
from rust_cleanup.artefact_vocabulary import (
    CONTAINERS,
    HASHED,
    FileType,
    GroupLayout,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import Member

_UNIT = re.compile(r"[0-9a-fA-F]{16}")
_UNIT_ENTRIES = frozenset({"fingerprint", "out", "run"})


class _Found(typ.NamedTuple):
    """One group's top-level records, before its members are judged."""

    profile: Member
    unit_hash: str
    layout: GroupLayout
    roots: list[Member]
    fingerprints: list[Member]
    own: list[Member]


class _Target:
    """The collected entries of one target, by directory."""

    def __init__(self, device: int, members: cabc.Iterable[Member]) -> None:
        """Index the members by the directory that holds them."""
        self.device = device
        self.listings: list[Listing] = []
        self.preserved: dict[str, PreservationReason] = {}
        self.children: dict[str, dict[str, Member]] = {}
        for member in members:
            parent, _, name = member.relative_path.rpartition("/")
            self.children.setdefault(parent, {})[name] = member

    def entries(self, directory: str) -> list[tuple[str, Member]]:
        """List a directory's entries in name order.

        Returns
        -------
        list[tuple[str, Member]]
            Each name with its record.
        """
        return sorted(self.children.get(directory, {}).items())

    def child(self, directory: str, name: str) -> Member | None:
        """Find one entry of a directory.

        Returns
        -------
        Member | None
            Its record, if it was collected.
        """
        return self.children.get(directory, {}).get(name)

    def below(self, member: Member) -> list[Member]:
        """List an entry and everything beneath it.

        Returns
        -------
        list[Member]
            The records.
        """
        found, pending = [], [member]
        while pending:
            current = pending.pop()
            found.append(current)
            pending.extend(self.children.get(current.relative_path, {}).values())
        return found

    def keep(self, member: Member, reason: PreservationReason) -> None:
        """Preserve an entry, with the first reason found for it."""
        self.preserved.setdefault(member.relative_path, reason)

    def is_here(self, member: Member | None) -> typ.TypeGuard[Member]:
        """Say whether a record is a real directory on the target's device.

        Returns
        -------
        bool
            ``False`` too when there is no record.
        """
        return (
            member is not None
            and member.file_type is FileType.DIRECTORY
            and member.device == self.device
        )

    def barred(self, member: Member) -> PreservationReason | None:
        """Say why an entry may hold no group, whatever its type.

        Returns
        -------
        PreservationReason | None
            A link, another device, or a target root of its own.
        """
        if member.file_type is FileType.LINK:
            return PreservationReason.MEMBER_LINK
        if member.device != self.device:
            return PreservationReason.MEMBER_OTHER_DEVICE
        if self.child(member.relative_path, ROOT_MARKER) is not None:
            return PreservationReason.NESTED_TARGET_ROOT
        return None

    def has_fingerprint(self, directory: Member | None) -> bool:
        """Say whether a fingerprint directory holds at least one regular file.

        Returns
        -------
        bool
            ``False`` too for anything but a real directory on this device.
        """
        return self.is_here(directory) and any(
            child.file_type is FileType.FILE
            for child in self.children.get(directory.relative_path, {}).values()
        )

    def holds_units(self, package: Member) -> bool:
        """Say whether a ``build`` entry holds per-unit directories.

        Returns
        -------
        bool
            Whether a hash-named directory in it has a ``fingerprint`` entry.
        """
        return any(
            _UNIT.fullmatch(name)
            and self.child(unit.relative_path, "fingerprint") is not None
            for name, unit in self.entries(package.relative_path)
        )

    def is_profile(self, directory: Member) -> bool:
        """Say whether a directory is a profile of either layout.

        Returns
        -------
        bool
            Whether it holds a real ``.fingerprint``, or a real ``build`` with
            at least one per-unit group.
        """
        path = directory.relative_path
        if self.is_here(self.child(path, ".fingerprint")):
            return True
        build = self.child(path, "build")
        return self.is_here(build) and any(
            self.has_fingerprint(self.child(unit.relative_path, "fingerprint"))
            for _, package in self.entries(build.relative_path)
            for name, unit in self.entries(package.relative_path)
            if _UNIT.fullmatch(name)
        )

    def keep_bad_containers(self, profile: Member) -> None:
        """Preserve containers that are links, elsewhere, or marked.

        Unlike a directory above a profile, where Cargo writes its cache marker,
        a container is barred by any mark that would keep a member.
        """
        for name in CONTAINERS:
            container = self.child(profile.relative_path, name)
            if container is None:
                continue
            reason = self.barred(container)
            inside = self.children.get(container.relative_path, {}).values()
            if reason is None and any(map(marks_a_target, inside)):
                reason = PreservationReason.NESTED_TARGET_ROOT
            if reason:
                self.keep(container, reason)

    def add(self, group: _Found) -> None:
        """Record one group, or preserve its top-level members."""
        profile, unit_hash, layout, roots, fingerprints, own = group
        members = [found for root in roots for found in self.below(root)]
        kept = (self.preserved.get(root.relative_path) for root in roots)
        reason = next(filter(None, kept), None)
        reason = reason or member_reason(self.device, roots, members)
        if reason is None and not all(map(self.has_fingerprint, fingerprints)):
            reason = PreservationReason.FINGERPRINT_UNKNOWN
        if reason is not None:
            for root in roots:
                self.keep(root, reason)
            return
        paths = sorted((root.relative_path for root in roots), key=path_order)
        self.listings.append(
            Listing(
                profile.relative_path,
                unit_hash,
                layout,
                tuple(paths),
                tuple(members),
                tuple(found.relative_path for found in fingerprints),
                tuple(found.relative_path for found in own),
            )
        )

    def per_unit(self, profile: Member, package: Member) -> None:
        """Group each unit directory of a per-unit package."""
        inside = self.children.get(package.relative_path, {}).values()
        if any(map(marks_a_target, inside)):
            self.keep(package, PreservationReason.NESTED_TARGET_ROOT)
            return
        for name, unit in self.entries(package.relative_path):
            if reason := self.barred(unit):
                self.keep(unit, reason)
            elif not _UNIT.fullmatch(name) or unit.file_type is not FileType.DIRECTORY:
                self.keep(unit, PreservationReason.UNRECOGNIZED_NAME)
            else:
                self.unit(profile, unit)

    def unit(self, profile: Member, unit: Member) -> None:
        """Group one per-unit directory, which holds nothing unknown."""
        inside = dict(self.entries(unit.relative_path))
        if not inside.keys() <= _UNIT_ENTRIES:
            self.keep(unit, PreservationReason.UNRECOGNIZED_UNIT_ENTRY)
            return
        fingerprint = inside.get("fingerprint")
        if fingerprint is None:
            self.keep(unit, PreservationReason.FINGERPRINT_UNKNOWN)
            return
        own = [unit, *inside.values()]
        self.add(
            _Found(
                profile,
                name_of(unit),
                GroupLayout.PER_UNIT,
                [unit],
                [fingerprint],
                own,
            )
        )

    def build_entry(
        self, profile: Member, entry: Member, hashed: dict[str, list[Member]]
    ) -> None:
        """Place one child of ``build`` in the layout its grammar gives.

        A hashed child stays with its hash even when it must be kept, so that
        the rest of that legacy group is kept with it.
        """
        legacy = HASHED.fullmatch(name_of(entry))
        units, reason = self.holds_units(entry), self.barred(entry)
        if legacy:
            if units:
                reason = PreservationReason.AMBIGUOUS_BUILD_ENTRY
            if reason:
                self.keep(entry, reason)
            hashed.setdefault(legacy[1], []).append(entry)
        elif reason:
            self.keep(entry, reason)
        elif any(map(_UNIT.fullmatch, self.children.get(entry.relative_path, {}))):
            # A package: each of its units is judged on its own.
            self.per_unit(profile, entry)
        else:
            self.keep(entry, PreservationReason.UNRECOGNIZED_NAME)

    def outputs(
        self, profile: Member, bad: cabc.Container[str]
    ) -> dict[str, list[Member]]:
        """Gather the hashed entries of the shared directories, by hash.

        Returns
        -------
        dict[str, list[Member]]
            The legacy outputs; per-unit groups are recorded on the way.
        """
        hashed: dict[str, list[Member]] = {}
        path = profile.relative_path
        if "build" not in bad:
            for _, entry in self.entries(f"{path}/build"):
                self.build_entry(profile, entry, hashed)
        for container in ("deps", "native", ""):
            if container in bad:
                continue
            directory = f"{path}/{container}" if container else path
            for name, entry in self.entries(directory):
                if match := HASHED.fullmatch(name):
                    hashed.setdefault(match[1], []).append(entry)
                elif container:
                    self.keep(entry, PreservationReason.UNRECOGNIZED_NAME)
        return hashed

    def profile(self, profile: Member) -> None:
        """Group one profile; a hash never joins across profiles or layouts."""
        # A legacy group can lie in any container: one not read keeps them all.
        here = profile.relative_path
        found = ((n, self.preserved.get(f"{here}/{n}")) for n in sorted(CONTAINERS))
        bad = {name: why for name, why in found if why}
        unread = next(iter(bad.values()), None)
        hashed = self.outputs(profile, bad)
        fingerprints: dict[str, list[Member]] = {}
        records = () if ".fingerprint" in bad else self.entries(f"{here}/.fingerprint")
        for name, entry in records:
            if match := HASHED.fullmatch(name):
                fingerprints.setdefault(match[1], []).append(entry)
            else:
                self.keep(entry, PreservationReason.UNRECOGNIZED_NAME)
        for unit_hash, found in fingerprints.items():
            roots = found + hashed.pop(unit_hash, [])
            if unread:
                self.keep(found[0], unread)
            group = _Found(profile, unit_hash, GroupLayout.LEGACY, roots, found, found)
            self.add(group)
        # With no fingerprint read, an output is not known to be an orphan.
        unmatched = bad.get(".fingerprint", PreservationReason.ORPHAN_ENTRY)
        for orphans in hashed.values():
            for orphan in orphans:
                self.keep(orphan, unmatched)

    def top(self, entry: Member) -> None:
        """Visit a directory of the target: a profile, or what holds some."""
        self.keep_bad_containers(entry)
        if self.is_profile(entry):
            self.profile(entry)
            return
        profiles = []
        for _, child in self.entries(entry.relative_path):
            if child.file_type is FileType.FILE:
                continue
            if reason := self.barred(child):
                self.keep(child, reason)
                continue
            self.keep_bad_containers(child)
            if self.is_profile(child):
                profiles.append(child)
        for profile in profiles:
            self.profile(profile)
        if not profiles:
            self.keep(entry, PreservationReason.UNSUPPORTED_LAYOUT)


def find_groups(
    device: int | None, members: cabc.Iterable[Member], *, partial: bool
) -> Layout:
    """Arrange one target's entries into groups, by design §11.2.

    Parameters
    ----------
    device : int | None
        The target's own device, as the walk gave it.
    members : collections.abc.Iterable[Member]
        Every relevant entry of the target, relative to it.
    partial : bool
        Whether the walk could not read everything.

    Returns
    -------
    Layout
        The groups' listings, and the preserved entries with their reasons.

    Raises
    ------
    ValueError
        If the walk was partial, which can show a group without all its
        members, or gave no device.

    Examples
    --------
    >>> find_groups(1, (), partial=False)
    Layout(listings=(), preserved=())
    """
    if partial or device is None:
        msg = "a walk that is partial, or has no device, supplies no group"
        raise ValueError(msg)
    target = _Target(device, members)
    for _, entry in target.entries(""):
        if entry.file_type is FileType.FILE:
            continue
        if reason := target.barred(entry):
            target.keep(entry, reason)
        else:
            target.top(entry)
    preserved = sorted(target.preserved.items(), key=lambda item: path_order(item[0]))
    return Layout(
        tuple(target.listings),
        tuple(PreservedEntry(PurePosixPath(path), why) for path, why in preserved),
    )
