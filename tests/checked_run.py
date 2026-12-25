"""Run one catalogued command for a test helper, and fail when it fails.

cuprum 0.1.0 neither raises for a non-zero exit nor takes a deadline, so both
are here.
"""

import asyncio
import typing as typ

if typ.TYPE_CHECKING:
    from cuprum import ExecutionContext, SafeCmd


def run_checked(
    command: SafeCmd,
    *,
    timeout: float | None = None,
    context: ExecutionContext | None = None,
    echo: bool = False,
) -> str:
    """Run ``command`` and give its standard output.

    Output is captured, or with ``echo`` streamed to this process instead. Past
    ``timeout`` the child is terminated, then killed.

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
    result = asyncio.run(asyncio.wait_for(running, timeout))
    if not result.ok:
        said = f"{result.stdout or ''}{result.stderr or ''}"
        msg = f"{command.argv_with_program}: exit {result.exit_code}\n{said}"
        raise RuntimeError(msg)
    return result.stdout or ""
