"""Trap fixture teardown calls before exercising harmless owned process groups."""

import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fixed fixture timeout type.
import typing as typ
from unittest import mock

import cargo_witness_group_cases as group_cases
import cargo_witness_holding as holding
import cargo_witness_process as fixture
import cargo_witness_support as support
import pytest
from bounded_worker import run as run_worker

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def process(monkeypatch: pytest.MonkeyPatch) -> mock.Mock:
    """Provide an explicit fake child with every group signal trapped.

    Returns
    -------
    unittest.mock.Mock
        A live unreaped child shape; no command or signal can reach the host.
    """
    selected = mock.Mock(pid=123, returncode=None)
    selected.communicate.configure_mock(return_value=(b"", None))
    monkeypatch.setattr(os, "killpg", selected.group_signal)
    selected.original_descriptor.configure_mock(return_value=321)
    monkeypatch.setattr(os, "pidfd_open", selected.original_descriptor)
    monkeypatch.setattr(os, "close", selected.close_pidfd)
    monkeypatch.setattr(signal, "pidfd_send_signal", selected.child_signal)
    monkeypatch.setattr(os, "waitid", mock.Mock(return_value=None))
    monkeypatch.setattr(os, "getpgid", mock.Mock(return_value=123))
    monkeypatch.setattr(signal, "getsignal", mock.Mock(return_value=signal.SIG_DFL))
    return selected


def test_stop_bounds_communication_and_reaps_the_direct_child(
    process: mock.Mock,
) -> None:
    """A live owned group is stopped before bounded communication can reap it."""
    support._stop(process)
    process.group_signal.assert_called_once_with(123, signal.SIGKILL)
    assert process.communicate.call_args.kwargs.get("timeout", 0) > 0, (
        "teardown communication has no finite deadline"
    )


@pytest.mark.parametrize(
    "loss", ["competing", "automatic", "unknown-wait", "other-group"]
)
def test_stop_refuses_lost_child_authority(
    process: mock.Mock,
    monkeypatch: pytest.MonkeyPatch,
    loss: str,
) -> None:
    """Unavailable ownership or an uncontrolled disposition cannot grant a signal."""
    match loss:
        case "automatic":
            monkeypatch.setattr(
                signal, "getsignal", mock.Mock(return_value=signal.SIG_IGN)
            )
        case "other-group":
            monkeypatch.setattr(os, "getpgid", mock.Mock(return_value=456))
        case _:
            errors = {"competing": ChildProcessError, "unknown-wait": AttributeError}
            monkeypatch.setattr(
                os, "waitid", mock.Mock(side_effect=errors[loss]("unavailable"))
            )
    with pytest.raises(RuntimeError, match="child"):
        support._stop(process)
    process.group_signal.assert_not_called()
    process.original_descriptor.assert_not_called()
    process.child_signal.assert_not_called()


def test_interrupt_reaped_leader_preserves_both_failures(process: mock.Mock) -> None:
    """Popen may reap during an interrupt; a stored PGID then grants no authority."""
    process.returncode = 0
    original = KeyboardInterrupt("original interruption")
    try:
        raise original
    except KeyboardInterrupt:
        with pytest.RaisesGroup(KeyboardInterrupt, RuntimeError) as caught:
            support._stop(process)
    assert caught.value.exceptions[0] is original, "teardown hid the interruption"
    process.group_signal.assert_not_called()


def test_post_signal_timeout_closes_only_owned_pipes_and_reports_failure(
    process: mock.Mock,
) -> None:
    """An escaped pipe holder stays a failed witness, even after direct-child wait."""
    process.communicate.configure_mock(
        side_effect=subprocess.TimeoutExpired("fixture", 1)
    )
    with pytest.raises(subprocess.TimeoutExpired):
        support._stop(process)
    process.stdout.close.assert_called_once_with()
    assert process.wait.call_args.kwargs.get("timeout", 0) > 0, (
        "direct-child reaping has no finite deadline"
    )


def test_watched_step_failure_uses_group_cleanup(
    process: mock.Mock,
    tmp_path: Path,
) -> None:
    """A lock-observation failure cannot leave a compiler blocked on its FIFO."""
    process.poll.configure_mock(return_value=None)
    crate = mock.Mock(path=tmp_path)
    crate.start.configure_mock(return_value=process)
    failure = mock.Mock(side_effect=ValueError("observation failed"))
    with pytest.raises(ValueError, match="observation failed"):
        holding._watched(crate, ["build"], failure)
    process.kill.assert_not_called()
    process.group_signal.assert_called_once_with(123, signal.SIGKILL)


@pytest.mark.parametrize("case", ["live", "exited", "pipe", "interrupt", "competing"])
def test_real_fixture_group_ownership_and_independent_deadline(case: str) -> None:
    """Real groups stop only before reaping; original pidfds own fallback cleanup."""
    evidence = run_worker(group_cases.run, seconds=12, arguments=(case,))
    assert isinstance(evidence, dict), (
        "the fixed group worker returned malformed evidence"
    )
    receipt = typ.cast("dict[str, object]", evidence)
    assert receipt["leader_reaped"] is True, "the original group leader was not reaped"
    if case != "live":
        assert receipt["observation_unreaped"] is True, (
            "the non-reaping observation consumed its child"
        )
    if case in {"interrupt", "competing"}:
        assert receipt["group_signals"] == 0, (
            "lost authority granted a late group signal"
        )
        assert receipt["teardown_failed"] is True, (
            "lost authority became a successful witness"
        )
    else:
        assert receipt["group_signals"] == 1, "the owned group was not stopped"
        assert receipt["teardown_failed"] is False, "the owned group stop was refused"
    if case in {"pipe", "interrupt"}:
        assert receipt["leaf_reaped"] is True, "the adopted pipe holder was not reaped"
    if case == "interrupt":
        assert receipt["communicate_interrupted"] is True, (
            "the actual communicate was not interrupted"
        )
        assert receipt["leader_reaped_by_communicate"] is True, (
            "the intended Popen reaping case was missed"
        )
        assert receipt["original_preserved"] is True, (
            "teardown hid the original real interruption"
        )


@pytest.mark.parametrize(
    "failure", [PermissionError, ProcessLookupError, TypeError, KeyboardInterrupt]
)
def test_group_signal_failure_preserves_the_original_error(
    process: mock.Mock,
    failure: type[BaseException],
) -> None:
    """Expected, unexpected and interrupted teardown all retain the original error."""
    process.group_signal.configure_mock(side_effect=failure("group signal refused"))
    original = ValueError("original observation")
    try:
        raise original
    except ValueError:
        with pytest.RaisesGroup(ValueError, failure) as caught:
            support._stop(process)
    assert caught.value.exceptions[0] is original, "group stop hid the original failure"
    process.child_signal.assert_called_once_with(321, signal.SIGKILL)
    process.communicate.assert_called_once()
    process.stdout.close.assert_called_once()
    process.wait.assert_called_once()
    process.close_pidfd.assert_called_once_with(321)


def test_successfully_reaped_child_grants_no_late_group_signal(
    process: mock.Mock,
) -> None:
    """Normal command completion grants no authority over a remembered group ID."""
    process.returncode = 0
    support._stop(process)
    process.group_signal.assert_not_called()
    process.communicate.assert_not_called()


def test_witness_start_bounds_compiler_jobs_before_starting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fixed mock launcher sees one compiler job and controlled child handling."""
    process = mock.Mock()
    launch = mock.Mock(return_value=process)
    prepare = mock.Mock()
    monkeypatch.setattr(support.subprocess, "Popen", launch)
    monkeypatch.setattr(support, "prepare", prepare)
    toolchain = support.Toolchain(
        "fixture", tmp_path / "cargo", tmp_path / "rustc", "host"
    )
    crate = support.Crate(tmp_path, toolchain)
    assert crate.start(["build"]) is process, "the fixed mock launch was bypassed"
    prepare.assert_called_once_with()
    assert launch.call_args.kwargs["env"].get("CARGO_BUILD_JOBS") == "1", (
        "the witness can launch unbounded compiler jobs"
    )
    assert launch.call_args.kwargs["start_new_session"], (
        "the child does not own its group"
    )


@pytest.mark.parametrize(
    "fault", ["acquisition", "child-signal", "pidfd-close", "close", "wait"]
)
def test_signal_recovery_attempts_later_stages_after_an_earlier_failure(
    process: mock.Mock,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """A failed original-handle action cannot skip owned pipes or bounded wait."""
    process.group_signal.configure_mock(side_effect=PermissionError("group"))
    match fault:
        case "acquisition":
            monkeypatch.setattr(
                os, "pidfd_open", mock.Mock(side_effect=OSError("pidfd"))
            )
        case "child-signal":
            process.child_signal.configure_mock(side_effect=KeyboardInterrupt("child"))
        case "pidfd-close":
            process.close_pidfd.configure_mock(side_effect=OSError("descriptor"))
        case "close":
            process.stdout.close.configure_mock(side_effect=OSError("pipe"))
        case "wait":
            process.wait.configure_mock(
                side_effect=subprocess.TimeoutExpired("child", 1)
            )
    expected = {
        "acquisition": OSError,
        "child-signal": KeyboardInterrupt,
        "pidfd-close": OSError,
        "close": OSError,
        "wait": subprocess.TimeoutExpired,
    }
    with pytest.RaisesGroup(PermissionError, expected[fault], flatten_subgroups=True):
        fixture.stop(process)
    process.stderr.close.assert_called_once()
    process.wait.assert_called_once()
    if fault != "acquisition":
        process.close_pidfd.assert_called_once_with(321)


def test_real_group_refusal_recovers_the_child_before_fallback() -> None:
    """Actual original-child stop/reaping is observed before test-only custody."""
    evidence = run_worker(group_cases.run, seconds=12, arguments=("signal-failure",))
    assert isinstance(evidence, dict), "missing real refusal evidence"
    receipt = typ.cast("dict[str, object]", evidence)
    assert receipt["teardown_failed"] is True, "group refusal appeared successful"
    assert receipt["returncode"] == -signal.SIGKILL, "alarm supplied retirement"
    assert receipt["group_signals"] == 1, "group refusal was not reached"
    assert receipt["helper_pipes_closed"] is True, "only fallback closed pipes"


def test_original_pidfd_zero_is_closed_after_the_group_attempt(
    process: mock.Mock,
) -> None:
    """Descriptor zero is an owned handle, rather than absent recovery evidence."""
    process.original_descriptor.configure_mock(return_value=0)
    fixture.stop(process)
    process.close_pidfd.assert_called_once_with(0)
