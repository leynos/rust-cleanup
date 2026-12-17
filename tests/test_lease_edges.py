"""Edge contracts for configuration, workspace, marker, and launcher refusal.

These cases cover the branches that the main lease workflows do not reach:
Cargo home discovery, malformed configuration and manifests, workspace
pointer and exclusion outcomes, marker and lock-file rejection, receipt
projection for unresolved targets, and launcher exit statuses.
"""

import hashlib
import os
import stat
import typing as typ

import pytest
from cargo_resolution_support import cargo_environment, make_workspace, write_config
from receipts_support import decode_receipts

from rust_cleanup import cargo_workspace
from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError, lease_units
from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_marker import (
    MARKER_CONTENT,
    MARKER_NAME,
    create_marker,
    read_marker,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.lease_workload import EXIT_NOT_EXECUTABLE
from rust_cleanup.receipts import (
    DECISION_TARGET_UNRESOLVED,
    LocalReceipts,
)
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.sweep_discovery import UnresolvedTarget
from rust_cleanup.sweep_telemetry import record_unresolved_receipts

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_home_cargo_config_is_read_when_cargo_home_is_unset(
    tmp_path: Path,
) -> None:
    """Without CARGO_HOME, Cargo reads ``$HOME/.cargo/config.toml``."""
    root = make_workspace(tmp_path / "ws")
    home = tmp_path / "home"
    config_dir = home / ".cargo"
    config_dir.mkdir(parents=True)
    (config_dir / "config.toml").write_text(
        '[build]\ntarget-dir = "home-output"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        root, ("cargo", "build"), {"HOME": str(home)}
    )

    assert directories.target_dir == home / "home-output", (
        "the home Cargo config was ignored"
    )


def test_a_malformed_config_is_refused(tmp_path: Path) -> None:
    """A TOML parse failure is an error, not a missing setting."""
    root = make_workspace(tmp_path / "ws")
    write_config(root, "not valid toml")

    with pytest.raises(LeaseIdentityError, match="cannot read"):
        resolve_build_directories(root, ("cargo", "build"), cargo_environment(tmp_path))


def test_a_non_table_build_section_is_refused(tmp_path: Path) -> None:
    """A scalar ``build`` key cannot name output directories."""
    root = make_workspace(tmp_path / "ws")
    write_config(root, "build = 1\n")

    with pytest.raises(LeaseIdentityError, match="non-table build"):
        resolve_build_directories(root, ("cargo", "build"), cargo_environment(tmp_path))


def test_a_non_string_target_directory_is_refused(tmp_path: Path) -> None:
    """A numeric target directory is not silently stringified."""
    root = make_workspace(tmp_path / "ws")
    write_config(root, "[build]\ntarget-dir = 1\n")

    with pytest.raises(LeaseIdentityError, match="non-string"):
        resolve_build_directories(root, ("cargo", "build"), cargo_environment(tmp_path))


def test_a_config_without_a_build_table_uses_the_workspace_default(
    tmp_path: Path,
) -> None:
    """An unrelated config table does not redirect the default target."""
    root = make_workspace(tmp_path / "ws")
    write_config(root, "[other]\nvalue = 1\n")

    directories = resolve_build_directories(
        root, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == root / "target", (
        "a config without a build table changed the default target"
    )


def test_a_standalone_package_uses_its_own_target(tmp_path: Path) -> None:
    """A manifest without ``[workspace]`` is its own workspace root."""
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").write_text(
        '[package]\nname = "solo"\nversion = "0.1.0"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        package, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == package / "target", (
        "a standalone package was assigned another workspace root"
    )


def test_a_package_workspace_pointer_is_followed(tmp_path: Path) -> None:
    """``package.workspace`` can name a workspace outside the package."""
    workspace = make_workspace(tmp_path / "other-ws")
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").write_text(
        '[package]\nname = "member"\nversion = "0.1.0"\nworkspace = "../other-ws"\n',
        encoding="utf-8",
    )

    directories = resolve_build_directories(
        package, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "the package.workspace pointer was not followed"
    )


@pytest.mark.parametrize("pointer", ["missing", "not-a-workspace"])
def test_an_unusable_package_workspace_pointer_is_refused(
    tmp_path: Path, pointer: str
) -> None:
    """A pointer to a missing or non-workspace directory names no root."""
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").write_text(
        f'[package]\nname = "solo"\nversion = "0.1.0"\nworkspace = "{pointer}"\n',
        encoding="utf-8",
    )
    if pointer == "not-a-workspace":
        target = package / pointer
        target.mkdir()
        (target / "Cargo.toml").write_text(
            '[package]\nname = "other"\nversion = "0.1.0"\n', encoding="utf-8"
        )

    with pytest.raises(LeaseIdentityError, match=r"package\.workspace"):
        resolve_build_directories(
            package, ("cargo", "build"), cargo_environment(tmp_path)
        )


def test_a_manifest_without_a_package_section_is_a_package_root(
    tmp_path: Path,
) -> None:
    """A manifest with neither workspace nor package is still a package root."""
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").write_text('[lib]\npath = "lib.rs"\n', encoding="utf-8")

    directories = resolve_build_directories(
        package, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == package / "target", (
        "a manifest without a package section lost its directory"
    )


def test_a_malformed_manifest_is_refused(tmp_path: Path) -> None:
    """A manifest that cannot be parsed is an unknown identity."""
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").write_text("not toml", encoding="utf-8")

    with pytest.raises(LeaseIdentityError, match="cannot read Cargo manifest"):
        resolve_build_directories(
            package, ("cargo", "build"), cargo_environment(tmp_path)
        )


def test_a_non_table_workspace_section_is_not_excluding(
    tmp_path: Path,
) -> None:
    """A scalar ``workspace`` key does not make the package standalone."""
    workspace = make_workspace(tmp_path / "ws")
    (workspace / "Cargo.toml").write_text("workspace = 1\n", encoding="utf-8")
    member = workspace / "member"
    member.mkdir()
    (member / "Cargo.toml").write_text(
        '[package]\nname = "member"\nversion = "0.1.0"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "a scalar workspace key changed the selected root"
    )


def test_workspace_discovery_without_manifests_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An empty tree has no workspace root and no manifest."""
    monkeypatch.setattr(
        cargo_workspace, "is_regular_file_following", lambda _path: False
    )

    assert cargo_workspace.workspace_for(tmp_path, ()) is None, (
        "an empty tree produced a workspace root"
    )


def test_a_marker_directory_is_not_read_or_created(tmp_path: Path) -> None:
    """A directory at the marker path cannot supply the version."""
    marker = tmp_path / MARKER_NAME
    marker.mkdir()

    assert read_marker(marker) is None, "a marker directory was read"
    assert not create_marker(marker), "a marker directory was accepted"


def test_a_fifo_marker_is_rejected_without_blocking(tmp_path: Path) -> None:
    """A special file at the marker path cannot stall a sweep."""
    marker = tmp_path / MARKER_NAME
    os.mkfifo(marker)

    assert read_marker(marker) is None, "a FIFO marker was read"


def test_a_registry_path_that_is_a_file_is_unusable(tmp_path: Path) -> None:
    """A registry directory replaced by a file is unknown."""
    registry_directory = tmp_path / "leases"
    registry_directory.write_text("not a directory", encoding="utf-8")
    registry = LeaseRegistry(registry_directory)
    unit = tmp_path / "target"
    unit.mkdir()

    assert registry.inspect(unit) is LeaseStatus.UNKNOWN, (
        "a file used as a registry was accepted"
    )


def test_a_non_regular_lock_file_is_unknown(tmp_path: Path) -> None:
    """A directory where the lock file belongs cannot be locked."""
    registry = LeaseRegistry(tmp_path / "leases")
    registry.directory.mkdir(mode=0o700)
    registry.directory.chmod(0o700)
    (registry.directory / MARKER_NAME).write_text(MARKER_CONTENT, encoding="utf-8")
    unit = tmp_path / "target"
    unit.mkdir()
    digest = hashlib.sha256(os.fsencode(str(unit.resolve()))).hexdigest()
    (registry.directory / f"{digest}.lock").mkdir()

    assert registry.inspect(unit) is LeaseStatus.UNKNOWN, (
        "a non-regular lock entry was accepted"
    )


def _isolate_launcher_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cwd: Path
) -> None:
    """Keep the real launcher away from host Cargo configuration."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CARGO_HOME", str(tmp_path / "cargo-home"))
    for variable in (
        "CARGO_TARGET_DIR",
        "CARGO_BUILD_TARGET_DIR",
        "CARGO_BUILD_BUILD_DIR",
        "CARGO_ALIAS_BUILD",
    ):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.chdir(cwd)


def test_an_incompatible_registry_refusal_is_described(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A launcher refusal names an unavailable registry, not a busy tree."""
    state_home = tmp_path / "state"
    leases = state_home / "rust-cleanup" / "leases"
    leases.mkdir(parents=True)
    (leases / MARKER_NAME).write_text("another version\n", encoding="utf-8")
    monkeypatch.setenv("XDG_STATE_HOME", str(state_home))
    workspace = make_workspace(tmp_path / "ws")
    _isolate_launcher_environment(tmp_path, monkeypatch, workspace)

    status = main([
        "--",
        "cargo",
        "build",
        "--manifest-path",
        str(workspace / "Cargo.toml"),
    ])

    assert status == EXIT_REFUSED, "the launcher did not refuse"
    error = capsys.readouterr().err
    assert "unavailable or unsupported" in error, (
        "the refusal did not name the unavailable registry"
    )
    assert "another holder owns" not in error, (
        "an incompatible registry was described as a busy tree"
    )


def test_a_non_executable_workload_reports_its_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A workload that cannot be executed reports the shell status."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    workspace = make_workspace(tmp_path / "ws")
    _isolate_launcher_environment(tmp_path, monkeypatch, workspace)
    script = tmp_path / "script"
    script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    script.chmod(stat.S_IRUSR)
    try:
        status = main(["--", str(script)])
    finally:
        script.chmod(stat.S_IRUSR | stat.S_IWUSR)

    assert status == EXIT_NOT_EXECUTABLE, "a non-executable workload was started"


def test_unresolved_targets_receive_a_receipt(tmp_path: Path) -> None:
    """A target preserved before planning is still diagnosed locally."""
    warnings: list[str] = []
    receipts = LocalReceipts(tmp_path / "receipts", warn=warnings.append)
    target = UnresolvedTarget(tmp_path / "crate" / "target", "inspection-failed")

    record_unresolved_receipts(receipts, [target], sweep_id="run_abc123")

    records = decode_receipts(tmp_path / "receipts")
    assert len(records) == 1, f"the projection wrote {len(records)} records"
    record = records[0]
    assert record["decision"] == DECISION_TARGET_UNRESOLVED, (
        "the unresolved decision was not recorded"
    )
    assert record["mode"] == "unknown", "the unresolved mode was not recorded"
    assert record["path"] == str(target.path), "the unresolved path was lost"
    assert record["sweep"] == "run_abc123", "the sweep token was lost"
    assert record["version"] == 1, "the receipt version changed"
    assert not warnings, "a valid unresolved receipt warned"


def test_lease_units_refuse_an_unresolvable_path(tmp_path: Path) -> None:
    """A path that cannot be canonicalized is an unknown identity."""
    loop = tmp_path / "loop"
    loop.symlink_to(loop)

    with pytest.raises(LeaseIdentityError):
        lease_units((loop,))


def test_build_lease_units_cover_the_workspace_default(tmp_path: Path) -> None:
    """The launcher leases the target and every ancestor."""
    workspace = make_workspace(tmp_path / "ws")

    units = build_lease_units(
        workspace, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert workspace / "target" in units, "the target was not leased"
    assert workspace in units, "an ancestor was not leased"
