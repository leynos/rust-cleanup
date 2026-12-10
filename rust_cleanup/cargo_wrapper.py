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
import re
import typing as typ
from pathlib import Path

from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

CARGO_PROGRAM = "cargo"
ENV_PROGRAM = "env"
ARGUMENT_SEPARATOR = "--"

_IGNORE_KIND = "ignore"
_HARMLESS_KIND = "harmless"
_UNSET_KIND = "unset"
_CHDIR_KIND = "chdir"
_FLAG_OPTIONS = {
    "-": _IGNORE_KIND,
    "-i": _IGNORE_KIND,
    "--ignore-environment": _IGNORE_KIND,
    "-0": _HARMLESS_KIND,
    "-v": _HARMLESS_KIND,
    "--null": _HARMLESS_KIND,
    "--debug": _HARMLESS_KIND,
}
_VALUE_OPTIONS = {
    "-u": _UNSET_KIND,
    "--unset": _UNSET_KIND,
    "-C": _CHDIR_KIND,
    "--chdir": _CHDIR_KIND,
}
_ATTACHED_OPTIONS = (
    ("-u", _UNSET_KIND),
    ("--unset=", _UNSET_KIND),
    ("-C", _CHDIR_KIND),
    ("--chdir=", _CHDIR_KIND),
)
_CHDIR_FLAGS = frozenset({"-C", "--chdir"})
_ASSIGNMENT = re.compile(r"\A[^-=][^=]*=")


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
    """Changes one ``env`` wrapper applies to its command.

    Attributes
    ----------
    chdir : str | None
        Directory change named by the wrapper, or ``None``.
    ignore_environment : bool
        Whether the wrapper starts from an empty environment.
    unsets : list[str]
        Variables the wrapper removes.
    assignments : list[tuple[str, str]]
        Variables the wrapper sets, in command-line order.
    """

    chdir: str | None = None
    ignore_environment: bool = False
    unsets: list[str] = dataclasses.field(default_factory=list)
    assignments: list[tuple[str, str]] = dataclasses.field(default_factory=list)


@dataclasses.dataclass(frozen=True, slots=True)
class _OptionSpec:
    """One recognized ``env`` option and any attached value.

    Attributes
    ----------
    kind : str
        Option family: ignore, harmless, unset, or chdir.
    value : str | None
        Attached value, or ``None`` when the value is a separate word.
    """

    kind: str
    value: str | None = None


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
    return WrappedInvocation(
        cargo_argv, effective, _merge_chdir(chdir, _cargo_chdir(cargo_argv))
    )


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
    index = _collect_env_options(words, index, options)
    _apply_environment(options, environment)
    return index, _merge_chdir(chdir, options.chdir)


def _collect_env_options(words: list[str], index: int, options: _EnvOptions) -> int:
    """Consume ``env`` options and assignments up to the wrapped command.

    Returns
    -------
    int
        The index of the wrapped command.

    Raises
    ------
    LeaseIdentityError
        If an option is not supported or has no value.
    """
    while index < len(words):
        word = words[index]
        if word == ARGUMENT_SEPARATOR:
            return _consume_separator_assignments(words, index + 1, options)
        if _is_assignment(word):
            _record_assignment(word, options)
            index += 1
            continue
        if not word.startswith("-"):
            return index
        spec = _option_spec(word)
        if spec is None:
            msg = f"unsupported env option in the managed invocation: {word}"
            raise LeaseIdentityError(msg)
        index = _apply_option(words, index, options, spec)
    return index


def _consume_separator_assignments(
    words: list[str], index: int, options: _EnvOptions
) -> int:
    """Record assignments that follow ``--`` and return the command index.

    Returns
    -------
    int
        The index of the wrapped command.
    """
    while index < len(words) and _is_assignment(words[index]):
        _record_assignment(words[index], options)
        index += 1
    return index


def _record_assignment(word: str, options: _EnvOptions) -> None:
    """Record one ``NAME=value`` operand on ``options``."""
    name, _separator, value = word.partition("=")
    options.assignments.append((name, value))


def _option_spec(word: str) -> _OptionSpec | None:
    """Return the recognized option specification for ``word``.

    Returns
    -------
    _OptionSpec | None
        The matching specification, or ``None`` for an unsupported option.
    """
    kind = _FLAG_OPTIONS.get(word) or _VALUE_OPTIONS.get(word)
    if kind is not None:
        return _OptionSpec(kind)
    for prefix, attached_kind in _ATTACHED_OPTIONS:
        if word.startswith(prefix):
            return _OptionSpec(attached_kind, word.removeprefix(prefix))
    return None


def _apply_option(
    words: list[str],
    index: int,
    options: _EnvOptions,
    spec: _OptionSpec,
) -> int:
    """Apply one recognized option and return the next word index.

    Returns
    -------
    int
        The index of the next word to examine.

    Raises
    ------
    LeaseIdentityError
        If the option's separate value is missing.
    """  # ruff: ignore[docstring-extraneous-exception] - _option_value raises it.
    word = words[index]
    if spec.kind == _IGNORE_KIND:
        options.ignore_environment = True
        return index + 1
    if spec.kind == _HARMLESS_KIND:
        return index + 1
    value = spec.value
    if value is None:
        value = _option_value(words, index, word)
    if spec.kind == _UNSET_KIND:
        options.unsets.append(value)
    else:
        options.chdir = _merge_chdir(options.chdir, value)
    return index + 1 if spec.value is not None else index + 2


def _apply_environment(options: _EnvOptions, environment: dict[str, str]) -> None:
    """Apply one wrapper's environment changes to ``environment``."""
    if options.ignore_environment:
        environment.clear()
    for name in options.unsets:
        environment.pop(name, None)
    environment.update(options.assignments)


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
    return _ASSIGNMENT.match(word) is not None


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
    for index, word in enumerate(arguments):
        attached = _attached_chdir(word)
        if attached is not None:
            chdir = _merge_chdir(chdir, attached)
        elif word in _CHDIR_FLAGS:
            chdir = _merge_chdir(chdir, _option_value(list(arguments), index, word))
    return chdir


def _attached_chdir(word: str) -> str | None:
    """Return a directory attached to ``-C`` or ``--chdir=``, if any.

    Returns
    -------
    str | None
        The attached directory, or ``None``.
    """
    for prefix in ("--chdir=", "-C"):
        if word.startswith(prefix) and word != prefix:
            return word.removeprefix(prefix)
    return None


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
