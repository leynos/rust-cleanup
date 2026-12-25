"""What changes while a process is judged must not make it look exited.

Threads appear, leave and are taken over between one read and the next, and a
descriptor table can fill. Each change is made at a chosen read.
"""

import errno
import os
import shutil
import tempfile
import typing as typ
from pathlib import Path

import proc_exit_support as support
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup import proc_exit

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _write_leader(process: Path, leader: support.Thread) -> None:
    """Replace the main thread's entry, keeping its directory and start time."""
    support.write_thread(process / "task" / support.PID, leader)


def _remade(directory: Path, make: cabc.Callable[[], object]) -> None:
    """Put another entry where ``directory`` was, under the same name."""
    directory.rename(directory.with_name(f"{directory.name}.old"))
    shutil.rmtree(directory.with_name(f"{directory.name}.old"))
    make()


@pytest.mark.parametrize(
    ("change", "uncertain"),
    [
        (lambda _process: None, False),
        (
            lambda process: (
                support.write_thread(process / "task" / "200", support.Thread()),
                (process / "stat").write_text(
                    support.stat_line(support.ZOMBIE, threads=2)
                ),
            ),
            True,
        ),
        # execve in another thread gives it the leader's id and start time.
        (lambda process: _write_leader(process, support.Thread(state="S")), True),
        (
            lambda process: _remade(
                process / "task" / support.PID,
                lambda: support.write_thread(
                    process / "task" / support.PID, support.ZOMBIE
                ),
            ),
            True,
        ),
        (
            lambda process: _remade(
                process, lambda: support.write_exited(process.parent)
            ),
            True,
        ),
        (
            lambda process: (process / "stat").write_text(
                support.stat_line(support.ZOMBIE, threads=0)
            ),
            True,
        ),
    ],
    ids=[
        "unchanged",
        "new-thread",
        "leader-taken-over",
        "same-tid-replacement",
        "same-pid-replacement",
        "no-threads",
    ],
)
def test_a_change_while_the_threads_are_read_is_noticed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: cabc.Callable[[Path], object],
    *,
    uncertain: bool,
) -> None:
    """A thread that appears, or an id given to another, protects."""
    process = support.write_exited(tmp_path)
    support.after_the_listing(monkeypatch, lambda: change(process))

    assert support.uncertain_snapshot(tmp_path) is uncertain, (
        "the change was not judged"
    )


def _two_at_the_second_count(
    monkeypatch: pytest.MonkeyPatch, process: Path
) -> list[int]:
    """Have ``process`` report two threads by the time of the second count.

    Returns
    -------
    list[int]
        The counts read, filled in as they are made.
    """
    return support.around_the_counts(
        monkeypatch,
        second=lambda: (process / "stat").write_text(
            support.stat_line(support.ZOMBIE, threads=2)
        ),
    )


def test_a_thread_started_before_the_last_count_is_noticed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A thread the listing missed may exec, start another, and exit unseen."""
    process = support.write_exited(tmp_path)
    counts = _two_at_the_second_count(monkeypatch, process)

    assert support.uncertain_snapshot(tmp_path), "the new thread was not counted"
    assert counts == [1, 2], "the threads were not counted twice"


def test_a_departure_before_the_last_count_hides_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first count still shows the thread the listing missed."""
    process = support.write_exited(
        tmp_path, support.Thread(flags=support.PF_EXITING), support.Thread()
    )
    list_threads = proc_exit._thread_ids
    monkeypatch.setattr(
        proc_exit, "_thread_ids", lambda entry: list_threads(entry) - {"125"}
    )
    counts = _two_at_the_second_count(monkeypatch, process)

    assert support.uncertain_snapshot(tmp_path), "the unlisted thread was hidden"
    assert counts == [3], "the first count did not settle it"


def test_a_leader_taken_over_is_not_made_up_for_by_another_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One thread still ended cannot stand in for one now running."""
    process = support.write_exited(tmp_path, support.Thread(flags=support.PF_EXITING))

    def taken_over() -> None:
        """Give the leader a running thread, now the only one counted."""
        _write_leader(process, support.Thread(state="S"))
        (process / "stat").write_text(
            support.stat_line(support.Thread(state="S"), threads=1)
        )

    support.around_the_counts(monkeypatch, first=taken_over)

    assert support.uncertain_snapshot(tmp_path), "the running leader was overlooked"


def _open_descriptors() -> int:
    """Return how many descriptors this process holds.

    Returns
    -------
    int
        The number of entries in its descriptor table.
    """
    return len(list(Path("/proc/self/fd").iterdir()))


@pytest.mark.parametrize(
    "refused",
    ["123", "task", "task/124", "stat", "status"],
)
def test_a_descriptor_that_cannot_be_opened_is_uncertain_not_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refused: str
) -> None:
    """Running out of descriptors says nothing about whether it has ended."""
    process = support.write_exited(tmp_path, support.Thread(private=support.KILL_MASK))
    assert proc_exit.has_ended(process), "the undamaged process had not ended"
    real = os.open
    failed: list[str] = []

    def exhausted(path: str | Path, flags: int, *, dir_fd: int | None = None) -> int:
        """Refuse the one name, as a full descriptor table would.

        Returns
        -------
        int
            The descriptor, for every other name.

        Raises
        ------
        OSError
            With ``EMFILE``, for the refused name.
        """
        if str(path) in {refused, str(process.parent / refused)}:
            failed.append(refused)
            raise OSError(errno.EMFILE, "Too many open files")
        return real(path, flags, dir_fd=dir_fd)

    held = _open_descriptors()
    monkeypatch.setattr(os, "open", exhausted)

    ended = proc_exit.has_ended(process)

    assert not ended, "an unopened entry was taken for gone"
    assert failed, "nothing was refused"
    assert _open_descriptors() == held, "a descriptor was left open"


@pytest.mark.parametrize(
    "others",
    [(), (support.Thread(flags=support.PF_EXITING),), (support.Thread(),)],
    ids=["ended", "two-ended", "live"],
)
def test_no_descriptor_is_left_open(
    tmp_path: Path, others: tuple[support.Thread, ...]
) -> None:
    """Every answer closes what it opened."""
    process = support.write_exited(tmp_path, *others)
    held = _open_descriptors()

    proc_exit.has_ended(process)

    assert _open_descriptors() == held, "a descriptor was left open"


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["listed", "departed", "unlisted"]),
            st.sampled_from([
                support.Thread(),
                support.Thread(flags=support.PF_EXITING),
                support.ZOMBIE,
            ]),
        ),
        max_size=5,
    )
)
def test_a_departure_never_hides_a_thread_the_listing_missed(
    threads: list[tuple[str, support.Thread]],
) -> None:
    """Every thread still counted must be one that was seen to have ended."""
    with (
        tempfile.TemporaryDirectory() as directory,
        pytest.MonkeyPatch.context() as monkeypatch,
    ):
        process = support.write_exited(
            Path(directory), *(thread for _, thread in threads)
        )
        names = {
            str(int(support.PID) + offset): where
            for offset, (where, _) in enumerate(threads, start=1)
        }
        departed = [tid for tid, where in names.items() if where == "departed"]
        unlisted = frozenset(t for t, where in names.items() if where == "unlisted")

        def depart() -> None:
            """Reap the departing threads and count those that remain."""
            for tid in departed:
                shutil.rmtree(process / "task" / tid)
            remaining = 1 + len(threads) - len(departed)
            (process / "stat").write_text(
                support.stat_line(support.ZOMBIE, threads=remaining)
            )

        support.after_the_listing(monkeypatch, depart, unlisted)
        # A listed thread seen running protects, even if it then goes.
        seen_live = any(not thread.has_ended for _, thread in threads)

        uncertain = support.uncertain_snapshot(Path(directory))

    assert uncertain is (seen_live or bool(unlisted)), f"misjudged {threads!r}"


def test_a_thread_gone_before_it_is_judged_leaves_the_rest_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A departure alone does not make the process uncertain."""
    support.write_exited(tmp_path, support.Thread(flags=support.PF_EXITING))
    list_threads = proc_exit._thread_ids
    monkeypatch.setattr(
        proc_exit, "_thread_ids", lambda entry: list_threads(entry) | {"999"}
    )

    assert not support.uncertain_snapshot(tmp_path), (
        "a departed thread was held against the rest"
    )
