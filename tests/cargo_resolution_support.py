"""Cargo workspace and configuration fixtures for resolution tests.

Both the lease-identity and Cargo-resolution suites build real workspaces and
configuration files. Keeping the builders here avoids copy-pasting the same
setup while leaving each suite to assert its own contract.
"""

import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

BOTH_ENVS = {"CARGO_TARGET_DIR": "relative-target"}


def cargo_environment(tmp_path: Path, **extra: str) -> dict[str, str]:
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


def make_workspace(root: Path) -> Path:
    """Create a workspace manifest and return its root.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    root.mkdir(parents=True, exist_ok=True)
    (root / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
    return root


def make_member(workspace: Path, name: str) -> Path:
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


def write_config(directory: Path, body: str) -> None:
    """Write a ``.cargo/config.toml`` below ``directory``."""
    config = directory / ".cargo"
    config.mkdir(parents=True, exist_ok=True)
    (config / "config.toml").write_text(body, encoding="utf-8")
