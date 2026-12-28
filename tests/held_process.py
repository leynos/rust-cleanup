"""Lend a process that waits at a gate, and leave nothing of it running.

A witness starts a Cargo, waits until its build script is held, looks, and lets
it go. The process must lead its own session, so that it and everything it
started can be ended by its process group, with no search by name. Its output
is one pipe, read when it ends.
"""

import contextlib
import os
import signal
import time
import typing as typ

import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import subprocess
    from pathlib import Path


def _end(process: subprocess.Popen[bytes], limit: float) -> bytes:
    """Kill what is left of the process's group, and reap the process.

    Returns
    -------
    bytes
        Its output, or nothing if that had been read already.
    """
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    if process.stdout is None or process.stdout.closed:
        return b""
    return process.communicate(timeout=limit)[0]


def _wait_for(process: subprocess.Popen[bytes], reached: Path, limit: float) -> None:
    """Wait for the gate to be reached, or fail saying why it was not."""
    end = time.monotonic() + limit
    while not reached.exists():
        status = process.poll()
        if status is None and time.monotonic() < end:
            time.sleep(0.02)
            continue
        how = f"was still running after {limit:.0f} s"
        if status is not None:
            how = f"exited {status}"
        output = _end(process, limit).decode(errors="replace")
        pytest.fail(f"no gate: the process {how}; its output:\n{output}")


@contextlib.contextmanager
def held_at_gate(
    process: subprocess.Popen[bytes], gate: Path, limit: float
) -> cabc.Generator[None]:
    """Run a block while the process waits at ``gate``, then let it finish.

    The process says that it has arrived by creating ``<gate>.in``, and goes on
    once ``gate`` exists. ``limit`` is for a hang only: give a generous one.
    """
    try:
        _wait_for(process, gate.with_name(f"{gate.name}.in"), limit)
        yield
        gate.touch()
        # Not ``communicate``: a child left behind may hold the pipe open.
        process.wait(timeout=limit)
    finally:
        _end(process, limit)
