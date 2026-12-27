"""Validate and poll the original scope handle for lease custody.

The custodian reads through the original descriptor to avoid recycled paths.
The injected environment isolates cgroup identity and population checks.
"""

import errno
import os

from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment


def _populated(events: int, kernel: CustodyEnvironment = KERNEL) -> bool | None:
    """Read scope state through its original descriptor.

    Returns
    -------
    bool | None
        ``None`` means emptiness could not be established.

    Raises
    ------
    OSError
        On an unexpected kernel read failure.
    """
    try:
        lines = kernel.read_events(events).splitlines()
    except OSError as error:
        if error.errno == errno.ENODEV:
            return False
        raise
    if b"populated 1" in lines:
        return True
    return False if b"populated 0" in lines else None


def _scope(events: int, kernel: CustodyEnvironment = KERNEL) -> bool:
    """Require a readable cgroup v2 events descriptor for a populated scope.

    Returns
    -------
    bool
        Whether a trusted supervisor supplied a live scope.

    Descriptor resolution or query failures propagate as ``OSError``.
    """
    path = kernel.readlink(events)
    return (
        path.is_relative_to("/sys/fs/cgroup")
        and path.name == "cgroup.events"
        and kernel.flags(events) & os.O_ACCMODE == os.O_RDONLY
        and _populated(events, kernel) is True
    )


def _wait_for_empty(events: int, kernel: CustodyEnvironment = KERNEL) -> None:
    """Keep the lease fence until the original cgroup reports empty.

    Examples
    --------
    A populated scope is polled until the descriptor reports ``populated 0``.
    """
    while _populated(events, kernel) is not False:
        kernel.sleep(0.1)
