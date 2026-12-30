"""Contracts for Cargo commands that build nothing outside a workspace.

``tmp_path`` itself belongs to no workspace.
"""

import typing as typ

import pytest
from cargo_resolution_support import cargo_environment, make_workspace, write_config

from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_launch_dependencies import LaunchDependencies
from rust_cleanup.lease_launcher import main
from rust_cleanup.lease_policy import lease_units_for

if typ.TYPE_CHECKING:
    from pathlib import Path

IDLE = [
    ("-V",),
    ("--version",),
    ("version",),
    ("--list",),
    ("help",),
    ("help", "build"),
    ("-h",),
    ("--help",),
    ("search", "serde"),
    ("new", "crate"),
    ("init",),
    ("login",),
    ("+stable", "--version"),
    ("--color", "never", "--list"),
    ("-vV",),
    ("-Vv",),
    ("-vh",),
    ("-qC", ".", "-V"),
]
BUSY_OR_UNKNOWN = [
    ("cargo",),
    ("cargo", "install", "ripgrep"),
    ("cargo", "build", "--version-ish"),
    ("cargo", "test", "--", "--version"),
    ("cargo", "build", "--help"),
    ("cargo", "nextest", "--version"),
    ("cargo", "other"),
    ("cargo", "-C.", "-ZhV", "build"),
    ("cargo", "-ZhV", "build"),
    ("cargo", "-C./V", "build"),
    ("make", "--version"),
    ("make", "help"),
]


@pytest.mark.parametrize("words", IDLE, ids=" ".join)
def test_a_command_that_builds_nothing_needs_no_lease(
    tmp_path: Path, words: tuple[str, ...]
) -> None:
    """Outside a workspace there is no tree to protect."""
    environment = cargo_environment(tmp_path)

    assert not lease_units_for(tmp_path, ("cargo", *words), environment), (
        "a command that builds nothing was leased"
    )
    assert not lease_units_for(tmp_path, ("env", "cargo", *words), environment), (
        "the env wrapper changed the answer"
    )


@pytest.mark.parametrize("command", BUSY_OR_UNKNOWN, ids=" ".join)
def test_everything_else_is_still_refused(
    tmp_path: Path, command: tuple[str, ...]
) -> None:
    """Only the closed set passes; the rest stays logged."""
    with pytest.raises(LeaseIdentityError, match="no manifest"):
        lease_units_for(tmp_path, command, cargo_environment(tmp_path))


@pytest.mark.parametrize(
    ("variables", "words"),
    [
        ({}, ("--target-dir", "named", "--version")),
        ({"CARGO_TARGET_DIR": "named"}, ("--version",)),
        ({"CARGO_BUILD_TARGET_DIR": "named"}, ("--version",)),
        ({}, ("--config", "build.target-dir='named'", "--version")),
    ],
    ids=["option", "target-variable", "build-target-variable", "config"],
)
def test_a_named_directory_is_still_leased(
    tmp_path: Path,
    variables: dict[str, str],
    words: tuple[str, ...],
) -> None:
    """A named directory is held whatever the command does."""
    units = lease_units_for(
        tmp_path, ("cargo", *words), cargo_environment(tmp_path, **variables)
    )

    assert tmp_path / "named" in units, "the named directory was not leased"


def test_a_directory_named_by_a_configuration_file_is_still_leased(
    tmp_path: Path,
) -> None:
    """Configuration names a directory as much as an option does."""
    write_config(tmp_path, "build.target-dir = 'named'\n")

    units = lease_units_for(
        tmp_path, ("cargo", "--version"), cargo_environment(tmp_path)
    )

    assert tmp_path / "named" in units, "the named directory was not leased"


@pytest.mark.parametrize(
    "variables",
    [{"CARGO_BUILD_BUILD_DIR": "named"}, {}],
    ids=["variable", "config-file"],
)
def test_a_named_build_directory_keeps_todays_refusal(
    tmp_path: Path, variables: dict[str, str]
) -> None:
    """A build directory alone does not name the target directory."""
    if not variables:
        write_config(tmp_path, "build.build-dir = 'named'\n")

    with pytest.raises(LeaseIdentityError, match="no manifest"):
        lease_units_for(
            tmp_path, ("cargo", "--version"), cargo_environment(tmp_path, **variables)
        )


@pytest.mark.parametrize("words", [("new", "crate"), ("init",), ("--version",)])
def test_inside_a_workspace_nothing_changes(
    tmp_path: Path, words: tuple[str, ...]
) -> None:
    """The workspace's tree is leased as before."""
    workspace = make_workspace(tmp_path / "ws")

    units = lease_units_for(workspace, ("cargo", *words), cargo_environment(tmp_path))

    assert workspace / "target" in units, "the workspace tree was not leased"


def test_the_launcher_starts_it_without_a_lease_or_a_log_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The workload starts, and ``--unleased-on-refusal`` records nothing."""
    journal = tmp_path / "journal"
    started: list[list[str]] = []
    monkeypatch.chdir(tmp_path)
    for name, value in cargo_environment(tmp_path).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    status = main(
        [
            "--unleased-on-refusal",
            str(journal),
            "--",
            "cargo",
            "--version",
        ],
        dependencies=LaunchDependencies(
            workload=lambda command, _environment: started.append(list(command)) or 0
        ),
    )

    assert (status, started) == (0, [["cargo", "--version"]]), "it did not start"
    assert not journal.exists(), "a log line was written"
    assert not (tmp_path / "state" / "rust-cleanup").exists(), "a lease was taken"
