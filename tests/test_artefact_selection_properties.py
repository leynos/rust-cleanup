"""A reclaim unit's groups, over generated targets in any order (design §11.5).

The expected groups come from a plain sort made here, never from the code under
test.
"""

import typing as typ

from hypothesis import example, given
from hypothesis import strategies as st
from test_artefact_selection import _group, _inventory

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_selection as selection
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

LIMIT = 4
# A target is its groups' last uses, which may tie, and how many are marked.
_TARGET = st.tuples(st.lists(st.integers(0, 5), max_size=LIMIT + 2), st.integers(0, 3))


def _inventories(
    targets: list[tuple[list[int], int]],
) -> list[contracts.TargetInventory]:
    """Make one inventory for each drawn target.

    Returns
    -------
    list[rust_cleanup.artefact_contracts.TargetInventory]
        With candidates and marked counts.
    """
    made = []
    for number, (times, marked) in enumerate(targets):
        where = f"/w/{number}/target"
        groups = tuple(
            _group(f"{index:04}", float(used), where)
            for index, used in enumerate(times)
        )
        kept = {"guard_lock_missing": marked} if marked else {}
        made.append(_inventory(*groups, target=where, **kept))
    return made


@example(targets=[([1] * LIMIT, 0)], order=None, veto=None)
@example(targets=[([2] * LIMIT, 1), ([1], 0)], order=None, veto=None)
@given(
    targets=st.lists(_TARGET, max_size=4),
    order=st.just(None) | st.randoms(use_true_random=False),
    veto=st.sampled_from([None, Reason.ACTIVE_BUILD, Reason.LEASE_HELD]),
)
def test_a_unit_keeps_its_oldest_groups_and_counts_the_rest(
    targets: list[tuple[list[int], int]],
    order: typ.Any,  # ruff: ignore[any-type] - a Random, or nothing.
    veto: Reason | None,
) -> None:
    """``INV-order`` and ``INV-veto``: every group is planned or kept, once."""
    given_ = _inventories(targets)
    every = sorted(
        (group for inventory in given_ for group in inventory.groups),
        key=contracts.order_key,
    )
    marked = sum(count for _times, count in targets)
    if hasattr(order, "shuffle"):
        order.shuffle(given_)
    unit = selection.UnitCandidates(limit=LIMIT)
    for inventory in given_:
        unit.add(inventory)

    settled = unit.settle(veto)

    expected = () if veto else tuple(every[:LIMIT])
    assert settled.candidates == expected, "not the oldest, or vetoed ones planned"
    accounted = len(settled.candidates) + sum(settled.preserved.values())
    assert accounted == len(every) + marked, "a group was lost or counted twice"
    assert settled.preserved.get(Reason.GUARD_LOCK_MISSING, 0) == marked, "marks"
    withheld = len(every) if veto else max(0, len(every) - LIMIT)
    why = veto or Reason.BATCH_GROUP_CAP
    assert settled.preserved.get(why, 0) == withheld, settled.preserved
