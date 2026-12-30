"""Bind capability tests only to an explicit, identity-checked CmdMox shim.

The default Commands execution port stays disabled. This test-only adapter
requires a registered, matching non-passthrough mock before any process runs.
It never selects a host launcher through PATH.
"""

import os
import stat
import typing as typ
from pathlib import Path

import managed_capability_commands as commands
from cmd_mox.shimgen import SHIM_PATH
from cuprum import Program, ProgramCatalogue, ProjectSettings
from installed_contract import require
from managed_capability_commands import bounded_execution

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import pytest
    from cmd_mox import CmdMox
    from cuprum import CommandResult, ExecutionContext, SafeCmd


def _same_shim(root: Path, identity: os.stat_result, command: SafeCmd) -> None:
    """Refuse a replaced private directory, launcher or installed shim target."""
    current = root.lstat()
    require(
        (current.st_dev, current.st_ino, current.st_uid, stat.S_IMODE(current.st_mode))
        == (identity.st_dev, identity.st_ino, os.getuid(), 0o700),
        "substituted CmdMox capability directory",
    )
    shim = root / "fixture-env"
    require(command.program == Program(str(shim)), "substituted capability programme")
    require(
        shim.is_symlink() and shim.resolve() == SHIM_PATH,
        "substituted CmdMox capability launcher",
    )


def _matching_mock(cmd_mox: CmdMox, command: SafeCmd) -> None:
    """Require an unconsumed exact mock, with passthrough disabled."""
    double = cmd_mox.mocks.get("fixture-env")
    require(
        double is not None
        and double.handler is None
        and not double.passthrough_mode
        and double.expectation.args == list(command.argv)
        and len(double.invocations) < double.expectation.count,
        "missing or mismatched capability mock",
    )


def intercepted_execution(
    cmd_mox: CmdMox, monkeypatch: pytest.MonkeyPatch
) -> cabc.Callable[[SafeCmd, ExecutionContext, str, dict], CommandResult]:
    """Select only this active CmdMox instance's absolute private shim.

    Returns
    -------
    Callable
        An explicit fake execution port. For example, missing or mismatched
        expectations fail before the bounded subprocess dispatcher is reached.
    """
    directory = cmd_mox.environment.shim_dir
    require(directory is not None, "CmdMox environment is not active")
    root = Path(typ.cast("Path", directory))
    identity = root.lstat()
    require(
        root.is_absolute()
        and root.resolve() == root
        and identity.st_uid == os.getuid()
        and stat.S_IMODE(identity.st_mode) == stat.S_IRWXU,
        "unsafe CmdMox shim directory",
    )
    shim = root / "fixture-env"
    programme = Program(str(shim))
    monkeypatch.setattr(commands, "ENV", programme)
    monkeypatch.setattr(
        commands,
        "CATALOGUE",
        ProgramCatalogue(
            projects=[ProjectSettings("capability-mock", (programme,), (), ())]
        ),
    )

    def execute(
        command: SafeCmd, context: ExecutionContext, mode: str, observation: dict
    ) -> CommandResult:
        """Refuse substitutions and unmatched expectations before running the shim.

        Returns
        -------
        CommandResult
            Actual intercepted command output and status.
        """
        _same_shim(root, identity, command)
        _matching_mock(cmd_mox, command)
        return bounded_execution(command, context, mode, observation)

    return execute
