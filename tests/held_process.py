"""Own the held Cargo and each nested command until group teardown.

Only the controlling thread observes child status. The reader drains a single
non-blocking stream, retaining at most the first 4096 bytes for diagnostics.
"""

import contextlib
import os
import threading
import time
import typing as typ

import cargo_witness_process as fixture
import cargo_witness_support as support
import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import subprocess
    from pathlib import Path


class _Output:
    """Drain even while other commands run. Never wait for a descendant's EOF."""

    def __init__(self) -> None:
        """Allocate no process resources until the caller owns teardown."""
        self.data = bytearray()
        self.done = threading.Event()
        self.errors: list[BaseException] = []
        self.truncated = False
        self.ready = threading.Event()
        self.thread: threading.Thread | None = None

    def start(self, stream: typ.IO[bytes] | None) -> None:
        """Give the reader exclusive access to the merged pipe.

        Raises
        ------
        RuntimeError
            If the merged pipe is missing.
        """
        if stream is None:
            message = "missing gate output pipe"
            raise RuntimeError(message)
        os.set_blocking(stream.fileno(), False)
        self.thread = threading.Thread(
            target=fixture._attempt,
            args=(self.errors, lambda: self.read(stream)),
            daemon=True,
        )
        self.thread.start()

    def retain(self, block: bytes) -> None:
        """Bound retained diagnostics independently of pipe capacity."""
        room = 4096 - len(self.data)
        self.data.extend(block[:room])
        self.ready.set()
        self.truncated |= len(block) > room

    def read(self, stream: typ.IO[bytes]) -> None:
        """Read available bytes, checking cancellation even during a flood."""
        while True:
            block = stream.read(65536)
            if block is None:
                if self.done.is_set():
                    return
                self.done.wait(0.005)
                continue
            if not block:
                return
            self.retain(block)
            if self.done.is_set():
                return

    def join(self) -> None:
        """Bound shutdown even if the pipe never reaches EOF.

        Raises
        ------
        TimeoutError
            If the reader did not retire.
        """
        self.done.set()
        thread = self.thread
        if thread is None or thread.ident is None:
            return
        thread.join(2)
        if thread.is_alive():
            message = "gate output reader did not retire"
            raise TimeoutError(message)


@contextlib.contextmanager
def _owned(process: subprocess.Popen[bytes]) -> cabc.Generator[_Output]:
    """Reserve the leader until the single stop, even on reader failure.

    Yields
    ------
    _Output
        The bounded diagnostic prefix.
    """
    stream = process.stdout
    process.stdout = None
    failures: list[BaseException] = []
    output: _Output | None = None
    try:
        output = _Output()
        output.start(stream)
        yield output
    except BaseException as error:
        failures.append(error)
        raise
    else:
        if process.returncode is not None:
            failures.append(RuntimeError("gate leader reaped prematurely"))
    finally:
        original = next(iter(failures), None)
        fixture._attempt(failures, lambda: fixture._stop(process, original))
        if output is not None:
            fixture._attempt(failures, output.join)
            failures.extend(output.errors)
        if stream is not None:
            fixture._attempt(failures, stream.close)
        fixture._raise_failed(failures)


def _status(process: subprocess.Popen[bytes]) -> int | None:
    """Observe exit without surrendering the original group.

    Returns
    -------
    int | None
        Zero for success, a negative signal, or None while running.
    """
    info = os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    if info is None:
        return None
    return info.si_status if info.si_code == os.CLD_EXITED else -info.si_status


def _finish(process: subprocess.Popen[bytes], limit: float) -> None:
    """Reject a failed exit while teardown can still preserve both failures.

    Raises
    ------
    RuntimeError
        If the command did not exit successfully.
    """
    fixture.wait_exited(process, limit)
    status = _status(process)
    if status != 0:
        message = f"gate command exited {status}"
        raise RuntimeError(message)


def nested(crate: support.Crate, *arguments: str) -> None:
    """Run one nested clean or build without resetting the outer signal policy.

    Raises
    ------
    RuntimeError
        If output cannot exclude a lock wait or an unexpected build target.
    """
    fixture._default_disposition()
    process = crate._launch([*arguments, "--offline"], crate.path)
    with _owned(process) as output:
        _finish(process, support.DEADLINE_SECONDS)
    if output.truncated or support.waits_for_a_profile(bytes(output.data)):
        message = "nested command waited or output was truncated"
        raise RuntimeError(message)
    if "--target" not in arguments and any(
        (crate.path / "target").glob("*/*/.cargo*lock")
    ):
        message = "unexpected nested build target"
        raise RuntimeError(message)


@contextlib.contextmanager
def held_at_gate(
    process: subprocess.Popen[bytes], gate: Path, limit: float
) -> cabc.Generator[None]:
    """Wait for the build script, run the case, then release and check exit."""
    with _owned(process) as output:
        _arrival(process, gate, limit, output)
        try:
            yield
        except BaseException as error:
            error.add_note("the gate was not released after the witness failed")
            raise
        gate.touch()
        _finish(process, limit)


def _arrival(
    process: subprocess.Popen[bytes], gate: Path, limit: float, output: _Output
) -> None:
    """Explain a missed gate with the original non-reaping status."""
    end = time.monotonic() + limit
    reached = gate.with_name(f"{gate.name}.in")
    while not reached.exists():
        status = _status(process)
        if status is not None or time.monotonic() >= end:
            how = f"was still running after {limit:.0f} s"
            if status is not None:
                how = f"exited {status}"
            output.ready.wait(0.2)
            text = output.data.decode(errors="replace")
            pytest.fail(f"no gate: the process {how}; its output:\n{text}")
        time.sleep(0.02)
