"""Contracts for resolving and normalizing managed lease identities.

Cargo names its target and build directories through configuration,
environment variables, and command-line options, and the cleaner must derive
the same unit from a discovered candidate. These tests build real workspaces
and configuration files, then assert the resolved directories and the shared
normalization that makes a nested tree cover its ancestor candidate.
"""

import typing as typ

import pytest

from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories
from rust_cleanup.lease_identity import (
    LeaseIdentityError,
    lease_units,
    reclaim_unit,
)

if typ.TYPE_CHECKING:
    from pathlib import Path


BOTH_ENVS = {"CARGO_TARGET_DIR": "relative-target"}


def _environment(tmp_path: Path, **extra: str) -> dict[str, str]:
    """Return an isolated environment for Cargo configuration discovery.

    Returns
    -------
    dict[str, str]
        A private home and Cargo home, plus the requested overrides.
    """
    return {
        "HOME": str(tmp_path / "home"),
        "CARGO_HOME": str(tmp_path / "cargo-home"),
        **extra,
    }


def _workspace(root: Path) -> Path:
    """Create a workspace manifest and return its root.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    root.mkdir(parents=True, exist_ok=True)
    (root / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
    return root


def _member(workspace: Path, name: str) -> Path:
    """Create a workspace member directory with its own manifest.

    Returns
    -------
    pathlib.Path
        The member directory.
    """
    member = workspace / name
    member.mkdir(parents=True)
    (member / "Cargo.toml").write_text(
        '[package]\nname = "member"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    return member


def _write_config(directory: Path, body: str) -> None:
    """Write a ``.cargo/config.toml`` below ``directory``."""
    config = directory / ".cargo"
    config.mkdir(parents=True, exist_ok=True)
    (config / "config.toml").write_text(body, encoding="utf-8")


def test_a_workspace_defaults_to_a_target_directory_at_its_root(
    tmp_path: Path,
) -> None:
    """The workspace root, not the working directory, owns the default target."""
    workspace = _workspace(tmp_path / "ws")
    member = _member(workspace, "member")

    directories = resolve_build_directories(
        member, ("cargo", "build"), _environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "the workspace default did not resolve to the workspace root"
    )
    assert directories.build_dir == directories.target_dir, (
        "the default build directory should equal the target directory"
    )


def test_the_environment_target_directory_resolves_against_the_cwd(
    tmp_path: Path,
) -> None:
    """A relative environment value is relative to the working directory."""
    workspace = _workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        workspace, ("cargo", "check"), _environment(tmp_path, **BOTH_ENVS)
    )

    assert directories.target_dir == workspace / "relative-target", (
        "the environment target directory resolved against the wrong base"
    )


def test_the_command_line_target_directory_outranks_environment_and_config(
    tmp_path: Path,
) -> None:
    """Precedence follows Cargo: command line, environment, then config."""
    workspace = _workspace(tmp_path / "ws")
    _write_config(workspace, '[build]\ntarget-dir = "from-config"\n')

    directories = resolve_build_directories(
        workspace,
        ("cargo", "build", "--target-dir", "from-cli"),
        _environment(tmp_path, **BOTH_ENVS),
    )

    assert directories.target_dir == workspace / "from-cli", (
        "the command-line target directory did not win"
    )


def test_a_config_target_directory_resolves_from_the_config_base(
    tmp_path: Path,
) -> None:
    """A relative config value is relative to the directory holding ``.cargo``."""
    workspace = _workspace(tmp_path / "ws")
    member = _member(workspace, "member")
    _write_config(workspace, '[build]\ntarget-dir = "config-output"\n')

    directories = resolve_build_directories(
        member, ("cargo", "build"), _environment(tmp_path)
    )

    assert directories.target_dir == workspace / "config-output", (
        "the config value resolved against the working directory instead"
    )


def test_the_closest_config_file_overrides_its_ancestors(tmp_path: Path) -> None:
    """Deeper configuration files take precedence, as Cargo documents."""
    workspace = _workspace(tmp_path / "ws")
    member = _member(workspace, "member")
    _write_config(workspace, '[build]\ntarget-dir = "outer"\n')
    _write_config(member, '[build]\ntarget-dir = "inner"\n')

    directories = resolve_build_directories(
        member, ("cargo", "build"), _environment(tmp_path)
    )

    assert directories.target_dir == member / "inner", (
        "an ancestor config overrode the closer config"
    )


def test_the_cargo_home_config_is_the_lowest_precedence_source(
    tmp_path: Path,
) -> None:
    """A project config overrides the shared Cargo home config."""
    workspace = _workspace(tmp_path / "ws")
    cargo_home = tmp_path / "cargo-home"
    cargo_home.mkdir()
    (cargo_home / "config.toml").write_text(
        '[build]\ntarget-dir = "home-output"\n', encoding="utf-8"
    )
    _write_config(workspace, '[build]\ntarget-dir = "project-output"\n')

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), _environment(tmp_path)
    )

    assert directories.target_dir == workspace / "project-output", (
        "the Cargo home config beat the closer project config"
    )


def test_a_separate_build_directory_is_resolved_with_its_template(
    tmp_path: Path,
) -> None:
    """``build.build-dir`` resolves separately and expands {workspace-root}."""
    workspace = _workspace(tmp_path / "ws")
    _write_config(
        workspace,
        '[build]\nbuild-dir = "{workspace-root}/intermediate"\n',
    )

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), _environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "the target directory changed with a build directory"
    )
    assert directories.build_dir == workspace / "intermediate", (
        "the build directory template was not expanded against the workspace"
    )


def test_a_manifest_path_selects_its_workspace(tmp_path: Path) -> None:
    """``--manifest-path`` anchors workspace discovery outside the cwd."""
    workspace = _workspace(tmp_path / "ws")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    directories = resolve_build_directories(
        elsewhere,
        ("cargo", "build", "--manifest-path", str(workspace / "Cargo.toml")),
        _environment(tmp_path),
    )

    assert directories.target_dir == workspace / "target", (
        "the manifest path was not used to find the workspace"
    )


def test_an_invocation_without_a_manifest_or_named_directory_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolution refuses to guess instead of substituting a workspace default."""
    monkeypatch.setattr("rust_cleanup.cargo_dirs._workspace_root", lambda _: None)

    with pytest.raises(LeaseIdentityError, match="no manifest"):
        resolve_build_directories(tmp_path, ("cargo", "build"), _environment(tmp_path))


def test_a_config_override_option_is_refused(tmp_path: Path) -> None:
    """``--config`` can silently redirect output and is not interpreted."""
    _workspace(tmp_path / "ws")

    with pytest.raises(LeaseIdentityError, match="--config"):
        resolve_build_directories(
            tmp_path / "ws",
            ("cargo", "build", "--config", "build.target-dir='elsewhere'"),
            _environment(tmp_path),
        )


def test_environment_assignments_in_the_wrapped_argv_are_honoured(
    tmp_path: Path,
) -> None:
    """A wrapper's ``CARGO_TARGET_DIR=...`` assignment names an output."""
    workspace = _workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        workspace,
        ("env", "CARGO_TARGET_DIR=assigned-target", "cargo", "build"),
        _environment(tmp_path),
    )

    assert directories.target_dir == workspace / "assigned-target", (
        "the environment assignment in the argv was ignored"
    )


def test_every_named_target_directory_is_leased(tmp_path: Path) -> None:
    """Both Cargo spellings are leased when both are visible."""
    workspace = _workspace(tmp_path / "ws")
    environment = _environment(
        tmp_path,
        CARGO_TARGET_DIR="legacy-target",
        CARGO_BUILD_TARGET_DIR="prefixed-target",
    )

    units = build_lease_units(workspace, ("cargo", "build"), environment)

    assert workspace / "legacy-target" in units, "the legacy spelling was not leased"
    assert workspace / "prefixed-target" in units, (
        "the build-prefixed spelling was not leased"
    )


def test_a_named_target_is_normalised_to_its_outermost_target_ancestor(
    tmp_path: Path,
) -> None:
    """A nested target leases the ancestor candidate that contains it."""
    outer = tmp_path / "outer" / "target"
    nested = outer / "fixture" / "target"
    nested.mkdir(parents=True)

    assert reclaim_unit(nested) == outer.resolve(), (
        "a nested target did not map to its enclosing candidate"
    )


def test_a_marked_ancestor_is_a_reclaim_unit(tmp_path: Path) -> None:
    """An ancestor carrying Cargo's metadata is the unit, not just its name."""
    outer = tmp_path / "output"
    outer.mkdir()
    (outer / ".rustc_info.json").write_text("{}", encoding="utf-8")
    inner = outer / "nested"
    inner.mkdir()

    assert reclaim_unit(inner) == outer.resolve(), (
        "a marked ancestor did not become the managed unit"
    )


def test_a_path_without_output_markers_is_its_own_unit(tmp_path: Path) -> None:
    """An ordinary directory maps to itself."""
    plain = tmp_path / "plain"
    plain.mkdir()

    assert reclaim_unit(plain) == plain.resolve(), (
        "an ordinary directory was mapped elsewhere"
    )


def test_a_symlinked_alias_resolves_to_the_same_unit(tmp_path: Path) -> None:
    """Two spellings of one directory produce one lease identity."""
    real = _workspace(tmp_path / "real")
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)

    assert reclaim_unit(alias) == reclaim_unit(real), (
        "an alias produced a different lease identity"
    )


def test_lease_units_deduplicate_and_sort_bytewise(tmp_path: Path) -> None:
    """Acquisition order is deterministic across participants."""
    first = tmp_path / "b" / "target"
    second = tmp_path / "a" / "target"
    first.mkdir(parents=True)
    second.mkdir(parents=True)

    units = lease_units((first, second, first))

    assert units == (second.resolve(), first.resolve()), (
        "units were not deduplicated and sorted bytewise"
    )


def test_the_build_units_include_both_resolved_directories(tmp_path: Path) -> None:
    """A split target and build directory each contribute one unit."""
    workspace = _workspace(tmp_path / "ws")
    _write_config(workspace, '[build]\nbuild-dir = "intermediate"\n')

    units = build_lease_units(workspace, ("cargo", "build"), _environment(tmp_path))

    assert workspace / "target" in units, "the target directory was not leased"
    assert workspace / "intermediate" in units, (
        "the separate build directory was not leased"
    )
