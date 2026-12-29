"""Run bounded installed commands through the existing Cuprum deadline.

This neutral test helper is shared by wheel verification and qualification.
It depends on neither the wheel verifier nor any installed_lane module.
For example, captured(command, context) retains at most one MiB per stream.
"""

import dataclasses
import io
import sys
import typing as typ

from checked_run import run_within
from cuprum import Program, ProgramCatalogue, ProjectSettings, current_context, sh
from installed_contract import MIB, require
from installed_stream import BoundedLog
from installed_utf8 import Echo

if typ.TYPE_CHECKING:
    from cuprum import CommandResult, ExecutionContext, SafeCmd, SafeCmdBuilder

ENV = Program("/usr/bin/env")
CATALOGUE = ProgramCatalogue(projects=[ProjectSettings("wheel", (ENV,), (), ())])


def require_bounded_observers() -> None:
    """Refuse unbounded line observers before any qualification child starts.

    For example, both captured inspection and exit-only fixture commands call
    this guard before selecting their different output policies.
    """
    require(
        not current_context().observe_hooks, "unbounded qualification line observer"
    )


def python_command() -> SafeCmdBuilder:
    """Resolve the current interpreter only at the Python command boundary.

    Returns
    -------
    SafeCmdBuilder
        For example, python_command()("-V") constructs the checked interpreter.
    """
    program = Program(sys.executable)
    catalogue = ProgramCatalogue(
        projects=[ProjectSettings("installed-python", (program,), (), ())]
    )
    return sh.make(program, catalogue=catalogue)


def logged(
    command: SafeCmd,
    context: ExecutionContext,
    sink: BoundedLog,
    seconds: float,
) -> int:
    """Stream one catalogued qualification command through the existing deadline.

    Returns
    -------
    int
        Its actual exit code. For example, exit five is never converted to zero.
    """
    require_bounded_observers()
    stdout, stderr = Echo(sink), Echo(sink)
    context = dataclasses.replace(
        context,
        stdout_sink=typ.cast("typ.IO[str]", stdout),
        stderr_sink=typ.cast("typ.IO[str]", stderr),
        errors="strict",
    )
    # Cuprum overlays the parent environment. Reuse the existing installed
    # harness's env -i boundary so only the explicitly selected values survive.
    assignments = tuple(
        f"{key}={value}" for key, value in sorted((context.env or {}).items())
    )
    isolated = sh.make(ENV, catalogue=CATALOGUE)(
        "-i", *assignments, *command.argv_with_program
    )
    result = run_within(isolated, context=context, timeout=seconds, echo=True)
    stdout.buffer.finish()
    stderr.buffer.finish()
    require(not sink.overflow, "qualification log overflow")
    return result.exit_code


def captured(
    command: SafeCmd, context: ExecutionContext, seconds: float = 120
) -> CommandResult:
    """Bound both streams before constructing a captured command result.

    Returns
    -------
    CommandResult
        At most one MiB per stream; excess output is drained and refused.
    """
    require_bounded_observers()
    with (
        io.StringIO() as output,
        io.StringIO() as error,
        BoundedLog(output, MIB) as stdout,
        BoundedLog(error, MIB) as stderr,
    ):
        out_echo, err_echo = Echo(stdout), Echo(stderr)
        selected = dataclasses.replace(
            context, stdout_sink=out_echo, stderr_sink=err_echo, errors="strict"
        )
        result = run_within(command, context=selected, timeout=seconds, echo=True)
        out_echo.buffer.finish()
        err_echo.buffer.finish()
        require(not (stdout.overflow or stderr.overflow), "command capture overflow")
        return dataclasses.replace(
            result, stdout=output.getvalue(), stderr=error.getvalue()
        )
