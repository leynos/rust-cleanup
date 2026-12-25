"""What holds for any thread states and retry orders, and what is reported."""

import tempfile
import time
import typing as typ
from pathlib import Path

import proc_exit_support as support
import pytest
from conftest import RecordingSink, build_run
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup import exit_retry
from rust_cleanup.active_build import ProcActiveBuildDetector, inspect_active_builds
from rust_cleanup.observability import EventEmitter
from rust_cleanup.proc_exit import Liveness, judge_process_without_memory
from rust_cleanup.sweep_telemetry import SweepTrace

if typ.TYPE_CHECKING:
    import collections.abc as cabc

THREADS = st.builds(
    support.Thread,
    state=st.sampled_from("RSDTtIZX"),
    flags=st.sampled_from([0, support.PF_EXITING, 0x400040, 0x400044]),
    private=st.sampled_from([0, support.KILL_MASK, support.KILL_MASK >> 1]),
    shared=st.sampled_from([0, support.KILL_MASK, support.KILL_MASK << 1]),
)


# Each example writes files, whose speed is the disk's business.
@settings(deadline=None)
@given(leader=THREADS, others=st.lists(THREADS, max_size=5), linked=st.booleans())
def test_without_memory_only_the_threads_decide(
    leader: support.Thread, others: list[support.Thread], *, linked: bool
) -> None:
    """``ENDED`` exactly when every thread has, whatever ``cwd`` reads."""
    with tempfile.TemporaryDirectory() as directory:
        process = support.write_exited(Path(directory), *others, leader=leader)
        if linked:
            (process / "cwd").symlink_to(directory)

        judged = judge_process_without_memory(process)

    ended = all(thread.has_ended for thread in (leader, *others))
    assert (judged is Liveness.ENDED) is ended, f"misjudged {leader!r} {others!r}"


@given(
    st.lists(st.integers(min_value=1, max_value=7), max_size=6),
    st.integers(min_value=0, max_value=6),
)
def test_retries_only_drop_processes_and_stop_within_the_pauses(
    looks_needed: list[int], decided_after: int
) -> None:
    """Each process settles after its own number of looks, or never in time.

    The answer is decided by something else after ``decided_after`` rounds.
    """
    left = {Path(str(number)): needed for number, needed in enumerate(looks_needed)}
    pauses: list[float] = []
    rounds: list[list[Path]] = []

    def new_look() -> cabc.Callable[[Path], bool]:
        """Start a round.

        Returns
        -------
        collections.abc.Callable[[pathlib.Path], bool]
            Counts one look at a process.
        """
        seen: list[Path] = []
        rounds.append(seen)

        def look(process: Path) -> bool:
            """Note the look.

            Returns
            -------
            bool
                Whether the process needs another.
            """
            seen.append(process)
            left[process] -= 1
            return left[process] > 0

        return look

    retried = exit_retry.settle(
        list(left), new_look, pauses.append, lambda: len(rounds) >= decided_after
    )

    assert pauses == list(exit_retry.PAUSES[: len(rounds)]), "not the pauses"
    assert sum(pauses) <= 0.03, "waited too long"
    for earlier, later in zip([list(left), *rounds], rounds, strict=False):
        assert [p for p in earlier if p in later] == later, "added or reordered"
    unsettled = sum(needed > 0 for needed in left.values())
    assert retried == (len(left), len(rounds), unsettled), "misreported"
    most = min(decided_after, len(exit_retry.PAUSES))
    assert len(rounds) <= most, "waited for an answer already decided"
    assert not unsettled or len(rounds) == most, "gave up early"


def _reported(
    table: Path, during_pause: cabc.Callable[[], object]
) -> dict[str, object]:
    """Inspect ``table`` as a sweep does.

    Returns
    -------
    dict[str, object]
        The finish record.
    """
    sink = RecordingSink()
    run = build_run(
        detector_factory=lambda: ProcActiveBuildDetector.snapshot(
            table, sleep=lambda _seconds: during_pause()
        )
    )
    trace = SweepTrace(EventEmitter(sink), "run_test", time.monotonic, dry_run=True)
    inspect_active_builds(run, trace)
    return dict(sink.records[-1])


@pytest.mark.parametrize(
    ("ends", "expected"),
    [(True, ("clean", 1, 1, 0)), (False, ("uncertain", 1, 5, 1))],
    ids=["settled", "gave-up"],
)
def test_the_inspection_reports_what_its_retries_did(
    tmp_path: Path, expected: tuple[str, int, int, int], *, ends: bool
) -> None:
    """Counts alone: no path and no process id."""
    process = support.write_exited(tmp_path, support.Thread())

    def finish() -> None:
        """Have the worker show that it is exiting."""
        if ends:
            worker = process / "task" / str(int(support.PID) + 1)
            support.write_thread(worker, support.Thread(flags=support.PF_EXITING))

    record = _reported(tmp_path, finish)

    names = ("outcome", "retried_processes", "retry_rounds", "unsettled_processes")
    assert tuple(record.get(name) for name in names) == expected, f"{record!r}"


def test_an_inspection_with_nothing_set_aside_reports_no_counts(
    tmp_path: Path,
) -> None:
    """The record keeps its old shape when there was nothing to retry."""
    record = _reported(tmp_path, lambda: None)

    assert not {"retried_processes", "retry_rounds"} & record.keys(), f"{record!r}"


def test_an_uncertain_snapshot_reports_what_it_did_not_retry(tmp_path: Path) -> None:
    """Another process settled the answer, so no round was made."""
    support.write_exited(tmp_path, support.Thread())
    other = support.write_exited(tmp_path / "other", support.Thread())
    (other / "cwd").symlink_to(tmp_path / "removed")
    other.rename(tmp_path / "200")

    record = _reported(tmp_path, lambda: None)

    assert record.get("retried_processes") == 1, f"{record!r}"
    assert record.get("retry_rounds") == 0, f"{record!r}"
    assert record.get("unsettled_processes") == 1, f"{record!r}"
