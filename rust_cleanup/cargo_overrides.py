"""Cargo's command-line ``--config``, read the way Cargo reads it.

A value is a configuration file when it names an existing path, relative to
Cargo's working directory, and a TOML ``KEY=VALUE`` otherwise. Later values
override earlier ones. A relative directory in a ``KEY=VALUE`` resolves against
the working directory; one in a file against the file's grandparent, as for a
file in ``.cargo``.

Every ``--config`` is read this way, including one after an external
subcommand: a forwarder such as ``cargo llvm-cov`` hands it to Cargo. Another
program's own file, such as a ``cargo deny`` policy, names no directory and so
changes nothing.
"""

import stat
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
    describes_the_path,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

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


def _names_a_file(value: str, path: Path) -> bool:
    """Return whether Cargo would read ``value`` as a configuration file.

    As for Cargo, a value that names nothing it can examine is an assignment:
    a missing or forbidden path, a looped link, or text too long for a name. A
    host failure is different. It says nothing about the path, and Cargo may
    find the file a moment later.

    Returns
    -------
    bool
        ``True`` for a regular file, following links.

    Raises
    ------
    LeaseIdentityError
        If the host cannot examine the path, or something other than a regular
        file is there.
    """
    try:
        mode = path.stat().st_mode
    except ValueError:
        return False
    except OSError as error:
        if describes_the_path(error):
            return False
        msg = f"cannot tell whether --config {value!r} names a file: {error}"
        raise LeaseIdentityError(msg) from error
    if not stat.S_ISREG(mode):
        # Reading a pipe would take the configuration away from Cargo.
        msg = f"--config {value!r} is not a regular file"
        raise LeaseIdentityError(msg)
    return True


def _load(value: str, cwd: Path) -> tuple[str, Path, dict[str, object]]:
    """Return one value's origin, relative base, and configuration table.

    Input and output: the value is looked up as a path relative to ``cwd``.
    When something exists there it must be a regular file, following links, and
    it is read in full. Otherwise the value itself is parsed and nothing is
    read; see :func:`_names_a_file`. Nothing is written.

    Returns
    -------
    tuple[str, pathlib.Path, dict[str, object]]
        A name for messages, the base for relative directories, and the table.

    Raises
    ------
    LeaseIdentityError
        If the value is neither a readable regular file nor a TOML assignment,
        cannot be told apart, or uses an include.
    """
    path = cwd / value
    if _names_a_file(value, path):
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

    Input and output: every value that names an existing path is read as a
    file, in command-line order. Nothing is written and nothing is run. A file
    that cannot be opened or parsed raises; no ``OSError`` escapes.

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
        If a value cannot be read or decided.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    values: list[_Value] = []
    for value in option_values(arguments, CONFIG_OPTION):
        origin, found, data = _read(value, cwd)
        _reject_redirecting_env(origin, data)
        values.append(found)
    targets = tuple(v.target for v in values if v.target is not None)
    builds = tuple(v.build for v in values if v.build is not None)
    return CommandLineConfig(
        target=targets[-1] if targets else None,
        build=builds[-1] if builds else None,
        named_targets=targets,
        named_builds=builds,
        aliases=frozenset().union(*(value.aliases for value in values)),
    )
