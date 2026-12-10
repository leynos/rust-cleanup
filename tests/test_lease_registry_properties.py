"""Property contracts for generated lease acquisition and release sequences.

The fixed contract cases pin named scenarios. These properties exercise the
registry's shared and exclusive protocol across arbitrary operation orders,
checking the holder model rather than one scripted interleaving.
"""

import enum
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


class _Operation(enum.Enum):
    """One generated registry operation."""

    SHARED = "shared"
    EXCLUSIVE = "exclusive"
    RELEASE = "release"


_OPERATIONS = st.lists(st.sampled_from(list(_Operation)), max_size=12)


@given(operations=_OPERATIONS)
@settings(deadline=None, max_examples=40)
def test_generated_acquisitions_match_the_holder_model(
    operations: list[_Operation],
) -> None:
    """Generated orders never admit an incompatible acquisition."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        registry = LeaseRegistry(root / "leases")
        unit = root / "crate" / "target"
        unit.mkdir(parents=True)
        shared: list[Lease] = []
        exclusive: list[Lease] = []
        try:
            for operation in operations:
                if operation is _Operation.SHARED:
                    _acquire_shared(registry, unit, shared, exclusive)
                elif operation is _Operation.EXCLUSIVE:
                    _acquire_exclusive(registry, unit, shared, exclusive)
                elif operation is _Operation.RELEASE and exclusive:
                    exclusive.pop().release()
                elif operation is _Operation.RELEASE and shared:
                    shared.pop().release()

            expected = LeaseStatus.BUSY if shared or exclusive else LeaseStatus.ACQUIRED
            assert registry.inspect(unit) is expected, (
                "the lock table disagreed with the generated holder set"
            )
        finally:
            for lease in (*shared, *exclusive):
                lease.release()


def _acquire_shared(
    registry: LeaseRegistry,
    unit: Path,
    shared: list[Lease],
    exclusive: list[Lease],
) -> None:
    """Acquire one shared lease and check it against the holder model."""
    status, lease = registry.acquire_shared(unit, wait=False)
    if exclusive:
        assert status is LeaseStatus.BUSY, (
            "a shared acquisition bypassed an exclusive holder"
        )
        assert lease is None, "a busy acquisition returned a lease"
        return
    assert status is LeaseStatus.ACQUIRED, (
        "a shared acquisition was refused with no exclusive holder"
    )
    assert lease is not None, "an acquired lease returned no holder"
    shared.append(lease)


def _acquire_exclusive(
    registry: LeaseRegistry,
    unit: Path,
    shared: list[Lease],
    exclusive: list[Lease],
) -> None:
    """Acquire one exclusive lease and check it against the holder model."""
    status, lease = registry.try_exclusive(unit)
    if shared or exclusive:
        assert status is LeaseStatus.BUSY, "an exclusive acquisition bypassed a holder"
        assert lease is None, "a busy acquisition returned a lease"
        return
    assert status is LeaseStatus.ACQUIRED, (
        "an exclusive acquisition was refused with no holder"
    )
    assert lease is not None, "an acquired lease returned no holder"
    exclusive.append(lease)
