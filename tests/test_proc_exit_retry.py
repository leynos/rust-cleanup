"""A build caught in the middle of exiting is looked at again.

Its ``cwd`` link goes before every thread of it shows as ending, and for a few
milliseconds nothing can say that it has. Each case changes the process table
while the snapshot waits.
"""

import errno
import os
import shutil
import typing as typ

import proc_exit_support as support
import pytest

from rust_cleanup import exit_retry
from rust_cleanup.active_build import BuildStatus, ProcActiveBuildDetector
from rust_cleanup.proc_reader import KERNEL

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.proc_reader import ProcReader


def _exiting(table: Path, pid: str = support.PID) -> Path:
    """Write a build whose main thread has gone while another still shows live.

    Returns
    -------
    pathlib.Path
        The process entry.
    """
    process = support.write_exited(table, support.Thread())
    return process if pid == support.PID else process.rename(table / pid)


def _finish_exiting(process: Path) -> None:
    """Have the remaining thread show that it is exiting."""
    thread = process / "task" / str(int(support.PID) + 1)
    support.write_thread(thread, support.Thread(flags=support.PF_EXITING))


def _snapshot(
    table: Path,
    during_pause: cabc.Callable[[], object] = lambda: None,
    reader: ProcReader = KERNEL,
) -> tuple[ProcActiveBuildDetector, list[float]]:
    """Snapshot ``table``, changing it at each pause.

    Returns
    -------
    tuple[ProcActiveBuildDetector, list[float]]
        The snapshot, and the pauses it asked for.
    """
    pauses: list[float] = []

    def pause(seconds: float) -> None:
        """Note the pause and make the change."""
        pauses.append(seconds)
        during_pause()

    detector = ProcActiveBuildDetector.snapshot(table, sleep=pause, reader=reader)
    return detector, pauses


@pytest.mark.parametrize(
    "outcome", [_finish_exiting, shutil.rmtree], ids=["ended", "reaped"]
)
def test_an_exit_that_completes_protects_nothing(
    tmp_path: Path, outcome: cabc.Callable[[Path], object]
) -> None:
    """The first look could not tell; a later one can."""
    process = _exiting(tmp_path)
    done: list[object] = []

    detector, pauses = _snapshot(
        tmp_path, lambda: done or done.append(outcome(process))
    )

    assert not detector.uncertain, "an exit that completed kept every target"
    assert pauses == [0.0], f"not settled at the first fresh look: {pauses}"


def test_a_process_seen_alive_again_is_read_afresh(tmp_path: Path) -> None:
    """``execve`` gives it a directory and arguments the first look never had."""
    table = tmp_path / "proc"
    process = _exiting(table)
    target = tmp_path / "work" / "target"
    target.mkdir(parents=True)

    def become_another_program() -> None:
        """Give the process a working directory and name the target."""
        (process / "cwd").symlink_to(tmp_path)
        (process / "cmdline").write_bytes(b"rustc\0" + os.fsencode(target) + b"\0")
        (process / "environ").write_bytes(b"")

    detector, _pauses = _snapshot(table, become_another_program)

    assert not detector.uncertain, "a readable process was left uncertain"
    assert detector.detect(target) is BuildStatus.ACTIVE, "its arguments were lost"


def test_a_retry_resolves_a_path_redirected_while_it_waited(tmp_path: Path) -> None:
    """A path the first pass resolved may name another directory by now."""
    table = tmp_path / "proc"
    deferred = _exiting(table, "200")
    old, new = tmp_path / "old", tmp_path / "new"
    for directory in (old, new):
        (directory / "output").mkdir(parents=True)
    alias = tmp_path / "alias"
    alias.symlink_to(old)
    argument = os.fsencode(alias / "output")
    first = support.write_exited(table)
    for process in (first, deferred):
        (process / "cmdline").write_bytes(b"rustc\0" + argument + b"\0")
    (first / "environ").write_bytes(b"")
    (first / "cwd").symlink_to(tmp_path)

    def redirect() -> None:
        """Point the alias elsewhere and let the deferred build be read."""
        alias.unlink()
        alias.symlink_to(new)
        (deferred / "environ").write_bytes(b"")
        (deferred / "cwd").symlink_to(tmp_path)

    detector, _pauses = _snapshot(table, redirect)

    assert not detector.uncertain, "not settled"
    target = new / "output"
    assert detector.detect(target) is BuildStatus.ACTIVE, "a stale answer was kept"


def test_a_lasting_case_stays_uncertain_within_a_small_bound(tmp_path: Path) -> None:
    """A main thread that left its workers running never settles."""
    _exiting(tmp_path)
    _exiting(tmp_path / "other", "200").rename(tmp_path / "200")

    detector, pauses = _snapshot(tmp_path)

    assert detector.uncertain, "a live worker was passed over"
    assert pauses == list(exit_retry.PAUSES), "the pauses were not shared"
    assert sum(pauses) <= 0.05, "a lasting case holds up every snapshot"


@pytest.mark.parametrize(
    "arrange",
    [
        support.write_exited,
        lambda table: (_exiting(table) / "cwd").symlink_to(table / "removed"),
    ],
    ids=["exit-already-complete", "removed-directory"],
)
def test_nothing_else_waits(
    tmp_path: Path, arrange: cabc.Callable[[Path], object]
) -> None:
    """Only a process with no ``cwd`` link and no settled answer is retried."""
    arrange(tmp_path)

    _detector, pauses = _snapshot(tmp_path)

    assert not pauses, f"the snapshot waited: {pauses}"


def test_a_snapshot_already_uncertain_does_not_wait(tmp_path: Path) -> None:
    """Waiting cannot change what another process has settled."""
    _exiting(tmp_path)
    removed = _exiting(tmp_path / "other", "200").rename(tmp_path / "200")
    (removed / "cwd").symlink_to(tmp_path / "removed")

    detector, pauses = _snapshot(tmp_path)

    assert detector.uncertain, "not uncertain"
    assert not pauses, f"the snapshot waited: {pauses}"


def _building(table: Path, *others: support.Thread) -> Path:
    """Write a live build under ``table / "work"``, its threads ready to end.

    The main thread reads as exited, as it will once the memory is gone, and
    ``others`` are the rest of its threads.

    Returns
    -------
    pathlib.Path
        The process entry.
    """
    work = table / "work" / "target"
    work.mkdir(parents=True)
    process = support.write_exited(table / "proc", *others)
    entries = {
        "cmdline": b"cargo\0build\0",
        "environ": b"",
        "statm": b"900 80 40 1 0 60 0\n",
    }
    for name, content in entries.items():
        (process / name).write_bytes(content)
    (process / "cwd").symlink_to(work.parent)
    return process


def _lose_memory(process: Path) -> None:
    """Leave what a process without memory shows."""
    (process / "cmdline").write_bytes(b"")
    (process / "statm").write_bytes(b"0 0 0 0 0 0 0\n")


def _refusing_environ(first: cabc.Callable[[], object] = lambda: None) -> ProcReader:
    """Refuse every read of an ``environ``, doing ``first`` before each.

    Returns
    -------
    ProcReader
        Reads of ``/proc`` that refuse an environment.
    """

    def refusing(path: Path) -> bytes:
        """Read, or refuse an environment.

        Returns
        -------
        bytes
            The content.

        Raises
        ------
        PermissionError
            For an ``environ``.
        """
        if path.name != "environ":
            return KERNEL.read_path(path)
        first()
        raise PermissionError(errno.EACCES, "refused")

    return KERNEL._replace(read_path=refusing)


def test_a_retry_that_settles_the_answer_ends_the_waiting(tmp_path: Path) -> None:
    """One process turns out unreadable for good, so the other cannot matter."""
    _exiting(tmp_path)
    spoiled = _exiting(tmp_path / "other", "200").rename(tmp_path / "200")

    def lose_its_directory() -> None:
        """Give one a working directory that has been removed."""
        if not (spoiled / "cwd").is_symlink():
            (spoiled / "cwd").symlink_to(tmp_path / "removed")

    detector, pauses = _snapshot(tmp_path, lose_its_directory)

    assert detector.uncertain, "not uncertain"
    assert pauses == [0.0], f"waited for what could not matter: {pauses}"


@pytest.mark.parametrize("workers", [0, 1], ids=["alone", "worker-ends"])
def test_a_build_that_has_lost_its_memory_is_read_again(
    tmp_path: Path, workers: int
) -> None:
    """``do_exit()`` drops the memory before the directory and the files.

    Once every thread has ended, the process holds nothing, whatever its
    directory still reads.
    """
    process = _building(tmp_path, *[support.Thread()] * workers)
    reader = _refusing_environ(lambda: _lose_memory(process))

    def end_workers() -> None:
        """Have any worker show that it is exiting."""
        if workers:
            _finish_exiting(process)

    detector, pauses = _snapshot(process.parent, end_workers, reader)

    assert not detector.uncertain, "an exit under way kept every target"
    assert pauses == [0.0], f"not settled at the first fresh look: {pauses}"
    target = tmp_path / "work" / "target"
    assert detector.detect(target) is BuildStatus.FREE, "an ended build held on"


@pytest.mark.parametrize(
    ("refused", "judged"),
    [(True, True), (False, True), (True, False)],
    ids=["refused", "read-as-root", "worker-unjudged"],
)
def test_an_empty_command_line_is_not_taken_from_a_leader_with_live_workers(
    tmp_path: Path, *, refused: bool, judged: bool
) -> None:
    """The workers hold the arguments the main thread no longer shows."""
    process = _building(tmp_path, support.Thread())
    _lose_memory(process)
    (process / "environ").write_bytes(b"")
    if not judged:
        worker = next(t for t in (process / "task").iterdir() if t.name != support.PID)
        (worker / "stat").write_bytes(b"unreadable\n")
    reader = _refusing_environ() if refused else KERNEL

    detector, pauses = _snapshot(process.parent, reader=reader)

    assert detector.uncertain, "arguments never read were taken for none"
    assert pauses == list(exit_retry.PAUSES), f"not given the bound: {pauses}"


def test_a_reading_finished_before_the_memory_went_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Arguments and environment were both read: nothing was missed."""
    process = _building(tmp_path, support.Thread())

    def read_then_exit(path: Path) -> bytes:
        """Lose the memory once ``environ`` has been read.

        Returns
        -------
        bytes
            What the file held.
        """
        content = KERNEL.read_path(path)
        if path.name == "environ":
            _lose_memory(process)
        return content

    reader = KERNEL._replace(read_path=read_then_exit)

    detector, pauses = _snapshot(process.parent, reader=reader)

    assert not detector.uncertain, "a complete reading was thrown away"
    assert not pauses, f"the snapshot waited: {pauses}"
    target = tmp_path / "work" / "target"
    assert detector.detect(target) is BuildStatus.ACTIVE, "its directory was lost"


def test_a_live_build_that_refuses_its_environment_stays_uncertain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A process that is not dumpable still has its memory: no wait for it."""
    process = _building(tmp_path)
    detector, pauses = _snapshot(process.parent, reader=_refusing_environ())

    assert detector.uncertain, "a refused environment was taken for an exit"
    assert not pauses, f"the snapshot waited: {pauses}"


@pytest.mark.parametrize(
    "statm",
    [None, b"", b"not a count\n"],
    ids=["unreadable", "empty", "malformed"],
)
def test_an_empty_command_line_beside_unreadable_memory_is_not_an_execve(
    tmp_path: Path, statm: bytes | None
) -> None:
    """Nothing shows the process still has its memory."""
    process = _building(tmp_path)
    (process / "cmdline").write_bytes(b"")
    if statm is None:
        (process / "statm").unlink()
    else:
        (process / "statm").write_bytes(statm)
    detector, _pauses = _snapshot(process.parent, reader=_refusing_environ())

    assert detector.uncertain, "an unread memory was taken for an execve"
