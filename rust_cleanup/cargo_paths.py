"""Turn one raw Cargo directory setting into a canonical directory.

Cargo lets ``build-dir`` use path templates. Only ``{workspace-root}`` is
expanded here; any other is refused, since Cargo may expand it to a directory
this resolver cannot lease.
"""

import re
import typing as typ
from pathlib import Path

from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    canonical_path,
    host_failure,
)

if typ.TYPE_CHECKING:
    from rust_cleanup.cargo_settings import _ConfiguredValue

WORKSPACE_ROOT_PLACEHOLDER = "{workspace-root}"
_TEMPLATE_TOKEN = re.compile(r"\{[^}]*\}")


def _template_tokens(value: str) -> list[str]:
    """Return the supported template tokens, refusing any other spelling.

    Returns
    -------
    list[str]
        The template tokens in ``value``.

    Raises
    ------
    LeaseIdentityError
        If a brace is unbalanced or names an unsupported template.
    """
    if "{" not in value and "}" not in value:
        return []
    if value.count("{") != value.count("}"):
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    tokens = _TEMPLATE_TOKEN.findall(value)
    if any(token != WORKSPACE_ROOT_PLACEHOLDER for token in tokens):
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    return tokens


def _substitute_workspace_root(value: str, workspace: Path | None) -> str:
    """Replace Cargo's workspace-root template with the actual root.

    Returns
    -------
    str
        The value with the supported template expanded.

    Raises
    ------
    LeaseIdentityError
        If the value uses any other template, which Cargo may expand to a
        directory this resolver cannot lease.
    """
    if not _template_tokens(value):
        return value
    if workspace is None:
        msg = "a Cargo output path uses {workspace-root} but no workspace was found"
        raise LeaseIdentityError(msg)
    return value.replace(WORKSPACE_ROOT_PLACEHOLDER, str(workspace))


def _resolve_setting(
    setting: _ConfiguredValue, workspace: Path | None, *, expand_template: bool
) -> Path:
    """Resolve one raw setting to a canonical absolute directory.

    Returns
    -------
    pathlib.Path
        The canonical directory the setting names.

    Raises
    ------
    LeaseIdentityError
        If the value uses an unsupported template.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    value = (
        _substitute_workspace_root(setting.value, workspace)
        if expand_template
        else setting.value
    )
    raw = Path(value)
    return canonical_path(raw if raw.is_absolute() else setting.base / raw)


def _resolve_if_possible(
    setting: _ConfiguredValue, workspace: Path | None, *, expand_template: bool
) -> Path | None:
    """Resolve a setting that ``--config`` may have overridden.

    Only an overridden setting can fail here, because the resolution with
    ``--config`` has already resolved every other. Cargo does not use it, so
    refusing would stop a build that is leased today: a configuration file's
    ``build-dir`` with a template this resolver does not expand, or a
    ``target-dir`` through a symbolic link loop. A host failure, such as
    descriptor exhaustion, says nothing about the path, so it propagates rather
    than narrow what is held.

    Returns
    -------
    pathlib.Path | None
        The directory, or ``None`` when it cannot be named.

    Raises
    ------
    LeaseIdentityError
        If the host, not the path, is the reason it cannot be resolved.
    """
    try:
        return _resolve_setting(setting, workspace, expand_template=expand_template)
    except LeaseIdentityError as error:
        if host_failure(error) is not None:
            raise
        return None
