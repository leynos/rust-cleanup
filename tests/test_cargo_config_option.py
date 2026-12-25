"""Contracts for Cargo's command-line ``--config``.

The rules were established against real Cargo, and
``test_cargo_witness_config.py`` repeats the comparison. These tests state them
without needing a toolchain.
"""

import os
import typing as typ

import cargo_resolution_support as support
import pytest

from rust_cleanup.cargo_dirs import build_lease_units, resolve_build_directories
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_revalidation import outputs_changed

if typ.TYPE_CHECKING:
    from pathlib import Path

HARMLESS = '[unstable]\ncodegen-backend = true\n[target."cfg(unix)"]\nrustflags = []\n'


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """Return a workspace with room beside it for configuration files.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    return support.make_workspace(tmp_path / "ws")


def _write(path: Path, body: str) -> Path:
    """Write one ``--config`` file.

    Returns
    -------
    pathlib.Path
        The file written.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "words",
    [
        ("--config", 'build.rustflags=["-Dwarnings"]', "clippy"),
        ('--config=build.rustflags=["-Cdebuginfo=0"]', "--offline", "build"),
        ("--config", "../tools/config.toml", "clippy"),
        ("--config", "../tools/config.toml", "nextest", "run"),
        ("test", "--config", "../tools/config.toml"),
        ("build", "--config", "alias.other='check'"),
        ("build", "--config", "env.RUST_LOG='debug'"),
    ],
)
def test_a_harmless_config_changes_nothing(
    tmp_path: Path, workspace: Path, words: tuple[str, ...]
) -> None:
    """A value that names no output directory leaves the lease set alone."""
    _write(tmp_path / "tools/config.toml", HARMLESS)
    environment = support.cargo_environment(tmp_path)

    units = build_lease_units(workspace, ("cargo", *words), environment)

    assert units == build_lease_units(workspace, ("cargo", "build"), environment), (
        "a harmless --config changed the lease set"
    )


# Each case: extra environment, Cargo's words, and the winning directory.
PRECEDENCE = {
    "config-over-file": ({}, ("--config", "build.target-dir='cli'"), "cli"),
    "config-over-build-variable": (
        {"CARGO_BUILD_TARGET_DIR": "weak"},
        ("--config", "build.target-dir='cli'"),
        "cli",
    ),
    "target-variable-over-config": (
        {"CARGO_TARGET_DIR": "strong"},
        ("--config", "build.target-dir='cli'"),
        "strong",
    ),
    "option-over-config": (
        {},
        ("--config", "build.target-dir='cli'", "--target-dir", "option"),
        "option",
    ),
    "last-config-wins": (
        {},
        ("--config", "build.target-dir='a'", "--config=build.target-dir='b'"),
        "b",
    ),
}


@pytest.mark.parametrize("case", PRECEDENCE.values(), ids=PRECEDENCE)
def test_config_takes_cargos_place_in_the_precedence(
    tmp_path: Path,
    workspace: Path,
    case: tuple[dict[str, str], tuple[str, ...], str],
) -> None:
    """The order is option, CARGO_TARGET_DIR, --config, then the rest."""
    variables, words, winner = case
    support.write_config(workspace, "[build]\ntarget-dir = 'from-file'\n")

    directories = resolve_build_directories(
        workspace,
        ("cargo", "build", *words),
        support.cargo_environment(tmp_path, **variables),
    )

    assert directories.target_dir == workspace / winner, "the wrong source won"


def test_config_outranks_the_build_directory_variable(
    tmp_path: Path, workspace: Path
) -> None:
    """``build.build-dir`` from --config beats CARGO_BUILD_BUILD_DIR."""
    directories = resolve_build_directories(
        workspace,
        ("cargo", "build", "--config", "build.build-dir='{workspace-root}/i'"),
        support.cargo_environment(tmp_path, CARGO_BUILD_BUILD_DIR="weak"),
    )

    assert directories.build_dir == workspace / "i", "the variable beat --config"


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        (("--config", "build.target-dir='rel'"), "ws/member/rel"),
        (("--config", "../../cfg/deep/c.toml"), "cfg/out"),
        (
            ("-Z", "unstable-options", "-C", "..", "--config", "c.toml"),
            "out",
        ),
    ],
    ids=["value-from-cwd", "file-from-its-grandparent", "after-chdir"],
)
def test_relative_values_use_cargos_bases(
    tmp_path: Path, workspace: Path, words: tuple[str, ...], expected: str
) -> None:
    """A KEY=VALUE is relative to the cwd; a file's value to its grandparent."""
    member = workspace / "member"
    member.mkdir()
    _write(tmp_path / "cfg/deep/c.toml", "build.target-dir = 'out'\n")
    _write(workspace / "c.toml", "build.target-dir = 'out'\n")

    directories = resolve_build_directories(
        member, ("cargo", *words, "build"), support.cargo_environment(tmp_path)
    )

    assert directories.target_dir == tmp_path / expected, "the base was wrong"


def test_a_named_directory_is_leased_beside_the_usual_one(
    tmp_path: Path, workspace: Path
) -> None:
    """Redirecting never drops a unit that would be held without --config."""
    units = build_lease_units(
        workspace,
        ("cargo", "build", "--config", "build.target-dir='elsewhere'"),
        support.cargo_environment(tmp_path),
    )

    assert {workspace / "elsewhere", workspace / "target"} <= set(units), (
        "a directory was left unleased"
    )


@pytest.mark.parametrize(
    ("value", "match"),
    [
        ("nope.toml", "neither an existing file nor"),
        ("build.target-dir=unquoted", "neither an existing file nor"),
        ("directory", "not a regular file"),
        ("pipe", "not a regular file"),
        ("broken.toml", "cannot read"),
        ("including.toml", "include"),
        ("include=['x.toml']", "include"),
        ("env.CARGO_TARGET_DIR='x'", r"\[env\]"),
        ("env.CARGO_HOME='x'", r"\[env\]"),
        ("alias.build='check'", "alias"),
        ("build=3", "non-table build"),
        ("build.target-dir=3", "non-string"),
    ],
)
def test_an_undecidable_config_is_refused_with_its_reason(
    tmp_path: Path, workspace: Path, value: str, match: str
) -> None:
    """What cannot be read or decided is refused, and the reason says which."""
    (workspace / "directory").mkdir()
    os.mkfifo(workspace / "pipe")
    _write(workspace / "broken.toml", "[build\n")
    _write(workspace / "including.toml", "include = 'x.toml'\n")

    with pytest.raises(LeaseIdentityError, match=match):
        resolve_build_directories(
            workspace,
            ("cargo", "build", "--config", value),
            support.cargo_environment(tmp_path),
        )


@pytest.mark.parametrize(
    "words",
    [
        ("build", "--config", "nope.toml"),
        ("clippy", "--config", "nope.toml"),
        ("nextest", "--config", "nope.toml"),
        ("-vC", ".", "test", "--config", "nope.toml"),
        ("--config", "nope.toml", "deny"),
    ],
    ids=["builtin", "clippy", "nextest", "after-cluster", "before-external"],
)
def test_cargos_own_config_must_be_readable(
    tmp_path: Path, workspace: Path, words: tuple[str, ...]
) -> None:
    """A ``--config`` Cargo itself reads is strict wherever it stands."""
    with pytest.raises(LeaseIdentityError, match="neither"):
        build_lease_units(
            workspace, ("cargo", *words), support.cargo_environment(tmp_path)
        )


@pytest.mark.parametrize(
    "value",
    ["deny.toml", "missing.toml", "broken.toml", "including.toml"],
)
def test_another_programs_config_is_not_refused(
    tmp_path: Path, workspace: Path, value: str
) -> None:
    """After an external subcommand, ``--config`` may mean something else."""
    _write(workspace / "deny.toml", "[licenses]\nallow = ['ISC']\n")
    _write(workspace / "broken.toml", "[build\n")
    _write(workspace / "including.toml", "include = 'x.toml'\n")
    environment = support.cargo_environment(tmp_path)
    words = ("cargo", "deny", "--offline", "--config", value, "check")

    units = build_lease_units(workspace, words, environment)

    assert units == build_lease_units(workspace, ("cargo", "build"), environment), (
        "another program's configuration changed the lease set"
    )


def test_what_another_programs_config_names_is_leased_too(
    tmp_path: Path, workspace: Path
) -> None:
    """When unsure who reads it, hold both the usual and the named directory."""
    words = ("cargo", "other", "--config", "build.target-dir='named'")
    environment = support.cargo_environment(tmp_path)

    units = build_lease_units(workspace, words, environment)
    directories = resolve_build_directories(workspace, words, environment)

    assert {workspace / "named", workspace / "target"} <= set(units), "too few"
    assert directories.target_dir == workspace / "target", "it was believed"


def test_a_config_file_edited_while_waiting_is_noticed(
    tmp_path: Path, workspace: Path
) -> None:
    """The re-check before the start reads the ``--config`` file again."""
    config = _write(workspace / "c.toml", "build.jobs = 1\n")
    words = ("cargo", "build", "--config", "c.toml")
    environment = support.cargo_environment(tmp_path)
    units = build_lease_units(workspace, words, environment)

    config.write_text("build.target-dir = 'moved'\n", encoding="utf-8")

    assert outputs_changed(workspace, words, units, environment) is not None, (
        "the edit was missed"
    )
