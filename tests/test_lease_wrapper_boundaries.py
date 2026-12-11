"""Launcher-boundary contracts for wrappers that hide a Cargo program.

The resolver refuses these forms, and the launcher must do so before a
workload can write its start marker.
"""

import os
import shutil
import typing as typ

import pytest
from lease_support import launcher_workspace

from rust_cleanup.lease_launcher import EXIT_REFUSED, main

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("relative", [False, True])
def test_a_path_qualified_cargo_behind_a_wrapper_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, relative: bool
) -> None:
    """An unknown wrapper cannot hide a path-shaped Cargo executable."""
    workspace, cargo, marker = launcher_workspace(tmp_path, monkeypatch)
    wrapper = cargo.parent / "strace"
    cargo_argument = os.path.relpath(cargo, workspace) if relative else str(cargo)

    status = main([
        "--",
        str(wrapper),
        cargo_argument,
        "build",
        "--target-dir",
        "/cache/ci/target",
    ])

    assert status == EXIT_REFUSED, "a path-qualified Cargo wrapper was not refused"
    assert not marker.exists(), "the workload started despite the refusal"


def test_a_git_alias_cannot_hide_a_path_cargo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new Git alias is not a path-argument exception."""
    git = shutil.which("git")
    if git is None:
        pytest.skip("git is not installed")
    workspace, cargo, marker = launcher_workspace(tmp_path, monkeypatch)

    status = main([
        "--",
        git,
        "-c",
        'alias.leasecheck=!f() { exec "$@"; }; f',
        "leasecheck",
        os.path.relpath(cargo, workspace),
        "build",
        "--target-dir",
        "/cache/ci/target",
    ])

    assert status == EXIT_REFUSED, "a Git alias hid a path-qualified Cargo"
    assert not marker.exists(), "the workload started despite the refusal"


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(
            [
                "git",
                "-c",
                "diff.external=../bin/cargo run --target-dir /cache/ci/target --",
                "diff",
                "--cached",
                "--ext-diff",
                "--",
                "docs/cargo",
            ],
            id="external-diff",
        ),
        pytest.param(
            [
                "env",
                "BUILD_FILTER=../bin/cargo build --target-dir /cache/ci/target && cat",
                "git",
                "--config-env=filter.example.clean=BUILD_FILTER",
                "add",
                "docs/input",
            ],
            id="configured-filter",
        ),
        pytest.param(
            ["timeout", "600", "git", "add", "docs/input"],
            id="wrapped-git",
        ),
        pytest.param(
            ["bash", "-c", "git add docs/input"],
            id="shell-git",
        ),
        pytest.param(
            [
                "env",
                "GIT_CONFIG_COUNT=1",
                "GIT_CONFIG_KEY_0=filter.example.clean",
                (
                    "GIT_CONFIG_VALUE_0=../bin/cargo build "
                    "--target-dir /cache/ci/target && cat"
                ),
                "git",
                "add",
                "docs/input",
            ],
            id="environment-config",
        ),
        pytest.param(
            [
                "env",
                "GIT_CONFIG_COUNT=1",
                "GIT_CONFIG_KEY_0=filter.example.clean",
                "GIT_CONFIG_VALUE_0=$BUILD_CMD",
                ("BUILD_CMD=../bin/cargo build --target-dir /cache/ci/target && cat"),
                "git",
                "add",
                "docs/input",
            ],
            id="environment-reference",
        ),
    ],
)
def test_a_git_command_runner_cannot_hide_cargo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, arguments: list[str]
) -> None:
    """A configured Git command cannot run Cargo unleased."""
    _workspace, cargo, marker = launcher_workspace(tmp_path, monkeypatch)
    fake_git = cargo.parent / "git"
    fake_git.write_text("#!/bin/sh\nexec ../bin/cargo build\n", encoding="utf-8")
    fake_git.chmod(0o700)

    status = main(["--", *arguments])

    assert status == EXIT_REFUSED, "a configured Git command hid Cargo"
    assert not marker.exists(), "the workload started despite the refusal"
