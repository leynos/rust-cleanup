"""Check the named locks of a single private debug attempt without listing it.

The removal observer owns its outer lease. This probe observes a sweep that
owns both claims, including a veto before any removal call. Use the existing
independent flock probe on exactly the names declared by the fixture.
"""

import contextlib
import dataclasses
import os
import sys
import typing as typ

from cargo_witness_holding import lock_state
from matrix_contract import require
from profile_guard_support import EVERY_LOCK

from rust_cleanup.lease_identity import reclaim_unit
from rust_cleanup.lease_registry import LOCK_SUFFIX
from rust_cleanup.lease_sidecar import digest
from rust_cleanup.provenance_identity import directory_identity

if typ.TYPE_CHECKING:
    import collections.abc as cabc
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


def sample_target(path: Path) -> list[int]:
    """Record a directory without listing its entries.

    Returns
    -------
    list[int]
        Device and inode, followed by the full identity when available.
    """
    info = path.lstat()
    identity = directory_identity(path)
    fields = [info.st_dev, info.st_ino]
    if identity is not None:
        fields.extend(dataclasses.astuple(identity))
    return fields


@contextlib.contextmanager
def stable_targets(root: Path) -> cabc.Generator[dict[str, list[int]]]:
    """Pin both surviving directories across the private sweep.

    Yields
    ------
    dict[str, list[int]]
        Initial samples keyed by relative name, for example first/target.
    """
    with contextlib.ExitStack() as stack:
        samples = {}
        for name in ("first/target", "last/target"):
            path = root / name
            descriptor = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, descriptor)
            held = os.fstat(descriptor)
            samples[name] = sample_target(path)
            require(
                samples[name][:2] == [held.st_dev, held.st_ino],
                "phase identity changed",
            )
        try:
            yield samples
        finally:
            if sys.exception() is None:
                for name, before in samples.items():
                    require(
                        sample_target(root / name) == before,
                        ("phase identity changed", name),
                    )
