"""The witnesses' gate harness leaves nothing of a process running."""

import subprocess  # ruff: ignore[suspicious-subprocess-import] - starts a fixed shell.
import time
from pathlib import Path

import pytest
from held_process import held_at_gate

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
        assert process.poll() is None, "not waiting"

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
