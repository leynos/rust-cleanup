"""Interpret the GNU ``env`` wrapper around a managed Cargo invocation.

``env`` can unset variables, assign them, change directory, or start from an
empty environment. The lease launcher must apply those changes before it
resolves Cargo's output directories, and it must stop at the command ``env``
started rather than treating the wrapper as Cargo. This module owns that
parsing; :mod:`rust_cleanup.cargo_wrapper` combines the result with Cargo's own
arguments.
"""

import dataclasses
import enum
import re

from rust_cleanup.lease_identity import LeaseIdentityError

ENV_PROGRAM = "env"
ARGUMENT_SEPARATOR = "--"
CHDIR_FLAGS = frozenset({"-C", "--chdir"})
_ASSIGNMENT = re.compile(r"\A[^-=][^=]*=")


class _OptionKind(enum.Enum):
    """The family an ``env`` option belongs to."""

    IGNORE = enum.auto()
    HARMLESS = enum.auto()
    UNSET = enum.auto()
    CHDIR = enum.auto()


_FLAG_OPTIONS = {
    "-": _OptionKind.IGNORE,
    "-i": _OptionKind.IGNORE,
    "--ignore-environment": _OptionKind.IGNORE,
    "-0": _OptionKind.HARMLESS,
    "-v": _OptionKind.HARMLESS,
    "--null": _OptionKind.HARMLESS,
    "--debug": _OptionKind.HARMLESS,
}
_VALUE_OPTIONS = {
    "-u": _OptionKind.UNSET,
    "--unset": _OptionKind.UNSET,
    "-C": _OptionKind.CHDIR,
    "--chdir": _OptionKind.CHDIR,
}
_ATTACHED_OPTIONS = (
    ("-u", _OptionKind.UNSET),
    ("--unset=", _OptionKind.UNSET),
    ("-C", _OptionKind.CHDIR),
    ("--chdir=", _OptionKind.CHDIR),
)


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
    kind : _OptionKind
        Option family.
    value : str | None
        Attached value, or ``None`` when the value is a separate word.
    """

    kind: _OptionKind
    value: str | None = None


def apply_env(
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
    return index, merge_chdir(chdir, options.chdir)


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
    """
    word = words[index]
    match spec.kind:
        case _OptionKind.IGNORE:
            options.ignore_environment = True
            return index + 1
        case _OptionKind.HARMLESS:
            return index + 1
        case _OptionKind.UNSET:
            options.unsets.append(_option_argument(words, index, spec, word))
        case _OptionKind.CHDIR:
            options.chdir = merge_chdir(
                options.chdir, _option_argument(words, index, spec, word)
            )
        case _:
            msg = f"unsupported env option kind in the managed invocation: {spec.kind}"
            raise LeaseIdentityError(msg)
    return index + 1 if spec.value is not None else index + 2


def _option_argument(words: list[str], index: int, spec: _OptionSpec, word: str) -> str:
    """Return an option's attached value or the separate value after it.

    Returns
    -------
    str
        The option value.

    Raises
    ------
    LeaseIdentityError
        If a separate value is missing.
    """  # ruff: ignore[docstring-extraneous-exception] - option_value raises it.
    return spec.value if spec.value is not None else option_value(words, index, word)


def _apply_environment(options: _EnvOptions, environment: dict[str, str]) -> None:
    """Apply one wrapper's environment changes to ``environment``."""
    if options.ignore_environment:
        environment.clear()
    for name in options.unsets:
        environment.pop(name, None)
    environment.update(options.assignments)


def option_value(words: list[str], index: int, option: str) -> str:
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


def merge_chdir(current: str | None, new: str | None) -> str | None:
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
    if current is not None:
        # Relative changes compose when wrappers nest, so even an identical
        # spelling can name a different final directory.
        msg = (
            "the managed invocation changes directory more than once; refusing to guess"
        )
        raise LeaseIdentityError(msg)
    return new
