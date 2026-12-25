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
    ZOMBIE,
    Thread,
    stat_line,
    write_exited,
    write_thread,
)

from rust_cleanup import active_build, proc_exit
from rust_cleanup.active_build import ProcActiveBuildDetector, ProcInspectionError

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
        lambda process: (process / "task" / "124" / "status").write_text("SigPnd:\n"),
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
        "empty-mask",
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


def _failing(
    error: BaseException, ran: list[Path], removing: Path | None = None
) -> cabc.Callable[..., typ.NoReturn]:
    """Return a stand-in for a read that fails with ``error``.

    Each call is noted in ``ran``, and first removes ``removing``, as a process
    going away during the read would.

    Returns
    -------
    collections.abc.Callable
        The stand-in.
    """

    def fail(path: Path, *_args: object, **_kwargs: object) -> typ.NoReturn:
        """Note the call, remove the entry if asked, and fail."""
        ran.append(path)
        if removing is not None:
            shutil.rmtree(removing)
        raise error

    return fail


def test_a_cwd_that_may_not_be_read_stays_uncertain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another user's build is refused its link, which proves nothing."""
    write_exited(tmp_path)
    monkeypatch.setattr(Path, "readlink", _failing(PermissionError(), []))

    assert _uncertain(tmp_path), "a refused link was taken for an exit"


@pytest.mark.parametrize(
    ("change", "uncertain"),
    [
        (lambda _process: None, False),
        (
            lambda process: (
                write_thread(process / "task" / "200", Thread()),
                (process / "stat").write_text(stat_line(ZOMBIE, threads=2)),
            ),
            True,
        ),
        (
            lambda process: (process / "stat").write_text(stat_line(ZOMBIE, start=101)),
            True,
        ),
        (
            lambda process: write_thread(process / "task" / PID, ZOMBIE, start=200),
            True,
        ),
        (
            lambda process: (process / "stat").write_text(stat_line(ZOMBIE, threads=0)),
            True,
        ),
    ],
    ids=["unchanged", "new-thread", "reused-pid", "reused-tid", "no-threads"],
)
def test_a_change_while_the_threads_are_read_is_noticed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: cabc.Callable[[Path], object],
    *,
    uncertain: bool,
) -> None:
    """A thread that appears, or an id given to another, protects."""
    process = write_exited(tmp_path)
    _after_the_listing(monkeypatch, lambda: change(process))

    assert _uncertain(tmp_path) is uncertain, "the change was not judged"


def _after_the_listing(
    monkeypatch: pytest.MonkeyPatch,
    change: cabc.Callable[[], object],
    unlisted: frozenset[str] = frozenset(),
) -> None:
    """Have the process change once its threads are listed and judged.

    ``unlisted`` threads exist but are left out of the listing, as the kernel
    leaves out those after a thread that went away while it was listing.
    ``change`` runs just before the thread count is read.
    """
    list_threads = proc_exit._thread_ids
    read_stat = proc_exit._read_stat
    reads: list[Path] = []

    def read(entry: Path) -> proc_exit._Stat:
        """Change the process before the second read of its own ``stat``.

        Returns
        -------
        proc_exit._Stat
            The fields read.
        """
        if entry.name == PID and entry.parent.name != "task":
            reads.append(entry)
            if len(reads) == 2:
                change()
        return read_stat(entry)

    monkeypatch.setattr(proc_exit, "_read_stat", read)
    monkeypatch.setattr(
        proc_exit, "_thread_ids", lambda entry: list_threads(entry) - unlisted
    )


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["listed", "departed", "unlisted"]),
            st.sampled_from([Thread(), Thread(flags=PF_EXITING), ZOMBIE]),
        ),
        max_size=5,
    )
)
def test_a_departure_never_hides_a_thread_the_listing_missed(
    threads: list[tuple[str, Thread]],
) -> None:
    """Every thread still counted must be one that was seen to have ended."""
    with (
        tempfile.TemporaryDirectory() as directory,
        pytest.MonkeyPatch.context() as monkeypatch,
    ):
        process = write_exited(Path(directory), *(thread for _, thread in threads))
        names = {
            str(int(PID) + offset): where
            for offset, (where, _) in enumerate(threads, start=1)
        }
        departed = [tid for tid, where in names.items() if where == "departed"]
        unlisted = frozenset(t for t, where in names.items() if where == "unlisted")

        def depart() -> None:
            """Reap the departing threads and count those that remain."""
            for tid in departed:
                shutil.rmtree(process / "task" / tid)
            remaining = 1 + len(threads) - len(departed)
            (process / "stat").write_text(stat_line(ZOMBIE, threads=remaining))

        _after_the_listing(monkeypatch, depart, unlisted)
        live = any(
            where != "departed" and not thread.has_ended for where, thread in threads
        )

        uncertain = _uncertain(Path(directory))

    assert uncertain is (live or bool(unlisted)), f"misjudged {threads!r}"


def test_a_thread_gone_before_it_is_judged_leaves_the_rest_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A departure alone does not make the process uncertain."""
    write_exited(tmp_path, Thread(flags=PF_EXITING))
    list_threads = proc_exit._thread_ids
    monkeypatch.setattr(
        proc_exit, "_thread_ids", lambda entry: list_threads(entry) | {"999"}
    )

    assert not _uncertain(tmp_path), "a departed thread was held against the rest"


def test_a_process_reaped_before_its_name_is_read_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pid that no longer exists holds nothing, whatever the read said."""
    process = write_exited(tmp_path)
    ran: list[Path] = []

    failing = _failing(ProcessLookupError(), ran, process)
    monkeypatch.setattr(Path, "read_bytes", failing)

    assert not _uncertain(tmp_path), "a reaped process made the snapshot uncertain"
    assert ran == [process / "comm"], "the read was not the one made to fail"
    assert not process.exists(), "the entry was left"


@pytest.mark.parametrize("gone", [False, True], ids=["present", "gone"])
def test_a_failed_inspection_is_forgiven_only_once_the_entry_has_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, gone: bool
) -> None:
    """The detector keeps its uncertainty while the process is still there."""
    process = write_exited(tmp_path)
    ran: list[Path] = []

    failing = _failing(ProcInspectionError(), ran, process if gone else None)
    monkeypatch.setattr(active_build, "read_process_command", failing)

    assert _uncertain(tmp_path) is not gone, "the entry's presence was not judged"
    assert ran == [process], "the inspection was not made to fail"


def test_a_process_reaped_while_it_is_judged_has_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its ``stat`` going away between the link and the threads is an exit."""
    process = write_exited(tmp_path, Thread())
    ran: list[Path] = []

    failing = _failing(FileNotFoundError(), ran, process)
    monkeypatch.setattr(Path, "readlink", failing)

    assert proc_exit.has_ended(process), "a reaped process was not judged ended"
    assert ran == [process / "cwd"], "the link was not read"
    assert not process.exists(), "the entry was left"


@pytest.mark.parametrize(
    ("failure", "reaped"),
    [(None, False), (FileNotFoundError, True), (PermissionError, False)],
    ids=["present", "missing", "refused"],
)
def test_only_an_absent_entry_is_reaped(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: type[OSError] | None,
    *,
    reaped: bool,
) -> None:
    """A refused lookup says nothing about whether the process has gone."""
    process = write_exited(tmp_path)

    if failure is not None:
        monkeypatch.setattr(Path, "stat", _failing(failure(), []))

    assert proc_exit.is_reaped(process) is reaped, "the lookup was misjudged"
