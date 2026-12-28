"""Exercise controller failure histories without invoking native Cargo."""

# Construct/serialize known test documents; all parsing uses defusedxml.
import json
import os
import typing as typ
from xml.etree.ElementTree import tostring  # ruff: ignore[suspicious-xml-etree-import] - construct/serialize only

import installed_lane_admission as admission
import installed_lane_evidence as evidence
import installed_lane_run as lane
import installed_lane_subject as subjects
import pytest
from cuprum import ExecutionContext
from test_installed_lane_results import _junit

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_refused_admission_never_reaches_preparation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A host refusal precedes packaging, fixture isolation and native lookup."""
    reached = []

    def refuse(*_: object) -> None:
        """Inject an initial physical-host refusal.

        Raises
        ------
        ValueError
            The explicit managed-device refusal, before preparation.
        """
        message = "managed host device present"
        raise ValueError(message)

    monkeypatch.setattr(admission, "survey", refuse)
    monkeypatch.setattr(subjects, "prepare", lambda *args: reached.append(args))
    with pytest.raises(ValueError, match="managed host device"):
        lane.execute("a" * 40, {})
    assert not reached, (
        "A host refusal precedes packaging, fixture isolation and native lookup"
    )


@pytest.mark.parametrize("interrupted", [False, True])
def test_preparation_failure_preserves_stage_and_original_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, interrupted: bool
) -> None:
    """No generic cancellation is reported as complete descendant retirement."""
    task = tmp_path / "evidence"
    task.mkdir(mode=0o700)
    (task / "preflight.json").write_text("{}")
    build = tmp_path / "build"
    build.mkdir()
    stage = build / "installed-acceptance.failure"
    stage.mkdir(mode=0o700)
    case = stage / "case-preserved"
    case.mkdir()
    (case / "sentinel").write_text("keep")
    error = KeyboardInterrupt() if interrupted else ValueError("package refused")

    def fail(*_: object) -> None:
        """Record the owned stage before the injected preparation failure."""
        lane.record(
            task / "stage.json",
            {
                "stage": str(stage),
                "identity": subjects.wheel.identity(stage),
            },
        )
        raise error

    monkeypatch.setattr(lane, "ROOT", tmp_path)
    monkeypatch.setattr(admission, "survey", lambda *args: {"hosting": {}})
    monkeypatch.setattr(evidence, "area", lambda *args: task)
    monkeypatch.setattr(subjects, "prepare", fail)
    with pytest.raises(type(error)) as caught:
        lane.execute("a" * 40, {})
    assert caught.value is error, (
        "No generic cancellation is reported as complete descendant retirement"
    )
    result = json.loads((task / "failure.json").read_text())
    assert result["exception"] == type(error).__name__, (
        "No generic cancellation is reported as complete descendant retirement"
    )
    assert result["retirement"]["remaining_case_names"] == ["case-preserved"], (
        "No generic cancellation is reported as complete descendant retirement"
    )
    assert (
        result["retirement"]["descendant_retirement"] == "not established after failure"
    ), "No generic cancellation is reported as complete descendant retirement"
    assert (case / "sentinel").read_text() == "keep", (
        "No generic cancellation is reported as complete descendant retirement"
    )


def test_dropped_actual_result_control_cannot_accept_its_input() -> None:
    """The copied successful JUnit loses a required identity and must refuse."""
    control = lane._negative_result(tostring(_junit()))
    assert control["control"] == "missing-actual-terminal", (
        "The copied successful JUnit loses a required identity and must refuse"
    )
    assert control["removed_name"] in lane.results.EXPECTED, (
        "The copied successful JUnit loses a required identity and must refuse"
    )


def test_passing_stdout_is_emitted_once_by_the_actual_pytest_capture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The lane's exact -rP choice preserves passing receipts without duplication."""
    test = tmp_path / "test_receipt.py"
    test.write_text(
        'def test_receipt():\n    print("recovery-receipt unique-owned-marker")\n'
    )
    task = tmp_path / "evidence"
    task.mkdir(mode=0o700)
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("PYTEST_")
    }
    environment["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    # xdist is explicitly loaded because the fixed lane always specifies -n0.
    environment["PYTEST_PLUGINS"] = "xdist.plugin"
    monkeypatch.setattr(lane.results, "CONTROL_SELECTORS", (str(test),))
    status = lane._pytest(
        ExecutionContext(cwd=tmp_path, env=environment),
        task,
        "controls",
        tmp_path / "child-base",
    )
    assert status == 0, (
        "The lane's exact -rP choice preserves passing receipts without duplication"
    )
    text = (task / "controls.log").read_text()
    assert text.splitlines().count("recovery-receipt unique-owned-marker") == 1, (
        "The lane's exact -rP choice preserves passing receipts without duplication"
    )
    assert (task / "controls.xml").is_file(), (
        "The lane's exact -rP choice preserves passing receipts without duplication"
    )
