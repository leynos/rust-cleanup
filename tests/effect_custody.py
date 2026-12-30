"""Keep debug removal observations tied to the original fixture locks.

The audit_effect_probe and test_reclamation_effects fixtures use guarded_effect
so that neither a successful unlink nor a cancellation can hide a changed
lock. A new lock with the same name could otherwise appear correctly released.

_claim requires an acquired lease from rust_cleanup.lease_registry with the
status defined by rust_cleanup.reclaim. _identities pairs descriptor identities
with the profile names from profile_guard_support. Its state probes check
exclusive custody immediately before group_removal takes each member and free
profile locks after unwinding, while a fresh outer claim checks reacquisition.
"""

import contextlib
import os
import typing as typ

import pytest
from matrix_contract import require
from profile_guard_support import EVERY_LOCK, before_call, states

from rust_cleanup import group_removal
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_handle import Lease


def _claim(registry: LeaseRegistry, target: Path) -> Lease:
    """Acquire a new independent claim on the private fixture.

    Returns
    -------
    Lease
        The original outer claim or a fresh claim after all attempts.

    Raises
    ------
    AssertionError
        Acquisition failed or supplied no holder.
    """
    status, lease = registry.try_exclusive(target)
    require(status is LeaseStatus.ACQUIRED, status)
    if lease is None:
        message = "missing acquired lease"
        raise AssertionError(message)
    return lease


def _identities(lease: Lease, profile: Path) -> tuple[tuple[int, int], ...]:
    """Bind all lease descriptors and each named lock without following links.

    Returns
    -------
    tuple
        Ordered device and inode pairs, including conditional locks.
    """
    facts = [os.fstat(fd) for fd in lease.descriptors]
    facts.extend((profile / name).lstat() for name in EVERY_LOCK)
    return tuple((item.st_dev, item.st_ino) for item in facts)


@contextlib.contextmanager
def guarded_effect(home: Path, target: Path) -> cabc.Generator[None]:
    """Verify actual member custody and independent release after unwinding.

    Yields
    ------
    None
        One serial removal fixture owns the outer lease. The production
        attempt must still acquire its own profile guard.
    """
    registry = LeaseRegistry(home / "leases")
    profile = target / "debug"
    with _claim(registry, target) as lease:
        original = _identities(lease, profile)

        def check(_args: tuple[object, ...]) -> None:
            """Inspect the real claims at entry to the member operation."""
            require(_identities(lease, profile) == original, "changed fixture lock")
            # The standalone child has no pytest-bdd configuration. Its
            # observations must also survive disabled Python assertions.
            status, shared = registry.acquire_shared(target, wait=False)
            if shared is not None:
                shared.release()
            require((status, shared) == (LeaseStatus.BUSY, None), status)
            require(
                states(profile) == dict.fromkeys(EVERY_LOCK, "exclusive"),
                "unprotected fixture member",
            )

        try:
            with pytest.MonkeyPatch.context() as patch:
                before_call(patch, (group_removal, "_take"), check)
                yield
        finally:
            lease.release()
            with _claim(registry, target) as again:
                require(_identities(again, profile) == original, "changed fixture lock")
                require(
                    states(profile) == dict.fromkeys(EVERY_LOCK, "free"),
                    "fixture retained a profile guard",
                )
