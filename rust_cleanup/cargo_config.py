"""Cargo configuration file discovery and directory settings.

Cargo names its target and build directories through configuration files,
environment variables, and command-line options. This module reads the two
configuration sources Cargo consults - ``$CARGO_HOME`` and every ``.cargo``
directory between the filesystem root and the working directory - and returns
the raw values with the base each resolves against.

Nothing here creates an output directory or invokes Cargo, so a managed
invocation can be refused before it touches the tree. Workspace discovery and
final path resolution live in :mod:`rust_cleanup.cargo_dirs`; the shared
argument and environment vocabulary lives in
:mod:`rust_cleanup.cargo_settings`.
"""

import dataclasses
import tomllib
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_settings import CARGO_HOME_VARIABLE, _ConfiguredValue
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    canonical_path,
    is_regular_file_following,
)
from rust_cleanup.xdg import user_home

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Cargo reads either spelling inside a ``.cargo`` directory. When both exist,
# Cargo uses the extensionless file and warns, so this lookup does the same.
CONFIG_FILE_NAMES = ("config", "config.toml")


def _read_build_settings(path: Path) -> dict[str, str]:
    """Return the directory settings from one Cargo configuration file.

    Returns
    -------
    dict[str, str]
        Present ``target-dir`` and ``build-dir`` values.

    Raises
    ------
    LeaseIdentityError
        If the file cannot be parsed or holds an invalid setting.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    return _build_settings(f"Cargo configuration {path}", _load_config_table(path))


def _load_config_table(path: Path) -> dict[str, object]:
    """Load the root table of one Cargo configuration file.

    Input and output: opens ``path`` and reads it in full. An ``OSError``, a
    decoding error and invalid TOML all become ``LeaseIdentityError``.

    Returns
    -------
    dict[str, object]
        The parsed root table, with unsupported includes rejected.

    Raises
    ------
    LeaseIdentityError
        If the file cannot be parsed or uses an include.
    """
    try:
        with path.open("rb") as config_file:
            data = tomllib.load(config_file)
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        msg = f"cannot read Cargo configuration {path}: {error}"
        raise LeaseIdentityError(msg) from error
    _reject_include(f"Cargo configuration {path}", data)
    return data


def _reject_include(origin: str, data: dict[str, object]) -> None:
    """Refuse a configuration table that includes another.

    Raises
    ------
    LeaseIdentityError
        If the table has an ``include`` key.
    """
    if "include" in data:
        msg = f"{origin} uses an include; included settings are not resolved"
        raise LeaseIdentityError(msg)


def _build_settings(origin: str, data: dict[str, object]) -> dict[str, str]:
    """Return the validated directory settings from one config table.

    Returns
    -------
    dict[str, str]
        Present ``target-dir`` and ``build-dir`` values.

    Raises
    ------
    LeaseIdentityError
        If the build section or a setting has the wrong type.
    """
    match data.get("build"):
        case None:
            return {}
        case dict() as build:
            pass
        case _:
            msg = f"{origin} has a non-table build section"
            raise LeaseIdentityError(msg)
    settings: dict[str, str] = {}
    for key in ("target-dir", "build-dir"):
        match build.get(key):
            case None:
                continue
            case str() as value:
                settings[key] = value
            case _:
                msg = f"{origin} has a non-string build.{key}"
                raise LeaseIdentityError(msg)
    return settings


def _cargo_home(cwd: Path, environment: cabc.Mapping[str, str]) -> tuple[Path, Path]:
    """Return the Cargo home config directory and its relative-value base.

    The base keeps the configured spelling, because Cargo joins a relative
    setting to the configured home's parent before following any symlink.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        The directory holding ``config.toml`` and the base for relative
        values.

    Raises
    ------
    LeaseIdentityError
        If no home is known.
    """
    configured = environment.get(CARGO_HOME_VARIABLE)
    if configured:
        raw = Path(configured)
        located = raw if raw.is_absolute() else cwd / raw
        return canonical_path(located), located.parent
    try:
        home = user_home(environment)
    except CleanupError as error:
        msg = f"cannot locate Cargo home: {error}"
        raise LeaseIdentityError(msg) from error
    return home / ".cargo", home


def _config_in(directory: Path) -> Path | None:
    """Return the preferred configuration file in ``directory``, if any.

    Returns
    -------
    pathlib.Path | None
        The extensionless file, then ``config.toml``, or ``None``.

    Raises
    ------
    LeaseIdentityError
        If an entry cannot be inspected.
    """  # ruff: ignore[extraneous-docstring-exception] - is_regular_file_following raises it.
    for name in CONFIG_FILE_NAMES:
        config = directory / name
        if is_regular_file_following(config):
            return config
    return None


def _config_candidates(
    cwd: Path, environment: cabc.Mapping[str, str]
) -> list[tuple[Path, Path]]:
    """Return config files and their relative-path base, lowest precedence first.

    Returns
    -------
    list[tuple[pathlib.Path, pathlib.Path]]
        ``(base, config)`` pairs. Later entries override earlier ones.
    """
    cargo_home, cargo_home_base = _cargo_home(cwd, environment)
    candidates: list[tuple[Path, Path]] = []
    selected = _config_in(cargo_home)
    if selected is not None:
        candidates.append((cargo_home_base, selected))
    for directory in reversed((cwd, *cwd.parents)):
        selected = _config_in(directory / ".cargo")
        if selected is not None:
            candidates.append((directory, selected))
    return candidates


def _configured_value(
    cwd: Path, environment: cabc.Mapping[str, str]
) -> tuple[_ConfiguredValue | None, _ConfiguredValue | None]:
    """Return configured target and build directories, lowest precedence first.

    Returns
    -------
    tuple[_ConfiguredValue | None, _ConfiguredValue | None]
        The effective ``target-dir`` and ``build-dir`` settings.
    """
    target: _ConfiguredValue | None = None
    build: _ConfiguredValue | None = None
    for base, config in _config_candidates(cwd, environment):
        settings = _read_build_settings(config)
        target = _setting_or(settings, "target-dir", base, target)
        build = _setting_or(settings, "build-dir", base, build)
    return target, build


@dataclasses.dataclass(frozen=True, slots=True)
class CargoAliases:
    """Alias names visible to one Cargo invocation.

    Attributes
    ----------
    configured : frozenset[str]
        Literal ``[alias]`` keys from the configuration hierarchy.
    environment : frozenset[str]
        Upper-case keys of ``CARGO_ALIAS_<KEY>`` variables.
    """

    configured: frozenset[str]
    environment: frozenset[str]

    def contains(self, name: str) -> bool:
        """Report whether ``name`` names a visible alias.

        Cargo looks up an alias by upper-casing the requested key and mapping
        dashes and dots to underscores for environment variables, so the
        invoked subcommand is normalized the same way.

        Returns
        -------
        bool
            Whether the subcommand is a configured or environment alias.
        """
        environment_key = name.upper().replace("-", "_").replace(".", "_")
        return name in self.configured or environment_key in self.environment


def configured_aliases(cwd: Path, environment: cabc.Mapping[str, str]) -> CargoAliases:
    """Return Cargo command aliases that could redirect output.

    Cargo expands ``[alias]`` entries and ``CARGO_ALIAS_<NAME>`` variables
    before it parses a subcommand. The launcher does not expand them, so it
    refuses an invocation that names one rather than leasing the wrong tree.

    Returns
    -------
    CargoAliases
        Alias names visible to the invocation.
    """
    configured: set[str] = set()
    for _base, config in _config_candidates(cwd, environment):
        data = _load_config_table(config)
        match data.get("alias"):
            case dict() as table:
                configured.update(str(name) for name in table)
    prefix = "CARGO_ALIAS_"
    environment_keys = frozenset(
        name.removeprefix(prefix).upper()
        for name in environment
        if name.startswith(prefix)
    )
    return CargoAliases(frozenset(configured), environment_keys)


def _setting_or(
    settings: dict[str, str],
    key: str,
    base: Path,
    current: _ConfiguredValue | None,
) -> _ConfiguredValue | None:
    """Return the configured setting when present, otherwise the current one.

    Returns
    -------
    _ConfiguredValue | None
        The effective setting for ``key``.
    """
    if key in settings:
        return _ConfiguredValue(settings[key], base)
    return current
