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

import contextlib
import functools
import os
import signal
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

PF_EXITING = 0x00000004
_KILL_MASK = 1 << (signal.SIGKILL - 1)
_DEAD_STATES = frozenset({"Z", "X"})
# Fields of ``stat`` counted from the state, which follows the command name.
_STATE, _FLAGS, _THREADS = 0, 6, 17
# What a read of an entry raises once its task has been reaped.
_REAPED = (FileNotFoundError, ProcessLookupError)


class _Stat(typ.NamedTuple):
    """The fields of ``stat`` that decide whether a task has ended."""

    state: str
    flags: int
    threads: int


def _read_entry(directory: int, name: str) -> bytes:
    """Read the file ``name`` of an open ``/proc`` directory.

    Returns
    -------
    bytes
        Its content.
    """
    opener = functools.partial(os.open, dir_fd=directory)
    with open(name, "rb", opener=opener) as entry:
        return entry.read()


def _read_stat(directory: int) -> _Stat:
    """Read the ``stat`` of an open process or thread directory.

    The command name may hold spaces and parentheses, so fields are counted
    from the last ``)``.

    Returns
    -------
    _Stat
        The state, flags and thread count.

    Raises
    ------
    OSError
        If it cannot be read.
    IndexError
        If a field is missing.
    ValueError
        If a field is not a number.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    line = _read_entry(directory, "stat").rpartition(b")")[2]
    fields = line.decode("ascii").split()
    return _Stat(fields[_STATE], int(fields[_FLAGS]), int(fields[_THREADS]))


def _kill_is_pending(task: int) -> bool:
    """Return whether ``SIGKILL`` is pending for the thread or its group.

    Returns
    -------
    bool
        Whether either pending mask holds it.
    """
    return any(
        int(line.split()[1], 16) & _KILL_MASK
        for line in _read_entry(task, "status").splitlines()
        if line.startswith((b"SigPnd:", b"ShdPnd:"))
    )


def _has_ended_thread(task: int) -> bool | None:
    """Return whether the thread behind ``task`` will run no more user code.

    Returns
    -------
    bool | None
        ``None`` when it is no longer there.
    """
    try:
        stat = _read_stat(task)
        return (
            stat.state in _DEAD_STATES
            or bool(stat.flags & PF_EXITING)
            or _kill_is_pending(task)
        )
    except _REAPED:
        return None


def _thread_ids(tasks: int) -> frozenset[str]:
    """List the threads in an open ``task`` directory.

    The kernel can end this listing early, when the thread it has reached goes
    away, so it is not taken to be complete.

    Returns
    -------
    frozenset[str]
        The thread ids.
    """
    return frozenset(os.listdir(tasks))


def _thread_count(process: int) -> int:
    """Return the number of threads an open process directory reports.

    Returns
    -------
    int
        The count in its ``stat``.
    """
    return _read_stat(process).threads


@contextlib.contextmanager
def _held_directories() -> cabc.Generator[cabc.Callable[..., int]]:
    """Open directories, and close every one of them on the way out.

    A ``/proc`` descriptor stays bound to the kernel's record of one task, so a
    number given to another task cannot answer through it.

    Yields
    ------
    collections.abc.Callable
        Opens a directory, relative to ``parent`` when given.
    """
    held: list[int] = []

    def hold(path: str | Path, parent: int | None = None) -> int:
        """Open ``path`` and remember to close it.

        Returns
        -------
        int
            The descriptor.
        """
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
        held.append(os.open(path, flags, dir_fd=parent))
        return held[-1]

    try:
        yield hold
    finally:
        for descriptor in held:
            with contextlib.suppress(OSError):
                os.close(descriptor)


def _cwd_link_is_absent(process: int) -> bool:
    """Return whether the main thread has given up its filesystem context.

    The link is read, not followed: a working directory that was deleted still
    has a link to read, and its process is alive.

    Returns
    -------
    bool
        Whether reading the link fails with ``ENOENT``.
    """
    try:
        os.readlink("cwd", dir_fd=process)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def _every_thread_has_ended(process: int, hold: cabc.Callable[..., int]) -> bool:
    """Judge the threads of an open process directory.

    Returns
    -------
    bool
        Whether every thread the process has was seen to have ended, twice.
    """
    listed = []
    for tid in _thread_ids(hold("task", process)):
        try:
            task = hold(f"task/{tid}", process)
        except _REAPED:
            continue
        if _has_ended_thread(task) is False:
            return False
        listed.append(task)
    threads = _thread_count(process)
    again = [_has_ended_thread(task) for task in listed]
    if False in again:
        return False
    counted = again.count(True)
    # A process being released can report no threads at all.
    return 0 < threads <= counted and _thread_count(process) <= counted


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

    Every thread the process has must be one seen to have ended. A descriptor
    is held for the process and for each listed thread, and all is read through
    them. A listed thread that may still run settles it. Otherwise ``stat``
    gives the number of threads, each held thread is judged again, and the
    number is read once more.

    - A thread counted the first time and still ended afterwards existed when
      the number was taken, so a number no larger than theirs accounts for
      every thread: one the listing missed leaves it short, and so does one
      reaped meanwhile.
    - ``execve`` in another thread hands it the leader's id, start time and
      kernel record (``de_thread()`` in ``fs/exec.c``), so the leader's
      descriptor then answers for a running thread. The second judgement sees
      that.
    - A thread the listing missed may exec, start another and exit before the
      second judgement. The second number counts the one it started.

    What remains needs two threads the listing missed to exec one after the
    other within one judgement. Nothing in ``/proc`` reads all threads at once,
    so that is accepted: the lease, lock and activity checks before a deletion
    still apply.

    Parameters
    ----------
    process : pathlib.Path
        Entry of a process whose working directory could not be resolved.

    Returns
    -------
    bool
        ``False`` whenever that cannot be established.
    """
    try:
        with _held_directories() as hold:
            entry = hold(process)
            return _cwd_link_is_absent(entry) and _every_thread_has_ended(entry, hold)
    except _REAPED:
        return is_reaped(process)
    except OSError, ValueError, IndexError:
        return False
