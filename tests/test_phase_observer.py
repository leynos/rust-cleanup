"""Qualify phase_observer through an isolated real-removal source schedule.

Launch phase_probe.py in bounded pytest children with owned synthetic process
roots. Compare physical controls, full-key factory/audit correspondence and an
independent quiet path. Mutation and child-isolation controls distinguish
observer failures from product outcomes; no native Cargo result is implied.
"""

import dataclasses
import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - bounded owned child.
import sys
import typing as typ
from pathlib import Path

import pytest
import relisting_support
from conftest import InactiveBuilds
from phase_observer import Observer, check_listing_budget, check_origins, group_key

from rust_cleanup import CleanupRun, active_build
from rust_cleanup.artefact_vocabulary import GroupLayout

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_CHILD = Path(__file__).with_name("phase_probe.py")
_PARENT_PYTEST = frozenset({
    "PYTEST_ADDOPTS",
    "PYTEST_XDIST_WORKER",
    "PYTEST_XDIST_WORKER_COUNT",
    "PYTEST_CURRENT_TEST",
})


def _run(root: Path, layout: GroupLayout, mode: str = "observe") -> dict:
    """Return the child receipt, whose process owns its permanent audit hook.

    Returns
    -------
    dict
        The bounded source witness, never a native Cargo receipt.
    """
    child_base = root.with_name(root.name + ".pytest")
    assert not os.path.lexists(child_base), "a fresh owned child temp root is required"
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv.
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-s",
            "-n",
            "0",
            f"--basetemp={child_base}",
            str(_CHILD),
        ],
        env={
            **{
                name: value
                for name, value in os.environ.items()
                if name not in _PARENT_PYTEST
            },
            "RUST_CLEANUP_PHASE_ROOT": str(root),
            "RUST_CLEANUP_PHASE_LAYOUT": layout.value,
            "RUST_CLEANUP_PHASE_MODE": mode,
        },
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    reports = [
        line.removeprefix("PHASE_REPORT ")
        for line in result.stdout.splitlines()
        if line.startswith("PHASE_REPORT ")
    ]
    assert len(reports) == 1, result.stdout
    report = json.loads(reports[0])
    assert report["layout"] == layout.value, "child fixture layout changed"
    check_origins(_CHILD, report["origins"])
    return report


def _protected(seen: dict) -> None:
    """Require the physical positive and protected controls, independently."""
    for field, message in (
        ("first_removed", "positive removal failed"),
        ("last_unchanged", "newly busy member protection failed"),
    ):
        assert seen[field], message
    assert {field: seen[field] for field in ("states", "reasons")} == {
        "states": ["completed", "preserved"],
        "reasons": [None, "active-build"],
    }, seen


def _attributed(seen: dict) -> None:
    """Compare call reports with independently audited process enumerations."""
    _placed(seen, "observed")

    assert seen["inventories"] == {"first/target": 1, "last/target": 1}, (
        "ordinary inventory attribution"
    )
    assert {
        name: seen[name] for name in ("uncertain", "process_listings", "snapshots")
    } == {"uncertain": 0, "process_listings": 3, "snapshots": 3}, seen
    assert seen["group_snapshots"] == [1, 1], seen
    assert seen["group_entry_reads"][0] == 0, seen
    assert seen["group_entry_reads"][1] > 0, seen
    assert seen["released_targets"] == ["first/target", "last/target"], (
        "independent guard checks missing"
    )
    placed = seen["placement"]
    assert placed["opening_process"] == 1, placed
    assert placed["group_process"] == [1, 1], "group process audit placement"
    assert set(placed["inventory_targets"]) == {"first/target", "last/target"}, placed
    assert all(value > 0 for value in placed["inventory_targets"].values()), placed
    assert all(value > 0 for value in placed["group_targets"]), placed
    _keyed_counts(seen)


def _keyed_counts(seen: dict) -> None:
    """Compare full identities and factory/scan counts with the fixture declaration."""
    expected = [
        [place + "/target", "debug", seen["layout"], relisting_support.HASH]
        for place in ("first", "last")
    ]
    assert [row["key"] for row in seen["outcomes"]] == expected, (
        "outcome full-key correspondence"
    )
    assert [row["key"] for row in seen["groups"]] == expected, (
        "phase full-key correspondence"
    )
    assert seen["factories"] == 3, "factory calls differ from underlying scans"
    fields = "held factory snapshot_attempts snapshots process_listings"
    for field in fields.split():
        assert [row[field] for row in seen["groups"]] == [1, 1], (
            f"group {field} attribution"
        )
    assert len({row["last_used"] for row in seen["outcomes"]}) == 1, (
        "planned fixture ages differ"
    )


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("mode", ["cancel-observer", "cancel-attempt"])
def test_cancellation_restores_adapters_and_releases_real_guards(
    tmp_path: Path, layout: GroupLayout, mode: str
) -> None:
    """Both interruption boundaries retain the original object and all payloads."""
    seen = _run(tmp_path / "case", layout, mode)
    assert seen["cancelled"], seen
    assert seen["first_unchanged"], seen
    assert seen["last_unchanged"], seen
    assert seen["released_targets"] == ["first/target", "last/target"], (
        "independent guard checks missing"
    )


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_fresh_group_checks_observe_a_process_that_appears_later(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """The default selector reaches fresh real detector code at each attempt."""
    seen = _run(tmp_path / "case", layout)
    _protected(seen)
    _attributed(seen)


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_observation_adds_no_target_listing(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Independent audit series agree on equivalent fresh fixtures."""
    observed = _run(tmp_path / "observed", layout)
    quiet = _run(tmp_path / "quiet", layout, "quiet")
    _protected(observed)
    _protected(quiet)
    assert quiet["inventories"] == {}, "quiet path retained inventory wrappers"
    assert quiet["groups"] == [], "quiet path retained attempt wrappers"
    assert quiet["snapshots"] == 0, "quiet path retained snapshot observation"
    _same_listings(observed, quiet)
    baseline = 60 if layout is GroupLayout.LEGACY else 49
    for name, report in (("observed", observed), ("quiet", quiet)):
        check_listing_budget(
            tmp_path / name / "roots",
            report["target_listings"],
            baseline,
            report["samples"],
        )


def _placed(report: dict, side: str) -> None:
    """Require complete audit evidence before attribution or series comparison."""
    assert not report["unplaced"], side + " audit includes unplaced events"


def _same_listings(observed: dict, quiet: dict) -> None:
    """Compare independent audit series from measured and unwrapped fixtures."""
    for side, report in (("observed", observed), ("quiet", quiet)):
        _placed(report, side)
    for field, problem in (
        ("target_listings", "added a traversal"),
        ("process_listings", "changed process enumeration"),
    ):
        assert observed[field] == quiet[field], "observation " + problem


@pytest.mark.parametrize("side", ["observed", "quiet"])
def test_unplaced_events_refuse_an_otherwise_equal_comparison(side: str) -> None:
    """Equal retained counts cannot establish completeness after lost placement."""
    reports = {
        name: {
            "unplaced": [],
            "target_listings": {"target/debug": 1},
            "process_listings": 3,
        }
        for name in ("observed", "quiet")
    }
    _same_listings(reports["observed"], reports["quiet"])
    reports[side]["unplaced"] = ["os.scandir"]
    with pytest.raises(AssertionError, match=side + " audit includes unplaced events"):
        _same_listings(reports["observed"], reports["quiet"])


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_an_observer_only_walk_is_rejected_by_the_independent_comparator(
    tmp_path: Path,
    layout: GroupLayout,
) -> None:
    """A wrapper's extra traversal cannot hide in the separate quiet path."""
    observed = _run(tmp_path / "observed", layout, "extra-walk")
    quiet = _run(tmp_path / "quiet", layout, "quiet")
    _protected(observed)
    _protected(quiet)
    with pytest.raises(AssertionError, match="observation added a traversal"):
        _same_listings(observed, quiet)


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("lost", ["key", "factory"])
def test_directed_correspondence_rejects_lost_identity_or_factory_count(
    tmp_path: Path,
    layout: GroupLayout,
    lost: str,
) -> None:
    """Challenge the projection with a copy of an otherwise qualified real row."""
    seen = _run(tmp_path / "case", layout)
    _protected(seen)
    _attributed(seen)
    if lost == "key":
        seen["groups"][0]["key"][0] = "last/target"
        message = "phase full-key correspondence"
    else:
        seen["groups"][0]["factory"] = 0
        message = "group factory attribution"
    with pytest.raises(AssertionError, match=message):
        _attributed(seen)


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("mode", ["cached", "drop", "drop-audit"])
def test_actual_cached_or_dropped_work_fails_its_acceptance_assertion(
    tmp_path: Path, layout: GroupLayout, mode: str
) -> None:
    """A real factory mutation differs from a lost observation record."""
    seen = _run(tmp_path / "case", layout, mode)
    check: cabc.Callable[[dict], None] = _protected if mode == "cached" else _attributed
    if mode == "cached":
        assert seen["first_removed"], "cached control lacks a real positive removal"
        assert seen["last_removed"], (
            "cached control must actually remove the newly busy group"
        )
    message = {
        "cached": "newly busy",
        "drop": "ordinary inventory attribution",
        "drop-audit": "group process audit placement",
    }[mode]
    with pytest.raises(AssertionError, match=message):
        check(seen)
    if mode != "cached":
        _protected(seen)


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_both_groups_are_eligible_without_the_new_process(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """No protected result can pass merely because the second group was ineligible."""
    seen = _run(tmp_path / "case", layout, "no-process")
    assert seen["states"] == ["completed", "completed"], seen
    assert seen["first_removed"], seen
    assert seen["last_removed"], "known second-group members remain"
    assert seen["released_targets"] == ["first/target", "last/target"], (
        "independent guard checks missing"
    )


def test_default_factory_selects_fresh_snapshots_and_preserves_injection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default selection and the synthetic data adapter are distinct obligations."""
    detectors = [InactiveBuilds(), InactiveBuilds()]
    calls = iter(detectors)

    def snapshot() -> InactiveBuilds:
        """Return the next independent detector.

        Returns
        -------
        InactiveBuilds
            The scripted detector identity.
        """
        return next(calls)

    monkeypatch.setattr(active_build.ProcActiveBuildDetector, "snapshot", snapshot)
    run = CleanupRun()
    factory = active_build.active_build_factory(run)
    assert factory is snapshot, "default selection bypassed the snapshot method"
    assert factory() is detectors[0], "the opening detector changed"
    assert factory() is detectors[1], "default checks cached the opening detector"
    fixed = dataclasses.replace(run, active_build_detector=detectors[0])
    assert active_build.active_build_factory(fixed)() is detectors[0], (
        "fixed injection changed"
    )
    explicit = dataclasses.replace(fixed, detector_factory=lambda: detectors[1])
    assert active_build.active_build_factory(explicit)() is detectors[1], (
        "factory precedence changed"
    )


def test_attribution_keys_distinguish_every_identity_component(tmp_path: Path) -> None:
    """A genuine group's hash does not merge targets, profiles or grammars."""
    target = tmp_path / "target"
    relisting_support.write_unit(target, GroupLayout.LEGACY)
    (group,) = relisting_support.planned(target, relisting_support.invocation())
    keys = {
        group_key(
            dataclasses.replace(
                group, target=place, profile=profile, layout=layout, hash=unit_hash
            )
        )
        for place in (group.target, tmp_path / "other/target")
        for profile in (group.profile, group.profile.with_name("release"))
        for layout in GroupLayout
        for unit_hash in (group.hash, "f" * 16)
    }
    assert len(keys) == 16, "a full identity component was omitted"


def test_overflow_and_exception_restore_the_original_phase(tmp_path: Path) -> None:
    """No truncated or misattributed row can silently qualify."""
    observer = Observer(tmp_path / "roots", tmp_path / "processes")
    observer.events = 20_000
    with (
        pytest.raises(AssertionError, match="overflow"),
        observer.during("group", ("owned",)),
    ):
        observer.note("factory")
    assert observer.phase == ("planning", ()), "phase leaked after an error"
    assert not observer.calls, "overflow published a partial operation count"
    observer.events = 0
    observer.active = True
    observer.hook("os.listdir", (object(),))
    assert observer.unplaced == ["os.listdir"], "unplaced intent disappeared"
    with pytest.raises(AssertionError, match="path overflow"):
        observer.hook("os.listdir", ("/" + "x" * 4097,))


def test_nested_pytest_cannot_remove_a_parent_selected_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inherited pytest options cannot select the child runner's cleanup root."""
    forbidden = tmp_path / "parent-controlled"
    forbidden.mkdir()
    marker = forbidden / "parent-sentinel"
    marker.write_bytes(b"owned parent fixture")
    original = marker.stat()
    fallback = tmp_path / "owned-fallback"
    fallback.mkdir()
    monkeypatch.setenv("PYTEST_DEBUG_TEMPROOT", str(fallback))
    monkeypatch.setenv("PYTEST_ADDOPTS", f"--basetemp={forbidden}")
    seen = _run(tmp_path / "case", GroupLayout.LEGACY)
    _protected(seen)
    assert seen["harness"]["basetemp"] == str(tmp_path / "case.pytest"), (
        "child basetemp changed"
    )
    assert seen["harness"]["inherited_addopts"] is None, (
        "inherited pytest options leaked"
    )
    assert marker.exists(), "the child removed a parent-selected directory"
    assert os.path.samestat(original, marker.stat()), "the child replaced the sentinel"
    assert marker.read_bytes() == b"owned parent fixture", (
        "the child changed the sentinel"
    )
