"""A build caught in the middle of exiting is looked at again.

Its ``cwd`` link goes before every thread of it shows as ending, and for a few
milliseconds nothing can say that it has. Each case changes the process table
while the snapshot waits.
"""

import os
import shutil
import typing as typ
from pathlib import Path
from unittest import mock

import proc_exit_support as support
import pytest

from rust_cleanup import exit_retry
from rust_cleanup.active_build import BuildStatus, ProcActiveBuildDetector
from rust_cleanup.proc_exit import KERNEL

if typ.TYPE_CHECKING:
    import collections.abc as cabc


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
    table: Path, during_pause: cabc.Callable[[], object] = lambda: None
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

    return ProcActiveBuildDetector.snapshot(table, sleep=pause), pauses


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


@pytest.mark.parametrize(
    ("failure", "absent"),
    [(FileNotFoundError, True), (PermissionError, False), (None, False)],
    ids=["no-link", "refused", "linked"],
)
def test_only_a_missing_link_counts_as_missing(
    tmp_path: Path, failure: type[OSError] | None, *, absent: bool
) -> None:
    """A refused read says nothing, and the descriptor is closed either way."""
    process = support.write_exited(tmp_path)
    held = len(list(Path("/proc/self/fd").iterdir()))

    read_link = mock.Mock(side_effect=failure, return_value="/")
    reader = KERNEL._replace(read_link=read_link)

    assert exit_retry.lacks_cwd_link(process, reader) is absent, "misread"
    assert len(list(Path("/proc/self/fd").iterdir())) == held, "left open"
