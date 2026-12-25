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
so ``proc_inspection`` accepts it only once every thread has ended, and
otherwise fails the inspection.

So a process that could not be inspected, and has no ``cwd`` link or no memory,
is set aside until the rest of the table has been read, and then inspected again
from the beginning: one that has execed in the meantime is read as what it now
is. One still unsettled is retried after each of :data:`PAUSES`, which the whole
snapshot shares. What never settles, such as a main thread that left its workers
running, stays uncertain. A live process that is merely not dumpable also
refuses its ``environ``, but it has memory, so it is uncertain at once.

Each sign is a :class:`Sign`, so that a process seen to lack something and one
that could not be read are never the same value. Only :attr:`Sign.LACKING` is a
sign of an exit.
"""

import contextlib
import enum
import os
import typing as typ

from rust_cleanup.proc_reader import KERNEL

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.proc_reader import ProcReader

# Seconds waited before each further look; 30 ms in all.
PAUSES = (0.0, 0.002, 0.004, 0.008, 0.016)

# The counts ``statm`` holds (proc(5)).
_STATM_FIELDS = 7


class Sign(enum.Enum):
    """What a read showed of something an exiting process gives up.

    Attributes
    ----------
    LACKING
        The process was seen to be without it.
    HELD
        The process was seen to have it.
    UNREADABLE
        Neither was established: a read was refused, failed or made no sense.
    """

    LACKING = enum.auto()
    HELD = enum.auto()
    UNREADABLE = enum.auto()


class Settlement(enum.Enum):
    """How the retries of one snapshot ended.

    Attributes
    ----------
    NOTHING_PENDING
        No process was set aside.
    SETTLED
        Every process set aside was settled.
    GAVE_UP
        Some process was left unsettled.
    """

    NOTHING_PENDING = enum.auto()
    SETTLED = enum.auto()
    GAVE_UP = enum.auto()


class Retried(typ.NamedTuple):
    """What the retries of one snapshot did, in counts alone.

    Attributes
    ----------
    processes : int
        How many processes were set aside.
    rounds : int
        How many times they were looked at again.
    unsettled : int
        How many were left when the looking stopped.
    """

    processes: int = 0
    rounds: int = 0
    unsettled: int = 0

    @property
    def outcome(self) -> Settlement:
        """Which way it ended."""
        if not self.processes:
            return Settlement.NOTHING_PENDING
        return Settlement.GAVE_UP if self.unsettled else Settlement.SETTLED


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


def caught_exiting(process: Path, reader: ProcReader = KERNEL) -> bool:
    """Return whether a failed inspection of ``process`` is worth repeating.

    A sign that could not be read is no sign of an exit: a process of another
    user refuses these reads while it runs, and waiting would not change that.

    Returns
    -------
    bool
        Whether it was seen to lack its ``cwd`` link or its memory.
    """
    if cwd_link_sign(process, reader) is Sign.LACKING:
        return True
    return memory_sign(process, reader) is Sign.LACKING


def memory_sign(process: Path, reader: ProcReader = KERNEL) -> Sign:
    """Say whether ``process`` has an address space.

    A command line with anything in it shows one. An empty one does not show
    either way, so ``statm`` decides: it counts nothing for a process without
    memory.

    Returns
    -------
    Sign
        ``LACKING`` for an empty command line beside seven zero counts, and
        ``UNREADABLE`` when a read fails or ``statm`` is not seven counts.
    """
    try:
        with _held(process, reader) as descriptor:
            if reader.read_file(descriptor, "cmdline"):
                return Sign.HELD
            pages = reader.read_file(descriptor, "statm").split()
    except OSError:
        return Sign.UNREADABLE
    if len(pages) != _STATM_FIELDS or not all(count.isdigit() for count in pages):
        return Sign.UNREADABLE
    return Sign.LACKING if set(pages) == {b"0"} else Sign.HELD


def cwd_link_sign(process: Path, reader: ProcReader = KERNEL) -> Sign:
    """Say whether the main thread of ``process`` has a working directory.

    Returns
    -------
    Sign
        ``LACKING`` only when reading the link fails with ``ENOENT``, and
        ``UNREADABLE`` when the entry cannot be opened or the read otherwise
        fails.
    """
    try:
        with _held(process, reader) as descriptor:
            try:
                reader.read_link(descriptor, "cwd")
            except FileNotFoundError:
                return Sign.LACKING
    except OSError:
        return Sign.UNREADABLE
    return Sign.HELD


def settle(
    pending: cabc.Sequence[Path],
    new_look: cabc.Callable[[], cabc.Callable[[Path], bool]],
    sleep: cabc.Callable[[float], object],
    decided: cabc.Callable[[], bool],
) -> Retried:
    """Look again at each pending process until none is left, or give up.

    Parameters
    ----------
    pending : collections.abc.Sequence[pathlib.Path]
        Entries that could not be inspected while exiting.
    new_look : collections.abc.Callable
        Called once for each round. What it returns inspects one process from
        the beginning, answering whether it is still pending, and remembers
        nothing from before the pause.
    sleep : collections.abc.Callable[[float], object]
        Waits.
    decided : collections.abc.Callable[[], bool]
        Whether the snapshot's answer no longer depends on what is pending. No
        pause follows once it does not.

    Returns
    -------
    Retried
        How many there were, how many rounds were made and how many are left.
    """
    processes, rounds = len(pending), 0
    for pause in PAUSES:
        if not pending or decided():
            break
        sleep(pause)
        rounds += 1
        look = new_look()
        pending = [process for process in pending if look(process)]
    return Retried(processes, rounds, len(pending))
