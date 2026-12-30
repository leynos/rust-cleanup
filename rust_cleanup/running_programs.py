"""Say whether a program started from below a directory is still running.

A build lock stops Cargo, not what Cargo started. A running test binary or
binary built here can lose files it has yet to open, so whoever is about to
remove a directory's contents asks first. A match or an unexpected OS error
preserves the directory. Other exceptions propagate.

The kernel names an executable by its path, and after an unlink adds
``" (deleted)"`` to the last component. Paths are compared by whole components,
so the suffix never changes which directory holds the program, and a file
really named that way needs no special case.
"""

import enum
import os
from pathlib import Path

from rust_cleanup.errors import preserve_primary
from rust_cleanup.proc_reader import KERNEL, ProcReader

# A process that has exited, or a kernel thread, has nothing to show.
_GONE = (FileNotFoundError, ProcessLookupError)


class Observation(enum.Enum):
    """The first decisive observation, or exhaustion of the permitted checks.

    Attributes
    ----------
    MATCH
        An executable or accepted argument names a program below the directory.
    NO_MATCH
        No permitted comparison matched. Invisible processes may still exist.
    UNKNOWN
        An unexpected OS error prevented a decision.
    """

    MATCH = enum.auto()
    NO_MATCH = enum.auto()
    UNKNOWN = enum.auto()


def runs_within(
    directory: Path, proc_root: Path = Path("/proc"), reader: ProcReader = KERNEL
) -> Observation:
    """Say whether any process runs an executable below ``directory``.

    Parameters
    ----------
    directory : pathlib.Path
        Any directory about to lose files.
    proc_root : pathlib.Path
        The process table.
    reader : ProcReader
        Reads of the table.

    Returns
    -------
    Observation
        Stop at the first match or unexpected OS error. For example, a missing
        table yields UNKNOWN even when the directory is empty.
    """
    try:
        real = reader.resolve_path(directory)
        processes = [p for p in proc_root.iterdir() if p.name.isdecimal()]
        for process in processes:
            if _runs_below(process, (real, directory), reader):
                return Observation.MATCH
    except OSError:
        return Observation.UNKNOWN
    return Observation.NO_MATCH


def _runs_below(
    process: Path, directories: tuple[Path, Path], reader: ProcReader
) -> bool:
    """Judge one process against the directory's real and given names.

    Returns
    -------
    bool
        Whether it counts as running below the directory.
    """
    descriptor = None
    primary = None
    try:
        descriptor = reader.open_directory(process, None)
        executable = Path(reader.read_link(descriptor, "exe"))
    except _GONE:
        return False
    except PermissionError:
        pass
    except BaseException as error:
        # OS errors become observations. They must not mask a close interrupt.
        if not isinstance(error, OSError):
            primary = error
        raise
    else:
        return executable.is_relative_to(directories[0])
    finally:
        # Failure to release the descriptor says nothing about process exit.
        if descriptor is not None:
            with preserve_primary(primary, "Process directory close"):
                reader.close_directory(descriptor)
    return _named_below(process, directories, reader)


def _named_below(
    process: Path, directories: tuple[Path, Path], reader: ProcReader
) -> bool:
    """Judge a process whose link the kernel refuses by its first argument.

    The kernel refuses the link of another user's process, and of one that is
    not dumpable even to its own user; the first argument can still be read. A
    relative one says nothing about where the program lies, and counting every
    refusal would keep every directory for ever. Any process may name itself
    after a directory, which only keeps it. A process whose first argument is
    refused too says nothing.

    Returns
    -------
    bool
        Whether the first argument is an absolute path below the directory.
    """
    try:
        arguments = reader.read_path(process / "cmdline")
    # ``hidepid=1`` lists other users' processes and refuses all below them.
    except (*_GONE, PermissionError):
        return False
    first = Path(os.fsdecode(arguments.split(b"\0", 1)[0]))
    if not first.is_absolute():
        return False
    if any(first.is_relative_to(directory) for directory in directories):
        return True
    # Deleted executables can still be named. Other resolution errors must
    # reach the query boundary instead of silently returning a partial path.
    resolved = reader.resolve_program(first)
    return any(resolved.is_relative_to(directory) for directory in directories)
