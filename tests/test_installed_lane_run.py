"""Check installed qualification stages, refusal ordering and failure custody.

Directed ports exercise installed_lane_run while real private evidence files
show which stages completed or remained unavailable. The source histories do
not substitute for the independently verified hosted native success path.
"""

# Construct/serialize known test documents; all parsing uses defusedxml.
import json
import os
import tomllib
import typing as typ
from unittest import mock
from xml.etree.ElementTree import tostring  # ruff: ignore[suspicious-xml-etree-import] - construct/serialize only

import installed_lane_admission as admission
import installed_lane_evidence as evidence
import installed_lane_failure as failures
import installed_lane_protocol as protocol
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

    def refuse(*_: object, **__: object) -> None:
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
    monkeypatch.setattr(admission, "survey", lambda *args, **kwargs: {"hosting": {}})
    monkeypatch.setattr(evidence, "ensure_task", lambda *args, **kwargs: task)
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
    control = protocol.missing_terminal(tostring(_junit()))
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


def test_preflight_records_evidence_without_preparing_a_subject(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The external survey phase writes only its declared preflight boundary."""
    task = tmp_path / "evidence"
    task.mkdir()
    clock = mock.Mock(return_value=2000)
    survey = mock.Mock(return_value={"hosting": {"run_id": "123"}, "started_at": 1999})
    area = mock.Mock(return_value=task)
    prepare = mock.Mock(side_effect=AssertionError("preflight prepared native subject"))
    monkeypatch.setattr(admission, "survey", survey)
    monkeypatch.setattr(evidence, "ensure_task", area)
    monkeypatch.setattr(subjects, "prepare", prepare)
    assert lane.record_preflight("a" * 40, {}, clock=clock) == task, (
        "wrong evidence task"
    )
    survey.assert_called_once_with(lane.ROOT, {}, "a" * 40, clock=clock)
    area.assert_called_once_with(lane.ROOT, "a" * 40, {"run_id": "123"}, clock=clock)
    assert {path.name for path in task.iterdir()} == {"preflight.json"}, (
        "preflight crossed phase boundary"
    )
    prepare.assert_not_called()


def test_changed_post_subject_cannot_reach_retirement_or_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real post-verification refuses a changed subject before physical retirement."""
    subject = mock.Mock(
        verify=mock.Mock(
            side_effect=[
                {"wheel_pins": ["before"]},
                {"wheel_pins": ["changed"]},
            ]
        )
    )
    monkeypatch.setattr(lane, "_controls", lambda *_: None)
    monkeypatch.setattr(lane, "_native", lambda *_: (0, [], {}))
    retire = mock.Mock(side_effect=AssertionError("changed subject was retired"))
    monkeypatch.setattr(lane, "_retire", retire)
    with pytest.raises(ValueError, match="subject changed"):
        lane._qualify(
            subject,
            tmp_path,
            {},
            native_budget=lambda: admission.require_native_budget(
                2000, clock=lambda: 2000
            ),
        )
    retire.assert_not_called()
    assert not (tmp_path / "result.json").exists(), "changed subject published success"


def test_failed_retirement_cannot_publish_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A verified result remains incomplete when the actual retirement stage fails."""
    subject = mock.Mock(verify=mock.Mock(return_value={"wheel_pins": ["same"]}))
    subject.source, subject.runtime = "a" * 40, "b" * 40
    subject.digest = "c" * 64
    monkeypatch.setattr(lane, "_controls", lambda *_: None)
    monkeypatch.setattr(lane, "_native", lambda *_: (0, [], {}))
    failure = OSError("owned retirement refusal")
    retire = mock.Mock(side_effect=failure)
    monkeypatch.setattr(lane, "_retire", retire)
    with pytest.raises(OSError, match="owned retirement refusal") as caught:
        lane._qualify(
            subject,
            tmp_path,
            {},
            native_budget=lambda: admission.require_native_budget(
                2000, clock=lambda: 2000
            ),
        )
    assert caught.value is failure, "retirement failure changed"
    retire.assert_called_once()
    assert not (tmp_path / "result.json").exists(), (
        "failed retirement published success"
    )


def test_failure_recording_refusal_keeps_the_primary_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failure evidence adds a bounded note instead of replacing cancellation."""
    error = KeyboardInterrupt("owned cancellation")
    monkeypatch.setattr(
        failures, "record", mock.Mock(side_effect=OSError("disk refusal"))
    )
    failures.record_failure(tmp_path, tmp_path, error)
    assert error.__notes__ == ["Failure evidence could not be written: OSError"], (
        "recording uncertainty lost"
    )


def test_evidence_lease_uses_the_injected_wall_clock(tmp_path: Path) -> None:
    """Lease dates are deterministic and rejoining cannot refresh another lease."""
    root = tmp_path / "checkout"
    root.mkdir()
    hosting = {"run_id": "123", "attempt": "1"}
    task = evidence.ensure_task(root, "a" * 40, hosting, clock=lambda: 1_800_000_000)
    first = (task / "scratch.toml").read_bytes()
    lease = tomllib.loads(first.decode())
    assert lease["created_at"] == "2027-01-15T08:00:00+00:00", (
        "lease ignored explicit time"
    )
    assert lease["expires_at"] == "2027-01-17T08:00:00+00:00", "lease expiry changed"
    assert (
        evidence.ensure_task(root, "a" * 40, hosting, clock=lambda: 1_900_000_000)
        == task
    ), "attempt changed"
    assert (task / "scratch.toml").read_bytes() == first, (
        "rejoin silently renewed the lease"
    )


def test_budget_is_checked_after_controls_and_before_native_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Slow controls cannot consume finalization time unnoticed by the late check."""
    events = []
    subject = mock.Mock(verify=mock.Mock(return_value={"wheel_pins": ["same"]}))
    monkeypatch.setattr(lane, "_controls", lambda *_: events.append("controls"))
    native = mock.Mock(side_effect=AssertionError("native ran after budget exhaustion"))
    monkeypatch.setattr(lane, "_native", native)

    def exhausted() -> None:
        """Run the real admission predicate at the declared late boundary."""
        events.append("budget")
        admission.require_native_budget(2000, clock=lambda: 3200)

    with pytest.raises(ValueError, match="setup exhausted"):
        lane._qualify(subject, tmp_path, {}, native_budget=exhausted)
    assert events == ["controls", "budget"], "budget check moved before controls"
    native.assert_not_called()
