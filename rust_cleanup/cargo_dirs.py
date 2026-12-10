"""Resolution of Cargo's target and build directory identities.

A managed invocation must lease the directories Cargo will actually write
before Cargo starts. This module turns the raw settings discovered by
:mod:`rust_cleanup.cargo_config` into canonical directories, following Cargo's
workspace discovery and template rules, and maps them to managed units through
:mod:`rust_cleanup.lease_identity`.

Resolution is read-only and refuses to guess: a missing workspace, an unknown
template, or a ``--config`` that could redirect output raises
:class:`~rust_cleanup.lease_identity.LeaseIdentityError` before anything runs.
"""

import dataclasses
import tomllib
import typing as typ
from pathlib import Path

from rust_cleanup.cargo_config import (
    BUILD_DIR_ENVS,
    BUILD_DIR_OPTION,
    CONFIG_OPTION,
    MANIFEST_PATH_OPTION,
    TARGET_DIR_ENVS,
    TARGET_DIR_OPTION,
    _argument_value,
    _configured_value,
    _ConfiguredValue,
    _named_values,
    _raw_value,
    _ResolutionContext,
)
from rust_cleanup.lease_identity import (
    TARGET_DIR_NAME,
    LeaseIdentityError,
    canonical_path,
    lease_units,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

WORKSPACE_ROOT_PLACEHOLDER = "{workspace-root}"


@dataclasses.dataclass(frozen=True, slots=True)
class BuildDirectories:
    """The Cargo directories one managed invocation may write.

    Attributes
    ----------
    target_dir : pathlib.Path
        Canonical directory holding final build artefacts.
    build_dir : pathlib.Path
        Canonical directory holding Cargo's intermediate build output. Equal to
        ``target_dir`` unless Cargo was configured with a separate build
        directory.
    """

    target_dir: Path
    build_dir: Path


def _workspace_root(start: Path) -> Path | None:
    """Return the workspace root containing ``start``, or a package root.

    The search follows Cargo's workspace discovery: the first ancestor manifest
    with a ``[workspace]`` table wins, otherwise the nearest manifest is treated
    as a standalone package. A ``package.workspace`` pointer is followed when
    an ancestor declares it.

    Returns
    -------
    pathlib.Path | None
        The root directory, or ``None`` when no manifest is reachable.

    Raises
    ------
    LeaseIdentityError
        If an encountered manifest cannot be parsed.
    """  # ruff: ignore[docstring-extraneous-exception] - _manifest_data raises it.
    nearest: Path | None = None
    nearest_manifest: Path | None = None
    for directory in (start, *start.parents):
        manifest = directory / "Cargo.toml"
        if not manifest.is_file():
            continue
        if nearest is None:
            nearest = directory
            nearest_manifest = manifest
        if _declares_workspace(manifest):
            return directory
    if nearest is not None and nearest_manifest is not None:
        pointer = _workspace_pointer(nearest_manifest)
        if pointer is not None:
            candidate = canonical_path(nearest / pointer)
            if (candidate / "Cargo.toml").is_file() and _declares_workspace(
                candidate / "Cargo.toml"
            ):
                return candidate
    return nearest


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


def _workspace_for(current: Path, arguments: cabc.Sequence[str]) -> Path | None:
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


def _substitute_workspace_root(value: str, workspace: Path | None) -> str:
    """Replace Cargo's workspace-root template with the actual root.

    Returns
    -------
    str
        The value with every supported template expanded.

    Raises
    ------
    LeaseIdentityError
        If the value uses a template this resolver does not understand.
    """
    if WORKSPACE_ROOT_PLACEHOLDER not in value:
        return value
    if workspace is None:
        msg = "a Cargo output path uses {workspace-root} but no workspace was found"
        raise LeaseIdentityError(msg)
    expanded = value.replace(WORKSPACE_ROOT_PLACEHOLDER, str(workspace))
    if "{" in expanded:
        msg = f"unsupported Cargo path template in {value!r}"
        raise LeaseIdentityError(msg)
    return expanded


def _resolve_setting(setting: _ConfiguredValue, workspace: Path | None) -> Path:
    """Resolve one raw setting to a canonical absolute directory.

    Returns
    -------
    pathlib.Path
        The canonical directory the setting names.

    Raises
    ------
    LeaseIdentityError
        If the value uses an unsupported template.
    """  # ruff: ignore[docstring-extraneous-exception] - _substitute_workspace_root raises it.
    expanded = _substitute_workspace_root(setting.value, workspace)
    raw = Path(expanded)
    return canonical_path(raw if raw.is_absolute() else setting.base / raw)


def resolve_build_directories(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> BuildDirectories:
    """Resolve the Cargo directories one managed invocation may write.

    The precedence for both directories is Cargo's: command-line option,
    environment variable, configuration file, then the workspace default.
    Configuration is read from ``$CARGO_HOME`` and every ``.cargo`` directory
    between the filesystem root and ``cwd``, with deeper files overriding
    ancestor files. Relative values resolve against the documented base: the
    working directory for command-line and environment values, and the
    directory containing ``.cargo`` for configuration values.

    Parameters
    ----------
    cwd : pathlib.Path
        Working directory the managed invocation starts in.
    arguments : collections.abc.Sequence[str]
        The invocation's arguments, inspected for Cargo's naming options. The
        launcher passes the whole wrapped command line, so an option nested
        inside a wrapper is still seen.
    environment : collections.abc.Mapping[str, str]
        Environment the invocation inherits.

    Returns
    -------
    BuildDirectories
        The canonical target and build directories.

    Raises
    ------
    LeaseIdentityError
        If ``--config`` could override an output directory, or no identity can
        be established without guessing.
    """
    if CONFIG_OPTION in arguments or any(
        argument.startswith(f"{CONFIG_OPTION}=") for argument in arguments
    ):
        msg = (
            "--config may override Cargo's output directories and is not "
            "resolved by the lease launcher"
        )
        raise LeaseIdentityError(msg)
    current = canonical_path(cwd)
    workspace = _workspace_for(current, arguments)
    context = _ResolutionContext(current, arguments, environment, workspace)
    configured_target, configured_build = _configured_value(current, environment)
    target_setting = _raw_value(
        context, TARGET_DIR_OPTION, TARGET_DIR_ENVS, configured_target
    )
    build_setting = _raw_value(
        context, BUILD_DIR_OPTION, BUILD_DIR_ENVS, configured_build
    )
    if target_setting is None:
        if workspace is None:
            msg = (
                "cannot determine Cargo's target directory: no manifest was "
                "found and no target directory was named"
            )
            raise LeaseIdentityError(msg)
        target_setting = _ConfiguredValue(str(workspace / TARGET_DIR_NAME), current)
    target_dir = _resolve_setting(target_setting, workspace)
    if build_setting is None:
        return BuildDirectories(target_dir, target_dir)
    return BuildDirectories(target_dir, _resolve_setting(build_setting, workspace))


def build_lease_units(
    cwd: Path,
    arguments: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
) -> tuple[Path, ...]:
    """Return the managed units one invocation must hold as shared leases.

    Parameters
    ----------
    cwd : pathlib.Path
        Working directory the managed invocation starts in.
    arguments : collections.abc.Sequence[str]
        The invocation's arguments.
    environment : collections.abc.Mapping[str, str]
        Environment the invocation inherits.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Distinct managed units in acquisition order.

    Raises
    ------
    LeaseIdentityError
        If the directories cannot be resolved.
    """  # ruff: ignore[docstring-extraneous-exception] - resolve_build_directories raises it.
    current = canonical_path(cwd)
    directories = resolve_build_directories(cwd, arguments, environment)
    workspace = _workspace_for(current, arguments)
    context = _ResolutionContext(current, arguments, environment, workspace)
    named = [
        *_named_values(context, TARGET_DIR_OPTION, TARGET_DIR_ENVS),
        *_named_values(context, BUILD_DIR_OPTION, BUILD_DIR_ENVS),
    ]
    extra = tuple(_resolve_setting(setting, workspace) for setting in named)
    return lease_units((directories.target_dir, directories.build_dir, *extra))
