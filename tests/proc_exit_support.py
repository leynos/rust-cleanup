"""A synthetic ``/proc`` entry for a build process that may have exited.

:func:`write_exited` builds what an exited process leaves: ``comm``, an empty
``cmdline``, ``stat`` with the thread count, and a ``task`` directory holding
each thread's ``stat`` and ``status``. It has no ``cwd`` link.
:attr:`Thread.has_ended` states the rule the tests expect: a thread has ended
when it is in state ``Z`` or ``X``, has ``PF_EXITING`` set, or has ``SIGKILL``
pending for itself or its group. The ``test_proc_exit`` modules are the users. They also
share the hooks that change a process between one read of it and the next.
"""

import dataclasses
import typing as typ

from rust_cleanup import proc_exit
from rust_cleanup.active_build import ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    import pytest

PID = "123"
PF_EXITING = 0x4
# SIGKILL is signal 9, so bit 8 of a pending mask.
KILL_MASK = 1 << 8


@dataclasses.dataclass(frozen=True, slots=True)
class Thread:
    """What one thread's ``stat`` and ``status`` report."""

    state: str = "R"
    flags: int = 0
    private: int = 0
    shared: int = 0

    @property
    def has_ended(self) -> bool:
        """Whether it can never run user code again."""
        return (
            self.state in {"Z", "X"}
            or bool(self.flags & PF_EXITING)
            or bool((self.private | self.shared) & KILL_MASK)
        )


ZOMBIE = Thread(state="Z")


def stat_line(thread: Thread, *, threads: int = 1, start: int = 100) -> str:
    """Return a ``stat`` line whose command holds the awkward characters.

    Returns
    -------
    str
        The fields up to the start time, as the kernel orders them.
    """
    # Fields 4 to 22: the flags are field 9, the threads 20, the start 22.
    rest = ["0"] * 19
    rest[5], rest[16], rest[18] = str(thread.flags), str(threads), str(start)
    return f"{PID} (ca) r) {thread.state} {' '.join(rest)}\n"


def write_thread(directory: Path, thread: Thread, *, start: int = 100) -> None:
    """Write, or replace, one ``task`` entry."""
    # One mode for the task directory and any parent it needs.
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    (directory / "stat").write_text(stat_line(thread, start=start), encoding="utf-8")
    (directory / "status").write_text(
        f"Name:\tcargo\nSigPnd:\t{thread.private:016x}\n"
        f"ShdPnd:\t{thread.shared:016x}\n",
        encoding="utf-8",
    )


def write_exited(proc_root: Path, *others: Thread, leader: Thread = ZOMBIE) -> Path:
    """Write a build process with no ``cwd`` link, as an exited one has none.

    Returns
    -------
    pathlib.Path
        The process entry.
    """
    process = proc_root / PID
    threads = (leader, *others)
    for offset, thread in enumerate(threads):
        write_thread(process / "task" / str(int(PID) + offset), thread)
    (process / "stat").write_text(
        stat_line(leader, threads=len(threads)), encoding="utf-8"
    )
    (process / "comm").write_text("cargo\n", encoding="utf-8")
    (process / "cmdline").write_bytes(b"")
    return process


def uncertain_snapshot(proc_root: Path) -> bool:
    """Return whether a snapshot of ``proc_root`` is uncertain.

    Returns
    -------
    bool
        The detector's verdict.
    """
    return ProcActiveBuildDetector.snapshot(proc_root).uncertain


def around_the_counts(
    monkeypatch: pytest.MonkeyPatch,
    first: cabc.Callable[[], object] = lambda: None,
    second: cabc.Callable[[], object] = lambda: None,
) -> list[int]:
    """Have the process change just before each count of its threads.

    Returns
    -------
    list[int]
        The counts read, filled in as they are made.
    """
    count = proc_exit._thread_count
    changes = [first, second]
    counts: list[int] = []

    def changed_first(entry: int) -> int:
        """Make this count's change, then count.

        Returns
        -------
        int
            The number of threads.
        """
        changes.pop(0)()
        counts.append(count(entry))
        return counts[-1]

    monkeypatch.setattr(proc_exit, "_thread_count", changed_first)
    return counts


def after_the_listing(
    monkeypatch: pytest.MonkeyPatch,
    change: cabc.Callable[[], object],
    unlisted: frozenset[str] = frozenset(),
) -> None:
    """Have the process change once its threads are listed and judged.

    ``unlisted`` threads exist but are left out of the listing, as the kernel
    leaves out those after a thread that went away while it was listing.
    ``change`` runs just before the threads are first counted.
    """
    list_threads = proc_exit._thread_ids
    around_the_counts(monkeypatch, first=change)
    monkeypatch.setattr(
        proc_exit, "_thread_ids", lambda entry: list_threads(entry) - unlisted
    )
