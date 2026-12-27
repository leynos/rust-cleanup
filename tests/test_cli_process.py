"""Run the installed ``rust-cleanup`` command as a child process.

The other command-line tests call ``cli.main`` with the sweep, the lock, and
the loader replaced. These start the console script itself, so the exit status,
the streams, and ``sys.argv`` handling are the real ones; a run whose sweep must
not depend on the host's disk makes the script's own call with the usage given.
The child gets an environment built from nothing, so it reads no configuration,
state, or lock of the user running the tests, and it is only ever pointed at
temporary trees.
"""

import os
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the command under test.
import sys
import time
import typing as typ
from pathlib import Path

import half_full_disk
import pytest

from rust_cleanup import CACHEDIR_TAG

if typ.TYPE_CHECKING:
    import collections.abc as cabc

PROCESS_TIMEOUT = 60.0
_REPORT = "print('cyclopts' in sys.modules)"
USAGE_ERROR = 2
_ATTEMPTS = 10
# An incomplete inspection, whether the one that plans the sweep or one repeated
# before a deletion.
_INCOMPLETE = re.compile(r'"outcome": "uncertain"|"uncertain_inspections": [1-9]')


def _run_command(
    home: Path, *argv: str, half_full: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run the command with a private home and XDG layout.

    It is the installed console script, or with ``half_full`` the same entry
    point in a child that takes the disk to be half full.

    Returns
    -------
    subprocess.CompletedProcess[str]
        The finished process with its captured streams.
    """
    command = shutil.which("rust-cleanup", path=str(Path(sys.executable).parent))
    assert command is not None, "the rust-cleanup script is not installed"
    start = [sys.executable, "-P", "-c", half_full_disk.PROGRAM]
    environment = {"PATH": "/usr/bin:/bin", "COLUMNS": "80", "HOME": str(home)}
    for variable, name in (
        ("XDG_CONFIG_HOME", "config"),
        ("XDG_STATE_HOME", "state"),
        ("XDG_RUNTIME_DIR", "runtime"),
        ("CARGO_HOME", "cargo-home"),
    ):
        (home / name).mkdir(parents=True, exist_ok=True)
        environment[variable] = str(home / name)
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the argument vector is the test's own.
        [*(start if half_full else [command]), *argv],
        cwd=home.parent,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=PROCESS_TIMEOUT,
    )


def _seed_workspace(root: Path) -> None:
    """Give ``root`` a Cargo workspace whose target a sweep would inspect."""
    (root / "target").mkdir(parents=True)
    (root / "Cargo.toml").write_text("[workspace]\n", encoding="utf-8")
    (root / "target" / "CACHEDIR.TAG").write_text(CACHEDIR_TAG, encoding="utf-8")
    (root / "target" / "artefact").write_text("built", encoding="utf-8")


def _age(root: Path) -> None:
    """Date everything under ``root`` long past any retention period."""
    long_ago = time.time() - 30 * 24 * 60 * 60
    for entry in (root, *root.rglob("*")):
        os.utime(entry, (long_ago, long_ago))


def _tree(root: Path) -> dict[str, bytes | None]:
    """Return every entry under ``root`` with the contents of each file.

    Returns
    -------
    dict[str, bytes | None]
        Relative paths mapped to file contents, or ``None`` for a directory.
    """
    return {
        str(entry.relative_to(root)): None if entry.is_dir() else entry.read_bytes()
        for entry in root.rglob("*")
    }


@pytest.fixture
def run(tmp_path: Path) -> cabc.Callable[..., subprocess.CompletedProcess[str]]:
    """Return the command runner for a home beside two seeded workspaces.

    The child's working directory is ``tmp_path``, which holds ``root`` and
    ``other``.

    Returns
    -------
    collections.abc.Callable[..., subprocess.CompletedProcess[str]]
        A function taking the argument vector.
    """
    for name in ("root", "other"):
        _seed_workspace(tmp_path / name)
    home = tmp_path / "home"

    def invoke(*argv: str, half_full: bool = False) -> subprocess.CompletedProcess[str]:
        """Run the command with ``argv``.

        Returns
        -------
        subprocess.CompletedProcess[str]
            The finished process.
        """
        return _run_command(home, *argv, half_full=half_full)

    return invoke


def test_help_is_written_to_standard_output_only(
    run: cabc.Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """``--help`` succeeds and says nothing on standard error."""
    done = run("--help")

    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("Usage: rust-cleanup [OPTIONS]"), done.stdout
    assert not done.stderr, "help wrote to standard error"


@pytest.mark.parametrize(
    ("argv", "mentions"),
    [
        pytest.param(("--bogus", "root"), "--bogus", id="unknown-option"),
        pytest.param(("--dry", "root"), "--dry-run", id="abbreviation"),
        pytest.param(("--dry-run=maybe", "root"), "--dry-run", id="bad-boolean"),
    ],
)
def test_a_usage_error_is_written_to_standard_error_only(
    run: cabc.Callable[..., subprocess.CompletedProcess[str]],
    argv: tuple[str, ...],
    mentions: str,
) -> None:
    """A grammar mistake exits 2 and leaves standard output empty."""
    done = run(*argv)

    assert done.returncode == USAGE_ERROR, done.stderr
    assert done.stderr.startswith("rust-cleanup: error: "), done.stderr
    assert mentions in done.stderr, f"the message omitted {mentions!r}"
    assert not done.stdout, "a usage error wrote to standard output"


def test_a_missing_path_exits_one(
    run: cabc.Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """A path that is not there fails the run and is reported."""
    done = run("--dry-run", "missing")

    assert done.returncode == 1, done.stderr
    assert "Path does not exist" in done.stderr, done.stderr


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(("--dry-run", "--verbose", "root", "other"), id="spaced"),
        pytest.param(
            ("--dry-run=true", "--verbose=true", "root", "other"), id="equals"
        ),
        pytest.param(("root", "--dry-run", "--verbose", "other"), id="interleaved"),
    ],
)
def test_a_dry_run_reports_both_roots_and_changes_neither(
    run: cabc.Callable[..., subprocess.CompletedProcess[str]],
    tmp_path: Path,
    argv: tuple[str, ...],
) -> None:
    """A dry run exits 0, visits every path given, and alters nothing."""
    before = {name: _tree(tmp_path / name) for name in ("root", "other")}

    done = run(*argv, half_full=True)

    assert done.returncode == 0, done.stderr
    for name in ("root", "other"):
        assert str(tmp_path / name / "target") in done.stdout, done.stdout
    assert {name: _tree(tmp_path / name) for name in before} == before, (
        "a dry run changed a scanned tree"
    )


@pytest.mark.parametrize("dry_run", [True, False], ids=["dry-run", "control"])
def test_a_dry_run_keeps_a_target_the_same_command_would_delete(
    run: cabc.Callable[..., subprocess.CompletedProcess[str]],
    tmp_path: Path,
    *,
    dry_run: bool,
) -> None:
    """``--dry-run`` alone decides; the control shows the target was eligible.

    A sweep keeps a target when it cannot inspect all of the host's processes,
    which happens when others come and go, both when it plans and again before
    it deletes. Such a run shows nothing about the flag, so it is repeated; no
    other reason for keeping the target is.
    """
    _age(tmp_path / "root")
    before = _tree(tmp_path / "root")
    flags = ("--dry-run",) if dry_run else ()

    for _ in range(_ATTEMPTS):
        done = run("--verbose", *flags, "root", half_full=True)
        assert done.returncode == 0, done.stderr
        if not _INCOMPLETE.search(done.stderr):
            break
    else:
        pytest.fail(f"the host's processes were never fully inspected: {done.stderr}")

    said = f"{done.stdout}\n{done.stderr}"
    if dry_run:
        assert "Would delete 1 of 1 target" in done.stdout, said
        assert _tree(tmp_path / "root") == before, (
            f"a dry run deleted something: {said}"
        )
    else:
        assert not (tmp_path / "root" / "target").exists(), said
        assert (tmp_path / "root" / "Cargo.toml").exists(), (
            f"more than the target went: {said}"
        )


@pytest.mark.parametrize(
    ("statement", "loads_cyclopts"),
    [
        pytest.param("import rust_cleanup", False, id="package"),
        pytest.param("import rust_cleanup.lease_launcher", False, id="launcher"),
        pytest.param("import rust_cleanup.cli_arguments", True, id="parser"),
    ],
)
def test_only_the_parser_module_loads_cyclopts(
    statement: str, *, loads_cyclopts: bool
) -> None:
    """A fresh interpreter importing the package does not pay for Cyclopts.

    The parser case is the control: it shows the check can see Cyclopts.
    """
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the program is the test's own.
        [sys.executable, "-c", f"import sys\n{statement}\n{_REPORT}"],
        capture_output=True,
        text=True,
        check=True,
        timeout=PROCESS_TIMEOUT,
    )

    assert done.stdout.strip() == str(loads_cyclopts), done.stdout
