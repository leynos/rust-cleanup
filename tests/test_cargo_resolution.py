"""Contracts for resolving Cargo output directories and lease units.

The resolver reads Cargo configuration, environment, command line, and
workspace manifests without invoking Cargo; these tests assert its contracts.
"""

import typing as typ

import pytest
from cargo_resolution_support import (
    BOTH_ENVS,
    cargo_environment,
    make_member,
    make_workspace,
    write_config,
)

from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_workspace_defaults_to_a_target_directory_at_its_root(
    tmp_path: Path,
) -> None:
    """The workspace root, not the working directory, owns the default target."""
    workspace = make_workspace(tmp_path / "ws")
    member = make_member(workspace, "member")

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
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
    workspace = make_workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        workspace, ("cargo", "check"), cargo_environment(tmp_path, **BOTH_ENVS)
    )

    assert directories.target_dir == workspace / "relative-target", (
        "the environment target directory resolved against the wrong base"
    )


def test_the_command_line_target_directory_outranks_environment_and_config(
    tmp_path: Path,
) -> None:
    """Precedence follows Cargo: command line, environment, then config."""
    workspace = make_workspace(tmp_path / "ws")
    write_config(workspace, '[build]\ntarget-dir = "from-config"\n')

    directories = resolve_build_directories(
        workspace,
        ("cargo", "build", "--target-dir", "from-cli"),
        cargo_environment(tmp_path, **BOTH_ENVS),
    )

    assert directories.target_dir == workspace / "from-cli", (
        "the command-line target directory did not win"
    )


def test_a_config_target_directory_resolves_from_the_config_base(
    tmp_path: Path,
) -> None:
    """A relative config value is relative to the directory holding ``.cargo``."""
    workspace = make_workspace(tmp_path / "ws")
    member = make_member(workspace, "member")
    write_config(workspace, '[build]\ntarget-dir = "config-output"\n')

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "config-output", (
        "the config value resolved against the working directory instead"
    )


def test_the_closest_config_file_overrides_its_ancestors(tmp_path: Path) -> None:
    """Deeper configuration files take precedence, as Cargo documents."""
    workspace = make_workspace(tmp_path / "ws")
    member = make_member(workspace, "member")
    write_config(workspace, '[build]\ntarget-dir = "outer"\n')
    write_config(member, '[build]\ntarget-dir = "inner"\n')

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == member / "inner", (
        "an ancestor config overrode the closer config"
    )


def test_the_cargo_home_config_is_the_lowest_precedence_source(
    tmp_path: Path,
) -> None:
    """A project config overrides the shared Cargo home config."""
    workspace = make_workspace(tmp_path / "ws")
    cargo_home = tmp_path / "cargo-home"
    cargo_home.mkdir()
    (cargo_home / "config.toml").write_text(
        '[build]\ntarget-dir = "home-output"\n', encoding="utf-8"
    )
    write_config(workspace, '[build]\ntarget-dir = "project-output"\n')

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "project-output", (
        "the Cargo home config beat the closer project config"
    )


def test_a_separate_build_directory_is_resolved_with_its_template(
    tmp_path: Path,
) -> None:
    """``build.build-dir`` resolves separately and expands {workspace-root}."""
    workspace = make_workspace(tmp_path / "ws")
    write_config(
        workspace,
        '[build]\nbuild-dir = "{workspace-root}/intermediate"\n',
    )

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "the target directory changed with a build directory"
    )
    assert directories.build_dir == workspace / "intermediate", (
        "the build directory template was not expanded against the workspace"
    )


def test_a_manifest_path_selects_its_workspace(tmp_path: Path) -> None:
    """``--manifest-path`` anchors workspace discovery outside the cwd."""
    workspace = make_workspace(tmp_path / "ws")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    directories = resolve_build_directories(
        elsewhere,
        ("cargo", "build", "--manifest-path", str(workspace / "Cargo.toml")),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == workspace / "target", (
        "the manifest path was not used to find the workspace"
    )


def test_an_invocation_without_a_manifest_or_named_directory_is_refused(
    tmp_path: Path,
) -> None:
    """Resolution refuses to guess instead of substituting a workspace default."""
    root = tmp_path / "empty"
    root.mkdir()

    with pytest.raises(LeaseIdentityError, match="no manifest"):
        resolve_build_directories(root, ("cargo", "build"), cargo_environment(tmp_path))


def test_a_config_override_option_is_refused(tmp_path: Path) -> None:
    """``--config`` can silently redirect output and is not interpreted."""
    make_workspace(tmp_path / "ws")

    with pytest.raises(LeaseIdentityError, match="--config"):
        resolve_build_directories(
            tmp_path / "ws",
            ("cargo", "build", "--config", "build.target-dir='elsewhere'"),
            cargo_environment(tmp_path),
        )


def test_environment_assignments_in_the_wrapped_argv_are_honoured(
    tmp_path: Path,
) -> None:
    """A wrapper's ``CARGO_TARGET_DIR=...`` assignment names an output."""
    workspace = make_workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        workspace,
        ("env", "CARGO_TARGET_DIR=assigned-target", "cargo", "build"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == workspace / "assigned-target", (
        "the environment assignment in the argv was ignored"
    )


def test_every_named_target_directory_is_leased(tmp_path: Path) -> None:
    """Both Cargo spellings are leased when both are visible."""
    workspace = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path,
        CARGO_TARGET_DIR="legacy-target",
        CARGO_BUILD_TARGET_DIR="prefixed-target",
    )

    units = build_lease_units(workspace, ("cargo", "build"), environment)

    assert workspace / "legacy-target" in units, "the legacy spelling was not leased"
    assert workspace / "prefixed-target" in units, (
        "the build-prefixed spelling was not leased"
    )


def _assert_config_refused(tmp_path: Path, body: str, match: str) -> None:
    """Assert that a workspace config is refused with ``match``.

    Raises
    ------
    LeaseIdentityError
        If the resolver accepts the configuration.
    """  # ruff: ignore[docstring-extraneous-exception] - pytest.raises handles it.
    root = make_workspace(tmp_path / "ws")
    write_config(root, body)
    with pytest.raises(LeaseIdentityError, match=match):
        resolve_build_directories(root, ("cargo", "build"), cargo_environment(tmp_path))


def test_an_unsupported_template_is_refused(tmp_path: Path) -> None:
    """A template other than the workspace root must not become a literal path."""
    _assert_config_refused(
        tmp_path,
        '[build]\nbuild-dir = "{cargo-cache-home}/b"\n',
        "unsupported Cargo path template",
    )


def test_a_config_include_is_refused(tmp_path: Path) -> None:
    """An included config could redirect output, so it is not guessed."""
    _assert_config_refused(tmp_path, 'include = "shared.toml"\n', "include")


def test_the_extensionless_config_wins_when_both_exist(tmp_path: Path) -> None:
    """Cargo prefers ``.cargo/config`` over ``.cargo/config.toml``."""
    workspace = make_workspace(tmp_path / "ws")
    config_dir = workspace / ".cargo"
    config_dir.mkdir()
    (config_dir / "config").write_text(
        '[build]\ntarget-dir = "legacy"\n', encoding="utf-8"
    )
    (config_dir / "config.toml").write_text(
        '[build]\ntarget-dir = "new"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "legacy", (
        "the extensionless Cargo config did not win"
    )


def test_a_wrapper_cargo_home_selects_its_config(tmp_path: Path) -> None:
    """``env CARGO_HOME=...`` changes the config source Cargo reads."""
    workspace = make_workspace(tmp_path / "ws")
    alternate = tmp_path / "alternate-cargo"
    alternate.mkdir()
    (alternate / "config.toml").write_text(
        '[build]\ntarget-dir = "alternate"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        workspace,
        ("env", f"CARGO_HOME={alternate}", "cargo", "build"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == alternate.parent / "alternate", (
        "the wrapper CARGO_HOME config was ignored"
    )


class ExclusionCase(typ.NamedTuple):
    """One workspace-exclusion arrangement and the target owner it selects.

    Attributes
    ----------
    members : str
        TOML array literal for the workspace's ``members`` key.
    exclude : str
        TOML array literal for the workspace's ``exclude`` key.
    package : str
        Workspace-relative path of the package under test.
    is_standalone : bool
        Whether the package keeps its own target instead of the workspace's.
    """

    members: str
    exclude: str
    package: str
    is_standalone: bool


@pytest.mark.parametrize(
    "case",
    [
        pytest.param(
            ExclusionCase(
                "[]",
                '["tools/standalone"]',
                "tools/standalone",
                is_standalone=True,
            ),
            id="excluded",
        ),
        pytest.param(
            ExclusionCase(
                '["tools/demo"]',
                '["demo"]',
                "tools/demo",
                is_standalone=False,
            ),
            id="relative-not-matched",
        ),
        pytest.param(
            ExclusionCase(
                '["tools/demo"]',
                '["tools"]',
                "tools/demo",
                is_standalone=False,
            ),
            id="explicit-member-wins",
        ),
        pytest.param(
            ExclusionCase(
                "[]",
                '["tools"]',
                "tools/demo",
                is_standalone=True,
            ),
            id="prefix-excluded",
        ),
        pytest.param(
            ExclusionCase(
                '["demo"]',
                '["tools"]',
                "tools/demo",
                is_standalone=True,
            ),
            id="unanchored-member-does-not-win",
        ),
    ],
)
def test_workspace_exclusions_match_workspace_relative_paths(
    tmp_path: Path, case: ExclusionCase
) -> None:
    """An exclusion matches the relative path Cargo uses, not a basename."""
    workspace = make_workspace(tmp_path / "ws")
    (workspace / "Cargo.toml").write_text(
        f"[workspace]\nmembers = {case.members}\nexclude = {case.exclude}\n",
        encoding="utf-8",
    )
    member = workspace / case.package
    member.mkdir(parents=True)
    (member / "Cargo.toml").write_text(
        '[package]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
    )

    expected = member / "target" if case.is_standalone else workspace / "target"
    assert directories.target_dir == expected, (
        "the workspace exclusion did not follow Cargo's relative-path rule"
    )


def test_the_build_units_include_both_resolved_directories(tmp_path: Path) -> None:
    """A split target and build directory each contribute one unit."""
    root = make_workspace(tmp_path / "ws")
    write_config(root, '[build]\nbuild-dir = "intermediate"\n')

    units = build_lease_units(root, ("cargo", "build"), cargo_environment(tmp_path))

    assert root / "target" in units, "the target directory was not leased"
    assert root / "intermediate" in units, "the separate build directory was not leased"
