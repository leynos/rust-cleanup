"""Shared Cargo argument, environment, and setting primitives.

Cargo's output paths can be named on the command line, in environment
variables, or in configuration files. This module owns the small vocabulary
those sources share: the option and variable names, the argument separator
handling, the effective environment of a wrapped invocation, and the raw
setting values with the base each resolves against.

Configuration-file discovery lives in :mod:`rust_cleanup.cargo_config`;
workspace discovery and final resolution live in
:mod:`rust_cleanup.cargo_dirs`.
"""

import dataclasses
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


# Cargo accepts both spellings of the configured target directory.
TARGET_DIR_ENVS = ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR")
BUILD_DIR_ENVS = ("CARGO_BUILD_BUILD_DIR",)
TARGET_DIR_OPTION = "--target-dir"
BUILD_DIR_OPTION = "--build-dir"
MANIFEST_PATH_OPTION = "--manifest-path"
CONFIG_OPTION = "--config"
CARGO_HOME_VARIABLE = "CARGO_HOME"

_ARGUMENT_SEPARATOR = "--"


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


def cargo_arguments(arguments: cabc.Sequence[str]) -> cabc.Sequence[str]:
    """Return the arguments that belong to Cargo rather than its run program.

    Returns
    -------
    collections.abc.Sequence[str]
        The arguments before the first ``--`` separator.
    """
    for index, argument in enumerate(arguments):
        if argument == _ARGUMENT_SEPARATOR:
            return arguments[:index]
    return arguments


def _argument_value(arguments: cabc.Sequence[str], option: str) -> str | None:
    """Return the last value supplied for ``option`` in Cargo's arguments.

    Returns
    -------
    str | None
        The last raw value, or ``None`` when the option is absent.
    """
    values = _all_option_values(arguments, option)
    return values[-1] if values else None


def _environment_assignments(arguments: cabc.Sequence[str]) -> dict[str, str]:
    """Return ``NAME=value`` arguments that set Cargo's own variables.

    A launcher may wrap ``env CARGO_HOME=... CARGO_TARGET_DIR=... cargo ...``,
    which changes Cargo's configuration lookup and output just as the inherited
    environment does. Only values before Cargo's ``--`` separator count.

    Returns
    -------
    dict[str, str]
        The last assignment seen for each relevant variable.
    """
    names = {CARGO_HOME_VARIABLE, *TARGET_DIR_ENVS, *BUILD_DIR_ENVS}
    found: dict[str, str] = {}
    for argument in cargo_arguments(arguments):
        name, separator, value = argument.partition("=")
        if separator and name in names:
            found[name] = value
    return found


def effective_environment(
    arguments: cabc.Sequence[str], environment: cabc.Mapping[str, str]
) -> dict[str, str]:
    """Return the environment Cargo observes for this wrapped invocation.

    Returns
    -------
    dict[str, str]
        The inherited environment overlaid with relevant wrapper assignments.
    """
    merged = dict(environment)
    merged.update(_environment_assignments(arguments))
    return merged


def _all_option_values(arguments: cabc.Sequence[str], option: str) -> list[str]:
    """Return every value supplied for ``option`` in Cargo's arguments.

    Returns
    -------
    list[str]
        Raw values in command-line order.
    """
    values: list[str] = []
    index = 0
    cargo_argv = cargo_arguments(arguments)
    while index < len(cargo_argv):
        argument = cargo_argv[index]
        if argument == option and index + 1 < len(cargo_argv):
            values.append(cargo_argv[index + 1])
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
        Canonical working directory Cargo will observe.
    arguments : collections.abc.Sequence[str]
        Wrapped invocation arguments.
    environment : collections.abc.Mapping[str, str]
        Effective environment, including relevant wrapper assignments.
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
    from_option = _argument_value(context.arguments, option)
    if from_option is not None:
        return _ConfiguredValue(from_option, context.cwd)
    for variable in variables:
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
    values.extend(
        _ConfiguredValue(context.environment[variable], context.cwd)
        for variable in variables
        if variable in context.environment
    )
    return values
