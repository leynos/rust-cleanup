"""Exercise exit-only commands and the exact captured-echo boundary without sudo.

These real processes are disposable test children. A held descendant is retired
through its original pidfd; its continued life is never inferred from a command
return. No account, service, native compiler or host admission is involved.
"""

import contextlib
import os
import select
import signal
import time
import typing as typ

import checked_run
import pytest
from cuprum import ExecutionContext
from installed_capture import captured, python_command

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@contextlib.contextmanager
def _retire_descendant(marker: Path) -> cabc.Generator[None]:
    """Hold the created child's original identity and retire it after the control.

    Yields
    ------
    None
        Until the exact command boundary returns or fails.
    """
    try:
        yield
    finally:
        # The child self-exits after ten seconds even if fixture setup fails.
        if marker.exists():
            descriptor = os.pidfd_open(int(marker.read_text(encoding="ascii")))
            try:
                poll = select.poll()
                poll.register(descriptor, select.POLLIN)
                assert not poll.poll(0), "held descendant already exited"
                signal.pidfd_send_signal(descriptor, signal.SIGKILL)
                assert poll.poll(2000), "controlled descendant failed to retire"
            finally:
                os.close(descriptor)


@pytest.mark.parametrize("stream", [1, 2], ids=["stdout", "stderr"])
@pytest.mark.parametrize("discard", [False, True], ids=["captured-echo", "discard"])
def test_exited_parent_with_inherited_stream(
    tmp_path: Path, stream: int, *, discard: bool
) -> None:
    """Only discard can complete while a descendant keeps either output open."""
    marker = tmp_path / "descendant"
    script = (
        "import os,sys,time; from pathlib import Path; pid=os.fork(); "
        "(Path(sys.argv[1]).write_text(str(pid)),os._exit(0)) if pid else None; "
        "os.close(3-int(sys.argv[2])); time.sleep(10); os._exit(0)"
    )
    command = python_command()("-I", "-c", script, str(marker), str(stream))
    context = ExecutionContext(cwd=tmp_path)
    began = time.monotonic()
    with _retire_descendant(marker):
        if discard:
            result = checked_run.run_without_output(command, context=context, timeout=1)
            assert result.exit_code == 0, "the direct parent did not exit successfully"
        else:
            with pytest.raises(TimeoutError):
                captured(command, context, seconds=1)
        assert time.monotonic() - began < 1 + checked_run.ALLOWANCE + 2, (
            "the boundary waited for the held descendant"
        )


@pytest.mark.parametrize("status", [0, 7])
def test_discard_keeps_actual_exit_and_does_not_capture(
    tmp_path: Path, status: int
) -> None:
    """Discarding diagnostics must neither fabricate output nor convert exit status."""
    command = python_command()(
        "-I", "-c", f"import sys; print('unused'); sys.exit({status})"
    )
    result = checked_run.run_without_output(
        command, context=ExecutionContext(cwd=tmp_path), timeout=2
    )
    assert result.exit_code == status, "discard changed the actual exit code"
    assert not result.stdout, "discard enabled stdout capture"
    assert not result.stderr, "discard enabled stderr capture"


@pytest.mark.parametrize("interrupt", [False, True], ids=["timeout", "interrupt"])
def test_discard_preserves_cancellation_and_reaps_direct_child(
    tmp_path: Path, *, interrupt: bool
) -> None:
    """Actual direct children remain subject to the shared deadline and SIGINT path."""
    marker = tmp_path / "direct-child"
    script = (
        "import os,signal,sys,time; from pathlib import Path; "
        "Path(sys.argv[1]).write_text(str(os.getpid())); "
        + ("os.kill(os.getppid(),signal.SIGINT); " if interrupt else "")
        + "time.sleep(10)"
    )
    command = python_command()("-I", "-c", script, str(marker))
    with pytest.raises(KeyboardInterrupt if interrupt else TimeoutError):
        checked_run.run_without_output(
            command, context=ExecutionContext(cwd=tmp_path), timeout=1
        )
    with pytest.raises(ProcessLookupError):
        os.kill(int(marker.read_text(encoding="ascii")), 0)
