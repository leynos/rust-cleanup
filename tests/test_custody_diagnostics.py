"""Bounded custody diagnostics follow failure boundaries without exposing rights."""

import dataclasses as dc
import socket
from pathlib import Path

import pytest
from fault_support import fail_with_os_error

from rust_cleanup import lease_custody
from rust_cleanup.custody_process import PROCESS, CustodyProcess


@pytest.mark.parametrize("phase", ["arm", "fence", "remove"])
def test_custody_reports_the_failed_phase(
    monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    """Every failure leaves a distinguishable fixed operation category."""
    messages: list[str] = []
    process = dc.replace(PROCESS, report=messages.append)

    fail = fail_with_os_error("fixture sync failure")

    monkeypatch.setattr(
        lease_custody, "_received_scope", lambda *_: None if phase == "arm" else 42
    )
    monkeypatch.setattr(
        lease_custody, "_fence", fail if phase == "fence" else lambda *_: []
    )
    monkeypatch.setattr(lease_custody, "_wait_for_empty", lambda *_: None)
    monkeypatch.setattr(
        lease_custody, "_remove_fences", fail if phase == "remove" else lambda *_: None
    )

    if phase == "arm":
        _run_watch(process)
        assert messages == ["arm-rejected"], "a rejected arm must be distinguishable"
    else:
        with pytest.raises(OSError, match="fixture"):
            _run_watch(process)
        assert messages[-1] == (
            "fence-failed" if phase == "fence" else "fence-removal-failed"
        ), "the failure category must name the failed phase"


def _run_watch(process: CustodyProcess) -> None:
    """Use a real control transport for the isolated phase diagnostics."""
    control, peer = socket.socketpair()
    with control, peer:
        lease_custody._watch(control, Path("/fixture"), (), process)
