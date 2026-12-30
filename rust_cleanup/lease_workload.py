"""Replace the launcher with a managed workload.

The launcher execs the workload rather than supervising it. The lease
descriptors are inheritable, so the kernel holds the lease for as long as the
workload, and signals, terminal handling, and the exit status are the
workload's own with nothing forwarded or translated. This module also turns a
start failure into the status a shell would report; it owns those two
statuses, and the launcher re-exports them for callers and tests that check
the launcher's documented surface.
"""

import contextlib
import errno
import os
import signal
import sys
import typing as typ

from rust_cleanup.lease_streams import (
    keep_standard_descriptors_open,
    write_diagnostic,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

EXIT_NOT_EXECUTABLE = 126
EXIT_NOT_FOUND = 127

_LAUNCHER_NAME = "rust-cleanup-lease"

# CPython ignores these for itself, and an ignored signal stays ignored across
# exec, so a workload such as ``yes | head`` would see write errors instead of
# ending quietly.
_IGNORED_BY_PYTHON = (signal.SIGPIPE, signal.SIGXFSZ)


def start_workload(
    command: cabc.Sequence[str], environment: cabc.Mapping[str, str]
) -> int:
    """Become ``command``, returning only when it cannot be started.

    Every inheritable descriptor passes to the workload, so the caller must
    have made non-inheritable any that must stay behind. Before the exec,
    any of descriptors 0, 1, and 2 that would close at it is given to the
    null device in this process.

    Parameters
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    environment : collections.abc.Mapping[str, str]
        Environment the workload receives.

    Returns
    -------
    int
        A shell-style status for a workload that could not be started. A
        started workload never returns here.

    Raises
    ------
    OSError
        If starting the workload fails for a reason other than a known
        shell-style status.

    Examples
    --------
    >>> start_workload(["no-such-workload"], {"PATH": "/nonexistent"})
    127
    """
    keep_standard_descriptors_open()
    try:
        return replace_process(command, environment)
    except FileNotFoundError:
        say(f"command not found: {command[0]}")
        return EXIT_NOT_FOUND
    except PermissionError:
        say(f"command is not executable: {command[0]}")
        return EXIT_NOT_EXECUTABLE
    except OSError as error:
        if error.errno == errno.ENOEXEC:
            say(f"command has an unrecognized executable format: {command[0]}")
            return EXIT_NOT_EXECUTABLE
        raise


def replace_process(
    command: cabc.Sequence[str], environment: cabc.Mapping[str, str]
) -> typ.NoReturn:
    """Exec ``command`` over this process, searching the environment's PATH.

    This is the only point the launcher cannot return from, kept apart so that
    in-process tests can stand a child process in for it. A workload that
    cannot be executed leaves this process's signal handling as it was and
    lets the ``OSError`` from the exec escape.

    Parameters
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    environment : collections.abc.Mapping[str, str]
        Environment the workload receives.
    """
    # A stream is ``None`` when the process was started without its descriptor.
    for stream in filter(None, (sys.stdout, sys.stderr)):
        with contextlib.suppress(OSError, ValueError):
            stream.flush()
    previous = [
        (number, signal.signal(number, signal.SIG_DFL)) for number in _IGNORED_BY_PYTHON
    ]
    try:
        os.execvpe(command[0], list(command), dict(environment))  # ruff: ignore[start-process-with-no-shell] - operator's argv, no shell.
    finally:
        for number, handler in previous:
            signal.signal(number, handler)


def say(message: str) -> None:
    """Write one launcher diagnostic, losing it rather than failing.

    Parameters
    ----------
    message : str
        Text to report, without the launcher's name prefix.

    Examples
    --------
    >>> say("starting")
    """
    write_diagnostic(f"{_LAUNCHER_NAME}: {message}", sys.stderr)
