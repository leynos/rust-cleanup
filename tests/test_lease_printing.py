"""``rust-cleanup-lease`` prints names that are not UTF-8, under strict output."""

import contextlib
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the installed launcher without a shell.
import sys
import typing as typ
from pathlib import Path

import cargo_resolution_support as cargo
import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# A workspace name that is not UTF-8, and its stub ``cargo``, which records
# whether a cleaner could take the tree while it runs.
NAME = os.fsdecode(b"a\xffb")
_STUB = """#!{python}
from pathlib import Path
from rust_cleanup.lease_registry import LeaseRegistry

tried = LeaseRegistry(Path({state!r}, "rust-cleanup", "leases")).try_exclusive(
    Path({tree!r})
)
Path({state!r}, "seen").write_text(tried[0].name)
"""


# Start the command with descriptor 2 closed, so ``sys.stderr`` is ``None``.
_NO_STDERR = ("/bin/sh", "-c", 'exec "$@" 2>&-', "sh")
# The launcher starts in the workspace, so the journal is written there.
_UNLEASED = ("--unleased-on-refusal", "journal", "--")


def _launch(
    tmp_path: Path,
    *words: str,
    stderr: int = subprocess.PIPE,
    stdout: int = subprocess.PIPE,
    under: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[bytes]:
    """Run the launcher from a workspace whose name is not UTF-8.

    Returns
    -------
    subprocess.CompletedProcess[bytes]
        The finished process.
    """
    workspace = cargo.make_workspace(tmp_path / NAME)
    state, tools = tmp_path / "state", tmp_path / "bin"
    state.mkdir(exist_ok=True)
    tools.mkdir(exist_ok=True)
    code = _STUB.format(
        python=sys.executable, state=str(state), tree=str(workspace / "target")
    )
    (tools / "cargo").write_text(code, encoding="utf-8")
    (tools / "cargo").chmod(0o700)
    search = f"{tools}{os.pathsep}{os.environ['PATH']}"
    variables = {"XDG_STATE_HOME": str(state), "PYTHONIOENCODING": "utf-8:strict"}
    launcher = str(Path(sys.executable).with_name("rust-cleanup-lease"))
    command = [*under, launcher, *words]
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the launcher and fixed words.
        command,
        cwd=workspace,
        env=cargo.cargo_environment(tmp_path, PATH=search, **variables),
        stdout=stdout,
        stderr=stderr,
        check=False,
        timeout=60,
    )


@contextlib.contextmanager
def _broken_pipe() -> cabc.Generator[int]:
    """Yield a descriptor that every write fails on.

    Yields
    ------
    int
        The write end of a pipe with no reader.
    """
    read_end, write_end = os.pipe()
    os.close(read_end)
    try:
        yield write_end
    finally:
        os.close(write_end)


def _refused_build(tmp_path: Path) -> tuple[str, ...]:
    """Return a build whose refusal message names a file below the workspace.

    Returns
    -------
    tuple[str, ...]
        The command words, whose ``--config`` file cannot be read.
    """
    config = tmp_path / NAME / "broken.toml"
    config.parent.mkdir(parents=True)
    config.write_text("[", encoding="utf-8")
    return ("cargo", "--config", str(config), "build")


def test_print_units_writes_each_paths_own_bytes(tmp_path: Path) -> None:
    """A script gets the real path, not an escaped one."""
    done = _launch(tmp_path, "--print-units", "--", "cargo", "build")

    assert done.returncode == 0, done.stderr
    tree = tmp_path / NAME / "target"
    assert os.fsencode(tree) in done.stdout.split(b"\n"), done.stdout


def test_a_refusal_is_one_line_and_keeps_its_status_unwritten(tmp_path: Path) -> None:
    """A dead standard error changes nothing a caller can act on."""
    words = ("--", *_refused_build(tmp_path))

    done = _launch(tmp_path, *words)
    with _broken_pipe() as stderr:
        unwritten = _launch(tmp_path, *words, stderr=stderr)

    assert (done.returncode, unwritten.returncode) == (2, 2), done.stderr
    assert done.stderr.count(b"\n") == 1, done.stderr
    assert rb"/a\xffb/broken.toml" in done.stderr, done.stderr


@pytest.mark.parametrize("broken", [False, True], ids=["written", "unwritable"])
def test_an_unleased_start_builds_and_keeps_its_lock(
    tmp_path: Path, *, broken: bool
) -> None:
    """The build runs, and no cleaner can take its tree, message or not."""
    words = (*_UNLEASED, *_refused_build(tmp_path))

    with _broken_pipe() as dead:
        done = _launch(tmp_path, *words, stderr=dead if broken else subprocess.PIPE)

    assert done.returncode == 0, "the build was blocked"
    assert (tmp_path / "state" / "seen").read_text("utf-8") == "BUSY", (
        "the tree was not held"
    )


@pytest.mark.parametrize("dead", [False, True], ids=["read", "unwritable"])
def test_without_standard_error_nothing_reaches_standard_output(
    tmp_path: Path, *, dead: bool
) -> None:
    """A refusal keeps its status, and an unleased start still builds."""
    words = _refused_build(tmp_path)

    with _broken_pipe() as broken:
        stdout = broken if dead else subprocess.PIPE
        refused, built = (
            _launch(tmp_path, *before, *words, stdout=stdout, under=_NO_STDERR)
            for before in (("--",), _UNLEASED)
        )

    assert not refused.stdout, refused.stdout
    assert not built.stdout, built.stdout
    assert (refused.returncode, built.returncode) == (2, 0), "a status changed"
    assert (tmp_path / "state" / "seen").read_text("utf-8") == "BUSY", "not held"
