"""An exited build process holds nothing; anything less certain protects.

The kernel keeps an exited process until its parent reaps it. Its ``comm`` is
still readable and its ``cwd`` link is gone, which the detector once reported
as uncertainty about every target.
"""

import shutil
import tempfile
import typing as typ
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from proc_exit_support import (
    KILL_MASK,
    PF_EXITING,
    PID,
    Thread,
    stat_line,
    write_exited,
    write_thread,
)

from rust_cleanup import proc_exit
from rust_cleanup.active_build import ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _uncertain(proc_root: Path) -> bool:
    """Return whether a snapshot of ``proc_root`` is uncertain.

    Returns
    -------
    bool
        The detector's verdict.
    """
    return ProcActiveBuildDetector.snapshot(proc_root).uncertain


@pytest.mark.parametrize(
    "others",
    [
        (),
        (Thread(flags=PF_EXITING), Thread(state="X")),
        (Thread(private=KILL_MASK),),
        (Thread(state="D", shared=KILL_MASK),),
    ],
    ids=["zombie", "exiting", "kill-pending", "kill-shared"],
)
def test_an_exited_process_protects_nothing(
    tmp_path: Path, others: tuple[Thread, ...]
) -> None:
    """No thread can run again, so the process holds no output."""
    write_exited(tmp_path, *others)

    assert not _uncertain(tmp_path), "an exited process made the snapshot uncertain"


# Each example writes files, whose speed is the disk's business.
@settings(deadline=None)
@given(
    st.lists(
        st.builds(
            Thread,
            state=st.sampled_from("RSDTtIZX"),
            flags=st.sampled_from([0, PF_EXITING, 0x400040, 0x400044]),
            private=st.sampled_from([0, KILL_MASK, KILL_MASK >> 1]),
            shared=st.sampled_from([0, KILL_MASK, KILL_MASK << 1]),
        ),
        max_size=5,
    )
)
def test_one_thread_that_may_still_run_keeps_it_uncertain(
    others: list[Thread],
) -> None:
    """Certainty needs every thread dead or on its way out."""
    with tempfile.TemporaryDirectory() as directory:
        write_exited(Path(directory), *others)

        expected = not all(thread.has_ended for thread in others)

        assert _uncertain(Path(directory)) is expected, f"misjudged {others!r}"


@pytest.mark.parametrize(
    "damage",
    [
        lambda process: (process / "cwd").symlink_to(process / "removed"),
        lambda process: (process / "stat").unlink(),
        lambda process: (process / "stat").write_text("123 (cargo) Z\n"),
        lambda process: shutil.rmtree(process / "task"),
        lambda process: (process / "task" / PID / "stat").write_text("nonsense"),
        lambda process: (process / "task" / "124" / "status").write_text(
            "SigPnd:\tnone\n"
        ),
        lambda process: (process / "stat").write_text(
            stat_line(Thread(state="Z"), threads=3)
        ),
    ],
    ids=[
        "deleted-cwd",
        "no-stat",
        "short-stat",
        "no-task-directory",
        "malformed-thread",
        "malformed-status",
        "thread-not-listed",
    ],
)
def test_what_cannot_be_established_stays_uncertain(
    tmp_path: Path, damage: cabc.Callable[[Path], object]
) -> None:
    """A deleted directory, or anything unreadable or malformed, protects."""
    process = write_exited(tmp_path, Thread(private=KILL_MASK))
    assert not _uncertain(tmp_path), "the undamaged process was not judged exited"

    damage(process)

    assert _uncertain(tmp_path), "an unestablished process was called gone"


def test_a_cwd_that_may_not_be_read_stays_uncertain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another user's build is refused its link, which proves nothing."""
    write_exited(tmp_path)

    def refuse(_path: Path) -> Path:
        """Refuse the read, as the kernel refuses another user.

        Raises
        ------
        PermissionError
            Always.
        """
        raise PermissionError

    monkeypatch.setattr(Path, "readlink", refuse)

    assert _uncertain(tmp_path), "a refused link was taken for an exit"


@pytest.mark.parametrize(
    ("change", "uncertain"),
    [
        (lambda _process: None, False),
        (lambda process: write_thread(process / "task" / "200", Thread()), True),
        (
            lambda process: (process / "stat").write_text(
                stat_line(Thread(state="Z"), start=101)
            ),
            True,
        ),
    ],
    ids=["unchanged", "new-thread", "reused-pid"],
)
def test_a_change_while_the_threads_are_read_is_noticed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: cabc.Callable[[Path], object],
    *,
    uncertain: bool,
) -> None:
    """A thread that appears, or a pid given to another, protects."""
    process = write_exited(tmp_path)
    list_threads = proc_exit._thread_ids
    listed: list[None] = []

    def list_then_change(entry: Path) -> frozenset[str]:
        """List the threads, changing the process after the first listing.

        Returns
        -------
        frozenset[str]
            The thread ids.
        """
        found = list_threads(entry)
        if not listed:
            listed.append(None)
            change(process)
        return found

    monkeypatch.setattr(proc_exit, "_thread_ids", list_then_change)

    assert _uncertain(tmp_path) is uncertain, "the change was not judged"


def test_a_process_reaped_during_inspection_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pid that no longer exists holds nothing, whatever the read said."""
    process = write_exited(tmp_path)

    def reaped(*_args: object, **_kwargs: object) -> str:
        """Remove the entry, then fail as a read of it would.

        Raises
        ------
        ProcessLookupError
            Always.
        """
        shutil.rmtree(process)
        raise ProcessLookupError

    monkeypatch.setattr(Path, "read_text", reaped)

    assert not _uncertain(tmp_path), "a reaped process made the snapshot uncertain"
