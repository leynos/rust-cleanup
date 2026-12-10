"""Interpret the wrapper around a managed Cargo invocation.

A gate launcher may wrap Cargo directly, or beneath a GNU ``env`` command that
changes environment variables or the working directory. The cleaner needs the
arguments and environment Cargo itself observes, not the wrapper's, because
``env -u CARGO_TARGET_DIR cargo build`` must resolve the workspace default
rather than an inherited override, and ``env -- cargo --config ...`` must still
expose Cargo's own ``--config``.

The ``env`` option grammar lives in :mod:`rust_cleanup.cargo_env`; this module
combines its result with Cargo's own arguments. It refuses a wrapper form it
cannot resolve rather than guessing, because a wrong guess would lease a
directory Cargo does not write or miss one it does.
"""

import dataclasses
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_env import (
    ARGUMENT_SEPARATOR,
    CHDIR_FLAGS,
    ENV_PROGRAM,
    apply_env,
    merge_chdir,
    option_value,
)
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

CARGO_PROGRAM = "cargo"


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
        index, chdir = apply_env(words, index + 1, effective, chdir)
    command = words[index:]
    _reject_unsupported_wrapper(command)
    cargo_argv = _cargo_arguments(command)
    return WrappedInvocation(
        cargo_argv, effective, merge_chdir(chdir, _cargo_chdir(cargo_argv))
    )


_WRAPPER_PROGRAMS = frozenset({
    "chrt",
    "doas",
    "flatpak-spawn",
    "ionice",
    "nice",
    "rustup",
    "stdbuf",
    "sudo",
    "systemd-run",
    "taskset",
    "timeout",
})
_SHELL_PROGRAMS = frozenset({"bash", "dash", "fish", "sh", "zsh"})


def _reject_unsupported_wrapper(command: list[str]) -> None:
    """Refuse a command that nests Cargo behind a wrapper we do not parse.

    Raises
    ------
    LeaseIdentityError
        If ``command`` invokes Cargo after a known wrapper or shell.
    """  # ruff: ignore[docstring-extraneous-exception] - _refuse_wrapper raises it.
    if not command or Path(command[0]).name == CARGO_PROGRAM:
        return
    program = Path(command[0]).name
    if _shell_runs_cargo(program, command) or _wrapper_runs_cargo(program, command):
        _refuse_wrapper()


def _shell_runs_cargo(program: str, command: list[str]) -> bool:
    """Report whether a shell command string names Cargo.

    Returns
    -------
    bool
        Whether the shell's ``-c`` operand contains a Cargo invocation.
    """
    if program not in _SHELL_PROGRAMS:
        return False
    try:
        index = command.index("-c")
    except ValueError:
        return False
    return any("cargo" in word for word in command[index + 1 :])


def _wrapper_runs_cargo(program: str, command: list[str]) -> bool:
    """Report whether a known wrapper later names the Cargo program.

    Returns
    -------
    bool
        Whether Cargo appears after a recognized wrapper.
    """
    return program in _WRAPPER_PROGRAMS and any(
        Path(word).name == CARGO_PROGRAM for word in command[1:]
    )


def _refuse_wrapper() -> None:
    """Raise the bounded refusal for an unsupported Cargo wrapper.

    Raises
    ------
    LeaseIdentityError
        Always.
    """
    msg = (
        "unsupported wrapper around Cargo; invoke Cargo directly or "
        "beneath env so its output directories can be leased"
    )
    raise LeaseIdentityError(msg)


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
    """  # ruff: ignore[docstring-extraneous-exception] - merge_chdir raises it.
    chdir: str | None = None
    for index, word in enumerate(arguments):
        attached = _attached_chdir(word)
        if attached is not None:
            chdir = merge_chdir(chdir, attached)
        elif word in CHDIR_FLAGS:
            chdir = merge_chdir(chdir, option_value(list(arguments), index, word))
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
