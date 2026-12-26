"""The preview's selection of groups: order, veto, and cap (design §11.5).

Nothing here reads a filesystem. Expected orders and counts are written by hand;
the preview cases come from ``docs/design/combined-sweep-cases.json``.
"""

import dataclasses
import json
from pathlib import Path, PurePosixPath

import pytest

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup import artefact_selection as selection
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

CASES = json.loads(
    Path("docs/design/combined-sweep-cases.json").read_text(encoding="utf-8")
)["preview_cases"]


def _group(
    name: str, last_used: float, target: str = "/w/a/target", **extra: str
) -> contracts.ArtefactGroup:
    """Return a candidate group, named by ``name`` in place of its hash.

    Returns
    -------
    rust_cleanup.artefact_contracts.ArtefactGroup
        The group.
    """
    return contracts.ArtefactGroup(
        target=Path(target),
        profile=PurePosixPath(extra.get("profile", "debug")),
        hash=name,
        layout=GroupLayout.LEGACY,
        last_used=last_used,
        logical_bytes=10,
    )


def _inventory(
    *groups: contracts.ArtefactGroup, target: str = "/w/a/target", **kept: int
) -> contracts.TargetInventory:
    """Return one target's inventory; ``kept`` counts its preserved groups.

    Returns
    -------
    rust_cleanup.artefact_contracts.TargetInventory
        The inventory.
    """
    return contracts.TargetInventory(
        Path(target),
        0.0,
        groups=groups,
        preserved_groups=tuple(
            (Reason(reason.replace("_", "-")), count) for reason, count in kept.items()
        ),
    )


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_a_preview_case_plans_and_preserves_as_recorded(case: dict) -> None:
    """Shortfalls use no slot; a unit's state and the cap preserve."""
    groups = [_group(f"{i:04}", float(i)) for i in range(case["eligible_groups"])]
    shortfall = {}
    if case["lock_shortfall"]:
        shortfall[case["lock_shortfall"]] = case["lock_shortfall_groups"]
    unit = selection.UnitCandidates()
    unit.add(_inventory(*groups, **shortfall))
    state = case["unit_state"]

    settled = unit.settle(None if state == "free" else Reason(state))

    assert len(settled.candidates) == case["expected_planned"], "planned"
    assert settled.preserved == case["expected_preserved"], "preserved"


def test_a_unit_keeps_its_oldest_groups_whatever_the_order_of_its_targets() -> None:
    """A later target's older group displaces an earlier target's younger one."""
    unit = selection.UnitCandidates(limit=2)
    unit.add(_inventory(_group("young", 30.0), _group("middle", 20.0)))
    unit.add(_inventory(_group("old", 10.0, "/w/b/target"), target="/w/b/target"))

    settled = unit.settle(None)

    assert [group.hash for group in settled.candidates] == ["old", "middle"], "oldest"
    assert settled.preserved == {Reason.BATCH_GROUP_CAP: 1}, "the rest counted"


def test_a_withheld_unit_records_every_group_and_keeps_its_marks() -> None:
    """The veto covers held and counted alike, but not what the inventory marked."""
    unit = selection.UnitCandidates(limit=1)
    unit.add(_inventory(_group("a", 1.0), _group("b", 2.0), guard_lock_missing=3))

    settled = unit.settle(Reason.LEASE_HELD)

    assert not settled.candidates, "nothing is offered"
    assert settled.preserved == {Reason.LEASE_HELD: 2, Reason.GUARD_LOCK_MISSING: 3}, (
        "the veto, and the mark"
    )


def test_units_follow_their_first_group_and_stay_whole() -> None:
    """Unit-batched order: a younger group can precede an older one elsewhere."""
    first, second = "/w/one/target", "/w/two/target"
    groups = (
        _group("late", 40.0, first),
        _group("early", 10.0, first),
        _group("between", 20.0, second),
        _group("tie-profile", 20.0, first, profile="release"),
        _group("b", 30.0, second),
        _group("a", 30.0, second),
    )

    ordered = selection.unit_batched(
        groups, {Path(first): Path("/w/one"), Path(second): Path("/w/two")}
    )

    assert [group.hash for group in ordered] == [
        "early",
        "tie-profile",
        "late",
        "between",
        "a",
        "b",
    ], "one unit's groups stay together, oldest first"


def test_targets_of_one_unit_interleave_by_age_then_path() -> None:
    """Within a unit the sort runs across targets, component by component."""
    unit = Path("/w")
    targets = ("/w/a/target", "/w/a-b/target")
    groups = tuple(_group("x", 5.0, target) for target in reversed(targets))

    ordered = selection.unit_batched(groups, dict.fromkeys(map(Path, targets), unit))

    assert [str(group.target) for group in ordered] == list(targets), "a before a-b"


def test_the_layout_settles_a_tie_of_one_hash() -> None:
    """The same hash in both layouts of one profile is two groups."""
    legacy = _group("x", 5.0)
    per_unit = dataclasses.replace(legacy, layout=GroupLayout.PER_UNIT)
    unit = {legacy.target: Path("/w")}

    ordered = selection.unit_batched((per_unit, legacy), unit)

    assert ordered == (legacy, per_unit), "legacy before per-unit, whichever came"


def test_a_planned_record_carries_the_estimate_and_no_reason() -> None:
    """A preview plans a group; it never completes or removes anything."""
    (record,) = selection.planned((_group("x", 1.0),))

    assert (record.state, record.reason, record.estimated_bytes) == (
        GroupState.PLANNED,
        None,
        10,
    ), "planned, at its logical size"
