"""Advisory-lock contracts for overlapping cleanup invocations.

The lock is the sweep's cross-process guard: a second invocation, whether in
this process or a separate one, must observe contention and leave reclamation
alone.
"""

import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fixed-argv child verifies cross-process exclusion.
import sys
from pathlib import Path

import pytest

from rust_cleanup import CleanupError, advisory_lock
from rust_cleanup.locking import lock_path


def test_advisory_lock_rejects_an_overlapping_local_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second lock acquisition observes contention without blocking."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    with (
        advisory_lock(lock_path()) as first_acquired,
        advisory_lock(lock_path()) as second_acquired,
    ):
        assert first_acquired, "first lock acquisition failed"
        assert not second_acquired, "second lock acquisition succeeded"


def test_advisory_lock_rejects_an_overlapping_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A separate process cannot race the lock held by the current sweep."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    source_root = Path(__file__).resolve().parents[1]
    environment = {**os.environ, "PYTHONPATH": str(source_root)}
    command = (
        "from rust_cleanup.locking import advisory_lock, lock_path\n"
        "with advisory_lock(lock_path()) as acquired:\n"
        "    print(acquired)\n"
    )
    with advisory_lock(lock_path()) as acquired:
        assert acquired, "parent lock acquisition failed"
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed Python code and interpreter, no shell.
            [sys.executable, "-c", command],
            check=True,
            capture_output=True,
            env=environment,
            text=True,
        )
    assert result.stdout.strip() == "False", "subprocess acquired held lock"


def test_a_lock_file_that_cannot_be_secured_is_closed_and_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A descriptor that cannot be re-secured is closed before the error."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    closed: list[int] = []
    real_close = os.close

    def refuse_securing(_descriptor: int, _mode: int) -> None:
        """Simulate a lock file whose permissions cannot be tightened.

        Raises
        ------
        OSError
            Always, as the kernel would for an unsupported operation.
        """
        message = "cannot secure the lock file"
        raise OSError(message)

    def record_close(descriptor: int) -> None:
        """Record the release and then really close the descriptor.

        Parameters
        ----------
        descriptor : int
            Descriptor the code under test is releasing.
        """
        closed.append(descriptor)
        real_close(descriptor)

    monkeypatch.setattr(os, "fchmod", refuse_securing)
    monkeypatch.setattr(os, "close", record_close)

    with (
        pytest.raises(CleanupError, match="failed to open cleanup lock") as excinfo,
        advisory_lock(lock_path()),
    ):
        pass

    assert isinstance(excinfo.value.__cause__, OSError), (
        "the securing failure was not preserved as the cause"
    )
    assert len(closed) == 1, f"the rejected descriptor was not closed: {closed!r}"
