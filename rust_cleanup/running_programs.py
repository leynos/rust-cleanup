"""Say whether a program started from below a directory is still running.

A build lock stops Cargo, not what Cargo started. A running test binary or
binary built here can lose files it has yet to open, so whoever is about to
remove a directory's contents asks first. The answer leans towards ``True``:
what cannot be looked at, other than another user's program, counts.

The kernel names an executable by its path, and after an unlink adds
``" (deleted)"`` to the last component. Paths are compared by whole components,
so the suffix never changes which directory holds the program, and a file
really named that way needs no special case.
"""

import os
import typing as typ
from pathlib import Path

from rust_cleanup.proc_reader import KERNEL, ProcReader

# A process that has exited, or a kernel thread, has nothing to show.
_GONE = (FileNotFoundError, ProcessLookupError)


def runs_within(
    directory: Path, proc_root: Path = Path("/proc"), reader: ProcReader = KERNEL
) -> bool:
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
    bool
        ``True`` also when the table cannot be listed, the directory cannot be
        resolved, or a process of our own cannot be looked at.
    """
    try:
        real = reader.resolve_path(directory)
        processes = [p for p in proc_root.iterdir() if p.name.isdecimal()]
    except OSError:
        return True
    return any(_runs_below(process, (real, directory), reader) for process in processes)


def _runs_below(
    process: Path, directories: tuple[Path, Path], reader: ProcReader
) -> bool:
    """Judge one process against the directory's real and given names.

    Returns
    -------
    bool
        Whether it counts as running below the directory.
    """
    try:
        descriptor = reader.open_directory(process, None)
        try:
            executable = Path(reader.read_link(descriptor, "exe"))
        finally:
            os.close(descriptor)
    except _GONE:
        return False
    except PermissionError:
        return _named_below(process, directories, reader)
    except OSError:
        return True
    return executable.is_relative_to(directories[0])


def _named_below(
    process: Path, directories: tuple[Path, Path], reader: ProcReader
) -> bool:
    """Judge a process whose link the kernel refuses by its first argument.

    A process that is not dumpable refuses even its own user. For another user's
    process nothing is read. A relative first argument says nothing about where
    the program lies; some of the host's own services refuse the link, so
    counting every refusal would keep every directory for ever.

    Returns
    -------
    bool
        Whether the first argument is an absolute path below the directory.
    """
    try:
        owner = typ.cast("os.stat_result", reader.look_up(process)).st_uid
        if owner != os.geteuid():
            return False
        arguments = reader.read_path(process / "cmdline")
    except _GONE:
        return False
    except OSError:
        return True
    first = Path(os.fsdecode(arguments.split(b"\0", 1)[0]))
    if not first.is_absolute():
        return False
    spellings = (first, Path(os.path.realpath(first)))
    return any(s.is_relative_to(d) for s in spellings for d in directories)
