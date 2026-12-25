"""Decide what one managed invocation must lease.

:mod:`rust_cleanup.cargo_dirs` resolves where Cargo would write. This module
adds the one policy above it: a command that builds nothing, with no tree to
write, needs no lease.
"""

import typing as typ

from rust_cleanup.cargo_command import _builds_nothing
from rust_cleanup.cargo_config import _configured_value
from rust_cleanup.cargo_dirs import resolution_context, units_for_context
from rust_cleanup.cargo_settings import (
    BUILD_DIR_ENVS,
    BUILD_DIR_OPTION,
    TARGET_DIR_ENVS,
    TARGET_DIR_OPTION,
    _named_values,
    _ResolutionContext,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def lease_units_for(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> tuple[Path, ...]:
    """Return the managed units one invocation must hold as shared leases.

    Parameters
    ----------
    cwd : pathlib.Path
        Working directory the managed invocation starts in.
    arguments : collections.abc.Sequence[str]
        The invocation's arguments.
    environment : collections.abc.Mapping[str, str]
        Environment the invocation inherits.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Distinct managed units in acquisition order; none for a command that
        builds nothing outside a workspace with no directory named.

    Raises
    ------
    LeaseIdentityError
        If the directories cannot be resolved.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    context = resolution_context(cwd, arguments, environment)
    if _has_nothing_to_lease(context):
        return ()
    return units_for_context(context)


def _has_nothing_to_lease(context: _ResolutionContext) -> bool:
    """Report whether no tree exists for this invocation to write.

    Returns
    -------
    bool
        Whether the command builds nothing, there is no workspace, and no
        option, variable or configuration names a directory.
    """
    if context.workspace is not None or not _builds_nothing(context.cargo_argv):
        return False
    named = (
        *_named_values(context, TARGET_DIR_OPTION, TARGET_DIR_ENVS),
        *_named_values(context, BUILD_DIR_OPTION, BUILD_DIR_ENVS),
        *context.command_line.named_targets,
        *context.command_line.named_builds,
        *_configured_value(context.cwd, context.environment),
    )
    return all(setting is None for setting in named)
