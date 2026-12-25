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
  so it is read only after that ``ENOENT``, or after ``statm`` showed no
  memory: ``exit_mm()`` comes later still than ``PF_EXITING``.

A thread that is dead, exiting, or has ``SIGKILL`` pending runs no more user
code, so it starts nothing new. A thread with ``SIGKILL`` pending may still be
inside a system call, and an ``openat`` or ``rename`` already in the kernel can
complete. That is accepted: the build has been killed, so what such a call
leaves is abandoned output, and the lease, lock and activity checks before a
deletion still apply. Anything less certain, including anything unreadable or
malformed, is not an exit.

The answer is a :class:`Liveness`, so that a process seen running and one that
could not be read are never the same value. Only :attr:`Liveness.ENDED` means
gone. ``proc_inspection.read_process_location`` asks :func:`judge_process` about
a build whose working directory cannot be resolved, ``exit_retry`` asks it about
one with no memory, and
``active_build.ProcActiveBuildDetector`` asks :func:`look_up_entry` whether
a process whose inspection failed is still there. Every read of ``/proc`` goes
through a :class:`ProcReader`, which a test replaces to change a process
between one read and the next.
"""

import contextlib
import enum
import functools
import os
import re
import signal
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

PF_EXITING = 0x00000004
_KILL_MASK = 1 << (signal.SIGKILL - 1)
_DEAD_STATES = frozenset({"Z", "X"})
# What follows the command name in ``stat``: the state, five fields, the flags,
# ten fields, and the number of threads.
_STAT = re.compile(rb" ([A-Za-z])(?: -?\d+){5} (\d+)(?: -?\d+){10} (\d+) ")
_PENDING = re.compile(rb"^(SigPnd|ShdPnd):(?:\t([0-9a-f]+)$)?", re.MULTILINE)
# What a read of an entry raises once its task has been reaped.
_REAPED = (FileNotFoundError, ProcessLookupError)


class Liveness(enum.Enum):
    """What could be established about whether a process may still run.

    Attributes
    ----------
    ENDED
        It has no entry, or every thread it has was seen to have ended.
    RUNNING
        Something was seen that may still run: a thread that has not ended, or
        a main thread that still holds its working directory.
    UNKNOWN
        Neither was established. A read was refused, failed or made no sense,
        or the threads seen do not account for the process's thread count.
    """

    ENDED = "ended"
    RUNNING = "running"
    UNKNOWN = "unknown"


class Presence(enum.Enum):
    """Whether a process still has an entry, whatever its threads are doing.

    Attributes
    ----------
    GONE
        The lookup reported that there is no such entry.
    PRESENT
        There is an entry. Its process may be running or may have exited.
    UNKNOWN
        The lookup failed in another way.
    """

    GONE = "gone"
    PRESENT = "present"
    UNKNOWN = "unknown"


def _open_directory(path: str | Path, parent: int | None) -> int:
    """Open a directory for reading, relative to ``parent`` when given.

    Returns
    -------
    int
        The descriptor.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
    return os.open(path, flags, dir_fd=parent)


def _read_file(directory: int, name: str) -> bytes:
    """Read the file ``name`` of an open directory.

    Returns
    -------
    bytes
        Its content.
    """
    opener = functools.partial(os.open, dir_fd=directory)
    with open(name, "rb", opener=opener) as entry:
        return entry.read()


def _read_link(directory: int, name: str) -> str:
    """Read, without following, the link ``name`` of an open directory.

    Returns
    -------
    str
        What it points at.
    """
    return os.readlink(name, dir_fd=directory)


class ProcReader(typ.NamedTuple):
    """The reads of ``/proc`` that judging a process makes.

    Attributes
    ----------
    open_directory : collections.abc.Callable
        Opens a process or thread directory.
    read_file : collections.abc.Callable
        Reads a file of an open directory.
    read_link : collections.abc.Callable
        Reads a link of an open directory.
    list_directory : collections.abc.Callable
        Lists an open directory.
    look_up : collections.abc.Callable
        Looks an entry up by path, needing no descriptor.
    """

    open_directory: cabc.Callable[[str | Path, int | None], int] = _open_directory
    read_file: cabc.Callable[[int, str], bytes] = _read_file
    read_link: cabc.Callable[[int, str], str] = _read_link
    list_directory: cabc.Callable[[int], list[str]] = os.listdir
    look_up: cabc.Callable[[Path], object] = Path.stat


KERNEL = ProcReader()


class _Stat(typ.NamedTuple):
    """The fields of ``stat`` that decide whether a task has ended."""

    state: str
    flags: int
    threads: int


def _read_stat(reader: ProcReader, directory: int) -> _Stat:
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
    ValueError
        If it is not what the kernel writes.
    """  # ruff: ignore[extraneous-docstring-exception] - the reader raises OSError.
    fields = _STAT.match(reader.read_file(directory, "stat").rpartition(b")")[2])
    if fields is None:
        msg = "malformed stat"
        raise ValueError(msg)
    state, flags, threads = fields.groups()
    return _Stat(state.decode("ascii"), int(flags), int(threads))


def _kill_is_pending(reader: ProcReader, task: int) -> bool:
    """Return whether ``SIGKILL`` is pending for the thread or its group.

    Returns
    -------
    bool
        Whether either pending mask holds it.

    Raises
    ------
    ValueError
        If ``status`` does not hold each mask once, as a hexadecimal number.
    """
    masks = _PENDING.findall(reader.read_file(task, "status"))
    names = sorted(name for name, _ in masks)
    if names != [b"ShdPnd", b"SigPnd"] or not all(mask for _, mask in masks):
        msg = "malformed pending signal masks"
        raise ValueError(msg)
    return any(int(mask, 16) & _KILL_MASK for _, mask in masks)


def _has_ended_thread(reader: ProcReader, task: int) -> bool | None:
    """Return whether the thread behind ``task`` will run no more user code.

    Returns
    -------
    bool | None
        ``None`` when it is no longer there.
    """
    try:
        stat = _read_stat(reader, task)
        return (
            stat.state in _DEAD_STATES
            or bool(stat.flags & PF_EXITING)
            or _kill_is_pending(reader, task)
        )
    except _REAPED:
        return None


@contextlib.contextmanager
def _held_directories(
    reader: ProcReader,
) -> cabc.Generator[cabc.Callable[..., int]]:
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
        held.append(reader.open_directory(path, parent))
        return held[-1]

    try:
        yield hold
    finally:
        for descriptor in held:
            with contextlib.suppress(OSError):
                os.close(descriptor)


def _cwd_link_is_absent(reader: ProcReader, process: int) -> bool:
    """Return whether the main thread has given up its filesystem context.

    The link is read, not followed: a working directory that was deleted still
    has a link to read, and its process is alive.

    Returns
    -------
    bool
        ``True`` when reading the link fails with ``ENOENT``, ``False`` when it
        reads. Any other failure is raised.
    """
    try:
        reader.read_link(process, "cwd")
    except FileNotFoundError:
        return True
    return False


def _judge_threads(
    reader: ProcReader, process: int, hold: cabc.Callable[..., int]
) -> Liveness:
    """Judge the threads of an open process directory.

    The kernel can end the ``task`` listing early, when the thread it has
    reached goes away, so it is not taken to be complete.

    Returns
    -------
    Liveness
        ``ENDED`` when every thread the process has was seen to have ended,
        twice.
    """
    listed = []
    for tid in reader.list_directory(hold("task", process)):
        try:
            task = hold(f"task/{tid}", process)
        except _REAPED:
            continue
        if _has_ended_thread(reader, task) is False:
            return Liveness.RUNNING
        listed.append(task)
    threads = _read_stat(reader, process).threads
    again = [_has_ended_thread(reader, task) for task in listed]
    if False in again:
        return Liveness.RUNNING
    counted = again.count(True)
    # A process being released can report no threads at all.
    if 0 < threads <= counted and _read_stat(reader, process).threads <= counted:
        return Liveness.ENDED
    return Liveness.UNKNOWN


def look_up_entry(process: Path, reader: ProcReader = KERNEL) -> Presence:
    """Say whether the process entry itself is still there.

    Parameters
    ----------
    process : pathlib.Path
        Process entry.
    reader : ProcReader
        Reads of ``/proc``.

    Returns
    -------
    Presence
        ``GONE`` only when the lookup reports that there is no such entry.
    """
    try:
        reader.look_up(process)
    except _REAPED:
        return Presence.GONE
    except OSError:
        return Presence.UNKNOWN
    return Presence.PRESENT


def judge_process(
    process: Path, reader: ProcReader = KERNEL, *, memory_gone: bool = False
) -> Liveness:
    """Judge whether ``process`` has exited, or is past the point of running.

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
    reader : ProcReader
        Reads of ``/proc``.
    memory_gone : bool, default=False
        The caller saw no address space, so the threads are judged even while
        the ``cwd`` link still reads: ``exit_mm()`` comes before ``exit_fs()``.

    Returns
    -------
    Liveness
        ``ENDED`` only when established. No failure to read escapes.
    """
    try:
        with _held_directories(reader) as hold:
            entry = hold(process)
            if not (memory_gone or _cwd_link_is_absent(reader, entry)):
                return Liveness.RUNNING
            return _judge_threads(reader, entry, hold)
    except _REAPED:
        gone = look_up_entry(process, reader) is Presence.GONE
        return Liveness.ENDED if gone else Liveness.UNKNOWN
    except OSError, ValueError:
        return Liveness.UNKNOWN
