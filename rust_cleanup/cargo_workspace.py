"""Cargo workspace discovery for managed build directories.

Cargo places its default target directory at the workspace root, and a
``package.workspace`` pointer or a ``workspace.exclude`` list can move that
root. This module reads those manifests without creating output or invoking
Cargo. It refuses an unreadable or malformed manifest rather than guessing a
target directory the cleaner may not share.
"""

import tomllib
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_settings import MANIFEST_PATH_OPTION, _argument_value
from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    canonical_path,
    is_regular_file_following,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _excluded_member(workspace_manifest: Path, package_dir: Path) -> bool:
    """Report whether ``package_dir`` is excluded from its enclosing workspace.

    Cargo matches each ``workspace.exclude`` entry as a path prefix relative to
    the workspace root: ``exclude = ["tools"]`` excludes the package at
    ``tools/demo``, while ``exclude = ["demo"]`` does not. Entries are not glob
    patterns, so they are compared component by component.

    Returns
    -------
    bool
        Whether a ``workspace.exclude`` entry contains the package.

    Raises
    ------
    LeaseIdentityError
        If the workspace manifest cannot be parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - _manifest_data raises it.
    match _manifest_data(workspace_manifest).get("workspace"):
        case dict() as workspace:
            pass
        case _:
            return False
    try:
        relative = package_dir.relative_to(workspace_manifest.parent)
    except ValueError:
        return False
    if _explicit_member(typ.cast("dict[str, object]", workspace), relative):
        return False
    match workspace.get("exclude"):
        case list() as patterns:
            return any(
                isinstance(pattern, str) and _is_within(relative, pattern)
                for pattern in patterns
            )
        case _:
            return False


def _explicit_member(workspace: cabc.Mapping[str, object], relative: Path) -> bool:
    """Report whether ``relative`` is explicitly listed in ``members``.

    Cargo gives an explicit member precedence over a matching ``exclude``
    prefix. Member entries support filename globs.

    Returns
    -------
    bool
        Whether a member entry names the package.
    """
    match workspace.get("members"):
        case list() as members:
            # Cargo's explicit-member check compares raw path prefixes and does
            # not expand member globs, so neither does this override.
            return any(
                isinstance(member, str) and _is_within(relative, member)
                for member in members
            )
        case _:
            return False


def _is_within(relative: Path, excluded: str) -> bool:
    """Report whether ``relative`` is ``excluded`` or lies beneath it.

    Returns
    -------
    bool
        Whether the path components place the package inside the entry.
    """
    try:
        relative.relative_to(Path(excluded))
    except ValueError:
        return False
    return True


def _workspace_root(start: Path) -> Path | None:
    """Return the workspace root containing ``start``, or a package root.

    The search follows Cargo's workspace discovery. A ``package.workspace``
    pointer on the nearest manifest wins, because Cargo follows it even when an
    ancestor manifest also declares a workspace. Without a pointer, the first
    ancestor manifest with a ``[workspace]`` table wins, unless its
    ``workspace.exclude`` list matches the nearest package, in which case that
    package is standalone.

    Returns
    -------
    pathlib.Path | None
        The root directory, or ``None`` when no manifest is reachable.

    Raises
    ------
    LeaseIdentityError
        If an encountered manifest cannot be inspected or parsed, or a
        ``package.workspace`` pointer names no usable workspace.
    """  # ruff: ignore[docstring-extraneous-exception] - its helpers raise it.
    nearest, nearest_manifest = _nearest_manifest(start)
    if nearest is None or nearest_manifest is None:
        return None
    if _workspace_pointer(nearest_manifest) is not None:
        return _pointer_workspace(nearest, nearest_manifest)
    workspace = _first_workspace(start)
    if workspace is None:
        return nearest
    if _excluded_from(workspace, nearest):
        return nearest
    return workspace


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
        if is_regular_file_following(manifest):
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
        if is_regular_file_following(manifest) and _declares_workspace(manifest):
            return directory
    return None


def _pointer_workspace(nearest: Path, nearest_manifest: Path) -> Path:
    """Resolve the workspace named by a ``package.workspace`` pointer.

    Returns
    -------
    pathlib.Path
        The verified pointed-to workspace.

    Raises
    ------
    LeaseIdentityError
        If the pointer target cannot be inspected, is not a workspace, or
        excludes the package. Cargo rejects such a manifest, so falling back
        to the enclosing tree could lease a directory Cargo never writes.
    """
    pointer = _workspace_pointer(nearest_manifest)
    if pointer is None:
        msg = f"Cargo manifest {nearest_manifest} has no package.workspace pointer"
        raise LeaseIdentityError(msg)
    candidate = canonical_path(nearest / pointer)
    _verify_workspace(candidate, nearest)
    return candidate


def _verify_workspace(candidate: Path, nearest: Path) -> None:
    """Refuse a pointer target Cargo would reject.

    Raises
    ------
    LeaseIdentityError
        If the target has no manifest, is not a workspace, or excludes the
        package.
    """
    candidate_manifest = candidate / "Cargo.toml"
    if not is_regular_file_following(candidate_manifest):
        msg = f"package.workspace points to no manifest: {candidate_manifest}"
        raise LeaseIdentityError(msg)
    if not _declares_workspace(candidate_manifest):
        msg = f"package.workspace target is not a workspace: {candidate_manifest}"
        raise LeaseIdentityError(msg)
    if _excluded_member(candidate_manifest, nearest):
        msg = f"package.workspace excludes its own package: {candidate_manifest}"
        raise LeaseIdentityError(msg)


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
    match _manifest_data(manifest).get("package"):
        case dict() as package:
            match package.get("workspace"):
                case str() as pointer:
                    return pointer
                case _:
                    return None
        case _:
            return None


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
    match data:
        case dict():
            return data
        case _:
            return {}


def workspace_for(current: Path, cargo_argv: cabc.Sequence[str]) -> Path | None:
    """Return the workspace root for one invocation's working directory.

    Parameters
    ----------
    current : pathlib.Path
        Canonical directory Cargo runs in.
    cargo_argv : collections.abc.Sequence[str]
        Cargo's own arguments, inspected for ``--manifest-path``.

    Returns
    -------
    pathlib.Path | None
        The workspace root, or ``None`` when no manifest is reachable.
    """
    manifest_value = _argument_value(cargo_argv, MANIFEST_PATH_OPTION)
    manifest = None
    if manifest_value is not None:
        raw_manifest = Path(manifest_value)
        manifest = (
            raw_manifest if raw_manifest.is_absolute() else current / raw_manifest
        )
    start = manifest.parent if manifest is not None else current
    return _workspace_root(canonical_path(start))
