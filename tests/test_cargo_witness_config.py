"""Compare the resolver's reading of ``--config`` with real Cargo's.

Each case asks ``cargo metadata`` where it would write and expects the resolver
to name the same directories from the same command line. Opt in as for the lock
witnesses.
"""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs resolved toolchain binaries without a shell.
import typing as typ

import cargo_witness_support as support
import pytest
from cargo_resolution_support import make_workspace, write_config

from rust_cleanup.cargo_dirs import resolve_build_directories

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]

KV = ("--config", "build.target-dir='kv'")
FILE = ("--config", "../cfg/deep/c.toml")
# Each case: extra environment and the words placed before ``metadata``.
CASES: dict[str, tuple[dict[str, str], tuple[str, ...]]] = {
    "value": ({}, KV),
    "file": ({}, FILE),
    "value-then-file": ({}, (*KV, *FILE)),
    "file-then-value": ({}, (*FILE, *KV)),
    "path-with-equals": ({}, ("--config", "a=b")),
    "harmless": ({}, ("--config", "build.rustflags=['-Dwarnings']")),
    "build-dir": (
        {"CARGO_BUILD_BUILD_DIR": "weak"},
        ("--config", "build.build-dir='{workspace-root}/i'"),
    ),
    "target-variable": ({"CARGO_TARGET_DIR": "strong"}, KV),
    "build-variable": ({"CARGO_BUILD_TARGET_DIR": "weak"}, KV),
    "env-table": ({}, ("--config", "env.UNRELATED='1'")),
}


@support.ROWS
@pytest.mark.parametrize("case", CASES)
def test_the_resolver_names_cargos_directories(
    row: dict[str, typ.Any], case: str, tmp_path: Path
) -> None:
    """The directories resolved are the ones Cargo reports."""
    toolchain = support.require(row["cargo"])
    root = tmp_path.resolve()
    workspace = make_workspace(root / "ws")
    write_config(workspace, "build.target-dir = 'from-file'\n")
    (root / "cfg/deep").mkdir(parents=True)
    (root / "cfg/deep/c.toml").write_text("build.target-dir = 'named'\n", "utf-8")
    (workspace / "a=b").write_text("build.target-dir = 'eq'\n", "utf-8")
    variables, words = CASES[case]
    environment = {
        "PATH": f"{toolchain.cargo.parent}{os.pathsep}{os.defpath}",
        "HOME": str(root / "home"),
        "CARGO_HOME": str(root / "cargo-home"),
        "RUSTC": str(toolchain.rustc),
        **variables,
    }
    query = ("metadata", "--no-deps", "--format-version", "1")

    for arguments in ((*words, *query), (*query, *words)):
        reported = json.loads(
            subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - resolved cargo, no shell.
                [str(toolchain.cargo), *arguments],
                cwd=workspace,
                env=environment,
                capture_output=True,
                check=True,
                text=True,
                timeout=support.DEADLINE_SECONDS,
            ).stdout
        )
        resolved = resolve_build_directories(
            workspace, ("cargo", *arguments), environment
        )

        assert str(resolved.target_dir) == os.path.realpath(
            reported["target_directory"]
        ), arguments
        build = reported.get("build_directory", reported["target_directory"])
        assert str(resolved.build_dir) == os.path.realpath(build), arguments
