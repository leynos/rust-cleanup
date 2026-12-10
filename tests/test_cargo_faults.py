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
    import os

_NO_HOME = "no home"


def test_an_env_chdir_space_form_is_supported(tmp_path: Path) -> None:
    """``env --chdir DIR`` is the working directory Cargo observes."""
    first = make_workspace(tmp_path / "first")
    second = make_workspace(tmp_path / "second")

    directories = resolve_build_directories(
        first,
        ("env", "--chdir", str(second), "cargo", "build"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == second / "target", (
        "the space-separated chdir was ignored"
    )


def test_an_env_short_chdir_is_supported(tmp_path: Path) -> None:
    """``env -CDIR`` is the working directory Cargo observes."""
    first = make_workspace(tmp_path / "first")
    second = make_workspace(tmp_path / "second")

    directories = resolve_build_directories(
        first,
        ("env", f"-C{second}", "cargo", "build"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == second / "target", "the short chdir was ignored"


def test_conflicting_env_chdirs_are_refused(tmp_path: Path) -> None:
    """Two different directory changes are not guessed."""
    first = make_workspace(tmp_path / "first")
    second = make_workspace(tmp_path / "second")

    with pytest.raises(LeaseIdentityError, match="more than once"):
        resolve_build_directories(
            first,
            ("env", f"--chdir={first}", f"--chdir={second}", "cargo", "build"),
            cargo_environment(tmp_path),
        )


def test_a_workspace_root_template_without_a_workspace_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The template cannot be expanded without a workspace."""
    monkeypatch.setattr(cargo_workspace, "_workspace_root", lambda _start: None)
    root = make_workspace(tmp_path / "ws")
    environment = cargo_environment(tmp_path, CARGO_TARGET_DIR="{workspace-root}/out")

    with pytest.raises(LeaseIdentityError, match="no workspace"):
        resolve_build_directories(root, ("cargo", "build"), environment)


def test_a_second_template_after_expansion_is_refused(tmp_path: Path) -> None:
    """An unsupported token next to the workspace root is not leased literally."""
    root = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path, CARGO_TARGET_DIR="{workspace-root}/{other}"
    )

    with pytest.raises(LeaseIdentityError, match="unsupported"):
        resolve_build_directories(root, ("cargo", "build"), environment)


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
