"""Launch CrossHair with an explicit environment and a wall-clock deadline.

The verification runner decides which claims to check. This module owns the
catalogued process and returns its output even when it exits unsuccessfully.
What a launch takes from its surroundings is a :class:`Launch`, so a caller can
give its own.
"""

import dataclasses
import os
import shutil
import sysconfig
import tempfile
import time
import typing as typ

from cuprum import (
    CommandResult,
    ExecutionContext,
    Program,
    ProgramCatalogue,
    ProjectSettings,
    SafeCmd,
    scoped,
    sh,
)

from scripts.contract_source import UnverifiedError
from scripts.process_run import run_within

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


ENV = Program("env")
# The caller's variables CrossHair is given. How many variables a process has
# can decide whether a claim is confirmed, so none of the others reach it.
PASSED = ("PATH", "HOME", "TMPDIR")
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


class Runner(typ.Protocol):
    """Run a command to its end, or raise ``TimeoutError`` at the deadline."""

    def __call__(
        self, command: SafeCmd, *, timeout: float, context: ExecutionContext
    ) -> CommandResult:
        """Run ``command``, as :func:`scripts.process_run.run_within` does."""


def _interpreter_scripts() -> str:
    """Give the directory of this interpreter's console scripts.

    Returns
    -------
    str
        The directory.
    """
    return sysconfig.get_path("scripts")


@dataclasses.dataclass(frozen=True, slots=True)
class Launch:
    """What a search takes from its surroundings.

    Attributes
    ----------
    scripts : str | None
        Where CrossHair is looked for. The default is beside this interpreter,
        not wherever ``PATH`` finds one, because the run states the versions
        installed here; ``None`` searches ``PATH``.
    passed : tuple[str, ...]
        The variables of ``inherited`` that CrossHair is given.
    inherited : collections.abc.Mapping[str, str]
        The caller's variables.
    temporary : collections.abc.Callable[[], str]
        Names the temporary directory that stands in for a variable of
        ``passed`` which ``inherited`` lacks.
    now : collections.abc.Callable[[], float]
        The clock that deadlines are set and read by, in seconds.
    run : Runner
        Runs the command under its remaining time.

    Examples
    --------
    >>> Launch(now=lambda: 0.0).now()
    0.0
    """

    scripts: str | None = dataclasses.field(default_factory=_interpreter_scripts)
    passed: tuple[str, ...] = PASSED
    inherited: cabc.Mapping[str, str] = dataclasses.field(
        default_factory=lambda: os.environ
    )
    temporary: cabc.Callable[[], str] = tempfile.gettempdir
    now: cabc.Callable[[], float] = time.monotonic
    run: Runner = run_within


@dataclasses.dataclass(frozen=True, slots=True)
class Setting:
    """What the searches of one harness share.

    Attributes
    ----------
    source : Path
        The directory CrossHair runs in.
    variables : dict[str, str]
        The environment it is started with.
    deadline : float
        When, on the launch's clock, a search must have ended.
    """

    source: Path
    variables: dict[str, str]
    deadline: float


def _launch_parameters(deadline: float, launch: Launch) -> tuple[str, float]:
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
    remaining = deadline - launch.now()
    if remaining <= 0:
        raise UnverifiedError(message)
    crosshair = shutil.which("crosshair", path=launch.scripts)
    if crosshair is None:
        message = "could not start CrossHair: not installed with this interpreter"
        raise UnverifiedError(message)
    return crosshair, remaining


def run_crosshair(
    arguments: tuple[str, ...], setting: Setting, *, launch: Launch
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
    crosshair, remaining = _launch_parameters(setting.deadline, launch)
    given = (f"{name}={value}" for name, value in setting.variables.items())
    context = ExecutionContext(cwd=setting.source)
    with scoped(allowlist=CATALOGUE.allowlist):
        command = sh.make(ENV, catalogue=CATALOGUE)("-i", *given, crosshair, *arguments)
        try:
            result = launch.run(command, timeout=remaining, context=context)
        except TimeoutError as error:
            message = "stopped at the wall-clock limit"
            raise UnverifiedError(message) from error
        except OSError as error:
            message = f"could not start CrossHair: {error}"
            raise UnverifiedError(message) from error
    return result.exit_code, result.stdout or "", result.stderr or ""
