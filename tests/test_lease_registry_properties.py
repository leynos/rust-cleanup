"""Property contracts for generated lease acquisition and release sequences.

The fixed contract cases pin named scenarios. These properties exercise the
registry's shared and exclusive protocol across arbitrary operation orders,
checking the holder model rather than one scripted interleaving.
"""

import dataclasses
import enum
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


class _Operation(enum.Enum):
    """One generated registry operation."""

    SHARED = enum.auto()
    EXCLUSIVE = enum.auto()
    RELEASE = enum.auto()


@dataclasses.dataclass(slots=True)
class _Model:
    """The registry under test and the holders the model expects.

    Attributes
    ----------
    registry : LeaseRegistry
        Registry the generated operations act on.
    unit : pathlib.Path
        One managed unit shared by every operation.
    shared : list[Lease]
        Shared holders the model believes are live.
    exclusive : list[Lease]
        Exclusive holder the model believes is live.
    """

    registry: LeaseRegistry
    unit: Path
    shared: list[Lease] = dataclasses.field(default_factory=list)
    exclusive: list[Lease] = dataclasses.field(default_factory=list)

    def release_all(self) -> None:
        """Release every holder the model still tracks."""
        for lease in (*self.shared, *self.exclusive):
            lease.release()


_OPERATIONS = st.lists(st.sampled_from(list(_Operation)), max_size=12)


@given(operations=_OPERATIONS)
@settings(deadline=None, max_examples=40)
def test_generated_acquisitions_match_the_holder_model(
    operations: list[_Operation],
) -> None:
    """Generated orders never admit an incompatible acquisition."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        unit = root / "crate" / "target"
        unit.mkdir(parents=True)
        model = _Model(LeaseRegistry(root / "leases"), unit)
        try:
            for operation in operations:
                _apply_operation(operation, model)

            expected = (
                LeaseStatus.BUSY
                if model.shared or model.exclusive
                else LeaseStatus.ACQUIRED
            )
            assert model.registry.inspect(model.unit) is expected, (
                "the lock table disagreed with the generated holder set"
            )
        finally:
            model.release_all()


def _apply_operation(operation: _Operation, model: _Model) -> None:
    """Apply one generated operation to the registry and holder model."""
    match operation:
        case _Operation.SHARED:
            _acquire_shared(model)
        case _Operation.EXCLUSIVE:
            _acquire_exclusive(model)
        case _Operation.RELEASE:
            _release_one(model)


def _release_one(model: _Model) -> None:
    """Release one exclusive holder if any, otherwise one shared holder."""
    if model.exclusive:
        model.exclusive.pop().release()
    elif model.shared:
        model.shared.pop().release()


def _acquire_shared(model: _Model) -> None:
    """Acquire one shared lease and check it against the holder model."""
    status, lease = model.registry.acquire_shared(model.unit, wait=False)
    if model.exclusive:
        assert status is LeaseStatus.BUSY, (
            "a shared acquisition bypassed an exclusive holder"
        )
        assert lease is None, "a busy acquisition returned a lease"
        return
    assert status is LeaseStatus.ACQUIRED, (
        "a shared acquisition was refused with no exclusive holder"
    )
    assert lease is not None, "an acquired lease returned no holder"
    model.shared.append(lease)


def _acquire_exclusive(model: _Model) -> None:
    """Acquire one exclusive lease and check it against the holder model."""
    status, lease = model.registry.try_exclusive(model.unit)
    if model.shared or model.exclusive:
        assert status is LeaseStatus.BUSY, "an exclusive acquisition bypassed a holder"
        assert lease is None, "a busy acquisition returned a lease"
        return
    assert status is LeaseStatus.ACQUIRED, (
        "an exclusive acquisition was refused with no holder"
    )
    assert lease is not None, "an acquired lease returned no holder"
    model.exclusive.append(lease)
