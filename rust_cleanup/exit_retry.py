"""Look again at a build process that was caught in the middle of exiting.

``do_exit()`` takes a thread's working directory away before the whole process
shows as ending: another thread may not have set ``PF_EXITING`` yet, or the
thread count may not yet be covered by the threads seen. For a few
milliseconds, longer under load, the process is neither readable nor
established as ended, and one such process makes a snapshot uncertain, which
keeps every target.

So a process with no ``cwd`` link that could not be inspected is set aside
until the rest of the table has been read, and then inspected again from the
beginning: one that has execed in the meantime is read as what it now is. One
still unsettled is retried after each of :data:`PAUSES`, which the whole
snapshot shares. What never settles, such as a main thread that left its
workers running, stays uncertain.
"""

import contextlib
import os
import typing as typ

from rust_cleanup.proc_exit import KERNEL

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.proc_exit import ProcReader

# Seconds waited before each further look; 30 ms in all.
PAUSES = (0.0, 0.002, 0.004, 0.008, 0.016)


def lacks_cwd_link(process: Path, reader: ProcReader = KERNEL) -> bool:
    """Return whether the main thread of ``process`` has no working directory.

    Returns
    -------
    bool
        ``True`` only when reading the link fails with ``ENOENT``.
    """
    try:
        descriptor = reader.open_directory(process, None)
    except OSError:
        return False
    try:
        reader.read_link(descriptor, "cwd")
    except FileNotFoundError:
        return True
    except OSError:
        return False
    finally:
        with contextlib.suppress(OSError):
            os.close(descriptor)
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
