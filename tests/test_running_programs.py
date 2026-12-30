"""A directory with a running program below it must be noticed.

The process tables are built by hand: a numbered directory with an ``exe`` link
and a ``cmdline`` file is all the check reads. One case runs a real program.
"""

import contextlib
import dataclasses
import errno
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - test programs.
import sys
import tempfile
import typing as typ
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup.proc_reader import KERNEL
from rust_cleanup.running_programs import Observation, runs_within

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.proc_reader import ProcReader


@dataclasses.dataclass(frozen=True, slots=True)
class Table:
    """A target beside a process table, both made for one case."""

    profile: Path
    proc: Path

    def process(self, executable: Path | str, argv0: str = "", pid: int = 7) -> None:
        """Add a process whose link names ``executable``."""
        entry = self.proc / str(pid)
        entry.mkdir()
        (entry / "exe").symlink_to(executable)
        (entry / "cmdline").write_bytes(os.fsencode(argv0) + b"\0--flag\0")


@pytest.fixture
def table(tmp_path: Path) -> Table:
    """Make an empty process table and a ``debug`` profile.

    Returns
    -------
    Table
        The two directories.
    """
    profile, proc = tmp_path / "target/debug", tmp_path / "proc"
    profile.mkdir(parents=True)
    proc.mkdir()
    (proc / "self").mkdir()
    return Table(profile, proc)


def _raising(error: OSError) -> cabc.Callable[..., typ.NoReturn]:
    """Make a read that fails.

    Returns
    -------
    collections.abc.Callable
        Raises ``error`` whatever it is asked.
    """

    def read(*_arguments: object) -> typ.NoReturn:
        """Fail as arranged."""
        raise error

    return read


def _refusing(error: int) -> ProcReader:
    """Refuse every read of a link with ``error``.

    Returns
    -------
    ProcReader
        Otherwise the ordinary reads.
    """
    return KERNEL._replace(read_link=_raising(OSError(error, os.strerror(error))))


# Paths are relative to the profile's parent, the target.
@pytest.mark.parametrize(
    ("executable", "expected"),
    [
        ("debug/deps/t-1", True),
        ("debug/tool", True),
        ("debug/deps/t-1 (deleted)", True),
        # A file really named so is judged by where it is, like any other.
        ("debug/odd (deleted)", True),
        ("elsewhere/odd (deleted)", False),
        ("elsewhere/t-1", False),
        ("debug-old/t-1", False),
        ("debug (deleted)", False),
    ],
)
def test_an_executable_counts_when_it_lies_below(
    table: Table, executable: str, *, expected: bool
) -> None:
    """Whole path components decide, whatever the last one is called."""
    table.process(table.profile.parent / executable)

    observed = runs_within(table.profile, table.proc)
    assert observed is (Observation.MATCH if expected else Observation.NO_MATCH), (
        executable
    )


def test_every_process_is_looked_at(table: Table) -> None:
    """One program elsewhere does not end the search."""
    for pid in range(1, 5):
        table.process("/usr/bin/true", pid=pid)
    table.process(table.profile / "tool", pid=9)

    assert runs_within(table.profile, table.proc) is Observation.MATCH, table


def test_a_directory_named_through_a_link_is_still_recognized(table: Table) -> None:
    """The kernel names the real place, so the directory is resolved."""
    table.process(table.profile / "tool")
    alias = table.proc.parent / "alias"
    alias.symlink_to(table.profile)

    assert runs_within(alias, table.proc) is Observation.MATCH, "the alias hid it"


def test_a_first_argument_through_a_link_is_followed(table: Table) -> None:
    """A refused process may name itself by another route."""
    alias = table.proc.parent / "alias"
    alias.symlink_to(table.profile)
    table.process("/unread", str(alias / "tool"))

    observed = runs_within(table.profile, table.proc, _refusing(errno.EACCES))
    assert observed is Observation.MATCH, alias


@pytest.mark.parametrize("error", [errno.EACCES, errno.EPERM])
@pytest.mark.parametrize(
    ("argv0", "expected"),
    [
        ("{profile}/tool", True),
        ("{profile}/../debug-old/../debug/tool", True),
        ("{profile}-old/tool", False),
        ("/usr/lib/systemd/systemd", False),
        ("./tool", False),
        ("target/debug/tool", False),
        ("", False),
    ],
)
def test_a_refused_link_is_judged_by_argv0(
    table: Table, error: int, argv0: str, *, expected: bool
) -> None:
    """Only an absolute first argument below the directory counts."""
    table.process("/unread", argv0.format(profile=table.profile))

    # A relative argument is relative to that process's directory, not to ours.
    with contextlib.chdir(table.profile):
        found = runs_within(table.profile, table.proc, _refusing(error))

    assert found is (Observation.MATCH if expected else Observation.NO_MATCH), argv0


def test_a_refused_link_is_judged_whoever_owns_the_process(table: Table) -> None:
    """Another user's program, started by its absolute path, keeps the profile."""
    table.process("/unread", str(table.profile / "tool"))
    stranger = os.stat_result((0o40555, 0, 0, 2, os.geteuid() + 1, 0, 0, 0, 0, 0))
    reader = _refusing(errno.EACCES)._replace(look_up=lambda _path: stranger)

    assert runs_within(table.profile, table.proc, reader) is Observation.MATCH, stranger


@pytest.mark.parametrize("gone", [FileNotFoundError, ProcessLookupError])
@pytest.mark.parametrize("read", ["open_directory", "read_link", "read_path"])
def test_a_process_that_exits_part_way_is_passed_over(
    table: Table, gone: type[OSError], read: str
) -> None:
    """Exit between any two reads is not a running program."""
    table.process("/unread", str(table.profile / "tool"))

    reader = _refusing(errno.EACCES)._replace(**{read: _raising(gone())})

    assert runs_within(table.profile, table.proc, reader) is Observation.NO_MATCH, read


@pytest.mark.parametrize("read", ["open_directory", "read_link", "read_path"])
def test_an_unexpected_failure_counts_as_running(table: Table, read: str) -> None:
    """What could not be looked at is not evidence of absence."""
    table.process("/unread", "/usr/bin/true")

    failure = _raising(OSError(errno.EIO, "read failed"))
    reader = _refusing(errno.EACCES)._replace(**{read: failure})

    assert runs_within(table.profile, table.proc, reader) is Observation.UNKNOWN, read


@pytest.mark.parametrize("missing", ["proc", "profile"])
def test_what_cannot_be_listed_or_found_counts_as_running(
    table: Table, missing: str
) -> None:
    """Missing process or directory evidence leaves the answer unknown."""
    absent = table.proc.parent / "absent"
    profile, proc = table.profile, table.proc
    if missing == "proc":
        proc = absent
    else:
        profile = absent

    assert runs_within(profile, proc) is Observation.UNKNOWN, missing


def test_an_empty_table_answers_no(table: Table) -> None:
    """The control for the cases that answer yes."""
    assert runs_within(table.profile, table.proc) is Observation.NO_MATCH, table


@contextlib.contextmanager
def _running(program: Path) -> cabc.Generator[None]:
    """Run a copy of ``sleep`` made at ``program`` until the block ends.

    Yields
    ------
    None
        While the program runs.
    """
    sleep = shutil.which("sleep")
    assert sleep is not None, "no sleep program"
    shutil.copy(sleep, program)
    process = subprocess.Popen([str(program), "60"])  # ruff: ignore[subprocess-without-shell-equals-true] - our own copy.
    try:
        yield
    finally:
        process.kill()
        process.wait()


@pytest.mark.parametrize("where", ["debug", "debug-old", "elsewhere"])
def test_a_real_program_is_seen_until_it_ends(table: Table, where: str) -> None:
    """The kernel's table shows it, also after its file is unlinked."""
    home = table.profile.parent / where
    home.mkdir(exist_ok=True)
    inside = Observation.MATCH if where == "debug" else Observation.NO_MATCH

    with _running(home / "sleep"):
        linked = runs_within(table.profile)
        (home / "sleep").unlink()
        unlinked = runs_within(table.profile)

    assert (linked, unlinked) == (inside, inside), "linked, then unlinked"
    assert runs_within(table.profile) is Observation.NO_MATCH, table


def test_the_host_table_answers_no_for_an_empty_directory(table: Table) -> None:
    """No ordinary process here, of any user, fails in a way that counts."""
    assert runs_within(table.profile) is Observation.NO_MATCH, table


# Stops being dumpable, so that even its own user is refused the link.
_UNDUMPABLE = (
    "import ctypes, sys, time\n"
    "ctypes.CDLL(None).prctl(4, 0)\n"
    "print('ready', flush=True)\n"
    "time.sleep(60)\n"
)


@pytest.mark.parametrize("where", ["debug", "debug-old"])
def test_a_real_process_that_refuses_its_link_is_judged_by_name(
    table: Table, where: str
) -> None:
    """The kernel refuses the link; the absolute first argument still shows."""
    name = table.profile.parent / where / "tool"
    with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - our interpreter.
        [str(name), "-c", _UNDUMPABLE],
        executable=sys.executable,
        stdout=subprocess.PIPE,
    ) as process:
        try:
            assert process.stdout is not None, "no pipe"
            assert process.stdout.readline() == b"ready\n", "the child failed"
            try:
                Path(f"/proc/{process.pid}/exe").readlink()
            except PermissionError:
                found = runs_within(table.profile)
            else:
                pytest.skip("this user may read any process's link")
        finally:
            process.kill()

    assert found is (Observation.MATCH if where == "debug" else Observation.NO_MATCH), (
        where
    )


def _hidden(entry: Path) -> ProcReader:
    """Refuse ``entry`` and all below it, as ``hidepid=1`` does to a stranger.

    Returns
    -------
    ProcReader
        The ordinary reads of every other process.
    """
    refuse = _raising(PermissionError(errno.EPERM, "Operation not permitted"))

    def open_directory(path: str | Path, parent: int | None) -> int:
        """Open any other directory.

        Returns
        -------
        int
            The descriptor.
        """
        return refuse() if path == entry else KERNEL.open_directory(path, parent)

    def read_path(path: Path) -> bytes:
        """Read any other process's file.

        Returns
        -------
        bytes
            Its content.
        """
        return refuse() if path.parent == entry else KERNEL.read_path(path)

    return KERNEL._replace(open_directory=open_directory, read_path=read_path)


@pytest.mark.parametrize("where", ["debug", "debug-old"])
def test_a_process_refused_altogether_leaves_the_others_to_decide(
    table: Table, where: str
) -> None:
    """Nothing can be read of it, so it is not evidence of a program here."""
    table.process("/unread", "/unread", pid=1)
    table.process(table.profile.parent / where / "tool", pid=2)

    found = runs_within(table.profile, table.proc, _hidden(table.proc / "1"))

    assert found is (Observation.MATCH if where == "debug" else Observation.NO_MATCH), (
        where
    )


@settings(deadline=None, max_examples=50)
@example(route="debug/tool", source="link", separator="/", suffix="")
@example(route="other/tool", source="argument", separator="/", suffix="")
@example(route="debug-old/tool", source="link", separator="/", suffix="")
@example(route="debug", source="link", separator="/", suffix=" (deleted)")
@example(route="debug-old/../debug/tool", source="argument", separator="//", suffix="")
@given(
    route=st.sampled_from((
        "debug/tool",
        "debug-old/tool",
        "debug",
        "alias/tool",
        "other/tool",
        "debug-old/../debug/tool",
        "debug/../debug-old/tool",
        "elsewhere/tool",
    )),
    source=st.sampled_from(("link", "argument", "relative")),
    separator=st.sampled_from(("/", "//")),
    suffix=st.sampled_from(("", " (deleted)")),
)
def test_spelling_preserves_component_boundaries(
    route: str, source: str, separator: str, suffix: str
) -> None:
    """Compare literal components and the known destinations of private aliases."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        table = Table(root / "debug", root / "proc")
        table.proc.mkdir()
        table.profile.mkdir()
        (root / "debug-old").mkdir()
        alias = root / "alias"
        alias.symlink_to(table.profile)
        (root / "other").symlink_to(table.profile)
        spelling = route.replace("/", separator) + suffix
        absolute = f"{root}{separator}{spelling}"
        table.process(root / "debug-old" / "tool", "tool", pid=3)
        table.process(absolute, spelling if source == "relative" else absolute)
        found = runs_within(
            alias, table.proc, KERNEL if source == "link" else _refusing(errno.EACCES)
        )
    first = (route + suffix).split("/", 1)[0]
    # Kernel link text is literal. Only the argument fallback resolves aliases.
    literal = first == "debug"
    resolved = first in {"alias", "other"} or route == "debug-old/../debug/tool"
    expected = (
        literal if source == "link" else source == "argument" and (literal or resolved)
    )
    assert found is (Observation.MATCH if expected else Observation.NO_MATCH), (
        source,
        spelling,
    )
