"""Run one catalogued command under a deadline, whatever its exit status.

cuprum 0.1.0 neither raises for a non-zero exit nor takes a deadline; the
deadline is here. ``scripts/crosshair_process.py`` runs CrossHair with
:func:`run_within`, and ``tests/checked_run.py`` builds the test harness's
checked runs on it.
"""

import asyncio
import contextlib
import signal
import threading
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cuprum import CommandResult, ExecutionContext, SafeCmd

# Longer than cuprum takes to terminate, and then kill, a cancelled child.
_LET_GO_AFTER = 2.0
# What the two cancellations may take beyond a deadline.
ALLOWANCE = 2 * _LET_GO_AFTER


async def _within(
    running: cabc.Coroutine[typ.Any, typ.Any, CommandResult], limit: float | None
) -> CommandResult:
    """Await a command's run, and stop waiting for it past ``limit`` seconds.

    A cancelled cuprum 0.1.0 run reads both pipes to their end, which a
    descendant can put off without limit; a second cancellation stops that.

    Returns
    -------
    CommandResult
        How the command ended.

    Raises
    ------
    TimeoutError
        If it was still running or being read at the deadline.
    """
    task = asyncio.ensure_future(running)
    try:
        done, _ = await asyncio.wait({task}, timeout=limit)
        if done:
            return task.result()
        raise TimeoutError
    finally:
        # Past the deadline, or cancelled from outside, which ``wait`` does not
        # pass on. Either way the exception in flight goes on once this ends.
        if not task.done():
            await _stop(task)


async def _stop(task: asyncio.Task[CommandResult]) -> None:
    """Cancel a command's run, again if it is still reading, then give it up."""
    for _ in range(2):
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=_LET_GO_AFTER)
        if done:
            return


@contextlib.contextmanager
def _interrupt_cancels(
    loop: asyncio.AbstractEventLoop, main: asyncio.Task[CommandResult]
) -> cabc.Generator[None]:
    """Make an interrupt cancel ``main`` while ``loop`` runs it.

    A ``KeyboardInterrupt`` raised wherever the loop happens to be can land
    inside the spawning of a child, which nothing would then end. A handler
    other than Python's own, and a thread other than the main one, are left be.

    Yields
    ------
    None
        While the handler is in place.

    Raises
    ------
    KeyboardInterrupt
        Once the run an interrupt cancelled has ended.
    asyncio.CancelledError
        If the run was cancelled otherwise.
    """
    ours = (
        signal.getsignal(signal.SIGINT) is signal.default_int_handler
        and threading.current_thread() is threading.main_thread()
    )
    if ours:
        loop.add_signal_handler(signal.SIGINT, main.cancel)
    try:
        yield
    except asyncio.CancelledError:
        if main.cancelling():  # which only the interrupt has asked for
            raise KeyboardInterrupt from None
        raise
    finally:
        if ours:
            loop.remove_signal_handler(signal.SIGINT)  # restores Python's own


def _run_loop(
    waiting: cabc.Coroutine[typ.Any, typ.Any, CommandResult],
) -> CommandResult:
    """Run ``waiting`` in a loop of its own, which closes without waiting.

    ``asyncio.run`` awaits whatever is left as it closes.

    Returns
    -------
    CommandResult
        What ``waiting`` gave.
    """
    loop = asyncio.new_event_loop()
    main = loop.create_task(waiting)
    try:
        with _interrupt_cancels(loop, main):
            try:
                return loop.run_until_complete(main)
            finally:
                if not main.done():  # something else broke out of the loop
                    main.cancel()
                    loop.run_until_complete(asyncio.wait({main}, timeout=ALLOWANCE))
    finally:
        loop.close()


def run_within(
    command: SafeCmd,
    *,
    timeout: float | None = None,
    context: ExecutionContext | None = None,
    echo: bool = False,
) -> CommandResult:
    """Run ``command`` and give how it ended, whatever its exit status.

    Output is captured, or with ``echo`` streamed to this process instead. Past
    ``timeout`` the child is terminated, then killed, and the call returns even
    if a descendant, not signalled, still holds its output: within ``timeout``
    plus :data:`ALLOWANCE` (4) seconds, scheduling apart. A run still
    unfinished then is left behind, and the call ends in ``TimeoutError``.

    Returns
    -------
    CommandResult
        The exit status and what the command printed.

    Examples
    --------
    >>> run_within(command, timeout=60.0).exit_code  # doctest: +SKIP
    0
    """
    running = command.run(capture=not echo, echo=echo, context=context)
    return _run_loop(_within(running, timeout))
