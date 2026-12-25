"""Look again at a build process that was caught in the middle of exiting.

``do_exit()`` takes a thread's working directory away before the whole process
shows as ending: another thread may not have set ``PF_EXITING`` yet, or the
thread count may not yet be covered by the threads seen. For a few
milliseconds, longer under load, the process is neither readable nor
established as ended, and one such process makes a snapshot uncertain, which
keeps every target.

The same exit shows earlier too. ``do_exit()`` runs ``exit_mm()`` before it
takes the files and the directory away. Without memory nothing says a task is
dumpable, so ``/proc`` gives its ``environ`` to root and refuses the user, and
an inspection that read the command line a moment before fails. The command
line then reads empty. A main thread leaving live workers behind shows the same,
so that reading is accepted only once every thread has ended.

So a process that could not be inspected, and has no ``cwd`` link or no memory,
is set aside until the rest of the table has been read, and then inspected again
from the beginning: one that has execed in the meantime is read as what it now
is. One still unsettled is retried after each of :data:`PAUSES`, which the whole
snapshot shares. What never settles, such as a main thread that left its workers
running, stays uncertain. A live process that is merely not dumpable also
refuses its ``environ``, but it has memory, so it is uncertain at once.
"""

import contextlib
import os
import typing as typ

from rust_cleanup.proc_exit import KERNEL, Liveness, judge_process

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.proc_exit import ProcReader

# Seconds waited before each further look; 30 ms in all.
PAUSES = (0.0, 0.002, 0.004, 0.008, 0.016)


@contextlib.contextmanager
def _held(process: Path, reader: ProcReader) -> cabc.Generator[int]:
    """Open a process directory and close it again.

    Yields
    ------
    int
        The descriptor.
    """
    descriptor = reader.open_directory(process, None)
    try:
        yield descriptor
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)


def may_have_named_more(process: Path, reader: ProcReader = KERNEL) -> bool:
    """Return whether a reading of a process may have missed what it names.

    A main thread exiting while its workers run has no memory of its own, so
    its command line reads empty and its environment is refused, or reads empty
    to root, while its directory may still read. The workers hold the arguments
    that were never seen. The empty command line is the whole story only once
    every thread has ended.

    Returns
    -------
    bool
        Whether the process has no memory and is not established as ended.
    """
    if not lacks_memory(process, reader):
        return False
    return judge_process(process, reader, memory_gone=True) is not Liveness.ENDED


def caught_exiting(process: Path, reader: ProcReader = KERNEL) -> bool:
    """Return whether a failed inspection of ``process`` is worth repeating.

    Returns
    -------
    bool
        Whether it shows that it has begun to exit, by either sign.
    """
    return lacks_cwd_link(process, reader) or lacks_memory(process, reader)


def lacks_memory(process: Path, reader: ProcReader = KERNEL) -> bool:
    """Return whether ``process`` has no address space.

    Returns
    -------
    bool
        ``True`` only when the command line reads empty and every field of
        ``statm`` reads zero.
    """
    try:
        with _held(process, reader) as descriptor:
            if reader.read_file(descriptor, "cmdline"):
                return False
            pages = reader.read_file(descriptor, "statm").split()
    except OSError:
        return False
    return set(pages) == {b"0"}


def lacks_cwd_link(process: Path, reader: ProcReader = KERNEL) -> bool:
    """Return whether the main thread of ``process`` has no working directory.

    Returns
    -------
    bool
        ``True`` only when reading the link fails with ``ENOENT``.
    """
    try:
        with _held(process, reader) as descriptor:
            try:
                reader.read_link(descriptor, "cwd")
            except FileNotFoundError:
                return True
    except OSError:
        return False
    return False


def settle(
    pending: cabc.Sequence[Path],
    look: cabc.Callable[[Path], bool],
    sleep: cabc.Callable[[float], object],
) -> bool:
    """Look again at each pending process until none is left, or give up.

    Parameters
    ----------
    pending : collections.abc.Sequence[pathlib.Path]
        Entries that could not be inspected while exiting.
    look : collections.abc.Callable[[pathlib.Path], bool]
        Inspects one from the beginning, answering whether it is still pending.
    sleep : collections.abc.Callable[[float], object]
        Waits.

    Returns
    -------
    bool
        Whether every one settled.
    """
    for pause in PAUSES:
        if not pending:
            break
        sleep(pause)
        pending = [process for process in pending if look(process)]
    return not pending
