"""Resolver contracts for Git invocations that can run another command.

Git aliases, external diff commands, and configuration-supplied filters can
turn a path-taking subcommand into a command runner. These cases pin the
fail-closed refusals while leaving ordinary path arguments resolvable.
"""

import typing as typ

import pytest
from cargo_resolution_support import cargo_environment, make_workspace

from rust_cleanup.cargo_dirs import resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(
            (
                "git",
                "-c",
                'alias.leasecheck=!f() { exec "$@"; }; f',
                "leasecheck",
                "bin/cargo",
                "build",
                "--target-dir",
                "/x",
            ),
            id="alias",
        ),
        pytest.param(
            (
                "git",
                "-c",
                "diff.external=bin/cargo run --target-dir /x --",
                "diff",
                "--cached",
                "--ext-diff",
                "--",
                "docs/cargo",
            ),
            id="external-diff",
        ),
        pytest.param(
            (
                "env",
                "BUILD_FILTER=cargo build --target-dir /x && cat",
                "git",
                "--config-env=filter.example.clean=BUILD_FILTER",
                "add",
                "docs/input",
            ),
            id="configured-filter",
        ),
        pytest.param(
            ("timeout", "600", "git", "add", "docs/input"),
            id="wrapped-git",
        ),
        pytest.param(
            ("bash", "-c", "git add docs/input"),
            id="shell-git",
        ),
        pytest.param(
            (
                "env",
                "GIT_CONFIG_COUNT=1",
                "GIT_CONFIG_KEY_0=filter.example.clean",
                "GIT_CONFIG_VALUE_0=cargo build --target-dir /x && cat",
                "git",
                "add",
                "docs/input",
            ),
            id="environment-config",
        ),
        pytest.param(
            (
                "env",
                "GIT_CONFIG_COUNT=1",
                "GIT_CONFIG_KEY_0=filter.example.clean",
                "GIT_CONFIG_VALUE_0=$BUILD_CMD",
                "BUILD_CMD=cargo build --target-dir /x && cat",
                "git",
                "add",
                "docs/input",
            ),
            id="environment-reference",
        ),
    ],
)
def test_a_git_command_runner_is_refused(
    tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    """A Git configuration that can run a command cannot be leased."""
    workspace = make_workspace(tmp_path / "ws")
    environment = cargo_environment(tmp_path)

    with pytest.raises(LeaseIdentityError, match="unsupported wrapper"):
        resolve_build_directories(workspace, arguments, environment)


@pytest.mark.parametrize(
    "override",
    [
        pytest.param(
            {"GIT_CONFIG_VALUE_0": "cargo build --target-dir /x && cat"},
            id="value",
        ),
        pytest.param({"GIT_CONFIG_GLOBAL": "/etc/gitconfig"}, id="file-override"),
        pytest.param(
            {
                "GIT_CONFIG_VALUE_0": "$BUILD_CMD",
                "BUILD_CMD": "cargo build --target-dir /x && cat",
            },
            id="reference",
        ),
    ],
)
def test_an_inherited_git_configuration_is_refused(
    tmp_path: Path, override: dict[str, str]
) -> None:
    """A Git configuration inherited from the environment is refused."""
    workspace = make_workspace(tmp_path / "ws")
    environment = cargo_environment(tmp_path, **override)

    with pytest.raises(LeaseIdentityError, match="unsupported wrapper"):
        resolve_build_directories(workspace, ("git", "add", "docs/input"), environment)
