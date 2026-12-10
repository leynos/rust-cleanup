"""Resolution of Cargo's target and build directory identities.

A managed invocation must lease the directories Cargo will actually write
before Cargo starts. This module turns the raw settings discovered by
:mod:`rust_cleanup.cargo_config` into canonical directories, following Cargo's
workspace discovery and template rules, and maps them to managed units through
:mod:`rust_cleanup.lease_identity`.

Resolution is read-only and refuses to guess: a missing workspace, an unknown
template, an unresolved config include, a workspace-excluded package, or a
``--config`` that could redirect output raises
:class:`~rust_cleanup.lease_identity.LeaseIdentityError` before anything runs.
"""

import dataclasses
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_config import _configured_value
from rust_cleanup.cargo_settings import (
    BUILD_DIR_ENVS,
    BUILD_DIR_OPTION,
    CONFIG_OPTION,
    TARGET_DIR_ENVS,
    TARGET_DIR_OPTION,
    _ConfiguredValue,
    _named_values,
    _raw_value,
    _ResolutionContext,
    cargo_arguments,
    effective_environment,
)
from rust_cleanup.cargo_workspace import workspace_for
from rust_cleanup.lease_identity import (
    TARGET_DIR_NAME,
    LeaseIdentityError,
    canonical_path,
    lease_units,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

WORKSPACE_ROOT_PLACEHOLDER = "{workspace-root}"
CHDIR_OPTIONS = ("--chdir", "-C")


@dataclasses.dataclass(frozen=True, slots=True)
class BuildDirectories:
    """The Cargo directories one managed invocation may write.

    Attributes
    ----------
    target_dir : pathlib.Path
        Canonical directory holding final build artefacts.
    build_dir : pathlib.Path
        Canonical directory holding Cargo's intermediate build output. Equal to
        ``target_dir`` unless Cargo was configured with a separate build
        directory.
    """

    target_dir: Path
    build_dir: Path


def _is_assignment(argument: str) -> bool:
    """Report whether ``argument`` is a ``NAME=value`` environment assignment.

    Returns
    -------
    bool
        Whether the argument contains a name and value.
    """
    name, separator, _value = argument.partition("=")
    return bool(separator) and bool(name)


def _chdir_values(arguments: cabc.Sequence[str]) -> list[str]:
    """Return ``env --chdir`` values from a wrapped command, if any.

    Only GNU ``env`` options are interpreted, and only before the command it
    runs. A ``--chdir`` belonging to another program is left alone.

    Returns
    -------
    list[str]
        Raw directory values supplied to ``env``.
    """
    words = cargo_arguments(arguments)
    try:
        command_index = next(
            index for index, word in enumerate(words) if not _is_assignment(word)
        )
    except StopIteration:
        return []
    if Path(words[command_index]).name != "env":
        return []
    values: list[str] = []
    index = command_index + 1
    while index < len(words):
        argument = words[index]
        if not argument.startswith("-"):
            break
        if argument in CHDIR_OPTIONS and index + 1 < len(words):
            values.append(words[index + 1])
            index += 1
        elif argument.startswith(f"{CHDIR_OPTIONS[0]}="):
            values.append(argument.removeprefix(f"{CHDIR_OPTIONS[0]}="))
        elif argument.startswith("-C") and argument != "-C":
            values.append(argument.removeprefix("-C"))
        index += 1
    return values


def _effective_cwd(cwd: Path, arguments: cabc.Sequence[str]) -> Path:
    """Return the working directory Cargo observes after wrapper options.

    Returns
    -------
    pathlib.Path
        The canonical directory Cargo runs in.

    Raises
    ------
    LeaseIdentityError
        If ``env`` changes directory more than once with different targets.
    """
    values = _chdir_values(arguments)
    if not values:
        return cwd
    resolved = {
        canonical_path(Path(value) if Path(value).is_absolute() else cwd / value)
        for value in values
    }
    if len(resolved) != 1:
        msg = "the wrapped env changes directory more than once; refusing to guess"
        raise LeaseIdentityError(msg)
    return resolved.pop()


def _substitute_workspace_root(value: str, workspace: Path | None) -> str:
    """Replace Cargo's workspace-root template with the actual root.

    Returns
    -------
    str
        The value with the supported template expanded.

    Raises
    ------
    LeaseIdentityError
        If the value uses any other template, which Cargo may expand to a
        directory this resolver cannot lease.
    """
    if "{" not in value:
        return value
    if WORKSPACE_ROOT_PLACEHOLDER not in value:
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    if workspace is None:
        msg = "a Cargo output path uses {workspace-root} but no workspace was found"
        raise LeaseIdentityError(msg)
    expanded = value.replace(WORKSPACE_ROOT_PLACEHOLDER, str(workspace))
    if "{" in expanded:
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    return expanded


def _resolve_setting(setting: _ConfiguredValue, workspace: Path | None) -> Path:
    """Resolve one raw setting to a canonical absolute directory.

    Returns
    -------
    pathlib.Path
        The canonical directory the setting names.

    Raises
    ------
    LeaseIdentityError
        If the value uses an unsupported template.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    expanded = _substitute_workspace_root(setting.value, workspace)
    raw = Path(expanded)
    return canonical_path(raw if raw.is_absolute() else setting.base / raw)


def _reject_config_override(arguments: cabc.Sequence[str]) -> None:
    """Refuse an invocation whose ``--config`` may redirect Cargo output.

    Raises
    ------
    LeaseIdentityError
        If Cargo's own arguments contain ``--config``.
    """
    cargo_argv = cargo_arguments(arguments)
    if CONFIG_OPTION in cargo_argv or any(
        argument.startswith(f"{CONFIG_OPTION}=") for argument in cargo_argv
    ):
        msg = (
            "--config may override Cargo's output directories and is not "
            "resolved by the lease launcher"
        )
        raise LeaseIdentityError(msg)


def _context(
    cwd: Path, arguments: cabc.Sequence[str], environment: cabc.Mapping[str, str]
) -> _ResolutionContext:
    """Return one shared resolution context for the invocation.

    Returns
    -------
    _ResolutionContext
        The effective working directory, environment, arguments, and workspace.
    """
    _reject_config_override(arguments)
    current = _effective_cwd(canonical_path(cwd), arguments)
    merged = effective_environment(arguments, environment)
    workspace = workspace_for(current, arguments)
    return _ResolutionContext(current, arguments, merged, workspace)


def _directories_from_context(context: _ResolutionContext) -> BuildDirectories:
    """Resolve both Cargo output directories from one context.

    Returns
    -------
    BuildDirectories
        The canonical target and build directories.

    Raises
    ------
    LeaseIdentityError
        If no identity can be established without guessing.
    """
    configured_target, configured_build = _configured_value(
        context.cwd, context.environment
    )
    target_setting = _raw_value(
        context, TARGET_DIR_OPTION, TARGET_DIR_ENVS, configured_target
    )
    build_setting = _raw_value(
        context, BUILD_DIR_OPTION, BUILD_DIR_ENVS, configured_build
    )
    if target_setting is None:
        if context.workspace is None:
            msg = (
                "cannot determine Cargo's target directory: no manifest was "
                "found and no target directory was named"
            )
            raise LeaseIdentityError(msg)
        target_setting = _ConfiguredValue(
            str(context.workspace / TARGET_DIR_NAME), context.cwd
        )
    target_dir = _resolve_setting(target_setting, context.workspace)
    if build_setting is None:
        return BuildDirectories(target_dir, target_dir)
    return BuildDirectories(
        target_dir, _resolve_setting(build_setting, context.workspace)
    )


def resolve_build_directories(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> BuildDirectories:
    """Resolve the Cargo directories one managed invocation may write.

    The precedence for both directories is Cargo's: command-line option,
    environment variable, configuration file, then the workspace default.
    Configuration is read from ``$CARGO_HOME`` and every ``.cargo`` directory
    between the filesystem root and Cargo's working directory, with deeper
    files overriding ancestor files. Relative values resolve against the
    documented base: the working directory for command-line and environment
    values, and the directory containing ``.cargo`` for configuration values.

    Parameters
    ----------
    cwd : pathlib.Path
        Working directory the managed invocation starts in.
    arguments : collections.abc.Sequence[str]
        The invocation's arguments, inspected for Cargo's naming options. The
        launcher passes the whole wrapped command line, so an option nested
        inside a wrapper is still seen.
    environment : collections.abc.Mapping[str, str]
        Environment the invocation inherits.

    Returns
    -------
    BuildDirectories
        The canonical target and build directories.

    Raises
    ------
    LeaseIdentityError
        If ``--config`` could override an output directory, an ``env`` wrapper
        changes directory ambiguously, or no identity can be established
        without guessing.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    return _directories_from_context(_context(cwd, arguments, environment))


def build_lease_units(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> tuple[Path, ...]:
    """Return the managed units one invocation must hold as shared leases.

    Every resolved output directory contributes itself and every ancestor, so
    a marker that appears after acquisition cannot move the cleaner's unit
    outside the held set.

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
        Distinct managed units in acquisition order.

    Raises
    ------
    LeaseIdentityError
        If the directories cannot be resolved.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    context = _context(cwd, arguments, environment)
    directories = _directories_from_context(context)
    named = [
        *_named_values(context, TARGET_DIR_OPTION, TARGET_DIR_ENVS),
        *_named_values(context, BUILD_DIR_OPTION, BUILD_DIR_ENVS),
    ]
    extra = tuple(_resolve_setting(setting, context.workspace) for setting in named)
    return lease_units((directories.target_dir, directories.build_dir, *extra))
