"""Independent accounting checks for the fixed plan and its outcomes (3.2.2)."""

import collections.abc as cabc
import dataclasses
from pathlib import Path
from unittest import mock

import pytest
from attempt_support import stub
from hypothesis import example, given
from hypothesis import strategies as st
from test_combined_properties import _group, _record

from rust_cleanup.artefact_contracts import GroupCounts, GroupDisposition
from rust_cleanup.artefact_preview import ArtefactPreview
from rust_cleanup.artefact_reporting import project
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.artefact_vocabulary import GroupState as State
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_execution import GroupExecution
from rust_cleanup.pressure import Mode


def _plan(*records: GroupDisposition) -> ArtefactPreview:
    """Freeze one slot per supplied outcome, including unsupported modes.

    Returns
    -------
    ArtefactPreview
        The groups before any refusals or member removals during execution.
    """
    return ArtefactPreview(
        planned=tuple(_record(r.group, State.PLANNED) for r in records),
        judged_at=1.0,
    )


def test_real_and_preview_use_separate_populations() -> None:
    """Five terminal records, three earlier refusals and one excluded slot."""
    refused = _record(_group("/c"), State.PRESERVED)
    records = (
        _record(_group("/a"), State.COMPLETED, 2),
        _record(_group("/a", layout=GroupLayout.LEGACY), State.COMPLETED, 1),
        _record(_group("/b"), State.FAILED, 1),
        dataclasses.replace(refused, reason=Reason.REMOVAL_FAILED),
        _record(_group("/c", profile="release"), State.PRESERVED),
    )
    frozen = dataclasses.replace(
        _plan(*records, _record(_group("/critical"), State.PLANNED)),
        preserved={Reason.ACTIVE_BUILD: 2, Reason.BATCH_GROUP_CAP: 1},
        skipped_entries=7,
        unexamined={Reason.INVENTORY_UNAVAILABLE: 1},
        estimated_bytes=4000,
        disabled_mounts=((Path("/kept"), Reason.ATIME_DISABLED),),
    )
    preview = project(frozen)
    real = project(frozen, records, outside_mode=1)

    assert preview.counts == GroupCounts(6, 0, 0, 0, 0, 4), (
        "preview changed terminal counts"
    )
    assert (preview.initially_planned, preview.outside_mode) == (6, 0), (
        "preview lost planned positions"
    )
    assert preview.preserved == 3, "preview changed planning vetoes"
    assert real.counts == GroupCounts(0, 2, 1, 2, 4, 2), "terminal counts diverged"
    assert (real.initially_planned, real.outside_mode) == (5, 1), (
        "inactive mode entered the plan"
    )
    assert real.preserved == 5, "planning and execution vetoes must add"
    for tally in (preview, real):
        assert tally.planning_preserved == frozen.preserved, "planning reasons changed"
        assert tally.unexamined == frozen.unexamined, "unexamined targets lost"
        assert tally.skipped_entries == 7, "unknown entries lost"
        assert tally.disabled_mounts == frozen.disabled_mounts, "mount evidence lost"


def test_planning_histograms_are_snapshots_even_without_attempts() -> None:
    """A caller changing the source mappings must leave the tally unchanged."""
    kept = {Reason.LEASE_HELD: 3}
    unknown = {Reason.INVENTORY_UNAVAILABLE: 2}
    frozen = ArtefactPreview(preserved=kept, unexamined=unknown, judged_at=1.0)
    tally = project(frozen, ())
    kept.clear()
    unknown.clear()

    assert tally.counts == GroupCounts(0, 0, 0, 0, 0, 0), (
        "empty execution gained outcomes"
    )
    assert tally.preserved == 3, "planning veto count mutated"
    assert not isinstance(tally.planning_preserved, cabc.MutableMapping), (
        "planning reasons are mutable"
    )
    assert not isinstance(tally.unexamined, cabc.MutableMapping), (
        "missing evidence is mutable"
    )
    assert tally.planning_preserved == {Reason.LEASE_HELD: 3}, (
        "planning vetoes aliased source"
    )
    assert tally.unexamined == {Reason.INVENTORY_UNAVAILABLE: 2}, (
        "unexamined targets aliased source"
    )


def _affected_count(history: list[tuple[str, str, int]]) -> int:
    """Count touched targets directly from the generated labels.

    Returns
    -------
    int
        A failed removal touches a target only with confirmed progress.
    """
    touched = {
        path
        for path, label, paths in history
        if label == "completed" or (label == "failed" and paths)
    }
    return len(touched)


@given(
    history=st.lists(
        st.tuples(
            st.sampled_from(["/a", "/b", "/c"]),
            st.sampled_from(["completed", "failed", "preserved", "outside"]),
            st.integers(0, 4),
        ),
        max_size=12,
    ),
    kept=st.integers(0, 1000),
)
@example(history=[("/a", "failed", 2), ("/a", "failed", 1)], kept=0)
@example(history=[("/a", "outside", 3)], kept=4)
@example(history=[], kept=0)
def test_projection_counts_only_dispatched_groups(
    history: list[tuple[str, str, int]], kept: int
) -> None:
    """Sample interleaved slots and tally their input labels independently."""
    groups = [_group(path, digit=f"{i:x}") for i, (path, _, _) in enumerate(history)]
    frozen = ArtefactPreview(
        planned=tuple(_record(group, State.PLANNED) for group in groups),
        preserved={Reason.ACTIVE_BUILD: kept},
        judged_at=1.0,
    )
    records = tuple(
        _record(group, State(label), 0 if label == "preserved" else paths)
        for group, (_, label, paths) in zip(groups, history, strict=True)
        if label != "outside"
    )
    labels = [label for _, label, _ in history]
    outside = labels.count("outside")
    tally = project(frozen, records, outside_mode=outside)
    removed = sum(n for _, label, n in history if label in {"completed", "failed"})
    assert tally.counts == GroupCounts(
        0,
        labels.count("completed"),
        labels.count("failed"),
        labels.count("preserved"),
        removed,
        _affected_count(history),
    ), "terminal counts differ from generated history"
    assert tally.initially_planned == len(history) - outside, (
        "plan includes inactive modes"
    )
    assert tally.outside_mode == outside, "inactive mode tally differs"
    assert tally.preserved == kept + labels.count("preserved"), "veto count differs"
    assert project(frozen).counts.affected_retained_targets == len({
        path for path, _, _ in history
    }), "preview must count distinct targets"


def test_real_outcomes_require_distinct_identities() -> None:
    """Two outcomes for one identity cannot fill two different slots."""
    done = _record(_group("/a"), State.COMPLETED, 1)
    other = _record(_group("/b"), State.PRESERVED)
    with pytest.raises(ValueError, match="more than one disposition"):
        project(_plan(done, other), (done, _record(done.group, State.FAILED)))


def test_preview_refuses_terminal_states() -> None:
    """The preview cannot include a group already attempted."""
    done = _record(_group("/a"), State.COMPLETED, 1)
    with pytest.raises(ValueError, match="preview state"):
        project(ArtefactPreview(planned=(done,), judged_at=1.0))


def test_real_projection_refuses_planned_states() -> None:
    """A planning record cannot stand in for an unreported outcome."""
    frozen = _plan(_record(_group("/a"), State.PLANNED))
    with pytest.raises(ValueError, match="planned state"):
        project(frozen, frozen.planned)


@pytest.mark.parametrize("slots", [0, 2])
def test_terminal_count_must_match_the_supported_slots(slots: int) -> None:
    """Both an interrupted prefix and a surplus record are incomplete accounts."""
    done = _record(_group("/a"), State.COMPLETED, 1)
    plan = _plan(done, _record(_group("/b"), State.PRESERVED)) if slots else _plan()
    with pytest.raises(ValueError, match="terminal count"):
        project(plan, (done,))


@pytest.mark.parametrize("outside", [-1, 2])
def test_excluded_count_stays_within_the_plan(outside: int) -> None:
    """Only a subset of planned slots can be outside the supported modes."""
    done = _record(_group("/a"), State.COMPLETED, 1)
    with pytest.raises(ValueError, match="outside mode"):
        project(_plan(done), (), outside_mode=outside)


def test_preview_keeps_every_mode() -> None:
    """Only a real run partitions supported and unsupported slots."""
    slot = _record(_group("/a"), State.PLANNED)
    with pytest.raises(ValueError, match="outside mode"):
        project(_plan(slot), outside_mode=1)


@pytest.mark.parametrize("change", ["intact", "substitute", "swap", "omit", "extra"])
def test_only_executable_positions_reach_the_terminal_report(change: str) -> None:
    """Equal hashes cannot substitute a profile, target or other device."""
    current = stub(
        diagnostics=stub(identity="here", selected_mode=Mode.NORMAL),
        usage_failed=False,
        watermark=None,
    )
    other = stub(
        diagnostics=stub(identity="there", selected_mode=Mode.CRITICAL, usage_after=95),
        usage_failed=False,
        watermark=90,
    )
    first = _record(_group("/one"), State.COMPLETED, 1)
    second = _record(_group("/one", profile="release"), State.FAILED, 1)
    third = _record(_group("/two"), State.PRESERVED)
    outside = _record(_group("/other"), State.COMPLETED, 1)
    fixed = stub(
        filesystems=(current, other),
        preview=_plan(first, outside, second, third),
        targets={
            Path("/one"): stub(filesystem="here"),
            Path("/two"): stub(filesystem="here"),
            Path("/other"): stub(filesystem="there"),
        },
    )
    execution = GroupExecution(fixed, mock.Mock(), mock.Mock())
    stream = {
        "intact": (first, second, third),
        "substitute": (outside, second, third),
        "swap": (second, first, third),
        "omit": (first, second),
        "extra": (first, second, third, outside),
    }[change]

    def dispatch(_plan: object, positions: cabc.Sequence[GroupDisposition]) -> None:
        """Supply a controlled terminal stream after checking the partition."""
        assert [p.group for p in positions] == [
            first.group,
            second.group,
            third.group,
        ], "wrong partition"
        execution.records.extend(stream)

    with mock.patch.object(execution, "_dispatch", dispatch):
        if change != "intact":
            with pytest.raises(ValueError, match="terminal position"):
                execution.reclaim_groups(current)
            return
        execution.reclaim_groups(current)

    def finish(_plan: object, positions: cabc.Sequence[GroupDisposition]) -> None:
        """Dispatch the other partition independently."""
        assert [p.group for p in positions] == [outside.group], "wrong second partition"
        execution.records.append(outside)

    with mock.patch.object(execution, "_dispatch", finish):
        execution.reclaim_groups(other)
    result = execution.terminal_projection()
    assert result["group_records"] == (*stream, outside), "changed stream"
    assert result["artefact_report"].outside_mode == 0, "excluded pressure"
