"""Cargo's command-line ``--config``, read the way Cargo reads it.

A value is a configuration file when it names an existing path, relative to
Cargo's working directory, and a TOML ``KEY=VALUE`` otherwise. Later values
override earlier ones. A relative directory in a ``KEY=VALUE`` resolves against
the working directory; one in a file against the file's grandparent, as for a
file in ``.cargo``.

Only Cargo's own ``--config`` is read strictly: one before the subcommand, or
after a builtin, ``clippy`` or ``nextest``, which hand theirs to Cargo. After
any other external subcommand the option may belong to that program, so what
cannot be read is ignored and what is named is leased beside the usual
directories.
"""

import contextlib
import tomllib
import typing as typ

from rust_cleanup.cargo_config import (
    _build_settings,
    _load_config_table,
    _reject_include,
    _setting_or,
)
from rust_cleanup.cargo_settings import (
    BUILD_DIR_ENVS,
    CARGO_HOME_VARIABLE,
    CONFIG_OPTION,
    TARGET_DIR_ENVS,
    CommandLineConfig,
    _ConfiguredValue,
    option_values,
)
from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    is_regular_file_following,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

# Global options whose value is the next word, so it is not the subcommand.
_GLOBAL_VALUE_OPTIONS = frozenset({
    "--color",
    "--config",
    "--explain",
    "-Z",
    "-C",
    "--manifest-path",
    "--target-dir",
    "--build-dir",
})
# Subcommands whose own ``--config`` is Cargo's. An alias cannot replace a
# builtin; ``clippy`` and ``nextest`` were observed to pass theirs to Cargo.
_CARGO_READING = frozenset({
    "add",
    "b",
    "bench",
    "build",
    "c",
    "check",
    "clean",
    "config",
    "d",
    "doc",
    "fetch",
    "fix",
    "generate-lockfile",
    "help",
    "info",
    "init",
    "install",
    "locate-project",
    "login",
    "logout",
    "metadata",
    "new",
    "owner",
    "package",
    "pkgid",
    "publish",
    "r",
    "read-manifest",
    "remove",
    "report",
    "rm",
    "run",
    "rustc",
    "rustdoc",
    "search",
    "t",
    "test",
    "tree",
    "uninstall",
    "update",
    "vendor",
    "verify-project",
    "version",
    "yank",
    "clippy",
    "nextest",
})
# ``[env]`` names that would move what Cargo's own subprocesses write.
_REDIRECTING_ENVS = frozenset({
    *TARGET_DIR_ENVS,
    *BUILD_DIR_ENVS,
    CARGO_HOME_VARIABLE,
})


class _Value(typ.NamedTuple):
    """The directory settings and alias names of one ``--config`` value."""

    target: _ConfiguredValue | None
    build: _ConfiguredValue | None
    aliases: frozenset[str]


def _subcommand_index(arguments: cabc.Sequence[str]) -> int | None:
    """Return where Cargo's subcommand word is, skipping global options.

    Returns
    -------
    int | None
        The position, or ``None`` when only options were supplied.
    """
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if word == "--":
            return None
        if word.startswith("+"):
            index += 1
            continue
        if not word.startswith("-"):
            return index
        index += 2 if _takes_next_word(word) else 1
    return None


def _takes_next_word(option: str) -> bool:
    """Report whether a global option's value is the following word.

    Returns
    -------
    bool
        Whether the next word belongs to ``option``, including a short cluster
        such as ``-vC``.
    """
    if option in _GLOBAL_VALUE_OPTIONS:
        return True
    return not option.startswith("--") and option.endswith(("C", "Z"))


def _cargo_subcommand(arguments: cabc.Sequence[str]) -> str | None:
    """Return Cargo's subcommand word.

    Returns
    -------
    str | None
        The subcommand, or ``None`` when only options were supplied.
    """
    index = _subcommand_index(arguments)
    return None if index is None else arguments[index]


def _split_values(arguments: cabc.Sequence[str]) -> tuple[list[str], list[str]]:
    """Separate Cargo's own ``--config`` values from possibly another program's.

    Returns
    -------
    tuple[list[str], list[str]]
        The values Cargo reads, then those it may not.
    """
    index = _subcommand_index(arguments)
    if index is None or arguments[index] in _CARGO_READING:
        return option_values(arguments, CONFIG_OPTION), []
    return (
        option_values(arguments[:index], CONFIG_OPTION),
        option_values(arguments[index + 1 :], CONFIG_OPTION),
    )


def _load(value: str, cwd: Path) -> tuple[str, Path, dict[str, object]]:
    """Return one value's origin, relative base, and configuration table.

    Returns
    -------
    tuple[str, pathlib.Path, dict[str, object]]
        A name for messages, the base for relative directories, and the table.

    Raises
    ------
    LeaseIdentityError
        If the value is neither a readable regular file nor a TOML assignment,
        or uses an include.
    """
    path = cwd / value
    if path.exists():
        # Reading a pipe would take the configuration away from Cargo.
        if not is_regular_file_following(path):
            msg = f"--config {value!r} is not a regular file"
            raise LeaseIdentityError(msg)
        return f"--config file {path}", path.parent.parent, _load_config_table(path)
    try:
        data = tomllib.loads(value)
    except tomllib.TOMLDecodeError as error:
        msg = f"--config {value!r} is neither an existing file nor a TOML KEY=VALUE"
        raise LeaseIdentityError(msg) from error
    origin = f"--config {value!r}"
    _reject_include(origin, data)
    return origin, cwd, data


def _read(value: str, cwd: Path) -> tuple[str, _Value, dict[str, object]]:
    """Read one value's directory settings.

    Returns
    -------
    tuple[str, _Value, dict[str, object]]
        A name for messages, what the value sets, and its table.
    """
    origin, base, data = _load(value, cwd)
    settings = _build_settings(origin, data)
    aliases = data.get("alias")
    found = _Value(
        _setting_or(settings, "target-dir", base, None),
        _setting_or(settings, "build-dir", base, None),
        frozenset(map(str, aliases)) if isinstance(aliases, dict) else frozenset(),
    )
    return origin, found, data


def _reject_redirecting_env(origin: str, data: dict[str, object]) -> None:
    """Refuse an ``[env]`` table that could move a subprocess's output.

    Raises
    ------
    LeaseIdentityError
        If the table is malformed or sets one of Cargo's directory variables.
    """
    match data.get("env"):
        case None:
            return
        case dict() as table:
            names = sorted(_REDIRECTING_ENVS.intersection(table))
        case _:
            msg = f"{origin} has a non-table env section"
            raise LeaseIdentityError(msg)
    if names:
        msg = (
            f"{origin} has an [env] table setting {', '.join(names)}; what "
            "Cargo's subprocesses would write is not resolved"
        )
        raise LeaseIdentityError(msg)


def command_line_config(arguments: cabc.Sequence[str], cwd: Path) -> CommandLineConfig:
    """Return what the invocation's ``--config`` values set.

    Parameters
    ----------
    arguments : collections.abc.Sequence[str]
        Cargo's own arguments.
    cwd : pathlib.Path
        Canonical directory Cargo runs in.

    Returns
    -------
    CommandLineConfig
        The effective settings, every named directory, and alias names.

    Raises
    ------
    LeaseIdentityError
        If one of Cargo's own values cannot be read or decided.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    own, foreign = _split_values(arguments)
    values: list[_Value] = []
    for value in own:
        origin, found, data = _read(value, cwd)
        _reject_redirecting_env(origin, data)
        values.append(found)
    targets = [value.target for value in values if value.target is not None]
    builds = [value.build for value in values if value.build is not None]
    named = list(values)
    for value in foreign:
        with contextlib.suppress(LeaseIdentityError):
            named.append(_read(value, cwd)[1])
    return CommandLineConfig(
        target=targets[-1] if targets else None,
        build=builds[-1] if builds else None,
        named_targets=tuple(v.target for v in named if v.target is not None),
        named_builds=tuple(v.build for v in named if v.build is not None),
        aliases=frozenset().union(*(value.aliases for value in values)),
    )
