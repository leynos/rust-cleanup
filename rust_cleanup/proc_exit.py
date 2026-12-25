"""Tell an exited build process from one that cannot be inspected.

A process that has exited keeps its entry until its parent reaps it: ``comm``
still reads, ``cmdline`` is empty, and the ``cwd`` link fails with ``ENOENT``.
It holds no output, and a busy build host always has some. Treating one as
uninspectable protects every target.

The kernel behaviour relied on:

- ``proc_cwd_link()`` in ``fs/proc/base.c`` returns ``-ENOENT`` when the task
  has no ``fs_struct``. ``do_exit()`` in ``kernel/exit.c`` sets ``PF_EXITING``
  (through ``exit_signals()``) before ``exit_fs()`` takes it away.
- ``PF_EXITING`` is ``0x00000004`` in ``include/linux/sched.h``, shown in the
  flags field of ``stat`` (proc(5)). It is not a promised userspace constant,
  so it is read only after that ``ENOENT``.

A thread that is dead, exiting, or has ``SIGKILL`` pending runs no more user
code, so it starts nothing new. A thread with ``SIGKILL`` pending may still be
inside a system call, and an ``openat`` or ``rename`` already in the kernel can
complete. That is accepted: the build has been killed, so what such a call
leaves is abandoned output, and the lease, lock and activity checks before a
deletion still apply. Anything less certain, including anything unreadable or
malformed, is not an exit.

``proc_inspection.read_process_location`` asks :func:`has_ended` about a build
whose working directory cannot be resolved, and
``active_build.ProcActiveBuildDetector`` asks :func:`is_reaped` about a process
whose inspection failed.
"""

import signal
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

PF_EXITING = 0x00000004
_KILL_MASK = 1 << (signal.SIGKILL - 1)
_DEAD_STATES = frozenset({"Z", "X"})
# Fields of ``stat`` counted from the state, which follows the command name.
_STATE, _FLAGS, _THREADS, _START = 0, 6, 17, 19
# What a read of an entry raises once its task has been reaped.
_REAPED = (FileNotFoundError, ProcessLookupError)


class _Stat(typ.NamedTuple):
    """The fields of ``stat`` that decide whether a task has ended."""

    state: str
    flags: int
    threads: int
    start: int


def _read_stat(entry: Path) -> _Stat:
    """Read ``entry/stat``.

    The command name may hold spaces and parentheses, so fields are counted
    from the last ``)``.

    Returns
    -------
    _Stat
        The state, flags, thread count and start time.

    Raises
    ------
    OSError
        If it cannot be read.
    IndexError
        If a field is missing.
    ValueError
        If a field is not a number.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    line = (entry / "stat").read_bytes().rpartition(b")")[2]
    fields = line.decode("ascii").split()
    return _Stat(
        fields[_STATE],
        int(fields[_FLAGS]),
        int(fields[_THREADS]),
        int(fields[_START]),
    )


def _kill_is_pending(task: Path) -> bool:
    """Return whether ``SIGKILL`` is pending for the thread or its group.

    Returns
    -------
    bool
        Whether either pending mask holds it.
    """
    status = (task / "status").read_bytes()
    return any(
        int(line.split()[1], 16) & _KILL_MASK
        for line in status.splitlines()
        if line.startswith((b"SigPnd:", b"ShdPnd:"))
    )


def _ended_thread_start(task: Path) -> int | None:
    """Return the start time of a thread that will run no more user code.

    Returns
    -------
    int | None
        ``None`` when the thread may still run, or is no longer there.
    """
    try:
        stat = _read_stat(task)
        ended = (
            stat.state in _DEAD_STATES
            or bool(stat.flags & PF_EXITING)
            or _kill_is_pending(task)
        )
    except _REAPED:
        return None
    return stat.start if ended else None


def _is_still_there(task: Path, start: int) -> bool:
    """Return whether the thread that started at ``start`` still has its entry.

    Returns
    -------
    bool
        ``False`` once it is reaped, even if its id has been given out again.
    """
    try:
        return _read_stat(task).start == start
    except _REAPED:
        return False


def _thread_ids(process: Path) -> frozenset[str]:
    """List the threads of ``process``.

    The kernel can end this listing early, when the thread it has reached goes
    away, so it is not taken to be complete.

    Returns
    -------
    frozenset[str]
        The thread ids.
    """
    return frozenset(task.name for task in (process / "task").iterdir())


def _cwd_link_is_absent(process: Path) -> bool:
    """Return whether the main thread has given up its filesystem context.

    The link is read, not followed: a working directory that was deleted still
    has a link to read, and its process is alive.

    Returns
    -------
    bool
        Whether reading the link fails with ``ENOENT``.
    """
    try:
        (process / "cwd").readlink()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def is_reaped(process: Path) -> bool:
    """Return whether the process entry itself no longer exists.

    Parameters
    ----------
    process : pathlib.Path
        Process entry.

    Returns
    -------
    bool
        ``True`` only when looking it up reports that there is no such entry.
    """
    try:
        process.stat()
    except _REAPED:
        return True
    except OSError:
        return False
    return False


def has_ended(process: Path) -> bool:
    """Return whether ``process`` has exited, or is past the point of running.

    Every thread the process has must be one seen to have ended. The threads are
    listed and judged, then ``stat`` gives their number, and only those judged
    ended whose entries are still there afterwards are counted. Such a thread
    existed when the number was taken, so a count that reaches it accounts for
    every thread: one the listing missed, or one that appeared, leaves the count
    short, and so does one reaped meanwhile. Ending cannot be undone, and no
    ended thread can start another. A thread's start time tells it from a later
    one given the same id, and the process's start time catches a pid given to
    another process.

    Parameters
    ----------
    process : pathlib.Path
        Entry of a process whose working directory could not be resolved.

    Returns
    -------
    bool
        ``False`` whenever that cannot be established.
    """
    if not _cwd_link_is_absent(process):
        return False
    try:
        before = _read_stat(process)
        ended = {
            tid: start
            for tid in _thread_ids(process)
            if (start := _ended_thread_start(process / "task" / tid)) is not None
        }
        after = _read_stat(process)
        counted = sum(
            _is_still_there(process / "task" / tid, start)
            for tid, start in ended.items()
        )
    except _REAPED:
        return is_reaped(process)
    except OSError, ValueError, IndexError:
        return False
    # A process being released can report no threads at all.
    return after.start == before.start and 0 < after.threads <= counted
