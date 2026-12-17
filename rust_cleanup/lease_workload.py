"""Start a managed workload and map its status to a shell-style one.

The launcher holds the leases; this module only runs the workload's process
and turns a start failure into the status a shell would report. It owns those
two statuses, and the launcher re-exports them for callers and tests that
check the launcher's documented surface.
"""

import errno
import subprocess  # ruff: ignore[suspicious-subprocess-import] - executing the operator's workload is the purpose.
import sys
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

EXIT_NOT_EXECUTABLE = 126
EXIT_NOT_FOUND = 127

_LAUNCHER_NAME = "rust-cleanup-lease"


def run_workload(
    command: cabc.Sequence[str],
    environment: cabc.Mapping[str, str],
    descriptors: cabc.Sequence[int],
) -> int:
    """Start the workload and return its status, mapping start failures.

    Parameters
    ----------
    command : collections.abc.Sequence[str]
        Workload command words.
    environment : collections.abc.Mapping[str, str]
        Environment the workload inherits, naming its lease descriptors.
    descriptors : collections.abc.Sequence[int]
        Descriptor numbers passed to the workload.

    Returns
    -------
    int
        The workload's exit status, or a shell-style error status.

    Raises
    ------
    OSError
        If starting the workload fails for a reason other than a known
        shell-style status.
    """
    try:
        with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - operator's argv, no shell.
            list(command), env=environment, pass_fds=tuple(descriptors)
        ) as process:
            status = _wait_for(process)
    except FileNotFoundError:
        print(
            f"{_LAUNCHER_NAME}: command not found: {command[0]}",
            file=sys.stderr,
        )
        return EXIT_NOT_FOUND
    except PermissionError:
        print(
            f"{_LAUNCHER_NAME}: command is not executable: {command[0]}",
            file=sys.stderr,
        )
        return EXIT_NOT_EXECUTABLE
    except OSError as error:
        if error.errno == errno.ENOEXEC:
            print(
                f"{_LAUNCHER_NAME}: command has an unrecognized executable "
                f"format: {command[0]}",
                file=sys.stderr,
            )
            return EXIT_NOT_EXECUTABLE
        raise
    return status if status >= 0 else 128 - status


def _wait_for(process: subprocess.Popen) -> int:
    """Wait for the workload, surviving terminal interrupts it also receives.

    Returns
    -------
    int
        The workload's raw wait status.
    """
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:
            # The terminal delivered the signal to the child too. Wait for it
            # rather than abandoning a workload that still holds the lease.
            continue
