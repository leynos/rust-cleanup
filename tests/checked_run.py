"""Run one catalogued command for a test helper, and fail when it fails.

cuprum 0.1.0 neither raises for a non-zero exit nor takes a deadline, so both
are here.
"""

import asyncio
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cuprum import CommandResult, ExecutionContext, SafeCmd

# Longer than cuprum takes to terminate, and then kill, a cancelled child.
_LET_GO_AFTER = 2.0


async def _within(
    running: cabc.Coroutine[typ.Any, typ.Any, CommandResult], limit: float | None
) -> CommandResult:
    """Await a command's run, and stop waiting for it past ``limit`` seconds.

    A cancelled cuprum 0.1.0 run ends its child and then reads both pipes to
    their end, which a descendant holding one can put off without limit. A
    second cancellation stops that reading.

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
    """Cancel a command's run, and again if it is still reading its pipes."""
    task.cancel()
    done, _ = await asyncio.wait({task}, timeout=_LET_GO_AFTER)
    if not done:
        task.cancel()
        await asyncio.wait({task})


def run_checked(
    command: SafeCmd,
    *,
    timeout: float | None = None,
    context: ExecutionContext | None = None,
    echo: bool = False,
) -> str:
    """Run ``command`` and give its standard output.

    Output is captured, or with ``echo`` streamed to this process instead. Past
    ``timeout`` the child is terminated, then killed, and the call returns even
    if a descendant still holds its output. The descendant is not signalled and
    may outlive the call.

    Returns
    -------
    str
        What the command printed; empty when it was echoed.

    Raises
    ------
    RuntimeError
        If the command exits with another status than zero.
    """
    running = command.run(capture=not echo, echo=echo, context=context)
    result = asyncio.run(_within(running, timeout))
    if not result.ok:
        said = f"{result.stdout or ''}{result.stderr or ''}"
        msg = f"{command.argv_with_program}: exit {result.exit_code}\n{said}"
        raise RuntimeError(msg)
    return result.stdout or ""
