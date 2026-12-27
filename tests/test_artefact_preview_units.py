"""The preview over generated reclaim units, candidates in any order (§11.5).

The walk and the grouping are replaced, so that only the planner's handling of
units is at work; the expected groups come from a plain sort made here.
"""

import collections
import dataclasses
import typing as typ
from pathlib import Path
from unittest import mock

from conftest import InactiveBuilds, build_run
from hypothesis import example, given
from hypothesis import strategies as st
from lease_support import granted_leases
from planner_doubles import candidate, memory_store
from test_artefact_preview import NOW, OLD, RECENT
from test_artefact_selection import _group

from rust_cleanup import artefact_preview, artefact_selection, planning
from rust_cleanup.artefact_contracts import TargetInventory
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.reclaim import BuildStatus, LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LIMIT = 3
# Why a target's state withholds its unit, the strongest first.
WHY = {
    "removed": Reason.WHOLE_TARGET_IN_UNIT,
    "held": Reason.LEASE_HELD,
    "unsure": Reason.LEASE_UNKNOWN,
    "active": Reason.ACTIVE_BUILD,
    "unread": Reason.INVENTORY_UNAVAILABLE,
}
_LEASES = {"held": LeaseStatus.BUSY, "unsure": LeaseStatus.UNKNOWN}
_UNITS = st.lists(
    st.lists(st.sampled_from(["free", *WHY]), min_size=1, max_size=3),
    min_size=1,
    max_size=3,
)
Where = tuple[int, int]


def _cases(units: list[list[str]]) -> st.SearchStrategy[tuple]:
    every = [(u, t) for u, states in enumerate(units) for t in range(len(states))]
    return st.tuples(st.just(units), st.permutations(every))


def _path(where: Where) -> Path:
    return Path(f"/w/{where[0]}/t{where[1]}")


def _groups(where: Where) -> tuple:
    # The ages interleave the targets, so no one target holds the oldest.
    return tuple(
        _group(f"{where[0]}{where[1]}{n}", float(10 * n + where[1]), str(_path(where)))
        for n in range(2)
    )


def _planner(
    states: dict[Path, str], walk: cabc.Callable[..., TargetInventory]
) -> planning.Planner:
    """Make the whole-target planner, its ports answering from ``states``.

    Returns
    -------
    rust_cleanup.planning.Planner
        With usage low enough to remove only what is stale.
    """
    leases = granted_leases()
    detector = InactiveBuilds()
    busy = {path for path, state in states.items() if state == "active"}
    return planning.Planner(
        config=DEFAULT_CONFIG,
        store=memory_store(),
        usage_getter=lambda _path: 1.0,
        inventory_getter=lambda path: walk(path, None),
        detector=mock.Mock(
            detect=lambda p: BuildStatus.ACTIVE if p in busy else detector.detect(p)
        ),
        lock_probe=mock.Mock(holds_lock=lambda _path: False),
        lease_probe=mock.Mock(
            inspection_pass=leases.inspection_pass,
            inspect=lambda p: _LEASES.get(states[p], LeaseStatus.ACQUIRED),
        ),
        now=NOW,
        warn=lambda _message: None,
    )


def _preview(units: list[list[str]], order: list[Where]) -> tuple[list, dict, dict]:
    """Run the planner over the targets, and give what it planned and counted.

    Returns
    -------
    tuple[list, dict, dict]
        The planned hashes, the groups kept, and the targets not examined.
    """
    states = {_path((u, t)): state for u, found in enumerate(units)
              for t, state in enumerate(found)}  # fmt: skip
    groups = {_path(where): _groups(where) for where in order}
    activity = {"removed": OLD, "unread": None}

    def walk(path: Path, _collect: object) -> TargetInventory:
        return TargetInventory(path, activity.get(states[path], RECENT))

    def assemble(
        inventory: TargetInventory, *_rest: object, **_named: object
    ) -> TargetInventory:
        if inventory.newest_mtime is None:
            return dataclasses.replace(inventory, unavailable=WHY["unread"])
        return dataclasses.replace(inventory, groups=groups[inventory.target])

    planner = _planner(states, walk)
    targets = [
        dataclasses.replace(candidate("w", None), path=_path(where)) for where in order
    ]
    with (
        mock.patch.object(artefact_preview, "inventory_target", walk),
        mock.patch.object(artefact_preview, "assemble", assemble),
        mock.patch.object(artefact_preview, "reclaim_unit", lambda p: p.parent),
        mock.patch.object(
            artefact_selection.UnitCandidates.__init__, "__defaults__", (LIMIT,)
        ),
    ):
        previewer = artefact_preview.PreviewPlanner(planner, build_run(), [])
        previewer.plan(targets[0].filesystem, targets)
        found = previewer.result(())
    planned = sorted(record.group.hash for record in found.planned)
    return planned, dict(found.preserved), dict(found.unexamined)


def _expected(units: list[list[str]]) -> tuple[list, dict, dict]:
    planned: list[str] = []
    kept: collections.Counter[Reason] = collections.Counter()
    for u, states in enumerate(units):
        # A target removed whole is not examined for groups, nor one unread.
        found = sorted(
            (group for t, state in enumerate(states)
             if state not in {"removed", "unread"} for group in _groups((u, t))),
            key=lambda group: group.last_used,
        )  # fmt: skip
        why = next((why for state, why in WHY.items() if state in states), None)
        if why is None:
            planned += [group.hash for group in found[:LIMIT]]
            why, found = Reason.BATCH_GROUP_CAP, found[LIMIT:]
        kept[why] += len(found)
    unread = sum(states.count("unread") for states in units)
    return (
        sorted(planned),
        dict(+kept),
        dict(+collections.Counter({WHY["unread"]: unread})),
    )


# The veto comes last in its unit; and two units interleave, one vetoed.
@example(case=([["free", "free", "held"]], [(0, 0), (0, 1), (0, 2)]))
@example(
    case=([["free", "free"], ["free", "active"]], [(0, 0), (1, 0), (0, 1), (1, 1)])
)
@given(case=_UNITS.flatmap(_cases))
def test_a_unit_is_settled_on_the_state_of_all_its_targets(
    case: tuple[list[list[str]], list[Where]],
) -> None:
    """``INV-veto`` and ``INV-order``: any state but free withholds the unit."""
    units, order = case

    found = _preview(units, typ.cast("list[Where]", order))

    assert found == _expected(units), "not what the units' states allow"
    assert found == _preview(units, sorted(order)), "the order changed the result"
