"""Run one catalogued command and require it to succeed, for tests.

The deadline is ``scripts/process_run.py``'s; this adds the failure for a
non-zero exit. The workload baseline, the mount images and the upstream corpus
tests use ``run_checked``.
"""

import sys
import typing as typ
from pathlib import Path

# ``make baseline`` runs a script from tests/ as a file, which puts that
# directory on the path and not the repository root.
if not __package__:
    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.process_run import ALLOWANCE, run_within

if typ.TYPE_CHECKING:
    from cuprum import ExecutionContext, SafeCmd

__all__ = ["ALLOWANCE", "run_checked"]


def run_checked(
    command: SafeCmd,
    *,
    timeout: float | None = None,
    context: ExecutionContext | None = None,
    echo: bool = False,
) -> str:
    """Run ``command`` and give its standard output.

    Output is captured, or with ``echo`` streamed to this process instead. The
    deadline is :func:`scripts.process_run.run_within`'s: a run past
    ``timeout`` raises ``TimeoutError`` within ``timeout`` plus
    :data:`ALLOWANCE` seconds, scheduling apart.

    Returns
    -------
    str
        What the command printed; empty when it was echoed.

    Raises
    ------
    RuntimeError
        If the command exits with another status than zero.
    """
    result = run_within(command, timeout=timeout, context=context, echo=echo)
    if not result.ok:
        said = f"{result.stdout or ''}{result.stderr or ''}"
        msg = f"{command.argv_with_program}: exit {result.exit_code}\n{said}"
        raise RuntimeError(msg)
    return result.stdout or ""
