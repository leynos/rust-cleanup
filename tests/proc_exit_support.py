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

import pytest

from rust_cleanup import proc_reader
from rust_cleanup.active_build import ProcActiveBuildDetector

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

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


def skip_unless_refused(path: Path) -> None:
    """Skip a test that needs ``path`` to be refused when it can be read.

    Only opening it tells: ``/proc`` checks ``ptrace`` access on top of the
    file mode, so what the mode permits can still be refused.
    """
    try:
        path.read_bytes()
    except PermissionError:
        return
    pytest.skip("this user can read it")


def uncertain_snapshot(
    proc_root: Path, reader: proc_reader.ProcReader = proc_reader.KERNEL
) -> bool:
    """Return whether a snapshot of ``proc_root`` is uncertain.

    Returns
    -------
    bool
        The detector's verdict.
    """
    return ProcActiveBuildDetector.snapshot(proc_root, reader=reader).uncertain


def around_the_counts(
    first: cabc.Callable[[], object] = lambda: None,
    second: cabc.Callable[[], object] = lambda: None,
    reader: proc_reader.ProcReader = proc_reader.KERNEL,
) -> tuple[proc_reader.ProcReader, list[int]]:
    """Return a reader that changes the process before each thread count.

    The process's own ``stat`` is read only to count its threads. ``first`` runs
    once the threads are listed and judged, ``second`` once they are judged
    again.

    Returns
    -------
    tuple[proc_reader.ProcReader, list[int]]
        The reader, and the counts it read, filled in as they are made.
    """
    changes = [first, second]
    entries: set[int] = set()
    counts: list[int] = []

    def open_directory(path: str | Path, parent: int | None) -> int:
        """Open, remembering which descriptor is the process's own.

        Returns
        -------
        int
            The descriptor.
        """
        descriptor = reader.open_directory(path, parent)
        entries.discard(descriptor)
        if parent is None:
            entries.add(descriptor)
        return descriptor

    def read_file(directory: int, name: str) -> bytes:
        """Make this count's change, then read.

        Returns
        -------
        bytes
            The content.
        """
        if directory not in entries or name != "stat":
            return reader.read_file(directory, name)
        changes.pop(0)()
        content = reader.read_file(directory, name)
        counts.append(int(content.rpartition(b")")[2].split()[17]))
        return content

    hooked = reader._replace(open_directory=open_directory, read_file=read_file)
    return hooked, counts


def listing_without(
    unlisted: frozenset[str], reader: proc_reader.ProcReader = proc_reader.KERNEL
) -> proc_reader.ProcReader:
    """Return a reader whose listing leaves ``unlisted`` threads out.

    The kernel leaves out those after a thread that went away while it was
    listing.

    Returns
    -------
    proc_reader.ProcReader
        The reader.
    """
    return reader._replace(
        list_directory=lambda directory: [
            name for name in reader.list_directory(directory) if name not in unlisted
        ]
    )
