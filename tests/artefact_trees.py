"""Records of generated targets, with the groups each one was built to hold.

A tree is described as records, as a walk's collector would give them, so that
links, other devices, and times need no filesystem. What a tree should yield is
known from how it was built, not from the grouping under test.
"""

import dataclasses
import itertools
import time
import types
import typing as typ
from pathlib import Path

from hypothesis import strategies as st

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import ArtefactPolicy, Member, TargetInventory
from rust_cleanup.artefact_layout import find_groups
from rust_cleanup.artefact_vocabulary import (
    AtimeClass,
    FileType,
    GroupLayout,
    MountClass,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_inventory import MountLookup
    from rust_cleanup.artefact_layout import Layout

DEVICE = 1
TARGET = Path("/work/target")
POINT = Path("/work")
DAY_NS = 86400 * 10**9
NOW_NS = 1_800_000_000 * 10**9
OLD_NS = NOW_NS - 30 * DAY_NS
PROFILES = ("debug", "release", "x86/release")
# Ruins a unit can have, and the reason each gives.
DEFECTS = {
    "empty-fingerprint": PreservationReason.FINGERPRINT_UNKNOWN,
    "member-link": PreservationReason.MEMBER_LINK,
    "member-other-device": PreservationReason.MEMBER_OTHER_DEVICE,
    "unknown-entry": PreservationReason.UNRECOGNIZED_UNIT_ENTRY,
}
# A container of the unit's profile that may not be looked into, by how.
BARS: dict[str, tuple[str, str]] = {
    f"{how}:{container}": (how, container)
    for how in ("marked", "link", "other-device")
    for container in (".fingerprint", "build", "deps", "native")
}
# A good legacy unit of every used profile, so that each is recognized.
ANCHOR = "a" * 16


class Records:
    """A target's entries by path, parents made as they are needed."""

    def __init__(self) -> None:
        """Start empty."""
        self.found: dict[str, Member] = {}
        self._inodes = itertools.count(100)

    def add(
        self, path: str, file_type: FileType = FileType.FILE, **changes: int
    ) -> str:
        """Record one entry, old unless ``changes`` says otherwise.

        Returns
        -------
        str
            The path.
        """
        parent = path.rpartition("/")[0]
        if parent and parent not in self.found:
            self.add(parent, FileType.DIRECTORY)
        member = Member(
            path,
            file_type,
            DEVICE,
            next(self._inodes),
            1,
            OLD_NS,
            OLD_NS,
            OLD_NS,
            nlink=1,
        )
        self.found[path] = dataclasses.replace(member, **changes)
        return path

    def change(self, path: str, **changes: typ.Any) -> None:  # ruff: ignore[any-type] - the fields of a record.
        """Replace fields of one record."""
        self.found[path] = dataclasses.replace(self.found[path], **changes)

    def under(self, root: str) -> set[str]:
        """List a path and everything recorded below it.

        Returns
        -------
        set[str]
            The paths.
        """
        return {p for p in self.found if p == root or p.startswith(f"{root}/")}

    def drop_below(self, root: str) -> None:
        """Forget everything below a path."""
        for path in self.under(root) - {root}:
            del self.found[path]


@dataclasses.dataclass(frozen=True, slots=True)
class Unit:
    """One unit to build, and how it is ruined, if it is."""

    profile: str
    layout: GroupLayout
    unit_hash: str
    defect: str | None = None
    victim: int = 0


def legacy_unit(records: Records, profile: str, unit_hash: str) -> list[str]:
    """Build a legacy unit with output in every container.

    Returns
    -------
    list[str]
        Its top-level members.
    """
    tag = f"p-{unit_hash}"
    fingerprint = f"{profile}/.fingerprint/{tag}"
    records.add(f"{fingerprint}/lib-p")
    records.add(f"{fingerprint}/lib-p.json")
    records.add(f"{profile}/build/{tag}/out/generated")
    roots = [fingerprint, f"{profile}/build/{tag}"]
    roots += [
        records.add(f"{profile}/{name}")
        for name in (f"deps/lib{tag}.rlib", f"native/{tag}", f"{tag}.d")
    ]
    return roots


def per_unit(records: Records, profile: str, unit_hash: str) -> list[str]:
    """Build a per-unit directory with its three entries.

    Returns
    -------
    list[str]
        The unit directory alone.
    """
    unit = f"{profile}/build/p/{unit_hash}"
    records.add(f"{unit}/fingerprint/lib-p")
    records.add(f"{unit}/out/libp.rlib")
    records.add(f"{unit}/run/stdout")
    return [unit]


def bar(records: Records, container: str, how: str) -> None:
    """Make a container one that planning may not look into."""
    match how:
        case "marked":
            records.add(f"{container}/.rustc_info.json")
        case "link":
            records.drop_below(container)
            records.change(container, file_type=FileType.LINK)
        case _:
            records.change(container, device=DEVICE + 1)


def _ruin(records: Records, unit: Unit, roots: list[str]) -> str | None:
    """Apply a unit's defect.

    Returns
    -------
    str | None
        The defect, or ``None`` where the layout cannot have it.
    """
    inside = sorted(set().union(*map(records.under, roots)))
    victim = inside[unit.victim % len(inside)]
    match unit.defect:
        case "empty-fingerprint":
            for path in inside:
                if path.endswith(("/fingerprint", f".fingerprint/p-{unit.unit_hash}")):
                    records.drop_below(path)
        case "member-link":
            records.drop_below(victim)
            records.change(victim, file_type=FileType.LINK)
        case "member-other-device":
            records.change(victim, device=DEVICE + 1)
        case "unknown-entry" if unit.layout is GroupLayout.PER_UNIT:
            records.add(f"{roots[0]}/extra")
        case _:
            return None
    return unit.defect


class Built(typ.NamedTuple):
    """A generated target and what it should yield.

    ``groups`` maps each expected group to its members; ``kept`` holds the
    defects that were applied, and ``barred`` the containers.
    """

    records: Records
    groups: dict[tuple[str, str, GroupLayout], set[str]]
    kept: set[str]
    barred: set[str]


def build(units: list[Unit]) -> Built:
    """Build the units beside entries that belong to no group.

    Returns
    -------
    Built
        The records and the expected groups.
    """
    built = Built(Records(), {}, set(), set())
    records = built.records
    distinct = {(u.profile, u.layout, u.unit_hash): u for u in units}
    for profile in {u.profile for u in units}:
        anchor = Unit(profile, GroupLayout.LEGACY, ANCHOR)
        distinct[profile, anchor.layout, anchor.unit_hash] = anchor
    for unit in distinct.values():
        make = legacy_unit if unit.layout is GroupLayout.LEGACY else per_unit
        roots = make(records, unit.profile, unit.unit_hash)
        if unit.defect and (applied := _ruin(records, unit, roots)):
            built.kept.add(applied)
            continue
        members = set().union(*map(records.under, roots))
        built.groups[unit.profile, unit.unit_hash, unit.layout] = members
        _noise(records, unit.profile)
    _bar_drawn(built, list(distinct.values()))
    return built


def _bar_drawn(built: Built, units: list[Unit]) -> None:
    """Bar the drawn containers, and forget the groups that could lie in them."""
    for unit in units:
        if unit.defect not in BARS:
            continue
        how, container = BARS[unit.defect]
        path = f"{unit.profile}/{container}"
        # One container can be drawn twice; the first way stands.
        if path in built.barred:
            continue
        built.barred.add(path)
        built.kept.add(unit.defect)
        bar(built.records, path, how)
        unread = {GroupLayout.LEGACY}
        if container == "build":
            unread.add(GroupLayout.PER_UNIT)
        affected = [g for g in built.groups if g[0] == unit.profile and g[2] in unread]
        for group in affected:
            del built.groups[group]


def _noise(records: Records, profile: str) -> None:
    """Add what no group may take: orphans, other names, and other trees."""
    for name in ("deps/libghost-" + "9" * 16 + ".rlib", "deps/unhashed", "final"):
        records.add(f"{profile}/{name}")
    # A target of its own inside this one, and a layout that is too deep.
    records.add("nested/.rustc_info.json")
    legacy_unit(records, "nested/debug", ANCHOR)
    legacy_unit(records, "too/deep/debug", ANCHOR)


def units() -> st.SearchStrategy[list[Unit]]:
    """Generate units of both layouts, some ruined, with hashes that collide.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[list[Unit]]
        One to six units.
    """
    unit = st.builds(
        Unit,
        st.sampled_from(PROFILES),
        st.sampled_from(list(GroupLayout)),
        st.sampled_from(["0" * 16, "1" * 16, "2" * 16]),
        st.none() | st.sampled_from(sorted(DEFECTS)) | st.sampled_from(sorted(BARS)),
        st.integers(0, 20),
    )
    return st.lists(unit, min_size=1, max_size=6)


def walked(target: Path) -> Layout:
    """Group a real target as a walk would list it.

    Returns
    -------
    Layout
        What the grouping found, from the collector's records.
    """
    collector = ArtefactCollector(target)
    inventory_target(target, collector)
    return find_groups(collector.device, collector.members, partial=collector.partial)


def independent(target: Path, roots: tuple[str, ...]) -> set[str]:
    """List the roots and everything below them without the collector.

    Returns
    -------
    set[str]
        Paths relative to the target.
    """
    found = [target / root for root in roots]
    found += [path for root in found for path in root.rglob("*")]
    return {path.relative_to(target).as_posix() for path in found}


def mounts(
    found: MountClass,
    point: Path | None = POINT,
    asked: list[Path] | None = None,
) -> MountLookup:
    """Stand in for a classifier that answers one class for every directory.

    Returns
    -------
    MountLookup
        It notes in ``asked`` each directory it is asked about.
    """

    def locate(directory: Path) -> tuple[MountClass, Path | None]:
        """Give the fixed answer.

        Returns
        -------
        tuple[MountClass, pathlib.Path | None]
            As set.
        """
        if asked is not None:
            asked.append(directory)
        return found, point

    return typ.cast("MountLookup", types.SimpleNamespace(locate=locate))


WORKING = mounts(MountClass(AtimeClass.COALESCED))


def collected(records: Records, target: Path = TARGET) -> ArtefactCollector:
    """Fill a collector as a walk of the records would.

    Returns
    -------
    ArtefactCollector
        With the records' device and members.
    """
    collector = ArtefactCollector(target)
    collector.device = DEVICE
    collector.members = list(records.found.values())
    return collector


def assembled(
    collector: ArtefactCollector,
    classifier: MountLookup = WORKING,
    newest: float | None = 0.0,
    *,
    renewed: bool = False,
) -> TargetInventory:
    """Assemble a collector's target at the trees' time.

    Returns
    -------
    TargetInventory
        What it holds.
    """
    invocation = inventories.Invocation(NOW_NS / 1e9, ArtefactPolicy(), classifier)
    # As ``inventory_target`` leaves it: unavailable for want of groups.
    inventory = TargetInventory(
        collector.target, newest, unavailable=PreservationReason.INVENTORY_UNAVAILABLE
    )
    return inventories.assemble(inventory, collector, invocation, renewed=renewed)


def ten_days_on(target: Path, *, renewed: bool = False) -> TargetInventory:
    """Walk and assemble a real target as if ten days had passed.

    ``renewed`` is what the fallback survey noted of its reads.

    Returns
    -------
    TargetInventory
        With the mounts taken to record access times.
    """
    collector = ArtefactCollector(target)
    inventory = inventory_target(target, collector)
    later = time.time() + 10 * DAY_NS / 1e9
    invocation = inventories.Invocation(later, ArtefactPolicy(), WORKING)
    return inventories.assemble(inventory, collector, invocation, renewed=renewed)
