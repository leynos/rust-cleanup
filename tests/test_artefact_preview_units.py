"""The preview over generated reclaim units, candidates in any order (§11.5).

Walk and grouping are replaced; the expected groups come from a plain sort.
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
    "pending": Reason.LEASE_CUSTODY_PENDING,
    "unsure": Reason.LEASE_UNKNOWN,
    "active": Reason.ACTIVE_BUILD,
    "unread": Reason.INVENTORY_UNAVAILABLE,
}
_LEASES = {
    "held": LeaseStatus.BUSY,
    "pending": LeaseStatus.FENCED,
    "unsure": LeaseStatus.UNKNOWN,
}
# Each target is named "unit/number" and given a state, in candidate order.
_CASES = st.lists(
    st.lists(st.sampled_from(["free", *WHY]), min_size=1, max_size=3),
    min_size=1,
    max_size=3,
).flatmap(
    lambda units: st.permutations([
        (f"{u}/{n}", state)
        for u, states in enumerate(units)
        for n, state in enumerate(states)
    ])
)


def _groups(target: Path) -> tuple:
    """Make the two groups of a target.

    Returns
    -------
    tuple
        The groups, with their ages.
    """
    return tuple(
        _group(
            f"{target.parent.name}{target.name}{n}",
            float(10 * n + int(target.name)),
            str(target),
        )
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
        inventory_getter=walk,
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


def _preview(case: list[tuple[str, str]]) -> tuple[list, dict, dict]:
    """Run the planner over the targets, and give what it planned and counted.

    Returns
    -------
    tuple[list, dict, dict]
        The planned hashes, the groups kept, and the targets not examined.
    """
    states = {Path(f"/w/{name}"): state for name, state in case}
    activity = {"removed": OLD, "unread": None}
    planner = _planner(
        states,
        lambda path, _=None: TargetInventory(path, activity.get(states[path], RECENT)),
    )
    targets = [dataclasses.replace(candidate("w", None), path=path) for path in states]
    with (
        mock.patch.object(
            artefact_preview, "inventory_target", planner.inventory_getter
        ),
        mock.patch.object(
            artefact_preview,
            "assemble",
            lambda found, *_rest, **_named: dataclasses.replace(
                found,
                **(
                    {"unavailable": WHY["unread"]}
                    if found.newest_mtime is None
                    else {"groups": _groups(found.target)}
                ),
            ),
        ),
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


def _expected(case: list[tuple[str, str]]) -> tuple[list, dict, dict]:
    """Sort each unit's groups as its targets' states allow.

    Returns
    -------
    tuple[list, dict, dict]
        As :func:`_preview` gives it.
    """
    units: dict[Path, dict[Path, str]] = collections.defaultdict(dict)
    for name, state in case:
        units[Path(f"/w/{name}").parent][Path(f"/w/{name}")] = state
    planned: list[str] = []
    kept: collections.Counter[Reason] = collections.Counter()
    unread: collections.Counter[Reason] = collections.Counter()
    for states in units.values():
        # A target removed whole is not examined for groups, nor one unread.
        unread[WHY["unread"]] += list(states.values()).count("unread")
        found = sorted(
            (
                group
                for target, state in states.items()
                if state not in {"removed", "unread"}
                for group in _groups(target)
            ),
            key=lambda group: group.last_used,
        )
        why = next(
            (why for state, why in WHY.items() if state in states.values()), None
        )
        if why is None:
            planned += [group.hash for group in found[:LIMIT]]
            why, found = Reason.BATCH_GROUP_CAP, found[LIMIT:]
        kept[why] += len(found)
    return sorted(planned), dict(+kept), dict(+unread)


# The veto comes last in its unit; and two units interleave, one vetoed.
@example(case=[("0/0", "free"), ("0/1", "free"), ("0/2", "held")])
@example(case=[("0/0", "free"), ("0/1", "pending")])
@example(case=[("0/0", "free"), ("1/0", "free"), ("0/1", "free"), ("1/1", "active")])
@given(case=_CASES)
def test_a_unit_is_settled_on_the_state_of_all_its_targets(
    case: list[tuple[str, str]],
) -> None:
    """``INV-veto`` and ``INV-order``: any state but free withholds the unit."""
    found = _preview(case)

    assert found == _expected(case), "not what the units' states allow"
    assert found == _preview(sorted(case)), "the order changed the result"
