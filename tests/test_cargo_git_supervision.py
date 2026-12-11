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
