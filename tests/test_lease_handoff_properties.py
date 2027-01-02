"""Generated descriptor identity and partial lease unwind contracts.

Generated descriptor offers complement the custody policy table and real
launcher tests by checking inherited descriptor ownership across inputs.
"""

import functools as ft
import os
import tempfile
import typing as typ
from pathlib import Path

import hypothesis as hyp
import pytest
from hypothesis import strategies as st

from rust_cleanup.lease_batch import Acquisition, RejectedLease, acquire_all
from rust_cleanup.lease_handoff import prepare_strict_descriptors
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


@hyp.given(st.lists(st.integers(min_value=1, max_value=5), min_size=1, max_size=8))
def test_strict_handoff_keeps_one_inheritable_descriptor_per_identity(
    group_sizes: list[int],
) -> None:
    """Strict inheritance deduplicates aliases while preserving distinct locks."""
    leases: list[Lease] = []
    descriptors: list[int] = []
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        _assert_strict_groups(root, group_sizes, leases, descriptors)


def _assert_strict_groups(
    tmp_path: Path, group_sizes: list[int], leases: list[Lease], descriptors: list[int]
) -> None:
    """Check every generated alias group and close its real descriptors."""
    identities: dict[tuple[int, int], list[int]] = {}
    try:
        for index, aliases in enumerate(group_sizes):
            path = tmp_path / f"lock-{index}"
            path.touch()
            primary = os.open(path, os.O_RDONLY)
            descriptors.append(primary)
            duplicates = tuple(os.dup(primary) for _ in range(aliases - 1))
            descriptors.extend(duplicates)
            leases.append(Lease(primary, path, extra_descriptors=duplicates))
            info = os.fstat(primary)
            identities[info.st_dev, info.st_ino] = [primary, *duplicates]

        selected = prepare_strict_descriptors(leases)
        # Checked after each call: a second could repair the first one's flags.
        _assert_one_inheritable_per_identity(identities, selected)
        repeated = prepare_strict_descriptors([*leases, *leases])
        _assert_one_inheritable_per_identity(identities, repeated)

        assert selected is not None, "open lock descriptors should be transferable"
        assert repeated == selected, "repeating the input cannot change selected rights"
        assert len(selected) == len(identities), "each lock identity appears once"
        assert {os.fstat(fd).st_ino for fd in selected} == {
            os.fstat(group[0]).st_ino for group in identities.values()
        }, "the selected descriptors cover every identity"
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def _assert_one_inheritable_per_identity(
    identities: dict[tuple[int, int], list[int]], selected: tuple[int, ...] | None
) -> None:
    """Require exactly the selected alias of each lock to survive exec."""
    for group in identities.values():
        inheritable = [fd for fd in group if os.get_inheritable(fd)]
        assert len(inheritable) == 1, "aliases must be closed at exec"
        assert inheritable[0] in (selected or ()), (
            "the selected alias remains inheritable"
        )


class _TrackedLease:
    """A disposable lease that records release order."""

    descriptors: tuple[int, ...] = ()

    def __init__(self, identity: int, released: list[int]) -> None:
        """Bind this lease identity to the shared release history."""
        self.identity = identity
        self.released = released

    def release(self) -> None:
        """Record one release in invocation order."""
        self.released.append(self.identity)


class _FailingRegistry:
    """Grant a generated prefix of units before refusing the next one."""

    def __init__(self, fail_at: int, released: list[int]) -> None:
        """Select the acquisition index that refuses ownership."""
        self.fail_at = fail_at
        self.released = released
        self.calls = 0

    def acquire_shared(
        self, _unit: Path, *, wait: bool
    ) -> tuple[LeaseStatus, _TrackedLease | None]:
        """Return a tracked lease until the selected refusal point.

        Returns
        -------
        tuple[LeaseStatus, _TrackedLease | None]
            A successful lease or the configured busy refusal.
        """
        del wait
        index = self.calls
        self.calls += 1
        if index == self.fail_at:
            return LeaseStatus.BUSY, None
        return LeaseStatus.ACQUIRED, _TrackedLease(index, self.released)


@hyp.given(
    unit_count=st.integers(min_value=1, max_value=8),
    failure_index=st.integers(min_value=0, max_value=7),
)
def test_partial_acquisition_unwinds_every_prior_lease_in_reverse_order(
    unit_count: int, failure_index: int
) -> None:
    """Every generated refusal point releases exactly the acquired prefix."""
    fail_at = min(failure_index, unit_count - 1)
    released: list[int] = []
    registry = _FailingRegistry(fail_at, released)
    units = [Path(f"unit-{index}") for index in range(unit_count)]

    acquisition = acquire_all(typ.cast("LeaseRegistry", registry), units, wait=False)

    assert isinstance(acquisition, Acquisition), "no lease was rejected"
    assert acquisition.status is LeaseStatus.BUSY, (
        "the primary status represents the configured refusal"
    )
    assert not acquisition.leases, "partial acquisition is never returned to the caller"
    assert released == list(reversed(range(fail_at))), (
        "every acquired lease is released in reverse order"
    )


class _ScreeningError(Exception):
    """An ordinary failure raised while a lease is being screened."""


@pytest.mark.parametrize("failure", [None, _ScreeningError, KeyboardInterrupt])
@hyp.given(
    unit_count=st.integers(min_value=1, max_value=8),
    index=st.integers(min_value=0, max_value=7),
)
def test_a_screening_refusal_unwinds_the_complete_acquired_prefix(
    failure: type[BaseException] | None, unit_count: int, index: int
) -> None:
    """A rejection or a raising screen releases every lease at any position."""
    position = min(index, unit_count - 1)
    released: list[int] = []
    registry = _FailingRegistry(unit_count, released)
    screened: list[tuple[Lease, list[int]]] = []

    def rejects(lease: Lease) -> bool:
        """Refuse only at the generated acquisition position.

        Returns
        -------
        bool
            Whether the caller cannot accept this lease.

        A configured failure is raised instead of returning at that position.
        """
        screened.append((lease, list(released)))
        refused = len(screened) == position + 1
        if refused and failure is not None:
            raise failure
        return refused

    acquire = ft.partial(
        acquire_all,
        typ.cast("LeaseRegistry", registry),
        [Path(f"unit-{n}") for n in range(unit_count)],
        wait=False,
        rejects=rejects,
    )
    if failure is None:
        assert isinstance(acquire(), RejectedLease), "rejection is its own outcome"
    else:
        with pytest.raises(failure):
            acquire()

    assert len(screened) == position + 1, "acquisition stops at the refused lease"
    assert all(not already for _, already in screened), (
        "every lease is screened while all acquired leases are still held"
    )
    assert released == list(reversed(range(position + 1))), (
        "the current and every earlier lease must be released in reverse order"
    )


class _AcquisitionFailureError(Exception):
    """The original registry failure that must escape after cleanup."""


class _RaisingRegistry(_FailingRegistry):
    """Grant a prefix, then raise one stable exception instance."""

    def __init__(
        self, fail_at: int, released: list[int], failure: _AcquisitionFailureError
    ) -> None:
        """Bind the generated failure position and original exception."""
        super().__init__(fail_at, released)
        self.failure = failure

    def acquire_shared(
        self, _unit: Path, *, wait: bool
    ) -> tuple[LeaseStatus, _TrackedLease | None]:
        """Acquire the prefix or raise the exact configured failure.

        Returns
        -------
        tuple[LeaseStatus, _TrackedLease | None]
            The inherited successful prefix acquisition result.

        The configured exception propagates at the selected position.
        """
        if self.calls == self.fail_at:
            self.calls += 1
            raise self.failure
        return super().acquire_shared(_unit, wait=wait)


@hyp.given(
    unit_count=st.integers(min_value=1, max_value=8),
    failure_index=st.integers(min_value=0, max_value=7),
)
def test_acquisition_exception_unwinds_and_preserves_original_exception(
    unit_count: int, failure_index: int
) -> None:
    """Every generated exception point unwinds prior leases before reraising."""
    fail_at = min(failure_index, unit_count - 1)
    released: list[int] = []
    failure = _AcquisitionFailureError("injected registry failure")
    registry = _RaisingRegistry(fail_at, released, failure)
    units = [Path(f"unit-{index}") for index in range(unit_count)]

    with pytest.raises(_AcquisitionFailureError) as observed:
        acquire_all(typ.cast("LeaseRegistry", registry), units, wait=False)
    assert observed.value is failure, "the original registry exception is propagated"

    assert released == list(reversed(range(fail_at))), (
        "every acquired lease is released in reverse order"
    )


@pytest.mark.parametrize("wait", [False, True])
def test_shared_launch_proceeds_beside_a_persistent_cleanup_fence(
    tmp_path: Path, *, wait: bool
) -> None:
    """A fence blocks cleanup while allowing another managed shared writer."""
    registry = LeaseRegistry(tmp_path / "registry")
    unit = tmp_path / "target"
    unit.mkdir()
    status, holder = registry.acquire_shared(unit)
    assert status is LeaseStatus.ACQUIRED, "fixture acquired"
    assert holder is not None, "fixture holds a descriptor"
    lock = next(registry.directory.glob("*.lock"))
    fence = lock.with_suffix(".pending")
    fence.hardlink_to(lock)
    holder.release()
    assert registry.try_exclusive(unit)[0] is LeaseStatus.FENCED, "cleanup refuses"
    acquired = acquire_all(registry, [unit], wait=wait)
    try:
        assert isinstance(acquired, Acquisition), "no lease was rejected"
        assert acquired.status is LeaseStatus.ACQUIRED, "shared writer starts"
        assert len(acquired.leases) == 1, "the writer retains its lease"
        assert fence.exists(), "shared launch preserves cleanup protection"
    finally:
        for lease in acquired.leases:
            lease.release()
