"""A synthetic ``/proc`` entry for a build process that may have exited."""

import dataclasses
import typing as typ

if typ.TYPE_CHECKING:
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


def write_thread(directory: Path, thread: Thread) -> None:
    """Write one ``task`` entry."""
    # One mode for the task directory and any parent it needs.
    directory.mkdir(mode=0o700, parents=True)
    (directory / "stat").write_text(stat_line(thread), encoding="utf-8")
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
