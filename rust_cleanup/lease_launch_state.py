"""Resolved launcher inputs shared by acquisition and start commands.

The launcher composes effects once, then each command receives the same
invocation values while retaining its own lifecycle responsibility.
"""

import dataclasses
import datetime as dt
import typing as typ
from pathlib import Path

from rust_cleanup import (
    lease_custody,
)
from rust_cleanup.custody_policy import OfferKind
from rust_cleanup.custody_process import PROCESS
from rust_cleanup.lease_registry import LeaseRegistry, default_registry_path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.custody_diagnostics import CustodyCategory
    from rust_cleanup.lease_refusal import RefusalChannel

type CustodianStarter = cabc.Callable[
    [OfferKind, Path, tuple[int, ...]], lease_custody.CustodianStart
]


def _utc_now() -> dt.datetime:
    """Return the current time in UTC.

    Returns
    -------
    datetime.datetime
        An aware timestamp.
    """
    return dt.datetime.now(dt.UTC)


@dataclasses.dataclass(frozen=True, slots=True)
class Execution:
    """The resolved invocation one launcher execution runs.

    The custody command receives the preclassified offer. Its failure path
    releases held leases and reports the refusal before the diagnostic sink.
    """

    command: cabc.Sequence[str]
    units: cabc.Sequence[Path]
    cwd: Path
    environment: cabc.Mapping[str, str]
    registry: LeaseRegistry | None
    channel: RefusalChannel
    workload: (
        cabc.Callable[[cabc.Sequence[str], cabc.Mapping[str, str]], int] | None
    ) = None
    custodian_start: CustodianStarter = lease_custody.start_custodian
    report: cabc.Callable[[CustodyCategory], None] = PROCESS.report
    offer_kind: OfferKind = OfferKind.ABSENT
    strict: bool = False
    wait: bool = True
    unleased_journal: Path | None = None
    now: cabc.Callable[[], dt.datetime] = _utc_now

    def lease_registry(self) -> LeaseRegistry:
        """Return the injected registry, else the supplied environment's own.

        Every path that locks asks here, so that it agrees with the workload,
        and with any cleaner the workload starts, about where the locks are.

        Returns
        -------
        LeaseRegistry
            The registry to lock in.

        Raises
        ------
        CleanupError
            If no injected registry exists and no home can be found.
        """  # ruff: ignore[extraneous-docstring-exception] - raised by the XDG lookup.
        if self.registry is not None:
            return self.registry
        return LeaseRegistry(default_registry_path(self.environment))
