"""Shared Cargo argument, environment, and setting primitives.

Cargo's output paths can be named on the command line, in environment
variables, or in configuration files. This module owns the small vocabulary
those sources share: the option and variable names and the raw setting values
with the base each resolves against. Wrapper interpretation lives in
:mod:`rust_cleanup.cargo_wrapper`.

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


def _argument_value(arguments: cabc.Sequence[str], option: str) -> str | None:
    """Return the last value supplied for ``option`` in Cargo's arguments.

    Returns
    -------
    str | None
        The last raw value, or ``None`` when the option is absent.
    """
    values = option_values(arguments, option)
    return values[-1] if values else None


def option_values(arguments: cabc.Sequence[str], option: str) -> list[str]:
    """Return every value supplied for ``option`` in Cargo's arguments.

    Both the space-separated and ``option=value`` spellings are read.

    Parameters
    ----------
    arguments : collections.abc.Sequence[str]
        Cargo's own arguments.
    option : str
        Option spelling to inspect, such as ``--target-dir``.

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
        Canonical working directory Cargo will observe.
    cargo_argv : collections.abc.Sequence[str]
        Cargo's own arguments, without the wrapper or its run program.
    environment : collections.abc.Mapping[str, str]
        Environment Cargo observes after wrapper changes.
    workspace : pathlib.Path | None
        Workspace root used by the default and the template.
    """

    cwd: Path
    cargo_argv: cabc.Sequence[str]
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
    from_option = _argument_value(context.cargo_argv, option)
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
        for value in option_values(context.cargo_argv, option)
    ]
    values.extend(
        _ConfiguredValue(context.environment[variable], context.cwd)
        for variable in variables
        if variable in context.environment
    )
    return values
