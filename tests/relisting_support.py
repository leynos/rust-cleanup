"""Real targets with units of both layouts, planned as the command would."""

import dataclasses
import os
import time
import typing as typ
from pathlib import PurePosixPath

import artefact_trees as trees
from profile_guard_support import held_guard

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import ArtefactPolicy, TargetInventory
from rust_cleanup.artefact_manifest import manifest_of
from rust_cleanup.artefact_vocabulary import GroupLayout, PreservationReason
from rust_cleanup.group_relisting import CheckedGroup, relist, revalidate

if typ.TYPE_CHECKING:
    import contextlib
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup
    from rust_cleanup.profile_guard import HeldProfile

DEBUG = PurePosixPath("debug")
HASH = "0123456789abcdef"
_LOCKS = (".cargo-build-lock", ".cargo-lock", ".cargo-artifact-lock")
# Each unit's files, by layout: ``{p}`` the profile and ``{h}`` the hash.
UNITS: typ.Final = {
    GroupLayout.LEGACY: (
        "{p}/.fingerprint/p-{h}/lib-p",
        "{p}/.fingerprint/p-{h}/lib-p.json",
        "{p}/deps/libp-{h}.rlib",
        "{p}/build/p-{h}/out/deep/generated",
        "{p}/native/p-{h}",
        "{p}/p-{h}.d",
    ),
    GroupLayout.PER_UNIT: (
        "{p}/build/p/{h}/fingerprint/lib-p",
        "{p}/build/p/{h}/out/deep/libp.rlib",
        "{p}/build/p/{h}/run/stdout",
    ),
}


def write_unit(
    target: Path, layout: GroupLayout, profile: str = "debug", unit_hash: str = HASH
) -> None:
    """Write one unit's files, and the profile's locks."""
    for name in UNITS[layout]:
        path = target / name.format(p=profile, h=unit_hash)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    for lock in _LOCKS:
        (target / profile / lock).touch()


def invocation(days_on: float = 10) -> inventories.Invocation:
    """Judge as if this many days had passed.

    Returns
    -------
    Invocation
        The default age limit and a mount that records access times.
    """
    now = time.time() + days_on * 86400
    return inventories.Invocation(now, ArtefactPolicy(), trees.WORKING)


def planned(target: Path, judged: inventories.Invocation) -> tuple[ArtefactGroup, ...]:
    """Walk a real target and keep its candidates, as planning does.

    Returns
    -------
    tuple[ArtefactGroup, ...]
        The groups.
    """
    collector = ArtefactCollector(target)
    found = inventory_target(target, collector)
    bare = TargetInventory(
        target,
        found.newest_mtime,
        unavailable=PreservationReason.INVENTORY_UNAVAILABLE,
    )
    return inventories.assemble(bare, collector, judged, renewed=False).groups


def guarded(group: ArtefactGroup) -> contextlib.AbstractContextManager[HeldProfile]:
    """Hold the guard of a group's profile.

    Returns
    -------
    contextlib.AbstractContextManager[HeldProfile]
        The held profile, for the length of a block.
    """
    return held_guard(group.target, group.profile)


def checked(
    group: ArtefactGroup, judged: inventories.Invocation | None = None
) -> CheckedGroup | PreservationReason:
    """Revalidate a group under a guard of its own.

    Returns
    -------
    CheckedGroup | PreservationReason
        What ``revalidate`` gave.
    """
    with guarded(group) as held:
        return revalidate(held, group, judged or invocation())


def as_listed(group: ArtefactGroup) -> ArtefactGroup:
    """Make a group's record from the listing now, whatever keeps it.

    Planning records no group that its own files keep, so this stands in for
    one, to show that revalidation asks again.

    Returns
    -------
    ArtefactGroup
        With the roots, digest, and last use of what is there.
    """
    with guarded(group) as held:
        listing = relist(held, group, frozenset())
    manifest = manifest_of(listing)
    return dataclasses.replace(
        group,
        roots=listing.roots,
        digest=manifest.digest,
        last_used=manifest.use.last_used,
    )


def one_legacy(target: Path) -> ArtefactGroup:
    """Write one legacy unit and plan it.

    Returns
    -------
    ArtefactGroup
        Its group.
    """
    write_unit(target, GroupLayout.LEGACY)
    (group,) = planned(target, invocation())
    return group


def fingerprint_child(inside: Path) -> int:
    """Add one unsupported child shared by relisting and hand-off fixtures.

    Returns
    -------
    int
        Its old access time, which actual relisting must not refresh.
    """
    inside.mkdir(mode=0o700)
    (inside / "unowned").write_bytes(b"preserve")
    os.utime(inside, ns=(1_000_000_000, 1_000_000_000))
    return inside.stat().st_atime_ns
