"""Interpret the wrapper around a managed Cargo invocation.

A gate launcher may wrap Cargo directly, or beneath a GNU ``env`` command that
changes environment variables or the working directory. The cleaner needs the
arguments and environment Cargo itself observes, not the wrapper's, because
``env -u CARGO_TARGET_DIR cargo build`` must resolve the workspace default
rather than an inherited override, and ``env -- cargo --config ...`` must still
expose Cargo's own ``--config``.

This module owns that interpretation as a pure transformation. It refuses a
wrapper form it cannot resolve rather than guessing, because a wrong guess
would lease a directory Cargo does not write or miss one it does.
"""

import dataclasses
import typing as typ
from pathlib import Path

from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

CARGO_PROGRAM = "cargo"
ENV_PROGRAM = "env"
ARGUMENT_SEPARATOR = "--"
_ASSIGNMENT = "="
_CHDIR_LONG = "--chdir"
_CHDIR_SHORT = "-C"
_UNSET_LONG = "--unset"
_UNSET_SHORT = "-u"
_IGNORE_LONG = "--ignore-environment"
_IGNORE_SHORT = "-i"
_HARMLESS_SHORT = frozenset({"-0", "-v"})


@dataclasses.dataclass(frozen=True, slots=True)
class WrappedInvocation:
    """The Cargo-facing view of one wrapped command line.

    Attributes
    ----------
    cargo_argv : collections.abc.Sequence[str]
        Cargo's own arguments before its ``--`` separator, or an empty tuple
        when the wrapped command is not Cargo.
    environment : dict[str, str]
        The environment Cargo observes, after wrapper unsets and assignments.
    chdir : str | None
        The raw directory change Cargo observes, or ``None``.
    """

    cargo_argv: tuple[str, ...]
    environment: dict[str, str]
    chdir: str | None


@dataclasses.dataclass(slots=True)
class _EnvOptions:
    """Changes one ``env`` wrapper applies to its command."""

    chdir: str | None = None
    ignore_environment: bool = False
    unsets: list[str] = dataclasses.field(default_factory=list)
    assignments: list[tuple[str, str]] = dataclasses.field(default_factory=list)


def parse_invocation(
    arguments: cabc.Sequence[str], environment: cabc.Mapping[str, str]
) -> WrappedInvocation:
    """Return the Cargo arguments, effective environment, and directory change.

    Parameters
    ----------
    arguments : collections.abc.Sequence[str]
        The whole wrapped command line.
    environment : collections.abc.Mapping[str, str]
        The environment the launcher inherits.

    Returns
    -------
    WrappedInvocation
        The Cargo-facing view of the invocation.

    Raises
    ------
    LeaseIdentityError
        If the wrapper uses an option this resolver cannot interpret, or two
        different directory changes are named.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    words = list(arguments)
    effective = dict(environment)
    index = 0
    chdir: str | None = None
    while index < len(words) and Path(words[index]).name == ENV_PROGRAM:
        index, chdir = _apply_env(words, index + 1, effective, chdir)
    cargo_argv = _cargo_arguments(words[index:])
    chdir = _merge_chdir(chdir, _cargo_chdir(cargo_argv))
    return WrappedInvocation(cargo_argv, effective, chdir)


def _apply_env(
    words: list[str],
    index: int,
    environment: dict[str, str],
    chdir: str | None,
) -> tuple[int, str | None]:
    """Apply one ``env`` wrapper and return the command index and directory.

    Returns
    -------
    tuple[int, str | None]
        The index of the wrapped command and its directory change.

    Raises
    ------
    LeaseIdentityError
        If an option is not supported or names a conflicting directory.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    options = _EnvOptions()
    while index < len(words):
        word = words[index]
        if word == ARGUMENT_SEPARATOR:
            index += 1
            break
        if _is_assignment(word):
            name, _separator, value = word.partition(_ASSIGNMENT)
            options.assignments.append((name, value))
            index += 1
            continue
        if not word.startswith("-") or word == "-":
            break
        index = _consume_env_option(words, index, options)
    if options.ignore_environment:
        environment.clear()
    for name in options.unsets:
        environment.pop(name, None)
    environment.update(options.assignments)
    return index, _merge_chdir(chdir, options.chdir)


def _consume_env_option(words: list[str], index: int, options: _EnvOptions) -> int:
    """Apply one ``env`` option and return the next word index.

    Returns
    -------
    int
        The index of the next word to examine.

    Raises
    ------
    LeaseIdentityError
        If the option is not supported or has no value.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    word = words[index]
    if word == "-":
        options.ignore_environment = True
        return index + 1
    if word.startswith("--"):
        return _consume_long_option(words, index, options)
    return _consume_short_option(words, index, options)


def _consume_long_option(words: list[str], index: int, options: _EnvOptions) -> int:
    """Apply one long ``env`` option.

    Returns
    -------
    int
        The index of the next word to examine.

    Raises
    ------
    LeaseIdentityError
        If the option is not supported or has no value.
    """
    word = words[index]
    if word == _IGNORE_LONG:
        options.ignore_environment = True
        return index + 1
    if word in {"--null", "--debug"}:
        return index + 1
    if word == _UNSET_LONG:
        options.unsets.append(_option_value(words, index, word))
        return index + 2
    if word.startswith(f"{_UNSET_LONG}="):
        options.unsets.append(word.removeprefix(f"{_UNSET_LONG}="))
        return index + 1
    if word == _CHDIR_LONG:
        options.chdir = _merge_chdir(options.chdir, _option_value(words, index, word))
        return index + 2
    if word.startswith(f"{_CHDIR_LONG}="):
        options.chdir = _merge_chdir(
            options.chdir, word.removeprefix(f"{_CHDIR_LONG}=")
        )
        return index + 1
    msg = f"unsupported env option in the managed invocation: {word}"
    raise LeaseIdentityError(msg)


def _consume_short_option(words: list[str], index: int, options: _EnvOptions) -> int:
    """Apply one short ``env`` option.

    Returns
    -------
    int
        The index of the next word to examine.

    Raises
    ------
    LeaseIdentityError
        If the option is not supported or has no value.
    """
    word = words[index]
    if word == _IGNORE_SHORT:
        options.ignore_environment = True
        return index + 1
    if word in _HARMLESS_SHORT:
        return index + 1
    if word == _UNSET_SHORT:
        options.unsets.append(_option_value(words, index, word))
        return index + 2
    if word.startswith(_UNSET_SHORT):
        options.unsets.append(word.removeprefix(_UNSET_SHORT))
        return index + 1
    if word == _CHDIR_SHORT:
        options.chdir = _merge_chdir(options.chdir, _option_value(words, index, word))
        return index + 2
    if word.startswith(_CHDIR_SHORT):
        options.chdir = _merge_chdir(options.chdir, word.removeprefix(_CHDIR_SHORT))
        return index + 1
    msg = f"unsupported env option in the managed invocation: {word}"
    raise LeaseIdentityError(msg)


def _option_value(words: list[str], index: int, option: str) -> str:
    """Return the value that must follow ``option``, refusing a missing value.

    Returns
    -------
    str
        The option's value.

    Raises
    ------
    LeaseIdentityError
        If the option has no following value.
    """
    if index + 1 >= len(words):
        msg = f"{option} in the managed invocation has no value"
        raise LeaseIdentityError(msg)
    return words[index + 1]


def _is_assignment(word: str) -> bool:
    """Report whether ``word`` is a ``NAME=value`` environment assignment.

    Returns
    -------
    bool
        Whether the word carries a name and value.
    """
    name, separator, _value = word.partition(_ASSIGNMENT)
    return bool(separator) and bool(name) and not name.startswith("-")


def _cargo_arguments(command: list[str]) -> tuple[str, ...]:
    """Return Cargo's own arguments before its separator.

    Returns
    -------
    tuple[str, ...]
        Cargo's arguments, or an empty tuple when the command is not Cargo.
    """
    if not command or Path(command[0]).name != CARGO_PROGRAM:
        return ()
    for index, word in enumerate(command[1:], start=1):
        if word == ARGUMENT_SEPARATOR:
            return tuple(command[1:index])
    return tuple(command[1:])


def _cargo_chdir(arguments: cabc.Sequence[str]) -> str | None:
    """Return Cargo's own directory change, refusing two different values.

    Returns
    -------
    str | None
        The raw directory change, or ``None``.

    Raises
    ------
    LeaseIdentityError
        If two different directory changes are named.
    """  # ruff: ignore[docstring-extraneous-exception] - _merge_chdir raises it.
    chdir: str | None = None
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if word in {_CHDIR_SHORT, _CHDIR_LONG}:
            chdir = _merge_chdir(chdir, _option_value(list(arguments), index, word))
            index += 2
            continue
        if word.startswith(f"{_CHDIR_LONG}="):
            chdir = _merge_chdir(chdir, word.removeprefix(f"{_CHDIR_LONG}="))
        elif word.startswith(_CHDIR_SHORT) and word != _CHDIR_SHORT:
            chdir = _merge_chdir(chdir, word.removeprefix(_CHDIR_SHORT))
        index += 1
    return chdir


def _merge_chdir(current: str | None, new: str | None) -> str | None:
    """Combine two directory changes, refusing two different targets.

    Returns
    -------
    str | None
        The single directory change.

    Raises
    ------
    LeaseIdentityError
        If two different directory changes are named.
    """
    if new is None:
        return current
    if current is not None and current != new:
        msg = (
            "the managed invocation changes directory more than once; refusing to guess"
        )
        raise LeaseIdentityError(msg)
    return new
