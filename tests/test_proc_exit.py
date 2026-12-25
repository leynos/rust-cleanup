"""An exited build process holds nothing; anything less certain protects.

The kernel keeps an exited process until its parent reaps it. Its ``comm`` is
still readable and its ``cwd`` link is gone, which the detector once reported
as uncertainty about every target.
"""

import os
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
    uncertain_snapshot,
    write_exited,
)

from rust_cleanup import active_build, proc_exit
from rust_cleanup.active_build import ProcInspectionError

if typ.TYPE_CHECKING:
    import collections.abc as cabc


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

    assert not uncertain_snapshot(tmp_path), (
        "an exited process made the snapshot uncertain"
    )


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
def test_one_thread_that_may_still_run_keeps_ituncertain(
    others: list[Thread],
) -> None:
    """Certainty needs every thread dead or on its way out."""
    with tempfile.TemporaryDirectory() as directory:
        write_exited(Path(directory), *others)

        expected = not all(thread.has_ended for thread in others)

        assert uncertain_snapshot(Path(directory)) is expected, f"misjudged {others!r}"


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
def test_what_cannot_be_established_staysuncertain(
    tmp_path: Path, damage: cabc.Callable[[Path], object]
) -> None:
    """A deleted directory, or anything unreadable or malformed, protects."""
    process = write_exited(tmp_path, Thread(private=KILL_MASK))
    assert not uncertain_snapshot(tmp_path), (
        "the undamaged process was not judged exited"
    )

    damage(process)

    assert uncertain_snapshot(tmp_path), "an unestablished process was called gone"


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


def test_a_cwd_that_may_not_be_read_staysuncertain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another user's build is refused its link, which proves nothing."""
    write_exited(tmp_path)
    monkeypatch.setattr(os, "readlink", _failing(PermissionError(), []))

    assert uncertain_snapshot(tmp_path), "a refused link was taken for an exit"


def test_a_process_reaped_before_its_name_is_read_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pid that no longer exists holds nothing, whatever the read said."""
    process = write_exited(tmp_path)
    ran: list[Path] = []

    failing = _failing(ProcessLookupError(), ran, process)
    monkeypatch.setattr(Path, "read_bytes", failing)

    assert not uncertain_snapshot(tmp_path), (
        "a reaped process made the snapshot uncertain"
    )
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

    assert uncertain_snapshot(tmp_path) is not gone, (
        "the entry's presence was not judged"
    )
    assert ran == [process], "the inspection was not made to fail"


def test_a_process_reaped_while_it_is_judged_has_ended(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its ``stat`` going away between the link and the threads is an exit."""
    process = write_exited(tmp_path, Thread())
    ran: list[Path] = []

    failing = _failing(FileNotFoundError(), ran, process)
    monkeypatch.setattr(os, "readlink", failing)

    assert proc_exit.has_ended(process), "a reaped process was not judged ended"
    assert ran == ["cwd"], "the link was not read"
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
