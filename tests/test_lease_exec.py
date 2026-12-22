"""Contracts for how the launcher starts its workload.

The launcher replaces itself with the workload, so whoever stops, signals, or
waits for the launcher is dealing with the workload itself. Every case here
starts a real launcher process.
"""

import contextlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the launcher under test.
import sys
import typing as typ
from pathlib import Path

import pytest
from cargo_resolution_support import make_workspace
from lease_arrangement import launcher_registry
from test_lease_workflow_support import (
    BARRIER_TIMEOUT,
    LAUNCHER,
    launcher_environment,
    start_launcher,
    terminate_launcher,
    wait_for,
)

from rust_cleanup.lease_workload import EXIT_NOT_EXECUTABLE, EXIT_NOT_FOUND
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from rust_cleanup.lease_registry import LeaseRegistry

# Writes its own PID, then sleeps. SIGINT is restored to its default because
# Python would otherwise turn it into an exception.
_SLEEPER = (
    "import os, signal, sys, time\n"
    "from pathlib import Path\n"
    "signal.signal(signal.SIGINT, signal.SIG_DFL)\n"
    "Path(sys.argv[1] + '.tmp').write_text(str(os.getpid()))\n"
    "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\n"
    "time.sleep(120)\n"
)


def _is_running(pid: int) -> bool:
    """Say whether ``pid`` is a live process rather than gone or a zombie.

    Returns
    -------
    bool
        Whether the process is still running.
    """
    try:
        status = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except FileNotFoundError:
        return False
    return status.rpartition(")")[2].split()[0] != "Z"


def _tree_is_free(registry: LeaseRegistry, target: Path) -> bool:
    """Say whether a cleaner could take ``target`` exclusively right now.

    Returns
    -------
    bool
        Whether no lease is held on the tree.
    """
    status, lease = registry.try_exclusive(target)
    if lease is not None:
        lease.release()
    return status is LeaseStatus.ACQUIRED


@pytest.mark.parametrize(
    "number",
    [signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT, signal.SIGINT, signal.SIGKILL],
    ids=lambda number: number.name,
)
def test_a_signal_to_the_launcher_stops_the_workload_and_frees_the_tree(
    tmp_path: Path, number: signal.Signals
) -> None:
    """The lease lasts as long as the workload, and no longer."""
    workspace = make_workspace(tmp_path / "ws")
    pid_file = tmp_path / "workload.pid"
    registry = launcher_registry(tmp_path)
    launcher = start_launcher(
        tmp_path, workspace, [sys.executable, "-c", _SLEEPER, str(pid_file)]
    )
    workload = 0
    try:
        wait_for(pid_file.exists, "the workload never started")
        workload = int(pid_file.read_text(encoding="ascii"))
        assert not _tree_is_free(registry, workspace / "target"), (
            "the running workload held no lease"
        )

        launcher.send_signal(number)
        status = launcher.wait(timeout=BARRIER_TIMEOUT)

        assert status == -number, "the signal was not reported as the workload's"
        assert not _is_running(workload), f"{number.name} left the workload running"
        assert _tree_is_free(registry, workspace / "target"), (
            "the lease outlived the workload"
        )
    finally:
        if workload and _is_running(workload):
            with contextlib.suppress(ProcessLookupError):
                os.kill(workload, signal.SIGKILL)
        terminate_launcher(launcher)


def _run_launcher(
    tmp_path: Path, command: list[str], *, pass_fds: tuple[int, ...] = ()
) -> subprocess.CompletedProcess[str]:
    """Run one real launcher to completion around ``command``.

    Returns
    -------
    subprocess.CompletedProcess[str]
        The finished process.
    """
    workspace = make_workspace(tmp_path / "ws")
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [sys.executable, "-c", LAUNCHER, "--", *command],
        cwd=workspace,
        env=launcher_environment(tmp_path, workspace),
        timeout=BARRIER_TIMEOUT,
        capture_output=True,
        text=True,
        check=False,
        pass_fds=pass_fds,
    )


def test_the_workload_takes_over_the_launcher_process(tmp_path: Path) -> None:
    """The workload's parent is the launcher's caller, not a launcher."""
    completed = _run_launcher(
        tmp_path, [sys.executable, "-c", "import os; print(os.getppid())"]
    )

    assert completed.returncode == 0, completed.stderr
    assert int(completed.stdout) == os.getpid(), "a launcher process stayed between"


def test_death_by_signal_is_reported_as_the_workload_reports_it(
    tmp_path: Path,
) -> None:
    """A caller sees the signal, not an exit status that encodes it."""
    completed = _run_launcher(
        tmp_path,
        [sys.executable, "-c", "import os; os.kill(os.getpid(), 9)"],
    )

    assert completed.returncode == -signal.SIGKILL, "the signal was translated"


def test_the_workload_keeps_the_default_broken_pipe_handling(tmp_path: Path) -> None:
    """Python ignores SIGPIPE for itself; the workload must not inherit that."""
    completed = _run_launcher(tmp_path, ["grep", "^SigIgn:", "/proc/self/status"])

    assert completed.returncode == 0, completed.stderr
    ignored = int(completed.stdout.split()[1], 16)
    assert not ignored & (1 << (signal.SIGPIPE - 1)), "SIGPIPE stayed ignored"
    assert not ignored & (1 << (signal.SIGXFSZ - 1)), "SIGXFSZ stayed ignored"


def test_the_callers_other_descriptors_reach_the_workload(tmp_path: Path) -> None:
    """A descriptor the caller passed, such as a jobserver's, is not closed."""
    read_end, write_end = os.pipe()
    try:
        try:
            completed = _run_launcher(
                tmp_path,
                [sys.executable, "-c", f"import os; os.write({write_end}, b'here')"],
                pass_fds=(write_end,),
            )
        finally:
            os.close(write_end)
        received = os.read(read_end, 4)
    finally:
        os.close(read_end)

    assert completed.returncode == 0, completed.stderr
    assert received == b"here", "the caller's descriptor was closed"


@pytest.mark.parametrize(
    ("mode", "expected"),
    [(None, EXIT_NOT_FOUND), (0o600, EXIT_NOT_EXECUTABLE)],
    ids=["missing", "not-executable"],
)
def test_a_workload_that_cannot_start_reports_the_shell_status(
    tmp_path: Path, mode: int | None, expected: int
) -> None:
    """A failed start keeps the launcher's 127 and 126."""
    command = tmp_path / "workload"
    if mode is not None:
        command.write_text("#!/bin/sh\n", encoding="utf-8")
        command.chmod(mode)

    completed = _run_launcher(tmp_path, [str(command)])

    assert completed.returncode == expected, completed.stderr
