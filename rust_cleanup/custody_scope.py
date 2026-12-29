"""Validate and poll the original scope handle for lease custody.

The custodian reads through the original descriptor to avoid recycled paths.
The injected environment isolates cgroup identity and population checks.
"""

import contextlib
import errno
import os
import typing as typ

from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.custody_policy import ScopePopulation
from rust_cleanup.custody_process import PROCESS

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.custody_diagnostics import CustodyCategory


def _populated(events: int, kernel: CustodyEnvironment = KERNEL) -> bool | None:
    """Read scope state through its original descriptor.

    For a validated cgroup v2 events handle, ``ENODEV`` establishes emptiness.
    Linux removes the original kernfs node only after rejecting populated
    cgroups and live children and preventing further migration. Other read
    failures propagate and do not authorize fence removal. See the developer
    guide for the versioned kernel source chain supporting this classification.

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


def read_population(
    events: int, kernel: CustodyEnvironment = KERNEL
) -> ScopePopulation:
    """Name unknown observations separately from known live work.

    Unrecognized records map to ``UNKNOWN``. A removed original cgroup maps
    ``ENODEV`` to ``EMPTY``. Other kernel read errors propagate without
    establishing emptiness or authorizing fence removal.

    Returns
    -------
    ScopePopulation
        The original handle's current population observation.

    Raises
    ------
    OSError
        A kernel read error other than ENODEV, which maps to EMPTY.
    """  # ruff: ignore[extraneous-docstring-exception] - _populated propagates read errors.
    population = _populated(events, kernel)
    return {
        None: ScopePopulation.UNKNOWN,
        True: ScopePopulation.POPULATED,
        False: ScopePopulation.EMPTY,
    }[population]


def _wait_for_empty(
    events: int,
    kernel: CustodyEnvironment = KERNEL,
    report: cabc.Callable[[CustodyCategory], None] = PROCESS.report,
) -> None:
    """Retain custody on unknown observations and wait for verified emptiness.

    Unknown state is reported once per custody wait. Neither an unreadable
    population nor a populated scope authorizes removal of persistent links.
    """
    has_reported_unknown = False
    while True:
        match read_population(events, kernel):
            case ScopePopulation.EMPTY:
                return
            case ScopePopulation.UNKNOWN:
                if not has_reported_unknown:
                    # Diagnostic transport failure must not end custody.
                    with contextlib.suppress(OSError):
                        report("scope-unknown")
                    has_reported_unknown = True
            case ScopePopulation.POPULATED:
                pass
        kernel.sleep(0.1)
