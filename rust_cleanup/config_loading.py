"""Load, merge, and validate rust-cleanup retention configuration.

Configuration precedence is command-line overrides, then TOML file settings,
then the built-in defaults. Keeping that machinery, and the XDG environment
lookup that locates the default file, here leaves :mod:`rust_cleanup.config` a
small, data-only model that the sweep consumes directly.
"""

import os
import tomllib
import typing as typ

from rust_cleanup import xdg
from rust_cleanup.artefact_config import artefact_policy
from rust_cleanup.config import (
    DEFAULT_CONFIG,
    CleanupConfig,
    ConfigError,
    PressurePolicy,
    RetentionPolicy,
)
from rust_cleanup.config_values import (
    duration_or_seconds,
    percent_value,
    reject_unknown_keys,
    require_table,
)
from rust_cleanup.scan_config import scan_policy

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def default_config_path(environment: cabc.Mapping[str, str] | None = None) -> Path:
    """Return the XDG configuration location for rust-cleanup.

    Parameters
    ----------
    environment : Mapping[str, str] or None
        Environment to resolve the location from. ``None`` reads the process
        environment; tests pass a mapping rather than mutating it.

    Returns
    -------
    Path
        The configured TOML file location.
    """
    resolved = os.environ if environment is None else environment
    return xdg.config_home(resolved) / "rust-cleanup" / "config.toml"


def default_home(environment: cabc.Mapping[str, str] | None = None) -> Path:
    """Return the home directory configuration expressions expand against.

    An absolute ``HOME`` is preferred; otherwise use the account database,
    matching the XDG fallback used for configuration and state.

    Parameters
    ----------
    environment : collections.abc.Mapping[str, str] | None, default=None
        Environment to read; ``None`` uses the process environment.

    Returns
    -------
    pathlib.Path
        The effective home directory.

    Raises
    ------
    CleanupError
        If neither environment nor account database provides an absolute home.
    """  # ruff: ignore[extraneous-docstring-exception] - raised by user_home.
    values = os.environ if environment is None else environment
    return xdg.user_home(values)


def _load_toml(path: Path) -> cabc.Mapping[str, object]:
    """Load one optional TOML file, returning an empty mapping when absent.

    Returns
    -------
    collections.abc.Mapping[str, object]
        Parsed TOML data, or an empty mapping for a missing file.

    Raises
    ------
    ConfigError
        If the file cannot be read or parsed safely.
    """
    try:
        with path.open("rb") as config_file:
            contents: object = tomllib.load(config_file)
    except FileNotFoundError:
        return {}
    # ValueError covers bad TOML, bad UTF-8, and integers too long to read.
    except (OSError, ValueError) as error:
        msg = f"failed to read configuration {path}: {error}"
        raise ConfigError(msg) from error
    return require_table(contents, "configuration root")


def _merged_settings(
    config_data: cabc.Mapping[str, object],
    cli_overrides: cabc.Mapping[str, object] | None,
) -> dict[str, object]:
    """Merge defaults, TOML data, and explicit CLI values by precedence.

    Returns
    -------
    dict[str, object]
        Unvalidated raw settings with CLI values taking precedence.

    Raises
    ------
    ConfigError
        If the TOML structure has an unknown or invalid section.
    """
    cleanup_data = _cleanup_data(config_data)
    settings: dict[str, object] = {
        "normal_stale_after": DEFAULT_CONFIG.normal.stale_after,
        "pressure_enter_percent": DEFAULT_CONFIG.pressure.enter_percent,
        "pressure_exit_percent": DEFAULT_CONFIG.pressure.exit_percent,
        "pressure_stale_after": DEFAULT_CONFIG.pressure.stale_after,
        "critical_enter_percent": DEFAULT_CONFIG.critical.enter_percent,
        "critical_exit_percent": DEFAULT_CONFIG.critical.exit_percent,
        "critical_stale_after": DEFAULT_CONFIG.critical.stale_after,
    }
    sections = {
        "normal": ("normal_stale_after",),
        "pressure": (
            "pressure_enter_percent",
            "pressure_exit_percent",
            "pressure_stale_after",
        ),
        "critical": (
            "critical_enter_percent",
            "critical_exit_percent",
            "critical_stale_after",
        ),
    }
    keys = {
        "normal_stale_after": "stale_after",
        "pressure_enter_percent": "enter_percent",
        "pressure_exit_percent": "exit_percent",
        "pressure_stale_after": "stale_after",
        "critical_enter_percent": "enter_percent",
        "critical_exit_percent": "exit_percent",
        "critical_stale_after": "stale_after",
    }
    _apply_toml_sections(settings, cleanup_data, sections, keys)
    unknown_sections = set(cleanup_data) - set(sections) - {"artefacts"}
    if unknown_sections:
        msg = f"unknown [cleanup] section(s): {', '.join(sorted(unknown_sections))}"
        raise ConfigError(msg)
    _apply_cli_overrides(settings, cli_overrides)
    return settings


def _cleanup_data(
    config_data: cabc.Mapping[str, object],
) -> cabc.Mapping[str, object]:
    """Validate the root table and return the cleanup section.

    Returns
    -------
    collections.abc.Mapping[str, object]
        The validated ``[cleanup]`` table.

    Raises
    ------
    ConfigError
        If the root has unknown sections or cleanup is not a table.
    """
    unknown_root_keys = set(config_data) - {"cleanup", "scan"}
    if unknown_root_keys:
        msg = (
            f"unknown configuration section(s): {', '.join(sorted(unknown_root_keys))}"
        )
        raise ConfigError(msg)
    return require_table(config_data.get("cleanup", {}), "[cleanup]")


def _apply_cli_overrides(
    settings: dict[str, object],
    cli_overrides: cabc.Mapping[str, object] | None,
) -> None:
    """Overlay recognized explicit command-line values onto settings."""
    if cli_overrides is None:
        return
    for key, value in cli_overrides.items():
        if key in settings and value is not None:
            settings[key] = value


def _apply_toml_sections(
    settings: dict[str, object],
    cleanup_data: cabc.Mapping[str, object],
    sections: cabc.Mapping[str, tuple[str, ...]],
    keys: cabc.Mapping[str, str],
) -> None:
    """Overlay validated per-mode TOML tables onto default settings."""
    for section, setting_names in sections.items():
        section_data = require_table(
            cleanup_data.get(section, {}), f"[cleanup.{section}]"
        )
        allowed = {keys[name] for name in setting_names}
        reject_unknown_keys(section_data, allowed, f"[cleanup.{section}]")
        _overlay_toml_section_settings(settings, section_data, setting_names, keys)


def _overlay_toml_section_settings(
    settings: dict[str, object],
    section_data: cabc.Mapping[str, object],
    setting_names: tuple[str, ...],
    keys: cabc.Mapping[str, str],
) -> None:
    """Copy present TOML values into their matching internal settings."""
    for setting_name in setting_names:
        toml_key = keys[setting_name]
        if toml_key in section_data:
            settings[setting_name] = section_data[toml_key]


def _watermark_error(config: CleanupConfig) -> str | None:
    """Compare the thresholds after every individual value is valid.

    Returns
    -------
    str | None
        The first ordering error, or ``None`` for valid thresholds.

    Examples
    --------
    >>> _watermark_error(DEFAULT_CONFIG) is None
    True
    """
    if config.pressure.exit_percent >= config.pressure.enter_percent:
        return "pressure.exit_percent must be lower than pressure.enter_percent"
    if config.critical.exit_percent >= config.critical.enter_percent:
        return "critical.exit_percent must be lower than critical.enter_percent"
    if config.critical.enter_percent <= config.pressure.enter_percent:
        return "critical.enter_percent must be greater than pressure.enter_percent"
    return None


def load_config(
    config_path: Path | None = None,
    cli_overrides: cabc.Mapping[str, object] | None = None,
) -> CleanupConfig:
    """Load validated configuration using CLI, TOML, then default precedence.

    Parameters
    ----------
    config_path : Path | None, default=None
        TOML file to read. ``None`` selects :func:`default_config_path`.

    cli_overrides : cabc.Mapping[str, object] | None, default=None
        Recognized command-line values, which outrank the file and defaults.

    Returns
    -------
    CleanupConfig
        The validated effective retention policy.

    Raises
    ------
    ConfigError
        If configuration parsing or validation fails.
    """
    path = config_path or default_config_path()
    config_data = _load_toml(path)
    settings = _merged_settings(config_data, cli_overrides)
    config = CleanupConfig(
        normal=RetentionPolicy(
            stale_after=duration_or_seconds(
                settings["normal_stale_after"], "normal.stale_after"
            )
        ),
        pressure=PressurePolicy(
            stale_after=duration_or_seconds(
                settings["pressure_stale_after"], "pressure.stale_after"
            ),
            enter_percent=percent_value(
                settings["pressure_enter_percent"], "pressure.enter_percent"
            ),
            exit_percent=percent_value(
                settings["pressure_exit_percent"], "pressure.exit_percent"
            ),
        ),
        critical=PressurePolicy(
            stale_after=duration_or_seconds(
                settings["critical_stale_after"], "critical.stale_after"
            ),
            enter_percent=percent_value(
                settings["critical_enter_percent"], "critical.enter_percent"
            ),
            exit_percent=percent_value(
                settings["critical_exit_percent"], "critical.exit_percent"
            ),
        ),
        scan=scan_policy(config_data, default_home),
        artefacts=artefact_policy(
            _cleanup_data(config_data), cli_overrides or {}, path
        ),
    )
    if msg := _watermark_error(config):
        raise ConfigError(msg)
    return config
