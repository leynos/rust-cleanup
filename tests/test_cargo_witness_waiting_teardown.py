"""Failure histories reach the actual waiting caller without executing Cargo."""

import contextlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - timeout type only.
import typing as typ
from unittest import mock

import cargo_witness_waiting_cases as cases
import pytest
import test_cargo_witness_running as waiting
from bounded_worker import run as run_worker
from test_cargo_witness_teardown import process as process

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@pytest.mark.parametrize(
    "fault", ["observation", "timeout", "lost", "refused", "normal"]
)
def test_waiting_caller_owns_every_exit(
    process: mock.Mock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Normal, failed and failed-cleanup exits preserve lock and child ownership."""
    locked = [False]

    @contextlib.contextmanager
    def held(_names: object) -> cabc.Generator[None]:
        """Track only this fake lock boundary.

        Yields
        ------
        None
            An explicitly held observation interval.
        """
        locked[0] = True
        try:
            yield
        finally:
            locked[0] = False

    def communicate(*, timeout: float) -> tuple[bytes, None]:
        """Complete the normal case after releasing locks.

        Returns
        -------
        tuple
            Fixed output, without launching a process.
        """
        assert not locked[0], "communication ran under locks"
        assert timeout > 0, "communication has no deadline"
        process.returncode = 0
        return b"", None

    original: Exception = ValueError("observation failed")
    observation = mock.Mock(return_value=(True, b"waiting"))
    expected: contextlib.AbstractContextManager
    match fault:
        case "normal":
            process.communicate.configure_mock(side_effect=communicate)
            expected = contextlib.nullcontext()
        case "timeout":
            original = subprocess.TimeoutExpired("owned", 0.05)
            process.communicate.configure_mock(side_effect=[original, (b"", None)])
            expected = pytest.raises(subprocess.TimeoutExpired)
        case _:
            observation.configure_mock(side_effect=original)
            match fault:
                case "lost":
                    monkeypatch.setattr(os, "getpgid", mock.Mock(return_value=456))
                    expected = pytest.RaisesGroup(ValueError, RuntimeError)
                case "refused":
                    process.group_signal.configure_mock(
                        side_effect=PermissionError("refused")
                    )
                    expected = pytest.RaisesGroup(ValueError, PermissionError)
                case _:
                    expected = pytest.raises(ValueError, match="observation failed")
    with (
        cases.arranged(process, tmp_path, observation),
        mock.patch.object(waiting, "held", held),
        expected as caught,
    ):
        cases.invoke()
    process.kill.assert_not_called()
    signals = {"normal": [], "lost": []}.get(fault, [mock.call(123, signal.SIGKILL)])
    assert process.group_signal.call_args_list == signals, "unexpected group signal"
    if fault != "normal":
        _assert_failure(caught, original, fault)
        assert process.wait.call_args.kwargs["timeout"] > 0, "unbounded reap"


def _assert_failure(
    caught: pytest.ExceptionInfo[BaseException] | None, original: Exception, fault: str
) -> None:
    """Check only the waiting caller's original and cleanup exception identities."""
    assert caught is not None, "the expected error was not observed"
    actual = caught.value
    if fault in {"lost", "refused"}:
        assert isinstance(actual, BaseExceptionGroup), "cleanup error was hidden"
        assert actual.exceptions[0] is original, "original error was hidden"
    else:
        assert actual is original, "teardown replaced the original error"


@pytest.mark.parametrize("fault", ["observation", "timeout", "nested"])
def test_real_waiting_failure_retires_descendant_before_fallback(fault: str) -> None:
    """Actual owned pipe holders die by SIGKILL before independent fixture cleanup."""
    evidence = run_worker(cases.run, seconds=12, arguments=(fault,))
    assert isinstance(evidence, dict), "the worker returned no retirement receipt"
    receipt = typ.cast("dict[str, object]", evidence)
    expected = "ValueError" if fault == "observation" else "TimeoutExpired"
    assert receipt.get("error") == (None if fault == "nested" else expected), (
        "the intended fault was not reached"
    )
    assert receipt["caller_reaped_leader"], "caller left its original leader unreaped"
    assert receipt["caller_closed_pipes"], "caller left its owned pipes open"
    assert receipt["caller_killed_descendant"], "caller did not kill its pipe holder"
    assert receipt["leader_reaped"], "fallback left the leader"
    assert receipt["leaf_reaped"], "fallback left the descendant"
