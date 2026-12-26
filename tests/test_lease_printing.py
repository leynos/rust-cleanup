"""``rust-cleanup-lease`` prints names that are not UTF-8 without harm.

``PYTHONIOENCODING`` makes its output strict, as under a UTF-8 locale.
"""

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


def _launch(
    tmp_path: Path, *words: str, stderr: int = subprocess.PIPE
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
    command = [str(Path(sys.executable).with_name("rust-cleanup-lease")), *words]
    return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - the launcher and fixed words.
        command,
        cwd=workspace,
        env=cargo.cargo_environment(tmp_path, PATH=search, **variables),
        stdout=subprocess.PIPE,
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


def test_a_refusal_shows_the_name_as_one_line(tmp_path: Path) -> None:
    """The message escapes the bytes that are not UTF-8."""
    done = _launch(tmp_path, "--", *_refused_build(tmp_path))

    assert done.returncode == 2, done.stderr
    assert done.stderr.count(b"\n") == 1, done.stderr
    assert rb"/a\xffb/broken.toml" in done.stderr, done.stderr


def test_a_refusal_that_cannot_be_written_keeps_its_status(tmp_path: Path) -> None:
    """A dead standard error changes nothing a caller can act on."""
    with _broken_pipe() as stderr:
        done = _launch(tmp_path, "--", *_refused_build(tmp_path), stderr=stderr)

    assert done.returncode == 2, "the refusal status was lost"


@pytest.mark.parametrize("broken", [False, True], ids=["written", "unwritable"])
def test_an_unleased_start_builds_and_keeps_its_lock(
    tmp_path: Path, *, broken: bool
) -> None:
    """The build runs, and no cleaner can take its tree, message or not."""
    journal = str(tmp_path / "journal")
    words = ("--unleased-on-refusal", journal, "--", *_refused_build(tmp_path))

    with _broken_pipe() as dead:
        done = _launch(tmp_path, *words, stderr=dead if broken else subprocess.PIPE)

    assert done.returncode == 0, "the build was blocked"
    assert (tmp_path / "state" / "seen").read_text("utf-8") == "BUSY", (
        "the tree was not held"
    )
