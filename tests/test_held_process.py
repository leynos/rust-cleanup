"""The witnesses' gate harness leaves nothing of a process running."""

import contextlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - starts a fixed shell.
import time
from pathlib import Path
from unittest import mock

import cargo_witness_process as fixture
import cargo_witness_support as support
import held_process
import pytest
import test_cargo_witness_attempt_unlocked as unlocked
from held_process import held_at_gate
from test_cargo_witness_teardown import process as process

# Starts a child, records its ID, says that it arrived if told to, and waits.
_SCRIPT = """
sleep 60 &
echo $! > child
echo said-before-waiting
{then}
"""
_ARRIVES = ": > gate.in; while [ ! -e gate ]; do sleep 0.02; done"


def _start(directory: Path, then: str) -> subprocess.Popen[bytes]:
    """Start the script in a session of its own.

    Returns
    -------
    subprocess.Popen[bytes]
        The shell.
    """
    fixture.prepare()
    return subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - a fixed script.
        ["/bin/sh", "-c", _SCRIPT.format(then=then)],
        cwd=directory,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )


def _running(identifier: str) -> bool:
    """Say whether a process is still alive, a zombie not counting.

    Returns
    -------
    bool
        Whether it is.
    """
    try:
        status = Path(f"/proc/{identifier}/stat").read_text("utf-8")
    except FileNotFoundError, ProcessLookupError:
        return False
    return status.rsplit(")", 1)[1].split()[0] != "Z"


def _gone(directory: Path) -> bool:
    """Wait a moment for the child to die.

    Returns
    -------
    bool
        Whether it did.
    """
    identifier = (directory / "child").read_text("utf-8").strip()
    end = time.monotonic() + 10
    while _running(identifier) and time.monotonic() < end:
        time.sleep(0.02)
    return not _running(identifier)


@pytest.mark.parametrize(
    ("then", "limit", "how"),
    [
        ("sleep 60", 2.0, "was still running after 2 s"),
        ("exit 3", 60.0, "exited 3"),
    ],
    ids=["hang", "exit"],
)
def test_a_process_that_never_arrives_is_ended_and_said(
    then: str, limit: float, how: str, tmp_path: Path
) -> None:
    """The failure tells a hang from an exit, and gives the output."""
    process = _start(tmp_path, then)

    with (
        pytest.raises(pytest.fail.Exception) as failure,
        held_at_gate(process, tmp_path / "gate", limit),
    ):
        pytest.fail("the block ran", pytrace=False)

    said = str(failure.value)
    assert how in said, said
    assert "said-before-waiting" in said, "the output was lost"
    assert process.returncode is not None, "not reaped"
    assert _gone(tmp_path), "its child was left running"


def test_a_case_that_fails_leaves_nothing_running(tmp_path: Path) -> None:
    """The process and its child are ended, though the gate was never opened."""
    process = _start(tmp_path, _ARRIVES)

    with (
        pytest.raises(ValueError, match="invalid literal"),
        held_at_gate(process, tmp_path / "gate", 30.0),
    ):
        int("the case failed")

    assert process.returncode is not None, "not reaped"
    assert _gone(tmp_path), "its child was left running"


def test_a_case_that_passes_lets_the_process_finish(tmp_path: Path) -> None:
    """The gate opens, the process exits by itself, and its child is ended."""
    process = _start(tmp_path, _ARRIVES)

    with held_at_gate(process, tmp_path / "gate", 30.0):
        assert not fixture.exited(process), "not waiting"

    assert process.returncode == 0, "it did not finish by itself"
    assert _gone(tmp_path), "its child was left running"


def test_a_child_reaped_during_the_stat_read(monkeypatch: pytest.MonkeyPatch) -> None:
    """An open proc file can lose its process before the read."""

    def reaped(path: Path, encoding: str) -> str:
        """Model a successful open followed by a failed read.

        Raises
        ------
        ProcessLookupError
            The kernel returns ESRCH after reaping the process.
        """
        assert path == Path("/proc/123/stat"), "unexpected process status path"
        assert encoding == "utf-8", "unexpected process status encoding"
        raise ProcessLookupError

    monkeypatch.setattr(Path, "read_text", reaped)
    assert not _running("123"), "a reaped child cannot still be running"


@pytest.mark.parametrize(
    "case",
    ["ok", "body", "release", "observe", "lost", "nonzero", "killed", "combined"],
)
def test_gate_owns_one_stop(process: mock.Mock, tmp_path: Path, case: str) -> None:
    """An inert leader cannot authorize a late signal or conceal exit failure."""
    gate = tmp_path / "gate"
    gate.with_suffix(".in").touch()
    original = ValueError("gate fault")
    status = _outcome(process, case)
    with (tmp_path / "output").open("w+b") as stream, contextlib.ExitStack() as stack:
        process.stdout = stream
        stack.callback(_check_closed, stream)
        stack.enter_context(mock.patch.object(os, "waitid", return_value=status))
        if case == "observe":
            stack.enter_context(mock.patch.object(Path, "exists", side_effect=original))
        if case == "release":
            stack.enter_context(mock.patch.object(Path, "touch", side_effect=original))
        caught = None
        match case:
            case "lost" | "combined":
                caught = stack.enter_context(
                    pytest.RaisesGroup(
                        RuntimeError,
                        RuntimeError if case == "lost" else PermissionError,
                    )
                )
            case "nonzero" | "killed":
                code = {"nonzero": 3, "killed": -9}[case]
                stack.enter_context(pytest.raises(RuntimeError, match=f"exited {code}"))
            case "body" | "observe" | "release":
                caught = stack.enter_context(
                    pytest.raises(ValueError, match="gate fault")
                )
        with held_at_gate(process, gate, 1):
            if case == "body":
                raise original
    if case in {"body", "observe", "release"}:
        assert caught is not None, "missing failure"
        assert caught.value is original, "primary lost"
    expected = [] if case == "lost" else [mock.call(123, signal.SIGKILL)]
    assert process.group_signal.call_args_list == expected, "wrong group stop"
    process.poll.assert_not_called()
    process.communicate.assert_called_once()
    process.wait.assert_called_once_with(timeout=5.0)


def _check_closed(stream: object) -> None:
    """Check closure before the test fixture gets a chance to close its file."""
    assert getattr(stream, "closed", False), "output left open"


def test_pipe_flood_on_both_sides_of_release(tmp_path: Path) -> None:
    """A full pipe cannot prevent arrival or exit, even with another writer."""
    flood = "head -c 1048576 /dev/zero"
    process = _start(tmp_path, f"{flood}; {_ARRIVES}; {flood}")
    stream = process.stdout
    with held_at_gate(process, tmp_path / "gate", 10):
        assert not fixture.exited(process), "early exit"
    assert process.returncode == 0, "failed leader"
    assert _gone(tmp_path), "incomplete retirement"
    assert stream is not None, "missing stream"
    assert stream.closed, "stream left open"


@pytest.mark.parametrize("case", unlocked._CASES)
def test_gate_launches(case: str, tmp_path: Path) -> None:
    """Every invocation pins the same environment and exact command shape."""
    tools = support.Toolchain("test", tmp_path / "cargo", tmp_path / "rustc", "host")
    crate = support.Crate(tmp_path / "crate", tools)
    other = tmp_path / "elsewhere"
    manifest = str(crate.path / "Cargo.toml")
    joined = f"--manifest-path={manifest}"
    expected = {
        "in-the-project": ["--offline"],
        "deleted-directory": ["--offline", "--manifest-path", manifest],
        "absolute-manifest": ["--offline", "--manifest-path", manifest],
        "relative-manifest": ["--offline", "--manifest-path", "../crate/Cargo.toml"],
        "joined-manifest": ["--offline", f"--manifest-path={manifest}"],
        "target-dir": ["--offline", joined, f"--target-dir={crate.path / 'target'}"],
        "joined-manifest-cross": ["--offline", "--target", "host", joined],
    }
    calls = mock.Mock()
    with (
        mock.patch.object(subprocess, "Popen", calls.launch),
        mock.patch.object(fixture.signal, "signal", calls.prepare),
    ):
        unlocked._start(crate, unlocked._build(case, "host"), other)
        crate.start(["build"])
    launch, standard = calls.launch.call_args_list
    assert [c[0] for c in calls.mock_calls] == ["prepare", "launch"] * 2, "launch order"
    assert launch.args == ([str(tools.cargo), "build", *expected[case]],), case
    cwd = crate.path if case == "in-the-project" else other
    assert launch.kwargs == standard.kwargs | {"cwd": cwd}, (
        "environment or session changed"
    )
    assert launch.kwargs["start_new_session"], "shared session"


def _outcome(process: mock.Mock, case: str) -> mock.Mock:
    """Arrange the observed status and independent teardown fault.

    Returns
    -------
    mock.Mock
        An inert waitid result.
    """
    status = mock.Mock(si_code=os.CLD_EXITED, si_status=0)
    if case == "killed":
        status.si_code, status.si_status = os.CLD_KILLED, signal.SIGKILL
    if case in {"nonzero", "combined"}:
        status.si_status = 3
    if case == "combined":
        process.group_signal.configure_mock(side_effect=PermissionError("refused"))
    if case == "lost":
        process.returncode = 0
    return status


def test_reader_failure_cannot_skip_stop(process: mock.Mock, tmp_path: Path) -> None:
    """A failed reader and group stop must not mask the primary fault."""
    gate = tmp_path / "gate"
    gate.with_suffix(".in").touch()
    process.group_signal.configure_mock(side_effect=PermissionError("stop"))
    original = ValueError("body")
    with (
        (tmp_path / "out").open("w+b") as stream,
        mock.patch.object(held_process._Output, "read", side_effect=OSError("read")),
        pytest.RaisesGroup(ValueError, PermissionError, OSError) as caught,
    ):
        process.stdout = stream
        with held_at_gate(process, gate, 1):
            raise original
    assert caught.value.exceptions[0] is original, "body failure lost"
    process.group_signal.assert_called_once()


def test_nested_commands_leave_signal_policy_alone(
    process: mock.Mock, tmp_path: Path
) -> None:
    """Neither nested command resets the outer leader's disposition."""
    crate = mock.Mock(path=tmp_path, _launch=mock.Mock(return_value=process))
    status = mock.Mock(si_code=os.CLD_EXITED, si_status=0)
    with (
        mock.patch.object(os, "waitid", return_value=status),
        mock.patch.object(signal, "signal") as reset,
    ):
        for command in ("clean", "build"):
            with (tmp_path / "nested").open("w+b") as stream:
                process.stdout = stream
                held_process.nested(crate, command)
                assert stream.closed, "nested pipe still open"
    reset.assert_not_called()
    assert process.group_signal.call_count == 2, "missing nested retirement"
