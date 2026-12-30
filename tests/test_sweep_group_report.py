"""Check the public sweep result against independently visible file outcomes."""

import typing as typ

import pytest
from test_artefact_preview import _sweep, _target, make_group

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.usefixtures("isolate_xdg")
def test_a_missing_lock_is_reported_before_execution(tmp_path: Path) -> None:
    """A retained planning refusal never becomes an attempted removal."""
    target = _target(tmp_path, "kept")
    make_group(target)
    (target / "debug/.cargo-lock").unlink()
    preview = _sweep(tmp_path).artefacts
    assert preview is not None, "no inventory"
    assert sum(preview.preserved.values()) == 1, preview

    outcome = _sweep(tmp_path, dry_run=False, prune_groups=True)
    assert tuple(outcome) == (1, 0), outcome
    assert not outcome.group_records, "an attempt escaped planning"
    assert outcome.artefacts is None, "real run exposed a preview"
    tally = outcome.artefact_report
    assert tally is not None, "planning refusal lost"
    assert tally.planning_preserved == preview.preserved, tally
    assert tally.preserved == 1, tally
    assert tally.initially_planned == tally.counts.preserved == 0, tally


@pytest.mark.usefixtures("isolate_xdg")
def test_real_pressure_preserves_the_plan_without_claiming_progress(
    tmp_path: Path,
) -> None:
    """Until pressure dispatch, distinguish unsupported positions from outcomes."""
    target = _target(tmp_path, "recent")
    make_group(target)
    outcome = _sweep(
        tmp_path, dry_run=False, prune_groups=True, usage_getter=lambda _: 99.0
    )
    assert outcome.unresolved_pressure, outcome
    assert tuple(outcome) == (1, 0), outcome
    tally = outcome.artefact_report
    assert tally is not None, "no inventory"
    assert tally.outside_mode == 1, tally
    assert tally.initially_planned == 0, tally
    assert not outcome.group_records, outcome
    assert tally.counts.completed_member_paths == 0, tally


@pytest.mark.usefixtures("isolate_xdg")
def test_no_selection_differs_from_an_empty_inventory(tmp_path: Path) -> None:
    """An empty preview differs from an ordinary whole-only run."""
    (tmp_path / "root").mkdir()
    empty = _sweep(tmp_path)
    assert empty.artefact_report is not None, empty
    assert not empty.artefact_report.initially_planned, empty
    disabled = _sweep(tmp_path, dry_run=False)
    assert disabled.artefact_report is None, disabled
    assert tuple(empty) == tuple(disabled) == (0, 0), disabled
