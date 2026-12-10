"""Fault-injection contracts for Cargo wrapper and workspace resolution.

These cases cover env directory changes, unsupported templates, unusable
homes, inline option values, and pointers to sibling workspaces.
"""

import errno
import typing as typ
from pathlib import Path

import pytest
from cargo_resolution_support import cargo_environment, make_workspace

from rust_cleanup import cargo_workspace
from rust_cleanup.cargo_dirs import resolve_build_directories
from rust_cleanup.errors import CleanupError
from rust_cleanup.lease_identity import LeaseIdentityError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import os

_NO_HOME = "no home"


@pytest.mark.parametrize(
    "chdir",
    [
        pytest.param(lambda path: ("--chdir", str(path)), id="space-separated"),
        pytest.param(lambda path: (f"--chdir={path}",), id="long-option"),
        pytest.param(lambda path: (f"-C{path}",), id="short-option"),
    ],
)
def test_an_env_chdir_form_is_supported(
    tmp_path: Path, chdir: cabc.Callable[[Path], tuple[str, ...]]
) -> None:
    """Both ``env --chdir DIR`` and ``env -CDIR`` name Cargo's directory."""
    first = make_workspace(tmp_path / "first")
    second = make_workspace(tmp_path / "second")

    directories = resolve_build_directories(
        first,
        ("env", *chdir(second), "cargo", "build"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == second / "target", (
        "the env directory change was ignored"
    )


def test_a_workspace_root_template_without_a_workspace_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The template cannot be expanded without a workspace."""
    monkeypatch.setattr(cargo_workspace, "_workspace_root", lambda _start: None)
    root = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path,
        CARGO_TARGET_DIR=str(tmp_path / "literal-target"),
        CARGO_BUILD_BUILD_DIR="{workspace-root}/out",
    )

    with pytest.raises(LeaseIdentityError, match="no workspace"):
        resolve_build_directories(root, ("cargo", "build"), environment)


def test_a_second_template_after_expansion_is_refused(tmp_path: Path) -> None:
    """An unsupported token next to the workspace root is not leased literally."""
    root = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path, CARGO_BUILD_BUILD_DIR="{workspace-root}/{other}"
    )

    with pytest.raises(LeaseIdentityError, match="unsupported"):
        resolve_build_directories(root, ("cargo", "build"), environment)


def test_a_target_directory_template_is_a_literal_path(tmp_path: Path) -> None:
    """Cargo expands templates only in build-directory settings."""
    root = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path, CARGO_TARGET_DIR="{workspace-root}/literal-out"
    )

    directories = resolve_build_directories(root, ("cargo", "build"), environment)

    assert directories.target_dir == root / "{workspace-root}" / "literal-out", (
        "a target directory template was expanded instead of leased literally"
    )


def test_a_workspace_path_with_braces_is_not_a_template(tmp_path: Path) -> None:
    """A checkout directory named with braces keeps Cargo's default target."""
    root = make_workspace(tmp_path / "repo{local}")
    environment = cargo_environment(
        tmp_path, CARGO_BUILD_BUILD_DIR="{workspace-root}/intermediate"
    )

    directories = resolve_build_directories(root, ("cargo", "build"), environment)

    assert directories.target_dir == root / "target", (
        "the workspace path was mistaken for a template"
    )
    assert directories.build_dir == root / "intermediate", (
        "the build-directory template was not expanded"
    )


def test_a_home_lookup_failure_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No usable home and no CARGO_HOME is an unresolved identity."""
    root = make_workspace(tmp_path / "ws")

    def refuse(_environment: object) -> Path:
        """Fail the way an unusable account home does.

        Raises
        ------
        CleanupError
            Always.
        """
        raise CleanupError(_NO_HOME)

    monkeypatch.setattr("rust_cleanup.cargo_config.user_home", refuse)

    with pytest.raises(LeaseIdentityError, match="cannot locate Cargo home"):
        resolve_build_directories(
            root, ("cargo", "build"), {"HOME": str(tmp_path / "missing")}
        )


def test_a_pointer_to_an_excluding_sibling_workspace_is_accepted(
    tmp_path: Path,
) -> None:
    """An exclusion pattern outside the package tree does not match it."""
    workspace = make_workspace(tmp_path / "other-ws")
    (workspace / "Cargo.toml").write_text(
        '[workspace]\nmembers = []\nexclude = ["package"]\n', encoding="utf-8"
    )
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").write_text(
        '[package]\nname = "solo"\nversion = "0.1.0"\nworkspace = "../other-ws"\n',
        encoding="utf-8",
    )

    directories = resolve_build_directories(
        package, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "a sibling workspace pointer was not used"
    )


def test_an_inline_option_value_is_leased(tmp_path: Path) -> None:
    """``--target-dir=value`` is the same option as the space-separated form."""
    root = make_workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        root,
        ("cargo", "build", "--target-dir=inline-out"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == root / "inline-out", (
        "the inline option was ignored"
    )


def test_a_marker_inspection_failure_is_an_unknown_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stat failure on an ancestor marker is not treated as absence."""
    from rust_cleanup.lease_identity import reclaim_unit

    candidate = tmp_path / "crate" / "target"
    candidate.mkdir(parents=True)
    real_stat = Path.stat

    def failing_stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        """Fail only for Cargo's metadata marker.

        Returns
        -------
        os.stat_result
            The real stat result for every other entry.

        Raises
        ------
        OSError
            For `.rustc_info.json`.
        """
        if self.name == ".rustc_info.json":
            raise OSError(errno.EIO, "stat failed")
        return real_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", failing_stat)

    with pytest.raises(LeaseIdentityError):
        reclaim_unit(candidate)
