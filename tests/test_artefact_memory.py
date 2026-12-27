"""What a run retains, and which candidates its budget keeps (``INV-memory``)."""

import dataclasses
import gc
import itertools
import os
import tracemalloc
import typing as typ
from pathlib import Path

import artefact_trees as trees
import pytest

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import ArtefactPolicy, TargetInventory

if typ.TYPE_CHECKING:
    import collections.abc as cabc

TARGETS = 5
# Units of each target: seven members each, so about 4,000 members a target.
UNITS = 571
NOW = trees.NOW_NS / 1e9
MEBIBYTE = 2**20
LOCKS = (".cargo-lock", ".cargo-build-lock")
CANDIDATE_BYTES, TARGET_BYTES = 900, 64 * 1024
MEMBER_BYTES, SPARE_BYTES = 600, 2 * MEBIBYTE


def _collected(target: int, moment: int) -> ArtefactCollector:
    """Fill a collector with one target's per-unit groups, last used then.

    Returns
    -------
    ArtefactCollector
        About 4,000 members.
    """
    records = trees.Records()
    for lock in LOCKS:
        records.add(f"debug/{lock}")
    for unit in range(UNITS):
        name = f"debug/build/some-package-name/{target:08x}{unit:08x}"
        for inside in ("fingerprint/lib-x", "fingerprint/lib-x.json", "out/libx.rlib"):
            records.add(f"{name}/{inside}", atime_ns=moment, mtime_ns=moment)
        records.add(f"{name}/out/libx-{unit}.d", atime_ns=moment, mtime_ns=moment)
    for path, member in records.found.items():
        records.found[path] = dataclasses.replace(member, mtime_ns=moment)
    collector = ArtefactCollector(Path(f"/work/target-{target}"))
    collector.device = trees.DEVICE
    collector.members = list(records.found.values())
    return collector


class _Measured(typ.NamedTuple):
    """One run's memory, above what was held before it."""

    retained: int
    transient: int
    members: int
    candidates: int


def _traced() -> tuple[int, int]:
    """Collect garbage and read what is traced now and at most.

    Returns
    -------
    tuple[int, int]
        Current and peak bytes.
    """
    gc.collect()
    return tracemalloc.get_traced_memory()


def _assemble_each(
    moment: int, budget: inventories.GroupBudget, before: int
) -> tuple[int, int]:
    """Assemble and offer the targets one after another, releasing each listing.

    Returns
    -------
    tuple[int, int]
        The most that one target added while assembled, and its most members.
    """
    invocation = inventories.Invocation(NOW, ArtefactPolicy(), trees.WORKING)
    transient = members = 0
    for target in range(TARGETS):
        tracemalloc.reset_peak()
        collector = _collected(target, moment)
        members = max(members, len(collector.members))
        inventory = TargetInventory(collector.target, 0.0)
        budget.offer(
            inventories.assemble(inventory, collector, invocation, renewed=False)
        )
        del collector
        current, peak = _traced()
        transient = max(transient, peak - max(current, before))
    return transient, members


def _measure(moment: int, budget: inventories.GroupBudget) -> _Measured:
    """Assemble the targets and hold every result.

    Returns
    -------
    _Measured
        What stayed, and the most that one target added while assembled.
    """
    tracemalloc.start()
    try:
        before, _ = _traced()
        transient, members = _assemble_each(moment, budget, before)
        results = budget.finish()
        after, _ = _traced()
    finally:
        tracemalloc.stop()
    candidates = sum(len(result.groups) for result in results)
    return _Measured(after - before, transient, members, candidates)


@pytest.mark.timeout(120)
def test_a_run_retains_its_candidates_and_little_else() -> None:
    """At most 900 bytes a candidate; a target's listing is released."""
    found = _measure(trees.OLD_NS, inventories.GroupBudget())

    assert found.candidates == TARGETS * UNITS, found
    allowed = CANDIDATE_BYTES * found.candidates + TARGET_BYTES * TARGETS
    assert found.retained <= allowed, found
    assert found.transient <= MEMBER_BYTES * found.members + SPARE_BYTES, found


def _linked_pairs(pairs: int) -> ArtefactCollector:
    """Fill a collector with one unit whose outputs are linked in pairs.

    Returns
    -------
    ArtefactCollector
        One group with that many link groups.
    """
    records = trees.Records()
    for lock in LOCKS:
        records.add(f"debug/{lock}")
    unit = f"debug/build/p/{'0' * 16}"
    records.add(f"{unit}/fingerprint/lib-p")
    for number in range(pairs):
        first = records.add(f"{unit}/out/a{number}", nlink=2)
        inode = records.found[first].inode
        records.add(f"{unit}/out/b{number}", inode=inode, nlink=2)
    return trees.collected(records)


def _retained_by_pairs(pairs: int) -> tuple[TargetInventory, int]:
    """Assemble one unit of linked pairs, and measure what stays of it.

    Returns
    -------
    tuple[TargetInventory, int]
        The inventory, and the bytes it retains.
    """
    tracemalloc.start()
    try:
        before, _ = _traced()
        offered = trees.assembled(_linked_pairs(pairs))
        after, _ = _traced()
    finally:
        tracemalloc.stop()
    assert len(offered.groups[0].links) == pairs, "not the pairs built"
    return offered, after - before


def test_a_record_is_charged_for_its_link_groups() -> None:
    """A budget short of what the pairs retain does not take their record.

    What one pair retains is taken off, for the parts every record has.
    """
    _retained_by_pairs(1)  # What a first assembly caches is not the record's.
    (_, one), (offered, many) = _retained_by_pairs(1), _retained_by_pairs(2000)
    budget = inventories.GroupBudget(max_bytes=many - one - 1)

    budget.offer(offered)

    assert budget.dropped == 1, f"{many - one} bytes retained, and charged less"


def _long_profiles(count: int) -> TargetInventory:
    """Assemble one candidate in each of many profiles with long names.

    Returns
    -------
    TargetInventory
        ``count`` candidates, no two sharing a profile.
    """
    records = trees.Records()
    for number in range(count):
        profile = "/".join([f"{number:06}".ljust(200, "x")] * 2)
        for lock in LOCKS:
            records.add(f"{profile}/{lock}")
        trees.per_unit(records, profile, f"{number:016x}")
    offered = trees.assembled(trees.collected(records))
    assert len(offered.groups) == count, "not the candidates built"
    return offered


def test_a_long_profile_name_is_charged() -> None:
    """A budget one byte short of what a run retains does not take it all."""
    _long_profiles(1)  # What a first assembly caches is not the run's.
    kept = inventories.GroupBudget()
    tracemalloc.start()
    try:
        before, _ = _traced()
        kept.offer(_long_profiles(200))
        after, _ = _traced()
    finally:
        tracemalloc.stop()
    short = inventories.GroupBudget(max_bytes=after - before - 1)

    short.offer(_long_profiles(200))

    assert short.dropped, f"{after - before} bytes retained, and charged less"
    assert not kept.dropped, kept.dropped


@pytest.mark.timeout(120)
def test_a_run_of_recent_groups_retains_almost_nothing() -> None:
    """Nothing is kept for a group that age leaves."""
    found = _measure(trees.NOW_NS, inventories.GroupBudget())

    assert not found.candidates, found
    assert found.retained < MEBIBYTE, found


def _taken(collector: ArtefactCollector, paths: cabc.Iterable[str]) -> int:
    """Hand a collector entries, and measure what it keeps of them.

    Returns
    -------
    int
        Bytes retained.
    """
    status = os.stat_result((0o100644, 1, 1, 1, 0, 0, 4, 0, 0, 0))
    tracemalloc.start()
    try:
        before, _ = _traced()
        for path in paths:
            collector(collector.target / path, status)
        after, _ = _traced()
    finally:
        tracemalloc.stop()
    return after - before


def test_incremental_files_are_not_retained() -> None:
    """The largest tree of a target costs nothing."""
    collector = ArtefactCollector(Path("/work/target"))
    paths = (f"debug/incremental/unit-{n % 40}/s/{n}.o" for n in range(20_000))

    retained = _taken(collector, paths)

    assert not collector.members, "something was kept"
    assert retained < MEBIBYTE, retained


def _aged(target: Path, days: cabc.Sequence[int]) -> TargetInventory:
    """Assemble a target with one candidate of each age.

    Returns
    -------
    TargetInventory
        The candidates, each hash naming its age.
    """
    records = trees.Records()
    for lock in LOCKS:
        records.add(f"debug/{lock}")
    for day in days:
        trees.legacy_unit(records, "debug", f"{day:016x}")
    for day in days:
        moment = trees.NOW_NS - day * trees.DAY_NS
        for path in records.found:
            if f"p-{day:016x}" in path:
                records.change(path, atime_ns=moment, mtime_ns=moment)
    return trees.assembled(trees.collected(records, target))


def _ages(found: cabc.Iterable[TargetInventory]) -> list[int]:
    """Read back the ages of what a run kept.

    Returns
    -------
    list[int]
        Sorted.
    """
    return sorted(int(group.hash, 16) for item in found for group in item.groups)


OFFERS = (("a", (3, 9, 4)), ("b", (8, 5)), ("c", (7, 10, 6)))


def _run(
    order: cabc.Sequence[tuple[str, tuple[int, ...]]], budget: inventories.GroupBudget
) -> tuple[TargetInventory, ...]:
    """Offer the targets in an order.

    Returns
    -------
    tuple[TargetInventory, ...]
        What the run keeps.
    """
    for name, days in order:
        budget.offer(_aged(Path("/work") / name, days))
    return budget.finish()


@pytest.mark.parametrize("order", list(itertools.permutations(OFFERS)))
def test_the_run_keeps_the_oldest_whatever_the_order(
    order: tuple[tuple[str, tuple[int, ...]], ...],
) -> None:
    """A lowered group limit, over several targets."""
    budget = inventories.GroupBudget(max_groups=3)

    found = _run(order, budget)

    assert _ages(found) == [8, 9, 10], _ages(found)
    counted = sum(
        dict(item.preserved_groups)[vocabulary.PreservationReason.RUN_GROUP_CAP]
        for item in found
    )
    assert (budget.dropped, counted) == (5, 5), (budget.dropped, counted)
    assert [item.target.name for item in found] == [name for name, _ in order], "order"


def _sized(package: str, day: int) -> TargetInventory:
    """Assemble one per-unit candidate, whose paths hold its package name.

    Returns
    -------
    TargetInventory
        The target named for the age.
    """
    records = trees.Records()
    for lock in LOCKS:
        records.add(f"debug/{lock}")
    unit = f"debug/build/{package}/{day:016x}"
    moment = trees.NOW_NS - day * trees.DAY_NS
    for name in ("fingerprint/lib-p", "out/libp.rlib"):
        records.add(f"{unit}/{name}", atime_ns=moment, mtime_ns=moment)
    for path in (unit, f"{unit}/fingerprint", f"{unit}/out"):
        records.change(path, mtime_ns=moment)
    return trees.assembled(trees.collected(records, Path("/work") / str(day)))


@pytest.mark.parametrize("order", list(itertools.permutations((10, 8, 5))))
def test_nothing_newer_than_a_dropped_candidate_slips_in(
    order: tuple[int, ...],
) -> None:
    """A short record that would still fit is newer than one left out."""
    offered = {day: _sized("p" * (200 if day == 8 else 1), day) for day in order}
    # The oldest and the long one together are one byte too many.
    charged = (offered[day].groups[0] for day in (10, 8))
    limit = sum(
        inventories._charge(group) + inventories._profile_charge(group.profile)
        for group in charged
    )
    limit -= 1
    budget = inventories.GroupBudget(max_bytes=limit)

    for day in order:
        budget.offer(offered[day])
    found = budget.finish()

    assert _ages(found) == [10], _ages(found)
    assert budget.dropped == 2, budget.dropped


def test_an_unbounded_run_keeps_each_targets_order() -> None:
    """Nothing is counted when nothing is left out."""
    offered = _aged(trees.TARGET, (3, 9, 4))
    budget = inventories.GroupBudget()

    budget.offer(offered)

    assert budget.finish() == (offered,), "changed"
    assert not budget.dropped, budget.dropped
