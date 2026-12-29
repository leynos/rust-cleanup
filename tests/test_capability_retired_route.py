"""Refuse retired bare-host capability dispatch before any real fixture work."""

from pathlib import Path
from unittest import mock

import pytest
from installed_capture import captured, python_command


@pytest.mark.parametrize("phase", ["capability", "publish-capability"])
def test_actual_cli_refuses_the_retired_host_route(phase: str) -> None:
    """Direct phase selection cannot restore the retired real-host fixture."""
    from cuprum import ExecutionContext

    root = Path(__file__).parents[1]
    result = captured(
        python_command()(
            str(root / "tests/installed_qualification.py"),
            "--source",
            "a" * 40,
            "--phase",
            phase,
        ),
        ExecutionContext(cwd=root, env={"QUALIFICATION_MODE": "capability"}),
        seconds=5,
    )
    assert result.exit_code != 0, "retired host qualification succeeded"
    assert "bare-host capability disabled; use the Podman pilot" in (
        result.stderr or ""
    ), "the CLI did not reach the explicit host-route refusal"


@pytest.mark.parametrize("phase", ["execute", "publish"])
def test_direct_driver_refuses_before_constructing_commands(
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
) -> None:
    """Neither direct dispatch nor publication can grant a real execution port."""
    import managed_capability as capability

    trap = mock.Mock(side_effect=AssertionError("retired host dispatcher reached"))
    monkeypatch.setattr(capability, "Commands", trap)
    monkeypatch.setattr(capability, "_prepare_fixture", trap)
    monkeypatch.setattr(capability.wheel, "_revision", trap)
    with pytest.raises(ValueError, match="bare-host capability disabled"):
        getattr(capability, phase)("a" * 40, {"QUALIFICATION_MODE": "capability"})
    trap.assert_not_called()
