"""What changes while a process is judged must not make it look exited.

Threads appear, leave and are taken over between one read and the next. Each
change is made at a chosen read, through the reader that judging takes.
"""

import shutil
import tempfile
import typing as typ
from pathlib import Path

import proc_exit_support as support
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.proc_exit import Liveness, judge_process
from rust_cleanup.proc_reader import KERNEL, ProcReader

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LIVE = support.Thread(state="S")


def _write_leader(process: Path, leader: support.Thread) -> None:
    """Replace the main thread's entry, keeping its directory and start time."""
    support.write_thread(process / "task" / support.PID, leader)


def _remade(directory: Path, make: cabc.Callable[[], object]) -> None:
    """Put another entry where ``directory`` was, under the same name."""
    aside = directory.with_name(f"{directory.name}.old")
    directory.rename(aside)
    shutil.rmtree(aside)
    make()


def _tid_remade(process: Path, thread: support.Thread) -> None:
    """Give the leader's id to ``thread``, with the same start time."""
    leader = process / "task" / support.PID
    _remade(leader, lambda: support.write_thread(leader, thread))


def _pid_remade(process: Path, leader: support.Thread) -> None:
    """Give the process's id to another, with the same start time."""
    _remade(process, lambda: support.write_exited(process.parent, leader=leader))


def _report(process: Path, leader: support.Thread, threads: int) -> None:
    """Rewrite the process's own ``stat``."""
    line = support.stat_line(leader, threads=threads)
    (process / "stat").write_text(line, encoding="utf-8")


def _new_thread(process: Path) -> None:
    """Start a thread the listing has not seen."""
    support.write_thread(process / "task" / "200", support.Thread())
    _report(process, support.ZOMBIE, 2)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda _process: None, Liveness.ENDED),
        (_new_thread, Liveness.UNKNOWN),
        # execve in another thread gives it the leader's id and start time.
        (lambda process: _write_leader(process, LIVE), Liveness.RUNNING),
        (lambda process: _tid_remade(process, support.ZOMBIE), Liveness.UNKNOWN),
        (lambda process: _tid_remade(process, LIVE), Liveness.UNKNOWN),
        (lambda process: _pid_remade(process, support.ZOMBIE), Liveness.UNKNOWN),
        (lambda process: _pid_remade(process, LIVE), Liveness.UNKNOWN),
        (lambda process: _report(process, support.ZOMBIE, 0), Liveness.UNKNOWN),
    ],
    ids=[
        "unchanged",
        "new-thread",
        "leader-taken-over",
        "same-tid-ended",
        "same-tid-live",
        "same-pid-ended",
        "same-pid-live",
        "no-threads",
    ],
)
def test_a_change_while_the_threads_are_read_is_noticed(
    tmp_path: Path,
    change: cabc.Callable[[Path], object],
    expected: Liveness,
) -> None:
    """A thread that appears, or an id given to another, protects."""
    process = support.write_exited(tmp_path)
    reader, _counts = support.around_the_counts(first=lambda: change(process))

    assert judge_process(process, reader) is expected, "the change was not judged"


def _two_at_the_second_count(
    process: Path, reader: ProcReader = KERNEL
) -> tuple[ProcReader, list[int]]:
    """Have ``process`` report two threads by the time of the second count.

    Returns
    -------
    tuple[ProcReader, list[int]]
        The reader, and the counts it read.
    """
    return support.around_the_counts(
        second=lambda: _report(process, support.ZOMBIE, 2), reader=reader
    )


def test_a_thread_started_before_the_last_count_is_noticed(tmp_path: Path) -> None:
    """A thread the listing missed may exec, start another, and exit unseen."""
    process = support.write_exited(tmp_path)
    reader, counts = _two_at_the_second_count(process)

    assert judge_process(process, reader) is Liveness.UNKNOWN, "it was not counted"
    assert counts == [1, 2], "the threads were not counted twice"


def test_a_departure_before_the_last_count_hides_nothing(tmp_path: Path) -> None:
    """The first count still shows the thread the listing missed."""
    exiting = support.Thread(flags=support.PF_EXITING)
    process = support.write_exited(tmp_path, exiting, support.Thread())
    listing = support.listing_without(frozenset({"125"}))
    reader, counts = _two_at_the_second_count(process, listing)

    assert judge_process(process, reader) is Liveness.UNKNOWN, "it was hidden"
    assert counts == [3], "the first count did not settle it"


def test_a_leader_taken_over_is_not_made_up_for_by_another_thread(
    tmp_path: Path,
) -> None:
    """One thread still ended cannot stand in for one now running."""
    exiting = support.Thread(flags=support.PF_EXITING)
    process = support.write_exited(tmp_path, exiting)

    def taken_over() -> None:
        """Give the leader a running thread, now the only one counted."""
        _write_leader(process, LIVE)
        _report(process, LIVE, 1)

    reader, _counts = support.around_the_counts(first=taken_over)

    assert judge_process(process, reader) is Liveness.RUNNING, "it was overlooked"


def _ids_of(threads: list[tuple[str, support.Thread]], kind: str) -> list[str]:
    """Return the ids ``write_exited`` gives the threads of one ``kind``.

    Returns
    -------
    list[str]
        Their ids.
    """
    return [
        str(int(support.PID) + offset)
        for offset, (where, _) in enumerate(threads, start=1)
        if where == kind
    ]


# Each example writes files, whose speed is the disk's business.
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
    with tempfile.TemporaryDirectory() as directory:
        others = (thread for _, thread in threads)
        process = support.write_exited(Path(directory), *others)
        departed = _ids_of(threads, "departed")
        unlisted = frozenset(_ids_of(threads, "unlisted"))

        def depart() -> None:
            """Reap the departing threads and count those that remain."""
            for tid in departed:
                shutil.rmtree(process / "task" / tid)
            _report(process, support.ZOMBIE, 1 + len(threads) - len(departed))

        listing = support.listing_without(unlisted)
        reader, _counts = support.around_the_counts(first=depart, reader=listing)
        # A listed thread seen running settles it, even if it would then go.
        seen_live = any(
            where != "unlisted" and not thread.has_ended for where, thread in threads
        )

        judged = judge_process(process, reader)

    expected = Liveness.UNKNOWN if unlisted else Liveness.ENDED
    assert judged is (Liveness.RUNNING if seen_live else expected), f"{threads!r}"


def test_a_thread_gone_before_it_is_judged_leaves_the_rest_counted(
    tmp_path: Path,
) -> None:
    """A departure alone does not make the process uncertain."""
    exiting = support.Thread(flags=support.PF_EXITING)
    process = support.write_exited(tmp_path, exiting)
    reader = KERNEL._replace(
        list_directory=lambda entry: [*KERNEL.list_directory(entry), "999"]
    )

    assert judge_process(process, reader) is Liveness.ENDED, "a departure was held"
