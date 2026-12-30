"""Bounded custody diagnostics follow failure boundaries without exposing rights.

Inject failures at the custodian's phase boundaries and check what the
operator sees. The successful path checks the severity of routine events.
"""

import dataclasses as dc
import socket
from pathlib import Path
from unittest import mock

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
        lease_custody,
        "receive_scope_or_close_rights",
        lambda *_: None if phase == "arm" else 42,
    )
    monkeypatch.setattr(
        lease_custody, "_fence", fail if phase == "fence" else lambda *_: []
    )
    monkeypatch.setattr(lease_custody, "_wait_for_empty", lambda *_: None)
    monkeypatch.setattr(
        lease_custody, "_remove_fences", fail if phase == "remove" else lambda *_: None
    )

    if phase == "arm":
        _run_watch(process, armed=False)
        assert messages == ["arm-rejected"], "a rejected arm must be distinguishable"
    else:
        with pytest.raises(OSError, match="fixture"):
            _run_watch(process, armed=phase == "remove")
        assert messages[-1] == (
            "fence-failed" if phase == "fence" else "fence-removal-failed"
        ), "the failure category must name the failed phase"


def _run_watch(process: CustodyProcess, *, armed: bool = True) -> None:
    """Use a real control transport for the isolated phase diagnostics."""
    control, peer = socket.socketpair()
    with peer:
        try:
            with control:
                lease_custody._watch(control, Path("/fixture"), (), process)
        finally:
            assert peer.recv(10) == (b"armed" if armed else b""), (
                "only a published fence permits an acknowledgement"
            )


def test_successful_custody_never_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    """An ordinary arm, drain and release must not page operators."""
    import syslog

    from rust_cleanup import custody_diagnostics

    records: list[tuple[int, str]] = []

    def capture(priority: int, line: str) -> None:
        """Observe the actual severity and payload passed to syslog."""
        records.append((priority, line))

    monkeypatch.setattr(syslog, "syslog", capture)
    monkeypatch.setattr(lease_custody, "receive_scope_or_close_rights", lambda *_: 42)
    monkeypatch.setattr(lease_custody, "_fence", lambda *_: [])
    monkeypatch.setattr(lease_custody, "_wait_for_empty", lambda *_: None)
    monkeypatch.setattr(lease_custody, "_remove_fences", lambda *_: None)
    custody_diagnostics.record("offer-accepted")
    _run_watch(dc.replace(PROCESS, report=custody_diagnostics.record))
    assert records == [
        (syslog.LOG_INFO, f"lease custody operation=custody outcome={event}")
        for event in ("offer-accepted", "armed", "scope-empty", "fences-removed")
    ], "the successful lifecycle is informational"
    custody_diagnostics.record("preparation-cleanup-complete")
    assert records[-1][0] == syslog.LOG_INFO, (
        "successful preparation cleanup is routine"
    )
    custody_diagnostics.record("fork-failed")
    assert records[-1] == (
        syslog.LOG_WARNING,
        "lease custody operation=custody outcome=fork-failed",
    ), "failed custody startup still warns"


def test_one_process_reporter_observes_scope_and_preparation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same reporter observes uncertain scope reads and failed preparation."""
    messages: list[str] = []
    readings = iter([b"unknown\n", b"populated 0\n"])
    sync = mock.Mock(side_effect=[None, OSError("fixture sync failure")])
    kernel = dc.replace(
        PROCESS.kernel,
        sync_directory=sync,
        read_events=lambda _: next(readings),
        sleep=lambda _: None,
    )
    process = dc.replace(PROCESS, kernel=kernel, report=messages.append)
    monkeypatch.setattr(lease_custody, "receive_scope_or_close_rights", lambda *_: 42)
    control, peer = socket.socketpair()
    with control, peer:
        lease_custody._watch(control, Path("/fixture"), (), process)
        with pytest.raises(OSError, match="fixture sync failure"):
            lease_custody._watch(control, Path("/fixture"), (), process)
    assert messages == [
        "armed",
        "scope-unknown",
        "scope-empty",
        "fences-removed",
        "preparation-cleanup-complete",
        "fence-failed",
    ], "all stages use the process reporter in lifecycle order"
