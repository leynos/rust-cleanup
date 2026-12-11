"""Detect wrappers that hide Cargo's own arguments from the lease launcher.

The launcher understands Cargo directly and beneath GNU ``env``. A shell
command string or a process wrapper can still invoke Cargo with output options
the launcher never sees, so those forms are refused rather than leased on a
guess. A Makefile that invokes Cargo internally remains a documented
limitation because its arguments are not present in the launcher's argv.
"""

import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

CARGO_PROGRAM = "cargo"
_WRAPPER_PROGRAMS = frozenset({
    "bwrap",
    "chroot",
    "chrt",
    "doas",
    "exec",
    "firejail",
    "flatpak-spawn",
    "flock",
    "ionice",
    "mold",
    "nice",
    "nohup",
    "nsenter",
    "parallel",
    "runuser",
    "rustup",
    "setsid",
    "stdbuf",
    "su",
    "sudo",
    "systemd-run",
    "taskset",
    "time",
    "timeout",
    "unbuffer",
    "unshare",
    "xargs",
})
_SHELL_PROGRAMS = frozenset({
    "ash",
    "bash",
    "csh",
    "dash",
    "fish",
    "ksh",
    "pwsh",
    "sh",
    "tcsh",
    "zsh",
})

# These commands take file arguments, so a path-shaped ``cargo`` after them is
# a plausible pathspec. Every other outer program is treated fail-closed.
_PATH_ARGUMENT_PROGRAMS = frozenset({"git", "hg", "svn"})


def hides_cargo(command: cabc.Sequence[str]) -> bool:
    """Report whether ``command`` invokes Cargo behind an opaque wrapper.

    A bare ``cargo`` word or a path-shaped Cargo executable is refused even
    after an unrecognized wrapper, as in ``mold -run cargo`` or
    ``strace bin/cargo``. A path argument to a known path-argument command,
    such as ``git add docs/cargo``, stays resolvable.

    Returns
    -------
    bool
        Whether a shell command string, a bare or path-shaped Cargo word
        after the program, or a known process wrapper names Cargo.
    """
    if not command or Path(command[0]).name == CARGO_PROGRAM:
        return False
    program = Path(command[0]).name
    path_cargo = (
        _names_path_cargo(command[1:]) and program not in _PATH_ARGUMENT_PROGRAMS
    )
    return (
        _shell_runs_cargo(command)
        or _names_bare_cargo(command[1:])
        or path_cargo
        or _wrapper_runs_cargo(program, command)
    )


def _shell_runs_cargo(command: cabc.Sequence[str]) -> bool:
    """Report whether any shell in the command string names Cargo.

    A process wrapper can put the shell after its own name, as in
    ``setsid bash -lc 'cargo build'``, so every word is considered. The
    over-approximation refuses a command whose arguments merely mention
    Cargo, which is the safe direction for a lease refusal.

    Returns
    -------
    bool
        Whether a shell option cluster containing ``c`` has a Cargo operand.
    """
    return any(
        Path(word).name in _SHELL_PROGRAMS
        and _shell_command_runs_cargo(command[index:])
        for index, word in enumerate(command)
    )


def _shell_command_runs_cargo(command: cabc.Sequence[str]) -> bool:
    """Report whether a shell's command operand string names Cargo.

    Returns
    -------
    bool
        Whether a single-dash option cluster containing ``c`` has a Cargo
        operand.
    """
    for index, word in enumerate(command[1:], start=1):
        if word == "--":
            return False
        if _names_command(word) and any(
            "cargo" in operand for operand in command[index + 1 :]
        ):
            return True
    return False


def _names_command(word: str) -> bool:
    """Report whether ``word`` is a single-dash cluster naming ``-c``.

    ``--norc`` is a long option, not a command selector, even though its text
    contains a ``c``. PowerShell's ``-Command`` is case-insensitive.

    Returns
    -------
    bool
        Whether the single-dash option cluster contains ``c``.
    """
    if word.startswith("--") or not word.startswith("-"):
        return False
    return "c" in word[1:].lower()


def _names_bare_cargo(words: cabc.Iterable[str]) -> bool:
    """Report whether any word is exactly the Cargo program.

    Returns
    -------
    bool
        Whether a bare ``cargo`` word appears.
    """
    return any(word == CARGO_PROGRAM for word in words)


def _names_path_cargo(words: cabc.Iterable[str]) -> bool:
    """Report whether any word is a path-shaped Cargo executable.

    The check is fail-closed: a relative path such as ``bin/cargo`` can be an
    executable just as easily as a file argument. The caller exempts commands
    whose documented job is to take file arguments.

    Returns
    -------
    bool
        Whether a path-shaped word's basename is ``cargo``.
    """
    return any(
        Path(word).name == CARGO_PROGRAM and ("/" in word or word.startswith("~"))
        for word in words
    )


def _wrapper_runs_cargo(program: str, command: cabc.Sequence[str]) -> bool:
    """Report whether a known wrapper later names the Cargo program.

    Returns
    -------
    bool
        Whether Cargo appears after a recognized wrapper.
    """
    return program in _WRAPPER_PROGRAMS and _names_cargo(command[1:])


def _names_cargo(words: cabc.Iterable[str]) -> bool:
    """Report whether any word names the Cargo program.

    Returns
    -------
    bool
        Whether a word's basename is ``cargo``.
    """
    return any(Path(word).name == CARGO_PROGRAM for word in words)
