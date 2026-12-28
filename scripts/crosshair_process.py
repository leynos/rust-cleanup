"""Launch CrossHair with an explicit environment and a wall-clock deadline.

The verification runner decides which claims to check. This module owns the
catalogued process and returns its output even when it exits unsuccessfully.
"""

import shutil
import sysconfig
import time
import typing as typ

from cuprum import (
    ExecutionContext,
    Program,
    ProgramCatalogue,
    ProjectSettings,
    scoped,
    sh,
)

from scripts.contract_source import UnverifiedError
from tests.checked_run import run_within

if typ.TYPE_CHECKING:
    from pathlib import Path


ENV = Program("env")
# CrossHair is taken from beside this interpreter, not from wherever ``PATH``
# finds one: the run states the versions installed here.
SCRIPTS: str | None = sysconfig.get_path("scripts")
CATALOGUE = ProgramCatalogue(
    projects=(
        ProjectSettings(
            name="verify-contracts",
            programs=(ENV,),
            documentation_locations=("docs/developers-guide.md",),
            noise_rules=(),
        ),
    )
)


def _launch_parameters(deadline: float) -> tuple[str, float]:
    """Locate the interpreter's own CrossHair within the search budget.

    Returns
    -------
    tuple[str, float]
        Executable path and remaining seconds.

    Raises
    ------
    UnverifiedError
        If the budget has expired or the executable is missing.
    """
    message = "stopped at the wall-clock limit"
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise UnverifiedError(message)
    crosshair = shutil.which("crosshair", path=SCRIPTS)
    if crosshair is None:
        message = "could not start CrossHair: not installed with this interpreter"
        raise UnverifiedError(message)
    return crosshair, remaining


def run_crosshair(
    arguments: tuple[str, ...], source: Path, variables: dict[str, str], deadline: float
) -> tuple[int, str, str]:
    """Run CrossHair, stopping it at the wall-clock deadline.

    Returns
    -------
    tuple[int, str, str]
        Exit status, standard output, and standard error.

    Raises
    ------
    UnverifiedError
        If it cannot be started, or the deadline has passed or passes while it
        runs.
    """
    crosshair, remaining = _launch_parameters(deadline)
    given = (f"{name}={value}" for name, value in variables.items())
    context = ExecutionContext(cwd=source)
    with scoped(allowlist=CATALOGUE.allowlist):
        command = sh.make(ENV, catalogue=CATALOGUE)("-i", *given, crosshair, *arguments)
        try:
            result = run_within(command, timeout=remaining, context=context)
        except TimeoutError as error:
            message = "stopped at the wall-clock limit"
            raise UnverifiedError(message) from error
        except OSError as error:
            message = f"could not start CrossHair: {error}"
            raise UnverifiedError(message) from error
    return result.exit_code, result.stdout or "", result.stderr or ""
