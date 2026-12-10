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
_SHELL_PROGRAMS = frozenset({"bash", "dash", "fish", "sh", "zsh"})


def hides_cargo(command: cabc.Sequence[str]) -> bool:
    """Report whether ``command`` invokes Cargo behind an opaque wrapper.

    Returns
    -------
    bool
        Whether a shell command string or known process wrapper names Cargo.
    """
    if not command or Path(command[0]).name == CARGO_PROGRAM:
        return False
    program = Path(command[0]).name
    return _shell_runs_cargo(command) or _wrapper_runs_cargo(program, command)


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
        Whether an option cluster containing ``c`` has a Cargo operand.
    """
    for index, word in enumerate(command[1:], start=1):
        if word == "--":
            return False
        if word.startswith("-") and "c" in word[1:]:
            return any("cargo" in operand for operand in command[index + 1 :])
    return False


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
