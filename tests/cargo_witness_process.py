"""Bound owned Cargo witness groups without signalling a reused group ID.

Only the fixture's single waiter may use these helpers. Before launching, it
resets default SIGCHLD handling; no other waiter or signal-disposition writer
may intervene. An unreaped direct child reserves its group ID through the
signal. Lost authority is a failed witness, never a late group signal.
"""

import os
import signal
import subprocess  # ruff: ignore[suspicious-subprocess-import] - fixed owned fixture handles.
import sys
import time
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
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


def _require_group(process: Popen[bytes]) -> None:
    """Require original-child authority before acquiring a handle or signalling.

    Raises
    ------
    RuntimeError
        If the controlled disposition, child or group authority is unavailable.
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


def _signal_owned(process: Popen[bytes]) -> None:
    """Stop the verified group with original-handle child recovery on failure.

    ESRCH and interruption remain failures, even if held-child recovery works.
    Failed pidfd acquisition still permits the authorized group attempt.
    Neither path proves group retirement. All stage failures remain visible.
    """
    _require_group(process)
    failures: list[BaseException] = []
    descriptor = None
    try:
        descriptor = os.pidfd_open(process.pid)
    except BaseException as error:  # ruff: ignore[catch-exception-or-base-exception] - retained for later aggregation.
        failures.append(error)
    try:
        _attempt(failures, lambda: os.killpg(process.pid, signal.SIGKILL))
        if failures and descriptor is not None:
            _attempt(
                failures, lambda: signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            )
    finally:
        if descriptor is not None:
            _attempt(failures, lambda: os.close(descriptor))
    _raise_failed(failures)


def _stop(process: Popen[bytes], original: BaseException | None) -> None:
    """Stop and reap with bounded waits; a reaped leader grants no group signal.

    Lost group authority and incomplete drainage propagate as failed recovery.
    """
    failures: list[BaseException] = []
    if process.returncode is not None:
        if original is None:
            return
        message = "witness teardown lost its original child before group stop"
        failures.append(RuntimeError(message))
    else:
        _attempt(failures, lambda: _signal_owned(process))
    _attempt(failures, lambda: _drain_stopped(process))
    _raise_failed(failures)


def _drain_stopped(process: Popen[bytes]) -> None:
    """Attempt each bounded recovery stage even when a preceding stage fails.

    For example, a pipe held past the deadline cannot skip other stream closes
    or the direct-child wait. The original timeout remains a failed witness.

    Multiple failures propagate together; a lone timeout propagates unchanged.
    """
    failures: list[BaseException] = []
    _attempt(failures, lambda: process.communicate(timeout=_STOP_SECONDS))
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None:
            _attempt(failures, stream.close)
    _attempt(failures, lambda: process.wait(timeout=_STOP_SECONDS))
    _raise_failed(failures)


def _attempt(failures: list[BaseException], action: cabc.Callable[[], object]) -> None:
    """Retain each recovery failure while allowing the next owned action.

    For example, an interrupted pipe close cannot skip the direct-child wait.
    This collector is confined to the fixture's bounded recovery stages.
    """
    try:
        action()
    except BaseException as error:  # ruff: ignore[catch-exception-or-base-exception] - retained for later aggregation.
        failures.append(error)


def _raise_failed(failures: list[BaseException]) -> None:
    """Propagate one original error or all independently attempted stage failures.

    Raises
    ------
    BaseExceptionGroup
        If several stages failed; for example, signalling and pipe closure.
    """
    if len(failures) == 1:
        raise failures[0]
    if failures:
        message = "incomplete witness recovery stages"
        raise BaseExceptionGroup(message, failures)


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
