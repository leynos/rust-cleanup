"""Why a command line reads empty, and what an inspection says about it."""

import typing as typ

import proc_exit_support as support
import pytest

from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.exec_or_exit import EmptyCommandLine, classify_empty_command_line
from rust_cleanup.proc_inspection import ProcInspectionError, read_process_location
from rust_cleanup.proc_reader import KERNEL

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

RUNNING = support.Thread()
NONE_HELD = b"0 0 0 0 0 0 0\n"
PAGES = b"900 80 40 1 0 60 0\n"
CASES = [
    (PAGES, (), EmptyCommandLine.HAS_MEMORY),
    (NONE_HELD, (), EmptyCommandLine.ENDED),
    (NONE_HELD, (RUNNING,), EmptyCommandLine.NOT_ENDED),
    (b"", (), EmptyCommandLine.MEMORY_UNREADABLE),
]
IDS = ["execve", "ended", "worker-runs", "unreadable"]


def _entry(table: Path, statm: bytes, others: tuple[support.Thread, ...]) -> Path:
    """Write a process with an empty command line and a readable ``cwd``.

    Returns
    -------
    pathlib.Path
        The process entry.
    """
    process = support.write_exited(table, *others)
    (process / "statm").write_bytes(statm)
    (process / "environ").write_bytes(b"")
    (process / "cwd").symlink_to(table)
    return process


@pytest.mark.parametrize(("statm", "others", "why"), CASES, ids=IDS)
def test_an_empty_command_line_is_explained(
    tmp_path: Path,
    statm: bytes,
    others: tuple[support.Thread, ...],
    why: EmptyCommandLine,
) -> None:
    """Each explanation is told apart from the others."""
    process = _entry(tmp_path, statm, others)

    assert classify_empty_command_line(process) is why, "misexplained"


@pytest.mark.parametrize(
    ("statm", "others", "why"),
    CASES[2:],
    ids=["worker-runs", "unreadable"],
)
def test_the_refusal_names_its_reason_and_nothing_else(
    tmp_path: Path,
    statm: bytes,
    others: tuple[support.Thread, ...],
    why: EmptyCommandLine,
) -> None:
    """Fixed words: no path, process id or argument."""
    process = _entry(tmp_path, statm, others)

    with pytest.raises(ProcInspectionError) as refusal:
        read_process_location(process)

    assert str(refusal.value) == f"empty command line: {why.value}", "other words"


def test_every_read_of_a_live_build_goes_through_the_reader(tmp_path: Path) -> None:
    """A test that replaces the reader sees, and can change, every read."""
    table = tmp_path / "proc"
    process = _entry(table, PAGES, ())
    (process / "cmdline").write_bytes(b"cargo\0build\0")
    seen: list[str] = []

    def noting(
        read: cabc.Callable[[Path], object],
    ) -> cabc.Callable[[Path], typ.Any]:
        """Wrap a read so that what it was asked for is kept.

        Returns
        -------
        collections.abc.Callable
            The read, noting each name.
        """

        def noted(path: Path) -> object:
            """Note the name and read.

            Returns
            -------
            object
                What the read answered.
            """
            seen.append(path.name)
            return read(path)

        return noted

    reader = KERNEL._replace(
        read_path=noting(KERNEL.read_path), resolve_path=noting(KERNEL.resolve_path)
    )

    detector = ProcActiveBuildDetector.snapshot(table, reader=reader)

    assert not detector.uncertain, "the build was not read"
    assert seen == ["comm", "cmdline", "cwd", "environ"], "a read went round it"


def test_memory_is_asked_of_the_reader(tmp_path: Path) -> None:
    """A reader that cannot read ``statm`` leaves the reason unread."""
    process = _entry(tmp_path, PAGES, ())

    def refusing(_directory: int, _name: str) -> bytes:
        """Refuse.

        Raises
        ------
        PermissionError
            Always.
        """
        raise PermissionError

    reader = KERNEL._replace(read_file=refusing)

    why = classify_empty_command_line(process, reader)

    assert why is EmptyCommandLine.MEMORY_UNREADABLE, "the file was read anyway"
