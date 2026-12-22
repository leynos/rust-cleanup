"""Start a workload without a lease after a refusal, when the caller asks.

A wrapper in front of every build must not stop one if it can help it, so with
``--unleased-on-refusal`` the launcher records the refusal and runs the
workload anyway. "Unleased" means the cleaner cannot be relied on to see the
lease, not that the cleaner is ignored:
:mod:`rust_cleanup.lease_unleased_locks` first takes every lock a cleaner could
be holding on the trees the workload would write, and the start is still
refused where that cannot be done. :mod:`rust_cleanup.lease_journal` records
the run.
"""

import typing as typ

from rust_cleanup.lease_handoff import handoff_environment
from rust_cleanup.lease_journal import record_unleased
from rust_cleanup.lease_lock import close_all
from rust_cleanup.lease_unleased_locks import hold_reachable_locks
from rust_cleanup.lease_workload import say, start_workload
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import datetime as dt
    from pathlib import Path

    from rust_cleanup.lease_lock_targets import Workload
    from rust_cleanup.lease_refusal import RefusalClass

_REFUSING = "refusing to start: "


class UnleasedStart(typ.NamedTuple):
    """What starting past a refusal needs.

    Attributes
    ----------
    journal : pathlib.Path
        Journal the run is recorded in.
    workload : Workload
        Workload to start.
    registry_directory : pathlib.Path
        Registry holding the lock files.
    wait : bool
        Whether to wait for an exclusive holder.
    now : collections.abc.Callable[[], datetime.datetime]
        Clock the journal line is stamped with.
    """

    journal: Path
    workload: Workload
    registry_directory: Path
    wait: bool
    now: cabc.Callable[[], dt.datetime]


def start_unleased(
    start: UnleasedStart,
    refusal: RefusalClass,
    message: str,
    *,
    refused_status: int,
) -> int:
    """Hold what a cleaner could hold, record the refusal, and exec.

    Parameters
    ----------
    start : UnleasedStart
        The invocation to start.
    refusal : RefusalClass
        Class the launcher would have refused in.
    message : str
        Human-readable reason for that refusal.
    refused_status : int
        Status to return when the start must be refused after all.

    Returns
    -------
    int
        ``refused_status`` or a start-failure status. A started workload does
        not return.

    Examples
    --------
    An unstartable command reports the shell's status:

    >>> import datetime, pathlib, tempfile
    >>> from rust_cleanup.lease_lock_targets import Workload
    >>> from rust_cleanup.lease_refusal import RefusalClass
    >>> with tempfile.TemporaryDirectory() as directory:
    ...     root = pathlib.Path(directory)
    ...     workload = Workload(["no-such-workload"], {"PATH": "/none"}, root)
    ...     start = UnleasedStart(
    ...         root / "log", workload, root / "registry", False,
    ...         lambda: datetime.datetime.now(datetime.UTC),
    ...     )
    ...     start_unleased(
    ...         start, RefusalClass.UNRESOLVED, "why", refused_status=2
    ...     )
    127
    """
    workload = start.workload
    held = hold_reachable_locks(start.registry_directory, workload, wait=start.wait)
    if held.status is LeaseStatus.BUSY:
        say(f"{_REFUSING}another holder owns a managed build tree")
        return refused_status
    if held.status is not LeaseStatus.ACQUIRED:
        say(f"{_REFUSING}{held.reason}")
        return refused_status
    try:
        environment = dict(workload.environment)
        if held.descriptors:
            passed_on = handoff_environment(
                environment, start.registry_directory, held.descriptors
            )
            if passed_on is None:
                # Locks that close at exec would protect nothing.
                say(f"{_REFUSING}cannot pass the held build-tree locks on")
                return refused_status
            environment = passed_on
        # The workload is about to start, so the reason must not say otherwise.
        reason = message.removeprefix(_REFUSING)
        announce(refusal, reason, held.skipped)
        record_unleased(start.journal, refusal, reason, now=start.now)
        return start_workload(workload.command, environment)
    finally:
        # Reached only when the start failed; a started workload keeps them.
        close_all(list(held.descriptors))


def announce(
    refusal: RefusalClass, message: str, skipped: cabc.Sequence[str] = ()
) -> None:
    """Say on standard error why the workload is about to run unleased.

    Parameters
    ----------
    refusal : RefusalClass
        Class the launcher would have refused in.
    message : str
        Human-readable reason.
    skipped : collections.abc.Sequence[str], default=()
        Locks passed over because no cleaner could hold them.

    Examples
    --------
    >>> from rust_cleanup.lease_refusal import RefusalClass
    >>> announce(RefusalClass.UNRESOLVED, "no manifest")
    """
    say(message)
    for line in skipped:
        say(f"no lock taken: {line}")
    say(f"starting the workload without a lease ({refusal.value})")
