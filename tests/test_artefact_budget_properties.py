"""What a run's budget keeps, over generated offers (``INV-memory``)."""

import gc
import tracemalloc
from itertools import permutations, starmap
from pathlib import Path, PurePosixPath

from artefact_trees import Records, assembled, collected, per_unit
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup import artefact_inventory as inventories
from rust_cleanup.artefact_contracts import ArtefactGroup, TargetInventory, order_key
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

# A candidate: when last used, which profile, and how long its root's name is.
_CANDIDATE = st.tuples(st.integers(0, 5), st.integers(0, 2), st.integers(1, 300))
_OFFERS = st.lists(st.lists(_CANDIDATE, max_size=4), min_size=1, max_size=4)


def _inventory(number: int, drawn: list[tuple[int, int, int]]) -> TargetInventory:
    """Build one target's inventory.

    Returns
    -------
    TargetInventory
        One candidate for each drawn tuple, no two with one hash.
    """
    target = Path(f"/work/target-{number}")
    groups = tuple(
        ArtefactGroup(
            target,
            PurePosixPath("p" * (1 + 40 * profile)),
            f"{number:08x}{position:08x}",
            GroupLayout.PER_UNIT,
            float(used),
            ("r" * length,),
        )
        for position, (used, profile, length) in enumerate(drawn)
    )
    return TargetInventory(target, 0.0, groups=groups)


def _oldest_that_fit(
    offered: list[TargetInventory], max_groups: int, max_bytes: int
) -> list[ArtefactGroup]:
    """Take candidates oldest first until the next would break a limit.

    Returns
    -------
    list[ArtefactGroup]
        The longest such run.
    """
    fitting: list[ArtefactGroup] = []
    held, profiles = 0, set()
    everything = (group for inventory in offered for group in inventory.groups)
    for group in sorted(everything, key=order_key):
        shared = (group.target, group.profile)
        held += inventories._charge(group)
        if shared not in profiles:
            held += inventories._profile_charge(group.profile)
            profiles.add(shared)
        if len(fitting) == max_groups or held > max_bytes:
            break
        fitting.append(group)
    return fitting


@settings(derandomize=True)
@given(offers=_OFFERS, max_groups=st.integers(0, 12), max_bytes=st.integers(0, 20_000))
# By name: nothing left out, the count limit, the byte limit, and no room.
@example(offers=[[(1, 0, 1)]], max_groups=12, max_bytes=20_000)
@example(offers=[[(1, 0, 1), (0, 0, 1)], [(2, 1, 1)]], max_groups=1, max_bytes=20_000)
@example(offers=[[(1, 0, 1)], [(0, 1, 300), (2, 0, 1)]], max_groups=9, max_bytes=2_000)
@example(offers=[[(1, 0, 1)]], max_groups=0, max_bytes=0)
def test_the_budget_keeps_the_oldest_that_fit(
    offers: list[list[tuple[int, int, int]]], max_groups: int, max_bytes: int
) -> None:
    """After each offer, whatever the order, and each target's loss counted."""
    offered = list(starmap(_inventory, enumerate(offers)))
    for count in range(1, len(offered) + 1):
        budget = inventories.GroupBudget(max_groups, max_bytes)
        for inventory in offered[:count]:
            budget.offer(inventory)
        dropped = budget.dropped

        found = budget.finish()

        expected = _oldest_that_fit(offered[:count], max_groups, max_bytes)
        kept = [group for inventory in found for group in inventory.groups]
        assert sorted(kept, key=order_key) == expected, "not the oldest that fit"
        lost = [
            len(before.groups) - len(after.groups)
            for before, after in zip(offered, found, strict=False)
        ]
        counted = [
            dict(inventory.preserved_groups).get(Reason.RUN_GROUP_CAP, 0)
            for inventory in found
        ]
        assert (counted, dropped) == (lost, sum(lost)), "a loss was miscounted"


def _profiled(profiles: int, length: int, pairs: int) -> TargetInventory:
    """Assemble a target with one unit in each profile, and linked outputs.

    Returns
    -------
    TargetInventory
        One candidate for each profile, each with ``pairs`` link groups.
    """
    records = Records()
    for number in range(profiles):
        profile = "/".join([f"{number:06}".ljust(length, "x")] * 2)
        for lock in (".cargo-lock", ".cargo-build-lock"):
            records.add(f"{profile}/{lock}")
        per_unit(records, profile, f"{number:016x}")
        unit = f"{profile}/build/p/{number:016x}/out"
        for pair in range(pairs):
            first = records.add(f"{unit}/a{pair}")
            second = records.add(f"{unit}/b{pair}")
            records.change(second, inode=records.found[first].inode)
    return assembled(collected(records))


@settings(derandomize=True, max_examples=40)
@given(
    profiles=st.integers(1, 4),
    length=st.integers(6, 200),
    pairs=st.integers(0, 40),
)
# Many long profile names, and one record of many link groups.
@example(profiles=200, length=200, pairs=0)
@example(profiles=1, length=6, pairs=2000)
def test_a_budget_short_of_what_is_retained_drops_something(
    profiles: int, length: int, pairs: int
) -> None:
    """The byte charge is not less than what ``tracemalloc`` sees kept."""
    _profiled(profiles, length, pairs)  # What a first assembly caches is not kept.
    kept = inventories.GroupBudget()
    gc.collect()
    tracemalloc.start()
    try:
        before, _ = tracemalloc.get_traced_memory()
        kept.offer(_profiled(profiles, length, pairs))
        gc.collect()
        after, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    short = inventories.GroupBudget(max_bytes=after - before - 1)

    short.offer(_profiled(profiles, length, pairs))

    assert not kept.dropped, "the fixture did not fit the default budget"
    assert short.dropped, f"{after - before} bytes retained, and charged less"


@given(uses=st.permutations(range(3)))
def test_identical_offers_in_every_order(uses: list[int]) -> None:
    """Only numeric last use decides among these three distinct target records."""
    offers = tuple(_inventory(i, [(used, 0, 1)]) for i, used in enumerate(uses))
    for cap in range(5):
        for order in permutations(offers):
            budget = inventories.GroupBudget(max_groups=cap)
            for inventory in order:
                budget.offer(inventory)
            results = budget.finish()
            assert len(results) == len(offers), results
            for original, result in zip(order, results, strict=True):
                # The timestamps are a permutation of 0, 1, 2, hence their ranks.
                kept = original.groups[0].last_used < cap
                assert result.target == original.target, result
                assert result.groups == (original.groups if kept else ()), result
                omitted = dict(result.preserved_groups).get(Reason.RUN_GROUP_CAP, 0)
                assert omitted == int(not kept), result
