"""Challenge the dispatcher independently of selection and command reporting."""

import contextlib
import dataclasses
import typing as typ
from unittest import mock

import pytest
from attempt_support import stub
from attempt_world import World
from test_group_batch import UNIT, A, _batch, _leases, _unit

from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.group_batch import run_batch
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.profile_guard import GuardOutcome


def test_batch_cap_without_prior_selection() -> None:
    """Run 512 successes directly and require an untouched final position."""
    batch = _batch([(A, "debug")] * 513)
    world = World(A)
    run_batch(batch, _leases(world), world.ports(), resolve=_unit)
    assert world.calls.count("remove") == 512, "extra removal"
    assert [r.group for r in world.records] == [r.group for r in batch.records], (
        "changed positions"
    )
    *completed, last = world.records
    assert all(r.completed_members == world.removes for r in completed), completed
    assert last.reason is Reason.BATCH_GROUP_CAP, last
    assert not last.completed_members, last


@pytest.mark.parametrize("inner", [True, False])
@pytest.mark.parametrize("interrupted", [True, False])
def test_batch_release_errors(*, inner: bool, interrupted: bool) -> None:
    """A release error escapes alone and annotates an earlier interruption."""
    world = World(A)
    fault = RuntimeError("release")
    stop = KeyboardInterrupt()
    outer = mock.Mock(side_effect=None if inner else fault)
    registry = stub(
        try_exclusive=lambda _: (LeaseStatus.ACQUIRED, stub(unit=UNIT, release=outer))
    )

    @contextlib.contextmanager
    def guard(target: Path, profile: PurePosixPath) -> cabc.Generator[GuardOutcome]:
        """Inject failure after releasing the inner guard.

        Yields
        ------
        GuardOutcome
            The scripted acquisition.
        """
        try:
            with world.hold(target, profile) as result:
                yield result
        finally:
            if inner:
                raise fault

    ports = dataclasses.replace(
        world.ports(),
        guard=guard,
        running=mock.Mock(side_effect=stop) if interrupted else lambda _: False,
    )
    expected = stop if interrupted else fault
    with pytest.raises(type(expected)) as raised:
        run_batch(_batch([(A, "debug")]), registry, ports, resolve=_unit)
    assert raised.value is expected, "lost primary"
    assert world.calls.count("release") == 1, "inner release count"
    outer.assert_called_once_with()
    if interrupted:
        operation = "Profile guard" if inner else "Group lease"
        assert stop.__notes__ == [f"{operation} release also failed (RuntimeError)"], (
            "lost secondary"
        )
