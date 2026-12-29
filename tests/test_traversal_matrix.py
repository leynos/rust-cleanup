"""Compare actual source traversal paths with the fixture's declared mode matrix."""

import collections
import copy
from pathlib import Path

import pytest
from traversal_child import run_probe
from traversal_contract import attributed, listing_delta, same_listings

from rust_cleanup.artefact_vocabulary import GroupLayout


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("operation", ["off", "preview", "mutate"])
def test_declared_modes_reach_actual_whole_and_group_work(
    tmp_path: Path, layout: GroupLayout, operation: str
) -> None:
    """Physical controls distinguish real successful removals from quiet no-ops."""
    seen = run_probe(tmp_path / "case", layout.value, "observe:" + operation)
    assert seen["scanned"] == 3, "declared whole plan changed"
    assert seen["deleted"] == 2, "declared whole plan changed"
    physical = seen["physical"]
    assert physical["retained_exists"], "recent target was removed whole"
    assert physical["survivor_atimes_unchanged"], (
        "observation refreshed judged file times"
    )
    assert physical["all_unchanged"] is (operation == "preview"), (
        "preview mutated output"
    )
    assert physical["cold_removed"] is (operation != "preview"), (
        "whole positive did not run"
    )
    assert physical["fallback_removed"] is (operation != "preview"), (
        "fallback positive did not run"
    )
    assert physical["retained_unchanged"] is (operation != "mutate"), (
        "retained output changed"
    )
    assert physical["group_removed"] is (operation == "mutate"), (
        "group positive did not run"
    )
    assert seen["groups"] == (["completed"] if operation == "mutate" else []), (
        "terminal outcomes changed"
    )
    attributed(seen)


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("operation", ["off", "preview", "mutate"])
def test_quiet_fresh_fixture_has_equal_listing_totals_and_outcomes(
    tmp_path: Path, layout: GroupLayout, operation: str
) -> None:
    """The independent audit still observes an unwrapped equivalent invocation."""
    observed = run_probe(tmp_path / "observed", layout.value, "observe:" + operation)
    quiet = run_probe(tmp_path / "quiet", layout.value, "quiet:" + operation)
    attributed(observed)
    assert not quiet["scopes"], "quiet path kept observation wrappers"
    assert not quiet["calls"], "quiet path kept observation wrappers"
    same_listings(observed, quiet)


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_unavailable_generation_evidence_has_its_own_enrolment_row(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """A first verification can succeed even when enrolment lacks identity evidence."""
    seen = run_probe(tmp_path / "case", layout.value, "observe:mutate:unavailable")
    attributed(seen)
    assert seen["physical"]["group_removed"], (
        "identity omission made group witness vacuous"
    )


@pytest.mark.parametrize("defect", ["drop-whole", "drop-fallback", "mislabel", "shift"])
def test_placement_controls_reject_changed_records_without_changing_the_walk(
    tmp_path: Path, defect: str
) -> None:
    """An otherwise qualified real row cannot hide dropped or misplaced phases."""
    original = run_probe(tmp_path / "case", "legacy", "observe:mutate")
    attributed(original)
    changed = copy.deepcopy(original)
    scopes = changed["scopes"]
    phase = "whole" if defect == "drop-whole" else "survey"
    scope = next(s for s in scopes if s["lineage"][-1][0] == phase)
    if defect.startswith("drop-"):
        scopes.remove(scope)
        message = "declared phase count correspondence"
    elif defect == "mislabel":
        scope["lineage"][-1][1][0] = original["targets"]["retained"]
        message = "target scope contains a foreign traversal|fallback attributed"
    else:
        scope["end"] = scope["start"]
        message = (
            "required target scope lost its raw interval|"
            "missing or misplaced parent interval"
        )
    assert changed["raw"] == original["raw"], "control changed the actual workload"
    assert changed["physical"] == original["physical"], (
        "control changed the actual workload"
    )
    with pytest.raises(AssertionError, match=message):
        attributed(changed)


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_extra_inventory_crosses_the_counted_boundary_for_only_one_target(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """An actual extra walk changes both the chosen call count and its raw paths."""
    normal = run_probe(tmp_path / "normal", layout.value, "observe:mutate")
    extra = run_probe(tmp_path / "extra", layout.value, "extra:mutate")
    attributed(normal)
    # The directed observation label is normalized only for the unchanged
    # matrix oracle; the child performed the extra actual counted traversal.
    extra["mode"] = "observe:mutate"
    with pytest.raises(AssertionError, match="declared phase count correspondence"):
        attributed(extra)
    inventories = [
        s["lineage"][-1][1][0]
        for s in extra["scopes"]
        if s["lineage"][-1][0] == "inventory"
    ]
    assert inventories.count(extra["targets"]["retained"]) == 2, (
        "chosen target was not walked twice"
    )
    assert all(
        inventories.count(extra["targets"][role]) == 1 for role in ("cold", "fallback")
    ), "extra traversal escaped its selected target"
    delta = listing_delta(normal, extra)
    assert delta, "extra counted inventory did not add raw work"
    assert all(amount > 0 for amount in delta.values()), (
        "extra inventory lost existing raw work"
    )
    assert all(
        Path(path).is_relative_to("roots/retained/target") for _, path in delta
    ), "extra inventory audit delta escaped its chosen target"
    assert extra["physical"] == normal["physical"], (
        "control changed reclamation outcomes"
    )
    with pytest.raises(AssertionError, match="added or removed a traversal"):
        same_listings(normal, extra)


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize(
    ("mode", "exception"), [("cancel", "KeyboardInterrupt"), ("error", "ValueError")]
)
def test_held_group_interruption_preserves_identity_and_releases_actual_guards(
    tmp_path: Path, layout: GroupLayout, mode: str, exception: str
) -> None:
    """An interruption after real acquisition preserves payload and unwinds ports."""
    seen = run_probe(tmp_path / "case", layout.value, mode + ":mutate")
    assert seen["exception_identity"], "original interruption replaced"
    assert seen["exception"] == exception, "original interruption replaced"
    assert seen["physical"]["retained_unchanged"], "interrupted group lost payload"
    assert seen["physical"]["cold_removed"], "whole positives did not run"
    assert seen["physical"]["fallback_removed"], "whole positives did not run"
    assert any(
        name == "held-interruption" and count == 1
        for _, _, name, count in seen["calls"]
    ), "interruption did not hold real guards"
    failed = [scope for scope in seen["scopes"] if scope["error"] == exception]
    assert {s["lineage"][-1][0] for s in failed} == {"group", "revalidation"}, (
        "failed scope lineage lost"
    )


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_disabled_access_time_evidence_preserves_the_partial_candidate(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Explicit source mount input cannot disable whole-target positive controls."""
    seen = run_probe(tmp_path / "case", layout.value, "disabled:mutate")
    attributed(seen)
    physical = seen["physical"]
    assert physical["cold_removed"], "whole TTL became dependent on group atime"
    assert physical["fallback_removed"], "whole TTL became dependent on group atime"
    assert physical["retained_unchanged"], "disabled evidence removed group"
    assert not physical["group_removed"], "disabled evidence removed group"
    assert physical["survivor_atimes_unchanged"], "preserved evidence was refreshed"


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_constant_reader_baseline_isolates_the_ordinary_planning_walks(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Changed activity input may alter cleanup; its planning delta stays explicit."""
    normal = run_probe(tmp_path / "normal", layout.value, "observe:off")
    baseline = run_probe(tmp_path / "baseline", layout.value, "constant:off")
    attributed(normal)
    assert baseline["deleted"] == 3, (
        "constant-reader control did not change eligibility"
    )
    assert not baseline["physical"]["retained_exists"], (
        "constant-reader control did not change eligibility"
    )
    assert not any(s["lineage"][-1][0] == "inventory" for s in baseline["scopes"]), (
        "baseline retained ordinary inventory"
    )

    def paths(report: dict, events: list) -> collections.Counter:
        """Normalize only this fixture's root, preserving every listing intent.

        Returns
        -------
        collections.Counter
            Per-event relative target directory counts before whole attempts.
        """
        root = Path(report["targets"]["cold"]).parent.parent
        return collections.Counter(
            (event, Path(path).relative_to(root).as_posix())
            for event, path in events
            if Path(path).is_relative_to(root)
        )

    def planning(report: dict) -> collections.Counter:
        """Cut at the first actual whole check, not a remembered duration.

        Returns
        -------
        collections.Counter
            Independent raw listing prefix before all physical whole removals.
        """
        first = min(
            s["start"] for s in report["scopes"] if s["lineage"][-1][0] == "whole"
        )
        return paths(report, report["raw"][:first])

    inventory = collections.Counter()
    for scope in normal["scopes"]:
        if scope["lineage"][-1][0] == "inventory":
            inventory.update(
                paths(normal, normal["raw"][scope["start"] : scope["end"]])
            )
    delta = planning(normal)
    delta.subtract(planning(baseline))
    assert inventory, "constant-reader planning delta contains unexplained traversals"
    assert delta == inventory, (
        "constant-reader planning delta contains unexplained traversals"
    )


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_late_busy_whole_cannot_refill_a_selectable_sibling_group(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """A frozen wider-unit veto has competing and independent positive controls."""
    seen = run_probe(tmp_path / "case", layout.value, "veto:mutate")
    assert len(seen["selectable"]) == 2, "sibling eligibility control missing"
    assert seen["frozen_groups"] == 0, "whole invalidation refilled partial plan"
    assert seen["groups"] == [], "whole invalidation refilled partial plan"
    assert all(seen["physical"].values()), (
        "shared-unit protection or independent removal failed"
    )
    assert seen["whole_activity_targets"] == [seen["positive"]], (
        "busy early exit replaced successful activity recheck"
    )
    wholes = [s for s in seen["scopes"] if s["lineage"][-1][0] == "whole"]
    assert {s["lineage"][-1][1][0] for s in wholes} == {
        seen["cold"],
        seen["positive"],
    }, "whole attempts were not reached"


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("mode", ["fallback", "marker", "normal-read"])
def test_group_evidence_reaches_full_fallback_veto_or_normal_read_preservation(
    tmp_path: Path, layout: GroupLayout, mode: str
) -> None:
    """A metadata-free retained target changes only its declared evidence route."""
    seen = run_probe(tmp_path / "case", layout.value, mode + ":mutate")
    physical = seen["physical"]
    assert physical["cold_removed"], "whole positives did not run"
    assert physical["fallback_removed"], "whole positives did not run"
    assert physical["retained_exists"], "recent target removed whole"
    assert physical["group_removed"] is (mode != "normal-read"), (
        "partial evidence policy changed"
    )
    if mode == "normal-read":
        assert seen["noatime_refusals"], "the actual no-atime flag was not refused"
        assert set(seen["normal_reads"]) == {seen["targets"]["retained"]}, (
            "actual normal-read notice list lost"
        )
        assert physical["retained_unchanged"], "renewed evidence reached removal"
        assert not seen["groups"], "renewed evidence reached removal"
    else:
        assert not seen["normal_reads"], "unrefused reads claimed renewed evidence"
        kinds = [s["lineage"][-1][0] for s in seen["scopes"]]
        assert kinds.count("survey") == (7 if mode == "marker" else 8), (
            "fallback stage count correspondence"
        )
        assert kinds.count("veto") == int(mode == "marker"), (
            "changed marker skipped structural veto"
        )
        assert physical["survivor_atimes_unchanged"], (
            "fallback observation refreshed judged times"
        )


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_actual_incomplete_discovery_preserves_every_target(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Real directory permission refusal cannot turn partial discovery into work."""
    seen = run_probe(tmp_path / "case", layout.value, "incomplete:mutate")
    assert seen["discovery_failed"], "unreadable target was silently accepted"
    assert seen["scanned"] < 3, "unreadable target was silently accepted"
    assert seen["deleted"] == 0, "incomplete discovery reclaimed output"
    assert not seen["groups"], "incomplete discovery reclaimed output"
    assert seen["physical"]["all_unchanged"], "incomplete scan changed any payload"
    kinds = [s["lineage"][-1][0] for s in seen["scopes"]]
    assert kinds.count("discovery") == kinds.count("root") == 1, (
        "actual failed scan was not reached"
    )
    assert not set(kinds) & {"inventory", "whole", "group", "enrolment"}, (
        "failed discovery reached later phases"
    )


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_live_shared_lease_refuses_the_group_before_its_attempt(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """A held descriptor protects an otherwise eligible group with real positives."""
    seen = run_probe(tmp_path / "case", layout.value, "refuse:mutate")
    assert seen["physical"]["retained_unchanged"], "held lease lost group payload"
    assert not seen["groups"], "held lease lost group payload"
    assert seen["physical"]["cold_removed"], "independent whole positives did not run"
    assert seen["physical"]["fallback_removed"], (
        "independent whole positives did not run"
    )
    assert not any(s["lineage"][-1][0] == "group" for s in seen["scopes"]), (
        "known busy unit reached a group attempt"
    )


def test_unexpected_child_fault_is_not_relabelled_as_a_directed_exception(
    tmp_path: Path,
) -> None:
    """The refusal packet retains the real original error class and diagnostic."""
    import json

    home = tmp_path / "case"
    with pytest.raises(AssertionError, match="probe failed"):
        run_probe(home, "legacy", "unexpected:mutate")
    failure = json.loads((home / "failure.json").read_text())
    assert failure["exception"] == "OSError", "controller replaced the original fault"
    assert failure["arguments"] == ["owned unexpected traversal fault"], (
        "original diagnostic changed"
    )
