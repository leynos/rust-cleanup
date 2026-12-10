"""Cargo workspace discovery for managed build directories.

Cargo places its default target directory at the workspace root, and a
``package.workspace`` pointer or a ``workspace.exclude`` list can move that
root. This module reads those manifests without creating output or invoking
Cargo. It refuses an unreadable or malformed manifest rather than guessing a
target directory the cleaner may not share.
"""

import fnmatch
import tomllib
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_settings import MANIFEST_PATH_OPTION, _argument_value
from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    canonical_path,
    is_regular_file,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _excluded_member(workspace_manifest: Path, package_dir: Path) -> bool:
    """Report whether ``package_dir`` is excluded from its enclosing workspace.

    Returns
    -------
    bool
        Whether a ``workspace.exclude`` pattern matches the package.

    Raises
    ------
    LeaseIdentityError
        If the workspace manifest cannot be parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - _manifest_data raises it.
    workspace = _manifest_data(workspace_manifest).get("workspace")
    if not isinstance(workspace, dict):
        return False
    patterns = workspace.get("exclude")
    if not isinstance(patterns, list):
        return False
    try:
        relative = package_dir.relative_to(workspace_manifest.parent)
    except ValueError:
        return False
    return any(
        isinstance(pattern, str)
        and (
            fnmatch.fnmatch(str(relative), pattern)
            or fnmatch.fnmatch(relative.name, pattern)
        )
        for pattern in patterns
    )


def _workspace_root(start: Path) -> Path | None:
    """Return the workspace root containing ``start``, or a package root.

    The search follows Cargo's workspace discovery: the first ancestor manifest
    with a ``[workspace]`` table wins, unless its ``workspace.exclude`` list
    matches the nearest package, in which case that package is standalone. A
    ``package.workspace`` pointer is followed when an ancestor declares it.

    Returns
    -------
    pathlib.Path | None
        The root directory, or ``None`` when no manifest is reachable.

    Raises
    ------
    LeaseIdentityError
        If an encountered manifest cannot be inspected or parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    nearest, nearest_manifest = _nearest_manifest(start)
    workspace = _first_workspace(start)
    if workspace is not None:
        if _excluded_from(workspace, nearest):
            return nearest
        return workspace
    if nearest is None or nearest_manifest is None:
        return nearest
    return _pointer_workspace(nearest, nearest_manifest) or nearest


def _excluded_from(workspace: Path, nearest: Path | None) -> bool:
    """Report whether the nearest package is excluded from ``workspace``.

    Returns
    -------
    bool
        Whether a package below the workspace is excluded from it.

    Raises
    ------
    LeaseIdentityError
        If the workspace manifest cannot be parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - _excluded_member raises it.
    if nearest is None or nearest == workspace:
        return False
    return _excluded_member(workspace / "Cargo.toml", nearest)


def _nearest_manifest(start: Path) -> tuple[Path | None, Path | None]:
    """Return the nearest directory holding a manifest and that manifest.

    Returns
    -------
    tuple[pathlib.Path | None, pathlib.Path | None]
        The package directory and manifest, or two ``None`` values.

    Raises
    ------
    LeaseIdentityError
        If a manifest cannot be inspected.
    """  # ruff: ignore[docstring-extraneous-exception] - is_regular_file raises it.
    for directory in (start, *start.parents):
        manifest = directory / "Cargo.toml"
        if is_regular_file(manifest):
            return directory, manifest
    return None, None


def _first_workspace(start: Path) -> Path | None:
    """Return the nearest ancestor that declares a ``[workspace]`` table.

    Returns
    -------
    pathlib.Path | None
        The workspace directory, or ``None``.

    Raises
    ------
    LeaseIdentityError
        If a manifest cannot be inspected or parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    for directory in (start, *start.parents):
        manifest = directory / "Cargo.toml"
        if is_regular_file(manifest) and _declares_workspace(manifest):
            return directory
    return None


def _pointer_workspace(nearest: Path, nearest_manifest: Path) -> Path | None:
    """Resolve the workspace named by a ``package.workspace`` pointer.

    Returns
    -------
    pathlib.Path | None
        The pointed-to workspace, or ``None`` when it is absent, not a
        workspace, or excludes the package.

    Raises
    ------
    LeaseIdentityError
        If the pointer target cannot be inspected or parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    pointer = _workspace_pointer(nearest_manifest)
    if pointer is None:
        return None
    candidate = canonical_path(nearest / pointer)
    candidate_manifest = candidate / "Cargo.toml"
    if not is_regular_file(candidate_manifest):
        return None
    if not _declares_workspace(candidate_manifest):
        return None
    if _excluded_member(candidate_manifest, nearest):
        return None
    return candidate


def _declares_workspace(manifest: Path) -> bool:
    """Report whether a manifest declares a ``[workspace]`` table.

    Returns
    -------
    bool
        Whether the table is present.

    Raises
    ------
    LeaseIdentityError
        If the manifest cannot be parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - _manifest_data raises it.
    return "workspace" in _manifest_data(manifest)


def _workspace_pointer(manifest: Path) -> str | None:
    """Return the raw ``package.workspace`` pointer in ``manifest``, if any.

    Returns
    -------
    str | None
        The configured pointer, or ``None`` when absent or not a string.

    Raises
    ------
    LeaseIdentityError
        If the manifest cannot be parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - _manifest_data raises it.
    package = _manifest_data(manifest).get("package")
    if not isinstance(package, dict):
        return None
    pointer = package.get("workspace")
    return pointer if isinstance(pointer, str) else None


def _manifest_data(manifest: Path) -> dict[str, object]:
    """Return the parsed root table of one Cargo manifest.

    Returns
    -------
    dict[str, object]
        The manifest's root table.

    Raises
    ------
    LeaseIdentityError
        If the manifest cannot be read or parsed.
    """
    try:
        with manifest.open("rb") as manifest_file:
            data: object = tomllib.load(manifest_file)
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        msg = f"cannot read Cargo manifest {manifest}: {error}"
        raise LeaseIdentityError(msg) from error
    return data if isinstance(data, dict) else {}


def workspace_for(current: Path, arguments: cabc.Sequence[str]) -> Path | None:
    """Return the workspace root for one invocation's working directory.

    Returns
    -------
    pathlib.Path | None
        The workspace root, or ``None`` when no manifest is reachable.
    """
    manifest_value = _argument_value(arguments, MANIFEST_PATH_OPTION)
    manifest = None
    if manifest_value is not None:
        raw_manifest = Path(manifest_value)
        manifest = (
            raw_manifest if raw_manifest.is_absolute() else current / raw_manifest
        )
    start = manifest.parent if manifest is not None else current
    return _workspace_root(canonical_path(start))
