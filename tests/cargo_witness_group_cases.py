"""Real harmless child-group cases in an independently bounded test worker.

The worker alone becomes a Linux subreaper, so its fixed pipe-holding
orphan is adopted and reaped here. Its children also have a kernel alarm.
Cleanup uses held original pidfds, never a stored reaped group number.
"""

import contextlib
import ctypes
import os
import selectors
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fixed owned Python fixture.
import sys
import threading
import time
import typing as typ
from unittest import mock

import cargo_witness_process as fixture

if typ.TYPE_CHECKING:
    from multiprocessing.connection import Connection

_CHILD = """
import os, signal, sys, time
signal.signal(signal.SIGALRM, signal.SIG_DFL)
signal.alarm(6)
if sys.argv[1] in ('pipe', 'interrupt', 'closed'):
    leaf = os.fork()
    if leaf == 0:
        signal.alarm(6)
        if sys.argv[1] == 'closed':
            os.close(1)
            os.close(2)
        time.sleep(60)
    print(leaf, flush=True)
else:
    print(0, flush=True)
    if sys.argv[1] in ('live', 'signal-failure'):
        time.sleep(60)
"""


def _subreaper() -> None:
    """Adopt only this isolated worker's fixed orphan for explicit reaping.

    Raises
    ------
    OSError
        If this kernel cannot establish the process-local subreaper flag.
    """
    library = ctypes.CDLL(None, use_errno=True)
    library.prctl.argtypes = [ctypes.c_int, *([ctypes.c_ulong] * 4)]
    library.prctl.restype = ctypes.c_int
    if library.prctl(36, 1, 0, 0, 0) != 0:
        message = "fixture subreaper unavailable"
        raise OSError(ctypes.get_errno(), message)


def _leaf(process: subprocess.Popen[bytes]) -> int:
    """Read one bounded line from the fixed fixture before its readiness deadline.

    Returns
    -------
    int
        Its pipe holder, or zero for the single-process cases.

    Raises
    ------
    RuntimeError
        If the fixed output pipe or readiness record is unavailable.
    TimeoutError
        If fixture readiness exceeds its finite deadline.
    """
    if process.stdout is None:
        message = "fixture has no owned output pipe"
        raise RuntimeError(message)
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        if not selector.select(2):
            message = "fixture readiness deadline exceeded"
            raise TimeoutError(message)
        data = os.read(process.stdout.fileno(), 128)
    if not data.endswith(b"\n"):
        message = "fixture readiness is incomplete"
        raise RuntimeError(message)
    return int(data)


def _reap_leaf(pid: int) -> None:
    """Reap only the adopted fixed fixture under a finite exit deadline.

    Raises
    ------
    RuntimeError
        If the adopted child remains unavailable for reaping.
    """
    end = time.monotonic() + 2
    while time.monotonic() < end:
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return
        time.sleep(0.01)
    message = "adopted fixture did not become reapable"
    raise RuntimeError(message)


def _interrupted(process: subprocess.Popen[bytes], receipt: dict) -> None:
    """Interrupt actual communicate and retain the original failure and authority.

    Raises
    ------
    RuntimeError
        If the owned interrupt sender does not finish.
    """
    signal.signal(signal.SIGINT, signal.default_int_handler)
    timer = threading.Timer(
        0.05, signal.pthread_kill, args=(threading.get_ident(), signal.SIGINT)
    )
    timer.start()
    try:
        process.communicate(timeout=1)
    except KeyboardInterrupt as original:
        receipt["communicate_interrupted"] = True
        receipt["leader_reaped_by_communicate"] = process.returncode is not None
        try:
            fixture.stop(process)
        except BaseExceptionGroup as error:
            receipt["original_preserved"] = error.exceptions[0] is original
            receipt["teardown_failed"] = True
    finally:
        timer.join(1)
        if timer.is_alive():
            message = "fixture interrupt sender survived"
            raise RuntimeError(message)


def _refused(process: subprocess.Popen[bytes], receipt: dict) -> None:
    """Capture real refusal recovery before the worker's separate fallback."""
    try:
        fixture.stop(process)
    except PermissionError:
        receipt["teardown_failed"] = True
    receipt["helper_pipes_closed"] = all(
        stream is None or stream.closed
        for stream in (process.stdin, process.stdout, process.stderr)
    )


def _refuse_group_signal(case: str) -> None:
    """Inject only this fixed real-child control's unavailable group operation.

    Raises
    ------
    PermissionError
        For the named refusal case before the actual group signal.
    """
    if case == "signal-failure":
        message = "injected owned group refusal"
        raise PermissionError(message)


def _exercise(process: subprocess.Popen[bytes], case: str, receipt: dict) -> None:
    """Exercise the actual communication path while recording group authority."""
    if case not in {"live", "signal-failure"}:
        fixture.wait_exited(process, 2)
        receipt["observation_unreaped"] = process.returncode is None
    actual = os.killpg

    def observed_group(group: int, kind: int, /) -> None:
        """Record original ownership before the actual group signal.

        Raises
        ------
        RuntimeError
            If a defect attempts to signal after reaping or another group.
        """
        if process.returncode is not None or group != process.pid:
            message = "unsafe group signal at the test boundary"
            raise RuntimeError(message)
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        receipt["group_signals"] += 1
        _refuse_group_signal(case)
        actual(group, kind)

    with mock.patch.object(os, "killpg", observed_group):
        match case:
            case "signal-failure":
                _refused(process, receipt)
            case "interrupt":
                _interrupted(process, receipt)
            case "competing":
                _pid, status = os.waitpid(process.pid, 0)
                try:
                    fixture.stop(process)
                except RuntimeError:
                    receipt["teardown_failed"] = True
                process.returncode = os.waitstatus_to_exitcode(status)
            case _:
                fixture.stop(process)
        receipt["returncode"] = process.returncode


def run(connection: Connection, case: str) -> None:
    """Run one fixed case and send evidence only after all owned tasks are reaped."""
    _subreaper()
    fixture.prepare()
    # Popen.__exit__ waits without a deadline; original-handle cleanup is below.
    # pylint: disable-next=consider-using-with
    process = subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed harmless programme.
        [sys.executable, "-c", _CHILD, case],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    held = os.pidfd_open(process.pid)
    leaf, leaf_fd = 0, None
    receipt = {"case": case, "group_signals": 0, "teardown_failed": False}
    try:
        leaf = _leaf(process)
        if leaf:
            leaf_fd = os.pidfd_open(leaf)
        _exercise(process, case, receipt)
    finally:
        if leaf_fd is not None:
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(leaf_fd, signal.SIGKILL)
            _reap_leaf(leaf)
            os.close(leaf_fd)
            receipt["leaf_reaped"] = True
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                signal.pidfd_send_signal(held, signal.SIGKILL)
            process.wait(timeout=2)
        os.close(held)
        if process.stdout is not None:
            process.stdout.close()
        receipt["leader_reaped"] = process.returncode is not None
    connection.send(receipt)
    connection.close()
