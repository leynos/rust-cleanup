"""Contracts for wrapper interpretation, workspace pointers, and config links.

A managed launcher may wrap Cargo in GNU ``env``, change directory with
``env -C`` or Cargo's own ``-C``, unset an inherited output override, and read
symlinked manifests or configuration. These cases assert that the lease set
follows what Cargo actually observes rather than the wrapper's spelling.
"""

import typing as typ

import pytest
from cargo_resolution_support import (
    cargo_environment,
    make_member,
    make_workspace,
    write_config,
)

from rust_cleanup.cargo_dirs import resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError, canonical_path

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("mode", ["unset", "ignore", "bare-dash"])
def test_env_changes_drop_inherited_output_overrides(tmp_path: Path, mode: str) -> None:
    """``env -u``, ``env -i``, and ``env -`` remove the inherited override."""
    workspace = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path, CARGO_TARGET_DIR=str(tmp_path / "alternate")
    )
    cargo_home = f"CARGO_HOME={tmp_path / 'cargo-home'}"
    match mode:
        case "unset":
            wrapper = ("env", "-u", "CARGO_TARGET_DIR")
        case "ignore":
            wrapper = ("env", "-i", cargo_home)
        case _:
            wrapper = ("env", "-", cargo_home)

    directories = resolve_build_directories(
        workspace, (*wrapper, "cargo", "build"), environment
    )

    assert directories.target_dir == workspace / "target", (
        "an env change still allowed an inherited output override"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(("git", "add", "docs/cargo"), id="path-argument"),
        pytest.param(
            ("setsid", "bash", "-lc", "printf '%s\\n' hello"),
            id="nested-shell",
        ),
        pytest.param(
            ("bash", "--norc", "./run-cargo-tests.sh"),
            id="long-option",
        ),
        pytest.param(("git", "add", "bin/cargo"), id="relative-path-argument"),
    ],
)
def test_a_non_cargo_command_is_not_treated_as_a_wrapper(
    tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    """A path argument or shell command that names no Cargo stays resolvable."""
    workspace = make_workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        workspace, arguments, cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "a non-Cargo command was mistaken for a Cargo wrapper"
    )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(("sh", "-c", "cargo build --target-dir /x"), id="short-c"),
        pytest.param(("bash", "-lc", "cargo build --target-dir /x"), id="combined-c"),
        pytest.param(("setsid", "cargo", "build"), id="setsid"),
        pytest.param(("nohup", "cargo", "build"), id="nohup"),
        pytest.param(
            ("setsid", "bash", "-lc", "cargo build --target-dir /x"),
            id="setsid-shell",
        ),
        pytest.param(
            ("timeout", "600", "sh", "-c", "cargo build --target-dir /x"),
            id="timeout-shell",
        ),
        pytest.param(("ksh", "-c", "cargo build --target-dir /x"), id="ksh-c"),
        pytest.param(
            ("pwsh", "-Command", "cargo build --target-dir /x"),
            id="pwsh-command",
        ),
        pytest.param(
            ("bash", "-o", "pipefail", "-c", "cargo build --target-dir /x"),
            id="pipefail-c",
        ),
        pytest.param(
            ("mold", "-run", "cargo", "build", "--target-dir", "/x"),
            id="linker-run",
        ),
        pytest.param(
            ("strace", "cargo", "build", "--target-dir", "/x"),
            id="unlisted-wrapper",
        ),
        pytest.param(
            ("strace", "/opt/cargo/bin/cargo", "build", "--target-dir", "/x"),
            id="path-qualified",
        ),
        pytest.param(
            ("strace", "bin/cargo", "build", "--target-dir", "/x"),
            id="relative-path-qualified",
        ),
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
            id="git-alias",
        ),
    ],
)
def test_shell_wrapped_cargo_is_refused(
    tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    """A shell or process wrapper that runs Cargo cannot have it leased."""
    workspace = make_workspace(tmp_path / "ws")

    with pytest.raises(LeaseIdentityError, match="unsupported wrapper"):
        resolve_build_directories(workspace, arguments, cargo_environment(tmp_path))


def test_cargo_behind_another_wrapper_is_refused(tmp_path: Path) -> None:
    """A wrapper that hides Cargo's arguments cannot be leased safely."""
    workspace = make_workspace(tmp_path / "ws")

    with pytest.raises(LeaseIdentityError, match="unsupported wrapper"):
        resolve_build_directories(
            workspace,
            ("timeout", "600", "cargo", "build", "--target-dir", "/x"),
            cargo_environment(tmp_path),
        )


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(("cargo", "ci"), id="plain"),
        pytest.param(("cargo", "+nightly", "ci"), id="toolchain-selector"),
    ],
)
def test_a_configured_cargo_alias_is_refused(
    tmp_path: Path, arguments: tuple[str, ...]
) -> None:
    """An alias can name an output tree the launcher never resolves."""
    workspace = make_workspace(tmp_path / "ws")
    write_config(
        workspace,
        '[alias]\nci = "build --target-dir /cache/ci/target"\n',
    )

    with pytest.raises(LeaseIdentityError, match="alias"):
        resolve_build_directories(workspace, arguments, cargo_environment(tmp_path))


@pytest.mark.parametrize(
    ("variable", "subcommand"),
    [
        pytest.param("CARGO_ALIAS_CI", "ci", id="simple"),
        pytest.param("CARGO_ALIAS_MY_CI", "my_ci", id="underscore"),
        pytest.param("CARGO_ALIAS_MY_CI", "my-ci", id="dash-normalized"),
    ],
)
def test_an_environment_cargo_alias_is_refused(
    tmp_path: Path, variable: str, subcommand: str
) -> None:
    """``CARGO_ALIAS_<KEY>`` is matched through Cargo's key normalization."""
    workspace = make_workspace(tmp_path / "ws")
    environment = cargo_environment(
        tmp_path, **{variable: "build --target-dir /cache/ci/target"}
    )

    with pytest.raises(LeaseIdentityError, match="alias"):
        resolve_build_directories(workspace, ("cargo", subcommand), environment)


def test_an_unused_alias_does_not_block_resolution(tmp_path: Path) -> None:
    """A visible alias is refused only when the invocation names it."""
    workspace = make_workspace(tmp_path / "ws")
    write_config(workspace, '[alias]\nci = "build"\n')

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "target", (
        "an unused alias changed the resolved target"
    )


def test_assignments_after_the_env_separator_reach_cargo(tmp_path: Path) -> None:
    """``env -- NAME=value cargo`` still sets the variable Cargo observes."""
    workspace = make_workspace(tmp_path / "ws")
    environment = cargo_environment(tmp_path)
    arguments = (
        "env",
        "--",
        "CARGO_TARGET_DIR=assigned",
        "cargo",
        "build",
    )

    directories = resolve_build_directories(workspace, arguments, environment)

    assert directories.target_dir == workspace / "assigned", (
        "an assignment after env's separator was dropped"
    )


@pytest.mark.parametrize(
    ("arguments", "match"),
    [
        pytest.param(
            ("env", "--", "cargo", "build", "--config", "build.target-dir='x'"),
            "--config",
            id="config-after-env-terminator",
        ),
        pytest.param(
            ("env", "--split-string", "cargo build", "cargo", "build"),
            "unsupported env option",
            id="unsupported-option",
        ),
    ],
)
def test_unresolvable_wrappers_are_refused(
    tmp_path: Path, arguments: tuple[str, ...], match: str
) -> None:
    """A wrapper this resolver cannot interpret is refused, not guessed."""
    workspace = make_workspace(tmp_path / "ws")

    with pytest.raises(LeaseIdentityError, match=match):
        resolve_build_directories(workspace, arguments, cargo_environment(tmp_path))


def test_cargos_own_separator_hides_the_run_program_options(tmp_path: Path) -> None:
    """``cargo run -- --config`` belongs to the program, not Cargo."""
    workspace = make_workspace(tmp_path / "ws")

    directories = resolve_build_directories(
        workspace,
        ("env", "--", "cargo", "run", "--", "--config", "unrelated"),
        cargo_environment(tmp_path),
    )

    assert directories.target_dir == workspace / "target", (
        "a run-program argument was treated as Cargo's config override"
    )


def test_a_repeated_relative_directory_change_is_refused(tmp_path: Path) -> None:
    """Nested relative changes compose even when their spelling is identical."""
    workspace = make_workspace(tmp_path / "ws")

    with pytest.raises(LeaseIdentityError, match="more than once"):
        resolve_build_directories(
            workspace,
            ("env", "-C", "sub", "env", "-C", "sub", "cargo", "build"),
            cargo_environment(tmp_path),
        )


@pytest.mark.parametrize("mode", ["env-only", "mixed"])
def test_conflicting_directory_changes_are_refused(tmp_path: Path, mode: str) -> None:
    """Two different directory changes are not guessed."""
    first = make_workspace(tmp_path / "first")
    second = make_workspace(tmp_path / "second")
    if mode == "env-only":
        arguments = (
            "env",
            "--chdir",
            str(first),
            "--chdir",
            str(second),
            "cargo",
            "build",
        )
    else:
        arguments = (
            "env",
            "-C",
            str(first),
            "cargo",
            "-C",
            str(second),
            "build",
        )

    with pytest.raises(LeaseIdentityError, match="more than once"):
        resolve_build_directories(first, arguments, cargo_environment(tmp_path))


def test_a_symlinked_manifest_is_followed(tmp_path: Path) -> None:
    """Cargo reads a manifest through a symbolic link."""
    workspace = make_workspace(tmp_path / "ws")
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "workspace.toml").write_text(
        "[workspace]\nmembers = []\n", encoding="utf-8"
    )
    manifest = workspace / "Cargo.toml"
    manifest.unlink()
    manifest.symlink_to(shared / "workspace.toml")
    member = make_member(workspace, "member")
    environment = cargo_environment(tmp_path)

    directories = resolve_build_directories(member, ("cargo", "build"), environment)

    assert directories.target_dir == workspace / "target", (
        "a symlinked workspace manifest was skipped"
    )
    assert directories.build_dir == directories.target_dir, (
        "a symlinked manifest changed the default build directory"
    )


def test_a_broken_manifest_link_is_refused(tmp_path: Path) -> None:
    """A manifest link with no target is an unknown identity."""
    package = tmp_path / "package"
    package.mkdir()
    (package / "Cargo.toml").symlink_to(tmp_path / "missing.toml")

    with pytest.raises(LeaseIdentityError, match="cannot inspect"):
        resolve_build_directories(
            package, ("cargo", "build"), cargo_environment(tmp_path)
        )


def test_a_symlinked_config_is_read(tmp_path: Path) -> None:
    """Cargo reads ``.cargo/config`` through a symbolic link."""
    workspace = make_workspace(tmp_path / "ws")
    shared = tmp_path / "shared.toml"
    shared.write_text('[build]\ntarget-dir = "linked"\n', encoding="utf-8")
    config_dir = workspace / ".cargo"
    config_dir.mkdir()
    (config_dir / "config").symlink_to(shared)
    (config_dir / "config.toml").write_text(
        '[build]\ntarget-dir = "ignored"\n', encoding="utf-8"
    )

    directories = resolve_build_directories(
        workspace, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == workspace / "linked", (
        "a symlinked extensionless config was skipped"
    )


def test_a_package_workspace_pointer_wins_over_an_enclosing_workspace(
    tmp_path: Path,
) -> None:
    """Cargo follows ``package.workspace`` before searching ancestors."""
    outer = make_workspace(tmp_path / "outer")
    member = make_member(outer, "member")
    (member / "Cargo.toml").write_text(
        '[package]\nname = "member"\nversion = "0.1.0"\nworkspace = "../../other"\n',
        encoding="utf-8",
    )
    other = make_workspace(tmp_path / "other")

    directories = resolve_build_directories(
        member, ("cargo", "build"), cargo_environment(tmp_path)
    )

    assert directories.target_dir == other / "target", (
        "the explicit package.workspace pointer was ignored"
    )


def test_a_missing_tail_with_parent_components_is_normalized(tmp_path: Path) -> None:
    """A missing ``..`` component names the directory Cargo will create."""
    candidate = tmp_path / "new" / ".." / "target"

    assert canonical_path(candidate) == tmp_path / "target", (
        "the missing tail kept a parent component Cargo collapses"
    )
