"""Tell why a live entry's command line reads empty: ``execve`` or an exit.

``execve`` clears a process's argument and environment areas in one operation,
so a process caught being replaced has memory and an empty command line. It
names no output, and its working directory still protects the build it is
becoming. Taking that for uncertainty would protect every candidate on the host,
and build processes are replaced often enough for a sweep to then clean nothing.

A process with no memory is not in ``execve``. A main thread exiting while its
workers run shows the same empty command line, and the workers hold the
arguments never seen, so it counts only once every thread has ended. Memory
that cannot be read shows neither, so it is not taken for ``execve``.
"""

import enum
import typing as typ

from rust_cleanup.exit_retry import Sign, memory_sign
from rust_cleanup.proc_exit import Liveness, judge_process_without_memory
from rust_cleanup.proc_reader import KERNEL

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.proc_reader import ProcReader


class EmptyCommandLine(enum.Enum):
    """Why a command line reads empty, in words fit for an error message.

    Attributes
    ----------
    HAS_MEMORY
        The process has its memory, as one caught in ``execve`` does.
    ENDED
        It has no memory, and every thread of it has ended.
    NOT_ENDED
        It has no memory, and a thread may still run or could not be judged.
    MEMORY_UNREADABLE
        Whether it has memory could not be read.
    """

    HAS_MEMORY = "the process has its memory"
    ENDED = "every thread has ended"
    NOT_ENDED = "no memory, and not established as ended"
    MEMORY_UNREADABLE = "its memory could not be read"


def classify_empty_command_line(
    process: Path, reader: ProcReader = KERNEL
) -> EmptyCommandLine:
    """Say why the command line of ``process`` reads empty.

    Returns
    -------
    EmptyCommandLine
        Only ``HAS_MEMORY`` and ``ENDED`` let the empty reading stand.
    """
    memory = memory_sign(process, reader)
    if memory is Sign.HELD:
        return EmptyCommandLine.HAS_MEMORY
    if memory is Sign.UNREADABLE:
        return EmptyCommandLine.MEMORY_UNREADABLE
    if judge_process_without_memory(process, reader) is Liveness.ENDED:
        return EmptyCommandLine.ENDED
    return EmptyCommandLine.NOT_ENDED
