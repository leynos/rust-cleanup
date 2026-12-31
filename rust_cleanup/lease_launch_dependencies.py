"""Compose independent custody supervision and workload execution effects.

Embedding callers can replace either effect without changing the other. The
same workload callback applies to strict and legacy launches.
"""

import dataclasses as dc
import typing as typ

from rust_cleanup.custody_process import PROCESS, CustodyProcess
from rust_cleanup.lease_workload import start_workload

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(frozen=True, slots=True)
class LaunchDependencies:
    """Independent startup adapters, e.g. a fake workload with real custody.

    Attributes
    ----------
    process : CustodyProcess
        Fork, session, descriptor and diagnostic operations for the custodian.
    workload : collections.abc.Callable
        Starts the command with its environment and returns its status.
    """

    process: CustodyProcess = PROCESS
    workload: cabc.Callable[[cabc.Sequence[str], cabc.Mapping[str, str]], int] = (
        start_workload
    )
