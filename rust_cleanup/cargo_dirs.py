"""Resolution of Cargo's target and build directory identities.

A managed invocation must lease the directories Cargo will actually write
before Cargo starts. This module turns the raw settings discovered by
:mod:`rust_cleanup.cargo_config` into canonical directories, following Cargo's
workspace discovery and template rules, and maps them to managed units through
:mod:`rust_cleanup.lease_identity`.

Resolution is read-only and refuses to guess: a missing workspace, an unknown
template, an unresolved config include, a workspace-excluded package, or a
``--config`` that cannot be read or decided raises
:class:`~rust_cleanup.lease_identity.LeaseIdentityError` before anything runs.
"""

import contextlib
import dataclasses
import re
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_command import _builds_nothing, _cargo_subcommand
from rust_cleanup.cargo_config import (
    CargoAliases,
    _configured_value,
    configured_aliases,
)
from rust_cleanup.cargo_overrides import command_line_config
from rust_cleanup.cargo_settings import (
    BUILD_DIR_ENVS,
    BUILD_DIR_OPTION,
    BUILD_DIR_SOURCES,
    TARGET_DIR_ENVS,
    TARGET_DIR_OPTION,
    TARGET_DIR_SOURCES,
    CommandLineConfig,
    _ConfiguredValue,
    _named_values,
    _raw_value,
    _ResolutionContext,
)
from rust_cleanup.cargo_workspace import workspace_for
from rust_cleanup.cargo_wrapper import parse_invocation
from rust_cleanup.lease_identity import (
    TARGET_DIR_NAME,
    LeaseIdentityError,
    canonical_path,
    lease_units,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

WORKSPACE_ROOT_PLACEHOLDER = "{workspace-root}"
_TEMPLATE_TOKEN = re.compile(r"\{[^}]*\}")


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


def _effective_cwd(cwd: Path, chdir: str | None) -> Path:
    """Return the working directory Cargo observes after wrapper options.

    Returns
    -------
    pathlib.Path
        The canonical directory Cargo runs in.
    """
    if chdir is not None:
        raw = Path(chdir)
        return canonical_path(raw if raw.is_absolute() else cwd / raw)
    return cwd


def _template_tokens(value: str) -> list[str]:
    """Return the supported template tokens, refusing any other spelling.

    Returns
    -------
    list[str]
        The template tokens in ``value``.

    Raises
    ------
    LeaseIdentityError
        If a brace is unbalanced or names an unsupported template.
    """
    if "{" not in value and "}" not in value:
        return []
    if value.count("{") != value.count("}"):
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    tokens = _TEMPLATE_TOKEN.findall(value)
    if any(token != WORKSPACE_ROOT_PLACEHOLDER for token in tokens):
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    return tokens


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
    if not _template_tokens(value):
        return value
    if workspace is None:
        msg = "a Cargo output path uses {workspace-root} but no workspace was found"
        raise LeaseIdentityError(msg)
    return value.replace(WORKSPACE_ROOT_PLACEHOLDER, str(workspace))


def _resolve_setting(
    setting: _ConfiguredValue, workspace: Path | None, *, expand_template: bool
) -> Path:
    """Resolve one raw setting to a canonical absolute directory.

    Returns
    -------
    pathlib.Path
        The canonical directory the setting names.

    Raises
    ------
    LeaseIdentityError
        If the value uses an unsupported template.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    value = (
        _substitute_workspace_root(setting.value, workspace)
        if expand_template
        else setting.value
    )
    raw = Path(value)
    return canonical_path(raw if raw.is_absolute() else setting.base / raw)


def _reject_alias(arguments: cabc.Sequence[str], aliases: CargoAliases) -> None:
    """Refuse an invocation whose subcommand is a Cargo alias.

    Cargo expands aliases before parsing, and an alias can name an output
    directory the launcher never sees. The launcher does not expand them, so a
    named alias is refused instead of leasing the default tree.

    Raises
    ------
    LeaseIdentityError
        If the subcommand names a configured or environment alias.
    """
    subcommand = _cargo_subcommand(arguments)
    if subcommand is not None and aliases.contains(subcommand):
        msg = (
            f"Cargo alias {subcommand!r} can redirect output and is not "
            "expanded by the lease launcher"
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
    invocation = parse_invocation(arguments, environment)
    current = _effective_cwd(canonical_path(cwd), invocation.chdir)
    command_line = command_line_config(invocation.cargo_argv, current)
    aliases = configured_aliases(current, invocation.environment)
    aliases = dataclasses.replace(
        aliases, configured=aliases.configured | command_line.aliases
    )
    _reject_alias(invocation.cargo_argv, aliases)
    workspace = workspace_for(current, invocation.cargo_argv)
    return _ResolutionContext(
        current,
        invocation.cargo_argv,
        invocation.environment,
        workspace,
        command_line,
    )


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
        context,
        TARGET_DIR_SOURCES,
        context.command_line.target,
        configured_target,
    )
    build_setting = _raw_value(
        context, BUILD_DIR_SOURCES, context.command_line.build, configured_build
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
    target_dir = _resolve_setting(
        target_setting, context.workspace, expand_template=False
    )
    if build_setting is None:
        return BuildDirectories(target_dir, target_dir)
    return BuildDirectories(
        target_dir,
        _resolve_setting(build_setting, context.workspace, expand_template=True),
    )


def resolve_build_directories(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> BuildDirectories:
    """Resolve the Cargo directories one managed invocation may write.

    The precedence for both directories is Cargo's: command-line option,
    ``CARGO_TARGET_DIR``, ``--config``, ``CARGO_BUILD_*`` variable,
    configuration file, then the workspace default.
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
        launcher passes the whole wrapped command line, so a direct Cargo
        invocation and one beneath GNU ``env`` expose those options. An
        opaque wrapper or non-Cargo program hides them.
    environment : collections.abc.Mapping[str, str]
        Environment the invocation inherits.

    Returns
    -------
    BuildDirectories
        The canonical target and build directories.

    Raises
    ------
    LeaseIdentityError
        If a ``--config`` cannot be read or decided, an ``env`` wrapper changes
        directory ambiguously, or no identity can be established without
        guessing.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    return _directories_from_context(_context(cwd, arguments, environment))


def build_lease_units(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> tuple[Path, ...]:
    """Return the managed units one invocation must hold as shared leases.

    Every resolved output directory contributes itself and every ancestor, so
    a marker that appears after acquisition cannot move the cleaner's unit
    outside the held set. With ``--config``, what would be written without it
    is held too, as is every directory any value names.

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
    context = _context(cwd, arguments, environment)
    if _has_nothing_to_lease(context):
        return ()
    directories = _directories_from_context(context)
    command_line = context.command_line
    target_names = [
        *_named_values(context, TARGET_DIR_OPTION, TARGET_DIR_ENVS),
        *command_line.named_targets,
    ]
    build_names = [
        *_named_values(context, BUILD_DIR_OPTION, BUILD_DIR_ENVS),
        *command_line.named_builds,
    ]
    extra = tuple(
        _resolve_setting(setting, context.workspace, expand_template=False)
        for setting in target_names
    ) + tuple(
        _resolve_setting(setting, context.workspace, expand_template=True)
        for setting in build_names
    )
    usual = _without_command_line(context)
    return lease_units((
        directories.target_dir,
        directories.build_dir,
        *usual,
        *extra,
    ))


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


def _without_command_line(context: _ResolutionContext) -> tuple[Path, ...]:
    """Return the directories the invocation would write with no ``--config``.

    Holding these as well means reading ``--config`` never narrows a lease.

    Returns
    -------
    tuple[pathlib.Path, ...]
        The two directories, or none when only ``--config`` names them.
    """
    if context.command_line == CommandLineConfig():
        return ()
    plain = dataclasses.replace(context, command_line=CommandLineConfig())
    with contextlib.suppress(LeaseIdentityError):
        directories = _directories_from_context(plain)
        return (directories.target_dir, directories.build_dir)
    return ()
