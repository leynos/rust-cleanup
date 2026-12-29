"""Bound owned Cargo witness groups without signalling a reused group ID.

Only the fixture's single waiter may use these helpers. Before launching, it
resets default SIGCHLD handling; no other waiter or signal-disposition writer
may intervene. An unreaped direct child reserves its group ID through the
signal. Lost authority is a failed witness, never a late group signal.
"""

import contextlib
import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fixed owned fixture handles.
import sys
import time
import typing as typ

if typ.TYPE_CHECKING:
    from subprocess import Popen

_STOP_SECONDS = 5.0


def prepare() -> None:
    """Reset automatic-reaping flags only under the controlled default disposition.

    For example, an inherited SIG_IGN refuses before a fixture starts.

    A non-default disposition raises RuntimeError before the fixture starts.
    """
    _default_disposition()
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)


def _default_disposition() -> None:
    """Require the unchanged signal policy shared by launch and group teardown.

    Raises
    ------
    RuntimeError
        If the controller's disposition could permit automatic reaping.
    """
    if signal.getsignal(signal.SIGCHLD) != signal.SIG_DFL:
        message = "uncontrolled witness child signal disposition"
        raise RuntimeError(message)


def exited(process: Popen[bytes]) -> bool:
    """Observe an exclusive child without releasing its reserved original ID.

    Returns
    -------
    bool
        Whether the original child has exited; a live child gives False.
    """
    return (
        os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        is not None
    )


def wait_exited(process: Popen[bytes], timeout: float) -> None:
    """Wait boundedly for exit without reaping before the cleanup decision.

    Raises
    ------
    subprocess.TimeoutExpired
        If the original child has not exited by the deadline.
    """
    end = time.monotonic() + timeout
    while not exited(process):
        if time.monotonic() >= end:
            raise subprocess.TimeoutExpired(process.args, timeout)
        time.sleep(0.01)


def _signal_owned(process: Popen[bytes]) -> None:
    """Signal only while the controlled original child remains unreaped.

    Raises
    ------
    RuntimeError
        If child authority or the controlled disposition is unavailable.
    """
    try:
        _default_disposition()
        exited(process)
        if os.getpgid(process.pid) != process.pid:
            message = "witness child no longer owns its process group"
            raise RuntimeError(message)
    except (OSError, AttributeError) as error:
        message = "unavailable original witness child authority"
        raise RuntimeError(message) from error
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def _stop(process: Popen[bytes], original: BaseException | None) -> None:
    """Stop and reap with bounded waits; a reaped leader grants no group signal.

    Raises
    ------
    RuntimeError
        If group authority was lost or pipe drainage remains incomplete.
    """
    if process.returncode is not None and original is not None:
        message = "witness teardown lost its original child before group stop"
        raise RuntimeError(message)
    if process.returncode is not None:
        return
    _signal_owned(process)
    _drain_stopped(process)


def _drain_stopped(process: Popen[bytes]) -> None:
    """Bound pipe drainage and direct-child reaping after the owned group signal.

    Raises
    ------
    RuntimeError
        If the output pipe remains held after the stop deadline.
    """
    try:
        process.communicate(timeout=_STOP_SECONDS)
    except subprocess.TimeoutExpired as error:
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()
        process.wait(timeout=_STOP_SECONDS)
        message = "witness teardown did not finish after group stop"
        raise RuntimeError(message) from error


def stop(process: Popen[bytes]) -> None:
    """Keep both the original failure and any incomplete teardown visible.

    For example, an interrupt-reaped leader refuses a late group signal and
    reports both that loss of authority and the original interruption.
    Unexpected adapter errors and interrupted teardown retain the same rule.
    Without an original failure, every teardown exception propagates unchanged.

    Raises
    ------
    BaseExceptionGroup
        If both the original operation and teardown failed.
    """
    original = sys.exception()
    try:
        _stop(process, original)
    except BaseException as error:
        if original is not None:
            message = "witness failure and incomplete teardown"
            raise BaseExceptionGroup(message, [original, error]) from None
        raise
