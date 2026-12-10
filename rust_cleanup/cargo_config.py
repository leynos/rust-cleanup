"""Cargo configuration discovery and raw output-directory settings.

Cargo names its target and build directories through configuration files,
environment variables, and command-line options. This module reads the two
configuration sources Cargo consults - ``$CARGO_HOME`` and every ``.cargo``
directory between the filesystem root and the working directory - applies the
documented precedence, and returns the raw values with the base each resolves
against.

Nothing here creates an output directory or invokes Cargo, so a managed
invocation can be refused before it touches the tree. Workspace discovery and
final path resolution live in :mod:`rust_cleanup.cargo_dirs`.
"""

import dataclasses
import tomllib
import typing as typ
from pathlib import Path

from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import LeaseIdentityError, canonical_path
from rust_cleanup.xdg import user_home

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Cargo accepts both spellings of the configured target directory.
TARGET_DIR_ENVS = ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR")
BUILD_DIR_ENVS = ("CARGO_BUILD_BUILD_DIR",)
TARGET_DIR_OPTION = "--target-dir"
BUILD_DIR_OPTION = "--build-dir"
MANIFEST_PATH_OPTION = "--manifest-path"
CONFIG_OPTION = "--config"

# Cargo reads either spelling inside a ``.cargo`` directory, preferring the
# documented ``config.toml`` when both exist.
CONFIG_FILE_NAMES = ("config.toml", "config")


@dataclasses.dataclass(frozen=True, slots=True)
class _ConfiguredValue:
    """One raw directory setting and the base it resolves against.

    Attributes
    ----------
    value : str
        Raw value exactly as configuration, the environment, or the command
        line supplied it.
    base : pathlib.Path
        Directory a relative value resolves against.
    """

    value: str
    base: Path


def _read_build_settings(path: Path) -> dict[str, str]:
    """Return the ``build`` table's directory settings from one config file.

    Parameters
    ----------
    path : pathlib.Path
        Cargo configuration file to read.

    Returns
    -------
    dict[str, str]
        Present ``target-dir`` and ``build-dir`` values, keyed by their TOML
        names.

    Raises
    ------
    LeaseIdentityError
        If the file cannot be parsed or a setting is not a string.
    """
    try:
        with path.open("rb") as config_file:
            data: object = tomllib.load(config_file)
    except FileNotFoundError:
        return {}
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        msg = f"cannot read Cargo configuration {path}: {error}"
        raise LeaseIdentityError(msg) from error
    build = data.get("build") if isinstance(data, dict) else None
    if build is None:
        return {}
    if not isinstance(build, dict):
        msg = f"Cargo configuration {path} has a non-table build section"
        raise LeaseIdentityError(msg)
    settings: dict[str, str] = {}
    for key in ("target-dir", "build-dir"):
        value = build.get(key)
        if value is None:
            continue
        if not isinstance(value, str):
            msg = f"Cargo configuration {path} has a non-string build.{key}"
            raise LeaseIdentityError(msg)
        settings[key] = value
    return settings


def _cargo_home(environment: cabc.Mapping[str, str]) -> Path:
    """Return the Cargo home directory the configuration lookup reads.

    Returns
    -------
    pathlib.Path
        The configured or default Cargo home.

    Raises
    ------
    LeaseIdentityError
        If a relative ``CARGO_HOME`` cannot be anchored or no home is known.
    """
    configured = environment.get("CARGO_HOME")
    if configured:
        return canonical_path(Path(configured))
    try:
        return user_home(environment) / ".cargo"
    except CleanupError as error:
        msg = f"cannot locate Cargo home: {error}"
        raise LeaseIdentityError(msg) from error


def _config_candidates(
    cwd: Path, environment: cabc.Mapping[str, str]
) -> list[tuple[Path, Path]]:
    """Return config files and their relative-path base, lowest precedence first.

    Returns
    -------
    list[tuple[pathlib.Path, pathlib.Path]]
        ``(base, config)`` pairs. Later entries override earlier ones.
    """
    candidates: list[tuple[Path, Path]] = []
    cargo_home = _cargo_home(environment)
    for name in CONFIG_FILE_NAMES:
        config = cargo_home / name
        if config.is_file():
            candidates.append((cargo_home.parent, config))
            break
    ancestors = list(reversed((cwd, *cwd.parents)))
    for directory in ancestors:
        for name in CONFIG_FILE_NAMES:
            config = directory / ".cargo" / name
            if config.is_file():
                candidates.append((directory, config))
                break
    return candidates


def _configured_value(
    cwd: Path, environment: cabc.Mapping[str, str]
) -> tuple[_ConfiguredValue | None, _ConfiguredValue | None]:
    """Return configured target and build directories, lowest precedence first.

    Later configuration files override earlier ones, as Cargo documents.

    Returns
    -------
    tuple[_ConfiguredValue | None, _ConfiguredValue | None]
        The effective ``target-dir`` and ``build-dir`` settings.
    """
    target: _ConfiguredValue | None = None
    build: _ConfiguredValue | None = None
    for base, config in _config_candidates(cwd, environment):
        settings = _read_build_settings(config)
        if "target-dir" in settings:
            target = _ConfiguredValue(settings["target-dir"], base)
        if "build-dir" in settings:
            build = _ConfiguredValue(settings["build-dir"], base)
    return target, build


def _argument_value(arguments: cabc.Sequence[str], option: str) -> str | None:
    """Return the last value supplied for ``option`` in ``arguments``.

    Returns
    -------
    str | None
        The last raw value, or ``None`` when the option is absent.
    """
    values = _all_option_values(arguments, option)
    return values[-1] if values else None


def _environment_assignments(arguments: cabc.Sequence[str]) -> dict[str, str]:
    """Return ``NAME=value`` arguments that set Cargo's output variables.

    A launcher may wrap ``env CARGO_TARGET_DIR=... cargo ...``, which names an
    output just as the environment does. Reading those assignments leases an
    extra tree in the worst case, which is safer than missing one.

    Returns
    -------
    dict[str, str]
        The last assignment seen for each relevant variable.
    """
    names = {*TARGET_DIR_ENVS, *BUILD_DIR_ENVS}
    found: dict[str, str] = {}
    for argument in arguments:
        name, separator, value = argument.partition("=")
        if separator and name in names:
            found[name] = value
    return found


def _all_option_values(arguments: cabc.Sequence[str], option: str) -> list[str]:
    """Return every value supplied for ``option`` in ``arguments``.

    Returns
    -------
    list[str]
        Raw values in command-line order.
    """
    values: list[str] = []
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        if argument == option and index + 1 < len(arguments):
            values.append(arguments[index + 1])
            index += 1
        elif argument.startswith(f"{option}="):
            values.append(argument.removeprefix(f"{option}="))
        index += 1
    return values


@dataclasses.dataclass(frozen=True, slots=True)
class _ResolutionContext:
    """Inputs shared by one invocation's setting resolvers.

    Attributes
    ----------
    cwd : pathlib.Path
        Canonical working directory.
    arguments : collections.abc.Sequence[str]
        Wrapped invocation arguments.
    environment : collections.abc.Mapping[str, str]
        Inherited environment.
    workspace : pathlib.Path | None
        Workspace root used by the default and the template.
    """

    cwd: Path
    arguments: cabc.Sequence[str]
    environment: cabc.Mapping[str, str]
    workspace: Path | None


def _raw_value(
    context: _ResolutionContext,
    option: str,
    variables: tuple[str, ...],
    configured: _ConfiguredValue | None,
) -> _ConfiguredValue | None:
    """Apply Cargo's precedence: command line, environment, then config.

    Returns
    -------
    _ConfiguredValue | None
        The effective raw setting, or ``None`` when none was supplied.
    """
    arguments = context.arguments
    assignment = _environment_assignments(arguments)
    from_option = _argument_value(arguments, option)
    if from_option is not None:
        return _ConfiguredValue(from_option, context.cwd)
    for variable in variables:
        if variable in assignment:
            return _ConfiguredValue(assignment[variable], context.cwd)
        if variable in context.environment:
            return _ConfiguredValue(context.environment[variable], context.cwd)
    return configured


def _named_values(
    context: _ResolutionContext,
    option: str,
    variables: tuple[str, ...],
) -> list[_ConfiguredValue]:
    """Return every command-line or environment value that names a directory.

    Cargo has one effective value, but more than one spelling can be visible
    at once, for example a wrapper's ``CARGO_TARGET_DIR=...`` assignment beside
    an ambient ``CARGO_BUILD_TARGET_DIR``. Leasing every named directory is
    deliberately conservative: an extra lease protects more output than the
    invocation may write, never less.

    Returns
    -------
    list[_ConfiguredValue]
        Distinct raw values, in discovery order.
    """
    values = [
        _ConfiguredValue(value, context.cwd)
        for value in _all_option_values(context.arguments, option)
    ]
    assignment = _environment_assignments(context.arguments)
    for variable in variables:
        if variable in assignment:
            values.append(_ConfiguredValue(assignment[variable], context.cwd))
        elif variable in context.environment:
            values.append(_ConfiguredValue(context.environment[variable], context.cwd))
    return values
