"""Checks on single values and tables read from a configuration source.

Each helper raises :class:`~rust_cleanup.config.ConfigError` naming the setting
at fault. Precedence between sources is not decided here: that belongs to
:mod:`rust_cleanup.config_loading`.
"""

import collections.abc as cabc
import typing as typ

from rust_cleanup.config import ConfigError, bounded_seconds, parse_duration

_MAX_PERCENT = 100


def require_table(value: object, context: str) -> cabc.Mapping[str, object]:
    """Return a TOML mapping or raise a clear configuration error.

    Returns
    -------
    collections.abc.Mapping[str, object]
        The validated TOML table.

    Raises
    ------
    ConfigError
        If the value is not a TOML table.
    """
    if not isinstance(value, cabc.Mapping):
        msg = f"{context} must be a TOML table"
        raise ConfigError(msg)
    # TOML parsing supplies string keys; the guard establishes table shape.
    return typ.cast("cabc.Mapping[str, object]", value)


def duration_value(value: object, name: str) -> int:
    """Validate and parse a TOML duration setting.

    Returns
    -------
    int
        The duration in seconds.

    Raises
    ------
    ConfigError
        If the setting is not a valid duration string.
    """
    if not isinstance(value, str):
        msg = f"{name} must be a duration string"
        raise ConfigError(msg)
    return parse_duration(value)


def percent_value(value: object, name: str) -> int:
    """Validate a percentage setting.

    Returns
    -------
    int
        The validated percentage.

    Raises
    ------
    ConfigError
        If the setting is not an integer percentage.
    """
    if not _is_percentage(value):
        msg = f"{name} must be an integer percentage from 0 through 100"
        raise ConfigError(msg)
    return value


def _is_percentage(value: object) -> typ.TypeGuard[int]:
    """Return whether a value is an ordinary integer percentage.

    Returns
    -------
    typing.TypeGuard[int]
        Whether the value is an integer from zero through 100.
    """
    return (
        not isinstance(value, bool)
        and isinstance(value, int)
        and 0 <= value <= _MAX_PERCENT
    )


def duration_or_seconds(value: object, name: str) -> int:
    """Parse a duration supplied by either TOML or the CLI.

    Returns
    -------
    int
        The validated duration in seconds.

    Raises
    ------
    ConfigError
        If the value is not a positive supported duration.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        if value <= 0:
            msg = f"{name} must be positive"
            raise ConfigError(msg)
        return bounded_seconds(value)
    return duration_value(value, name)


def reject_unknown_keys(
    table: cabc.Mapping[str, object], allowed: cabc.Set[str], where: str
) -> None:
    """Refuse a table that holds a key outside its setting set.

    Parameters
    ----------
    table : collections.abc.Mapping[str, object]
        The TOML table to check.
    allowed : collections.abc.Set[str]
        The keys the table may hold.
    where : str
        The table's name, as the error reports it.

    Raises
    ------
    ConfigError
        If the table contains an unknown setting.
    """
    unknown_keys = set(table) - allowed
    if unknown_keys:
        names = ", ".join(sorted(unknown_keys))
        msg = f"unknown setting(s) in {where}: {names}"
        raise ConfigError(msg)
