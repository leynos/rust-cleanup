"""Validation and precedence of the artefact settings.

The settings are ``[cleanup.artefacts]`` in the configuration file and the
``--artefacts``, ``--no-artefacts``, and ``--artefact-stale-after`` options.
Nothing in this release removes artefacts with them.

The file's table is checked whenever it is present, even where the command line
overrides it, and only then does the command line take precedence.
"""

import re
import typing as typ

from rust_cleanup import artefact_contracts as contracts
from rust_cleanup.config import ConfigError, parse_duration
from rust_cleanup.config_values import reject_unknown_keys, require_table

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactPolicy

_TABLE = "[cleanup.artefacts]"
_AGE_OPTION = "--artefact-stale-after"
_WHOLE_DAYS = re.compile(r"[0-9]+d")


def age_in_days(value: object, name: str) -> int:
    """Parse an artefact age written as a positive whole number of days.

    Parameters
    ----------
    value : object
        The value as given.
    name : str
        The setting, which begins the error message.

    Returns
    -------
    int
        The age in days.

    Raises
    ------
    ConfigError
        If the value is not ``<number>d``, is zero, or is too large.

    Examples
    --------
    >>> age_in_days("7d", "--artefact-stale-after")
    7
    """
    if not isinstance(value, str) or _WHOLE_DAYS.fullmatch(value) is None:
        # Only text is echoed: a TOML integer may be too long to print.
        shown = f" {value!r}" if isinstance(value, str) else ""
        msg = (
            f"{name}: artefact age{shown} must be a whole number of days such as "
            "2d or 7d; other units and bare numbers are refused because access "
            "times are only accurate to about a day"
        )
        raise ConfigError(msg)
    try:
        seconds = parse_duration(value)
    except ConfigError as error:
        msg = f"{name}: {error}"
        raise ConfigError(msg) from error
    return seconds // contracts.SECONDS_PER_DAY


def _file_policy(table_value: object) -> ArtefactPolicy:
    """Check the file's table and lay it over the built-in policy.

    Returns
    -------
    ArtefactPolicy
        The policy the file and the defaults give.

    Raises
    ------
    ConfigError
        If the table, a key, or a value is invalid.

    Examples
    --------
    >>> _file_policy({"stale_after": "7d"}).stale_after_days
    7
    """
    table = require_table(table_value, _TABLE)
    reject_unknown_keys(table, {"enabled", "stale_after"}, _TABLE)
    enabled = table.get("enabled", contracts.DEFAULT_ARTEFACT_POLICY.enabled)
    if not isinstance(enabled, bool):
        msg = f"{_TABLE} enabled must be true or false"
        raise ConfigError(msg)
    days = contracts.DEFAULT_ARTEFACT_POLICY.stale_after_days
    if "stale_after" in table:
        days = age_in_days(table["stale_after"], f"{_TABLE} stale_after")
    return contracts.ArtefactPolicy(enabled=enabled, stale_after_days=days)


def _switch(overrides: cabc.Mapping[str, object], name: str) -> bool:
    """Return whether a command-line switch was given.

    Returns
    -------
    bool
        ``True`` when given, ``False`` when absent.

    Raises
    ------
    ConfigError
        If the value is neither ``None`` nor ``True``.

    Examples
    --------
    >>> _switch({"artefacts": True}, "artefacts"), _switch({}, "artefacts")
    (True, False)
    """
    value = overrides.get(name)
    if value is not None and value is not True:
        msg = f"the {name} switch must be True when it is given"
        raise ConfigError(msg)
    return value is True


def _switches(overrides: cabc.Mapping[str, object]) -> tuple[bool, bool]:
    """Validate both switches before reading the file policy.

    Returns
    -------
    tuple[bool, bool]
        The on and off flags, both false when omitted.

    Raises
    ------
    ConfigError
        For invalid or conflicting switches.

    Examples
    --------
    >>> _switches({"no_artefacts": True})
    (False, True)
    """
    switched_on = _switch(overrides, "artefacts")
    switched_off = _switch(overrides, "no_artefacts")
    if switched_on and switched_off:
        msg = "--artefacts and --no-artefacts cannot be used together"
        raise ConfigError(msg)
    return switched_on, switched_off


def artefact_policy(
    cleanup_data: cabc.Mapping[str, object],
    overrides: cabc.Mapping[str, object],
    source: Path,
) -> ArtefactPolicy:
    """Resolve the artefact settings from the command line, file, and defaults.

    Parameters
    ----------
    cleanup_data : collections.abc.Mapping[str, object]
        The file's ``[cleanup]`` table.
    overrides : collections.abc.Mapping[str, object]
        Command-line values, under ``artefacts``, ``no_artefacts``, and
        ``artefact_stale_after``; ``None`` or absent means not given.
    source : pathlib.Path
        The configuration file, for the errors it causes.

    Returns
    -------
    ArtefactPolicy
        The effective policy.

    Raises
    ------
    ConfigError
        If the file's table or a command-line value is invalid, or both
        switches are given.

    Examples
    --------
    >>> from pathlib import Path
    >>> file = {"artefacts": {"stale_after": "7d"}}
    >>> given = {"no_artefacts": True}
    >>> artefact_policy(file, given, Path("config.toml"))
    ArtefactPolicy(enabled=False, stale_after_days=7)
    """
    switched_on, switched_off = _switches(overrides)
    try:
        policy = _file_policy(cleanup_data.get("artefacts", {}))
    except ConfigError as error:
        note = " --no-artefacts does not skip this check." if switched_off else ""
        msg = f"{error} (in {source}). Correct or remove it.{note}"
        raise ConfigError(msg) from error
    age = overrides.get("artefact_stale_after")
    days = policy.stale_after_days if age is None else age_in_days(age, _AGE_OPTION)
    enabled = (policy.enabled or switched_on) and not switched_off
    return contracts.ArtefactPolicy(enabled=enabled, stale_after_days=days)
