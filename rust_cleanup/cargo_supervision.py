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

# Git subcommands documented to take file arguments. Aliases cannot shadow a
# built-in subcommand, so a path-shaped ``cargo`` after one is a pathspec. Any
# other Git invocation, including a new alias, is treated fail-closed.
_GIT_PATH_SUBCOMMANDS = frozenset({
    "add",
    "checkout",
    "clean",
    "grep",
    "ls-files",
    "mv",
    "reset",
    "restore",
    "rm",
    "status",
})
_GIT_CONFIG_FILE_VARIABLES = frozenset({"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"})
_GIT_COMMAND_VARIABLES = frozenset({
    "GIT_ASKPASS",
    "GIT_EDITOR",
    "GIT_EXTERNAL_DIFF",
    "GIT_PAGER",
    "GIT_PROXY_COMMAND",
    "GIT_SEQUENCE_EDITOR",
    "GIT_SSH",
    "GIT_SSH_COMMAND",
})
_GIT_GLOBAL_VALUE_OPTIONS = frozenset({
    "-C",
    "-c",
    "--config-env",
    "--exec-path",
    "--git-dir",
    "--namespace",
    "--work-tree",
})


def hides_cargo(
    command: cabc.Sequence[str],
    environment: cabc.Mapping[str, str] | None = None,
) -> bool:
    """Report whether ``command`` invokes Cargo behind an opaque wrapper.

    A bare ``cargo`` word or a path-shaped Cargo executable is refused even
    after an unrecognized wrapper, as in ``mold -run cargo`` or
    ``strace bin/cargo``. A Git invocation with configuration or an external
    command option is refused outright, because it can run a configured
    command; a Git command environment carrying Cargo is refused too.
    Ordinary ``git add docs/cargo`` stays resolvable.

    Returns
    -------
    bool
        Whether a shell command string, a bare or path-shaped Cargo word
        after the program, a configured Git command or environment, or a
        known process wrapper names Cargo.
    """
    if not command or Path(command[0]).name == CARGO_PROGRAM:
        return False
    program = Path(command[0]).name
    path_cargo = _names_path_cargo(command[1:]) and not _takes_path_arguments(
        program, command[1:]
    )
    configured_git = program == "git" and (
        _git_runs_configured_command(command[1:])
        or (environment is not None and _git_environment_is_unsafe(environment))
    )
    return (
        _shell_runs_cargo(command)
        or _names_bare_cargo(command[1:])
        or path_cargo
        or configured_git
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


def _takes_path_arguments(program: str, words: cabc.Sequence[str]) -> bool:
    """Report whether this is a documented path-taking Git invocation.

    A configuration or external-command option disqualifies the exemption,
    because it can turn a built-in subcommand into a command runner.

    Returns
    -------
    bool
        Whether ``program`` is Git and its subcommand takes file arguments.
    """
    if program != "git" or _git_runs_configured_command(words):
        return False
    return _git_subcommand(words) in _GIT_PATH_SUBCOMMANDS


def _git_runs_configured_command(words: cabc.Sequence[str]) -> bool:
    """Report whether Git is given configuration or an external command.

    Returns
    -------
    bool
        Whether a configuration or external-command option is present.
    """
    return any(
        word
        in {"-c", "--config-env", "--ext-diff", "--textconv", "--open-files-in-pager"}
        or word.startswith(("-c", "--config-env=", "--open-files-in-pager="))
        for word in words
    )


def _git_environment_is_unsafe(environment: cabc.Mapping[str, str]) -> bool:
    """Report whether Git can take a command from its environment.

    Any non-empty configuration value, configuration file override, or
    command-carrying Git variable is refused. The value can expand other
    variables or shell syntax, so only a fail-closed rule is trustworthy.

    Returns
    -------
    bool
        Whether the environment can supply a Git command.
    """
    return any(
        value
        and (
            name in _GIT_CONFIG_FILE_VARIABLES
            or name.startswith("GIT_CONFIG_VALUE_")
            or name in {"GIT_CONFIG_PARAMETERS", *_GIT_COMMAND_VARIABLES}
        )
        for name, value in environment.items()
    )


def _git_subcommand(words: cabc.Sequence[str]) -> str | None:
    """Return Git's subcommand after its global options.

    Returns
    -------
    str | None
        The first non-option word, or ``None`` when only options are present.
    """
    index = 0
    while index < len(words):
        word = words[index]
        if word in _GIT_GLOBAL_VALUE_OPTIONS:
            index += 2
            continue
        if word.startswith("-"):
            index += 1
            continue
        return word
    return None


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
