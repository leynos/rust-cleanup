"""Test compiler-free creation diagnostics using only disposable local children.

The process observations are diagnostic evidence, never account ownership or
descendant-retirement authority. No command here invokes sudo or useradd.
"""

import os
import select
import time
import types
import typing as typ
from unittest import mock

import checked_run
import managed_creation_diagnostic as diagnostic
import pytest
from cuprum import ExecutionContext, current_context, observe
from installed_capture import python_command

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cuprum import CommandResult, ExecEvent, SafeCmd


@pytest.fixture(autouse=True)
def _no_creation_observer_leak() -> cabc.Generator[None]:
    """Check observer restoration even when a diagnostic control fails.

    Yields
    ------
    None
        While the case owns its observer changes.
    """
    baseline = (current_context().observe_hooks, current_context().before_hooks)
    yield
    assert (
        current_context().observe_hooks,
        current_context().before_hooks,
    ) == baseline, "creation observer context leaked"


@pytest.mark.parametrize("failed", [False, True], ids=["sample", "observer-error"])
def test_deadline_observation_precedes_cancellation_and_cannot_replace_it(
    tmp_path: Path, *, failed: bool
) -> None:
    """A true live child is sampled before termination; observer failure still fails."""
    marker = tmp_path / "child"
    command = python_command()(
        "-I",
        "-c",
        "import os,sys,time; from pathlib import Path; "
        "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(10)",
        str(marker),
    )
    observed = []

    def sample() -> None:
        """Sample this test-owned child, then optionally fail the observation.

        Raises
        ------
        RuntimeError
            When this control requests an observation failure.
        """
        descriptor = os.pidfd_open(int(marker.read_text(encoding="ascii")))
        try:
            poller = select.poll()
            poller.register(descriptor, select.POLLIN)
            observed.append(poller.poll(0))
        finally:
            os.close(descriptor)
        if failed:
            raise RuntimeError

    began = time.monotonic()
    with pytest.raises(TimeoutError):
        checked_run.run_without_output(
            command,
            context=ExecutionContext(cwd=tmp_path),
            timeout=0.5,
            before_timeout=sample,
        )
    assert observed == [[]], "the observation missed the original live child"
    assert time.monotonic() - began < 0.5 + checked_run.ALLOWANCE + 2, (
        "diagnostics extended the deadline"
    )
    with pytest.raises(ProcessLookupError):
        os.kill(int(marker.read_text(encoding="ascii")), 0)


def _short_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shorten only the test's diagnostic entry point, retaining actual cancellation."""

    def bounded(
        command: SafeCmd,
        *,
        context: ExecutionContext,
        timeout: float,
        before_timeout: cabc.Callable[[], None],
    ) -> CommandResult:
        """Use the actual exit-only helper with this test's small wall budget.

        Returns
        -------
        CommandResult
            The actual child status after the shortened test deadline.
        """
        assert timeout == 20, "the actual creation deadline changed"
        return checked_run.run_without_output(
            command, context=context, timeout=0.2, before_timeout=before_timeout
        )

    monkeypatch.setattr(diagnostic, "run_without_output", bounded)


def test_real_no_output_observer_never_constructs_a_stream_consumer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Large newline-free output goes to DEVNULL despite the internal event hook."""
    import importlib

    subprocess_module = importlib.import_module("cuprum.sh")
    forbidden = mock.Mock(side_effect=AssertionError("stream consumer constructed"))
    monkeypatch.setattr(subprocess_module, "_run_subprocess_with_streams", forbidden)
    command = python_command()(
        "-I",
        "-c",
        "import os,time; time.sleep(.05); "
        "[(os.write(1,b'x'*1024**2),os.write(2,b'y'*1024**2)) for _ in range(4)]",
    )
    collector = diagnostic.CreationObservation(command.argv_with_program)
    monkeypatch.setattr(
        diagnostic, "CreationObservation", mock.Mock(return_value=collector)
    )
    closed = mock.Mock(wraps=os.close)
    isolated_os = types.SimpleNamespace(**vars(os))
    isolated_os.close = closed
    monkeypatch.setattr(diagnostic, "os", isolated_os)
    observation = {}
    result = diagnostic.creation(command, ExecutionContext(cwd=tmp_path), observation)
    assert result.exit_code == 0, "actual discarded command failed"
    assert observation["status"] == 0, "actual discarded command status was lost"
    assert set(observation) == {"status", "preconditions"}, (
        "successful evidence retained diagnostics"
    )
    conditions = observation["preconditions"]
    assert set(conditions) == {"version", "loop", "watcher"}, (
        "watcher evidence has unknown fields"
    )
    assert conditions["version"] == 1, "unknown watcher evidence version"
    assert conditions["loop"] == "asyncio.unix_events._UnixSelectorEventLoop", (
        "uncertified loop"
    )
    assert conditions["watcher"] == "asyncio.unix_events._PidfdChildWatcher", (
        "uncertified watcher"
    )
    assert [event["phase"] for event in collector.events] == [
        "plan",
        "start",
        "exit",
    ], "the actual no-output event route was not observed"
    assert collector.close_status == "closed", "the original descriptor leaked"
    closed.assert_called_once()
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(closed.call_args.args[0])
    detached = collector.record()
    collector.sample()
    assert collector.record() == detached, (
        "a late deadline callback rewrote retired evidence"
    )
    forbidden.assert_not_called()


@pytest.mark.parametrize("fault", ["open", "foreign-child", "event-error"])
def test_diagnostic_failure_cannot_escape_start_or_grant_success(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Report hook faults after actual child exit and close the owned handle."""
    command = python_command()("-I", "-c", "import time; time.sleep(.05)")
    collector = diagnostic.CreationObservation(command.argv_with_program)
    monkeypatch.setattr(
        diagnostic, "CreationObservation", mock.Mock(return_value=collector)
    )
    isolated_os = types.SimpleNamespace(**vars(os))
    match fault:
        case "open":
            isolated_os.pidfd_open = mock.Mock(side_effect=PermissionError)
        case "foreign-child":
            isolated_os.waitid = mock.Mock(
                return_value=types.SimpleNamespace(si_pid=-1)
            )
        case "event-error":
            monkeypatch.setattr(
                type(collector), "_bind", mock.Mock(side_effect=RuntimeError)
            )
    monkeypatch.setattr(diagnostic, "os", isolated_os)
    observation = {}
    with pytest.raises(ValueError, match="creation diagnostic failed"):
        diagnostic.creation(command, ExecutionContext(cwd=tmp_path), observation)
    assert observation["status"] == 0, "a known direct exit was lost"
    assert observation["diagnostic"]["failures"], "the hook failure disappeared"
    assert collector.descriptor is None, "a failed observation retained its descriptor"
    assert not collector.active, "a failed observer remained attached"


@pytest.mark.parametrize("unavailable", [False, True], ids=["live", "poll-unavailable"])
def test_original_child_is_sampled_before_timeout_and_closed_afterwards(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    unavailable: bool,
) -> None:
    """Actual pre-cancellation pidfd evidence describes only the direct child."""
    _short_deadline(monkeypatch)
    if unavailable:
        monkeypatch.setattr(diagnostic, "_poll", mock.Mock(side_effect=OSError))
    command = python_command()("-I", "-c", "import time; time.sleep(10)")
    observation = {}
    with pytest.raises(TimeoutError):
        diagnostic.creation(command, ExecutionContext(cwd=tmp_path), observation)
    record = observation["diagnostic"]
    assert record["binding"] == "unreaped-direct-child", (
        "original identity was not bound"
    )
    if unavailable:
        assert record["deadline"]["original"] == "unknown", (
            "unavailable state was guessed"
        )
        assert record["failures"] == ["OSError"], "poll failure disappeared"
    else:
        assert record["deadline"]["original"] == "not-exited", (
            "the live child was missed"
        )
        assert record["deadline"]["pidfd_checks"][0]["events"] == [], (
            "exit was invented"
        )
    assert record["close_status"] == "closed", "the held descriptor leaked"


def test_an_unrelated_pid_stays_unknown_and_late_callbacks_do_nothing() -> None:
    """Keep a non-child PID unknown, without a PID-only liveness claim."""
    collector = diagnostic.CreationObservation(("synthetic",))
    try:
        with pytest.raises(ChildProcessError):
            collector._bind(os.getpid())
        collector.sample()
        assert collector.deadline == {"original": "unknown"}, (
            "a foreign process acquired direct-child identity"
        )
    finally:
        collector.close()
    before = collector.record()
    collector.event(mock.Mock(side_effect=AssertionError("late callback inspected")))
    collector.sample()
    assert collector.record() == before, "a late callback changed detached evidence"


def test_external_observers_and_nested_diagnostic_calls_refuse_before_spawn(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Only the internal no-output hook is admitted; inherited hooks stay refused."""
    refused = mock.Mock(side_effect=AssertionError("nested command launched"))
    monkeypatch.setattr(diagnostic, "run_without_output", refused)
    command = python_command()("-V")
    with observe(lambda _event: None), pytest.raises(ValueError, match="line observer"):
        diagnostic.creation(command, ExecutionContext(cwd=tmp_path), {})
    refused.assert_not_called()


def test_stalled_async_diagnostic_preserves_deadline_and_detaches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep a pending asynchronous hook from turning direct exit into success."""
    import asyncio

    _short_deadline(monkeypatch)
    ended = []

    async def stalled(
        _collector: diagnostic.CreationObservation,
        _event: ExecEvent,
    ) -> None:
        """Simulate a pending diagnostic and expose its cancellation cleanup."""
        try:
            await asyncio.Event().wait()
        finally:
            ended.append(True)

    monkeypatch.setattr(diagnostic.CreationObservation, "event", stalled)
    command = python_command()("-I", "-c", "pass")
    began = time.monotonic()
    observation = {}
    with pytest.raises(TimeoutError):
        diagnostic.creation(command, ExecutionContext(cwd=tmp_path), observation)
    assert time.monotonic() - began < 0.2 + checked_run.ALLOWANCE + 2, (
        "a stalled diagnostic held the command deadline"
    )
    assert ended, "the pending diagnostic did not retire"
    assert observation["diagnostic"]["binding"] == "unknown", "a binding was fabricated"


def test_cancellation_closes_original_descriptor_and_detaches_observer(
    tmp_path: Path,
) -> None:
    """Actual SIGINT retains unknown creation while cleaning up this owned command."""
    command = python_command()(
        "-I",
        "-c",
        "import os,signal,time; time.sleep(.05); "
        "os.kill(os.getppid(),signal.SIGINT); time.sleep(10)",
    )
    observation = {}
    with pytest.raises(KeyboardInterrupt):
        diagnostic.creation(command, ExecutionContext(cwd=tmp_path), observation)
    assert observation["diagnostic"]["close_status"] == "closed", (
        "interrupt left the original descriptor open"
    )


def test_event_overflow_or_output_never_retains_unbounded_content() -> None:
    """Unexpected line events remain bounded errors rather than retained text."""
    import json

    collector = diagnostic.CreationObservation(("synthetic",))
    event = mock.Mock(phase="stdout", line="x" * 1024**2)
    for _ in range(100):
        collector.event(event)
    assert len(collector.failures) == 4, "the error budget was exceeded"
    assert len(json.dumps(collector.record())) < 4096, "output leaked into diagnostics"


def test_immediate_exit_either_binds_original_child_or_refuses_unknown_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fast exit may race inspection; only positively bound observations can succeed."""
    command = python_command()("-I", "-c", "pass")
    collector = diagnostic.CreationObservation(command.argv_with_program)
    monkeypatch.setattr(
        diagnostic, "CreationObservation", mock.Mock(return_value=collector)
    )
    observation = {}
    try:
        result = diagnostic.creation(
            command, ExecutionContext(cwd=tmp_path), observation
        )
    except ValueError:
        assert observation["status"] == 0, "known fast exit was discarded"
        assert observation["diagnostic"]["failures"], "an unexplained refusal occurred"
    else:
        assert result.exit_code == 0, "fast exit returned another status"
        assert collector.binding == "unreaped-direct-child", (
            "unknown identity qualified"
        )
        assert not collector.failures, "failed diagnostics qualified"
    assert collector.descriptor is None, "fast exit leaked its observation handle"


def test_uncertified_actual_loop_watcher_refuses_before_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The selected running loop must not silently fall back to threaded waiting."""
    import importlib

    factory = checked_run.asyncio.new_event_loop

    def unknown_loop() -> checked_run.asyncio.AbstractEventLoop:
        """Return a real loop with a deliberately uncertified watcher.

        Returns
        -------
        AbstractEventLoop
            The real selector loop, without permission to spawn this command.
        """
        loop = factory()
        monkeypatch.setattr(loop, "_watcher", types.SimpleNamespace(close=lambda: None))
        return loop

    spawn = mock.AsyncMock(side_effect=AssertionError("uncertified spawn reached"))
    monkeypatch.setattr(checked_run.asyncio, "new_event_loop", unknown_loop)
    monkeypatch.setattr(
        importlib.import_module("cuprum.sh"), "_spawn_subprocess", spawn
    )
    with pytest.raises(ValueError, match="uncertified creation child watcher"):
        diagnostic.creation(
            python_command()("-I", "-c", "pass"), ExecutionContext(cwd=tmp_path), {}
        )
    spawn.assert_not_awaited()
