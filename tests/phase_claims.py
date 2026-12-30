"""Check the named locks of a single private debug attempt without listing it.

The removal observer owns its outer lease. This probe observes a sweep that
owns both claims, including a veto before any removal call. Use the existing
independent flock probe on exactly the names declared by the fixture.
"""

import dataclasses
import os
import typing as typ

from cargo_witness_holding import lock_state
from matrix_contract import require
from profile_guard_support import EVERY_LOCK

from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_registry import LOCK_SUFFIX
from rust_cleanup.lease_sidecar import digest

if typ.TYPE_CHECKING:
    from pathlib import Path


@dataclasses.dataclass(frozen=True, slots=True)
class Claims:
    """Retain each original identity from group entry until after unwind."""

    originals: dict[Path, os.stat_result]

    @classmethod
    def capture(cls, home: Path, target: Path) -> Claims:
        """Bind the production registry name and the fixture's profile names.

        Returns
        -------
        Claims
            For example, the conditional debug lock is always present here.
        """
        outer = home / "leases" / (digest(reclaim_unit(target)) + LOCK_SUFFIX)
        names = [outer, *(target / "debug" / name for name in EVERY_LOCK)]
        return cls({path: path.lstat() for path in names})

    def check(self, expected: str) -> None:
        """Require contention during observation or independent claims on release."""
        for path, original in self.originals.items():
            require(os.path.samestat(original, path.lstat()), "changed phase lock")
            require(lock_state(path) == expected, f"expected {expected} phase lock")
            require(os.path.samestat(original, path.lstat()), "replaced phase lock")
