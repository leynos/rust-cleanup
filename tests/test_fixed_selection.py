"""The combined pass freezes all group choices before the first operation."""

import functools
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from conftest import synthetic_identity
from hypothesis import example, given, settings
from hypothesis import strategies as st
from test_artefact_preview import DAY, OLD, _sweep, _target, make_group

from rust_cleanup import artefact_preview, group_batch, group_execution
from rust_cleanup.artefact_inventory import GroupBudget
from rust_cleanup.artefact_vocabulary import GroupState, PreservationReason
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclamation import Reclaimer

if typ.TYPE_CHECKING:
    from rust_cleanup import artefact_contracts, group_attempt, reclaim


def test_a_later_filesystem_can_displace_the_first_group(tmp_path: Path) -> None:
    """No filesystem may run before even a later budget winner is known."""
    first = _target(tmp_path, "a")
    second = _target(tmp_path, "b")
    make_group(first)
    make_group(second, "b", OLD - DAY)
    history = mock.Mock()
    budget = functools.partial(GroupBudget, max_groups=1)
    with (
        mock.patch.object(artefact_preview, "GroupBudget", budget),
        mock.patch.object(
            artefact_preview,
            "inventory_target",
            wraps=artefact_preview.inventory_target,
        ) as walk,
        mock.patch.object(Reclaimer, "reclaim", autospec=True) as reclaim,
    ):
        history.attach_mock(walk, "walk")
        history.attach_mock(reclaim, "execute")
        outcome = _sweep(
            tmp_path, identity_getter=lambda p: synthetic_identity(p.parent)
        )

    assert [call[0] for call in history.mock_calls] == [
        "walk",
        "walk",
        "execute",
        "execute",
    ], history.mock_calls
    assert outcome.artefacts is not None, "missing selection"
    (winner,) = outcome.artefacts.planned
    assert winner.group.target == second, "the older group must win"
    assert outcome.artefacts.preserved == {PreservationReason.RUN_GROUP_CAP: 1}, (
        "the displaced group must be counted"
    )


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize("refuse", [False, True])
def test_one_global_slot_never_refills(tmp_path: Path, *, refuse: bool) -> None:
    """An older winner on the second filesystem owns the only attempt."""
    first, second = _target(tmp_path, "a"), _target(tmp_path, "b")
    make_group(first)
    make_group(second, "b", OLD - DAY)
    options: dict[str, object] = {
        "identity_getter": lambda p: synthetic_identity(p.parent),
        "lease_guard": LeaseRegistry(tmp_path / "leases"),
        "monotonic": lambda: 0.0,
    }
    preview = _sweep(tmp_path, **options).artefacts
    assert preview is not None, "missing uncapped preview"
    assert {item.group.target for item in preview.planned} == {first, second}, preview
    with mock.patch.object(
        artefact_preview, "GroupBudget", functools.partial(GroupBudget, max_groups=1)
    ):
        preview = _sweep(tmp_path, **options).artefacts
        assert preview is not None, "missing capped preview"
        (winner,) = preview.planned
        assert winner.group.target == second, winner
        assert preview.preserved == {PreservationReason.RUN_GROUP_CAP: 1}, preview
        _check_dispatch(tmp_path, winner, options, refuse=refuse)
    _check_files(first, "a", retained=True)
    _check_files(second, "b", retained=refuse)


def _check_dispatch(
    root: Path,
    winner: artefact_contracts.GroupDisposition,
    options: dict[str, object],
    *,
    refuse: bool,
) -> None:
    """Observe real attempts, optionally withdrawing the winner's required lock."""
    attempt = group_batch.attempt_group
    records = []

    def observe(
        planned: artefact_contracts.GroupDisposition,
        identity: reclaim.FileIdentity,
        ports: group_attempt.AttemptPorts,
    ) -> group_attempt.Attempt:
        """Withdraw the lock after freezing and retain the real result.

        Returns
        -------
        Attempt
            The unchanged production response.
        """
        if refuse and planned.group.target == winner.group.target:
            (winner.group.target / "debug/.cargo-lock").unlink()
        result = attempt(planned, identity, ports)
        records.append(result.record)
        return result

    with (
        mock.patch.object(group_batch, "attempt_group", observe),
        mock.patch.object(
            group_execution, "remove_group", wraps=group_execution.remove_group
        ) as remove,
    ):
        _sweep(root, dry_run=False, prune_groups=True, **options)
    (record,) = records
    assert record.group == winner.group, record
    assert record.state == (GroupState.PRESERVED if refuse else GroupState.COMPLETED), (
        record
    )
    assert remove.call_count == int(not refuse), "unexpected removal"


def _check_files(
    target: Path, digit: str, *, retained: bool, name: str = "debug"
) -> None:
    """Check both output and fingerprint against the fixture's original bytes."""
    unit = digit * 16
    profile = target / name
    output = profile / "deps" / f"libp-{unit}.rlib"
    metadata = profile / ".fingerprint" / f"p-{unit}"
    if retained:
        assert output.read_bytes() == b"123456789", "output changed"
        assert (metadata / "lib-p").read_bytes() == b"12345", "fingerprint changed"
        assert (metadata / "lib-p.json").read_bytes() == b"{}", "metadata changed"
    else:
        assert not output.exists(), "winning output survived"
        assert not metadata.exists(), "winning fingerprint survived"


@settings(max_examples=16, deadline=None)
@example(mounts=[["debug"], ["release"]], ages=[0, 1], limit=1)
@given(
    mounts=st.lists(
        st.lists(st.sampled_from(("debug", "release")), min_size=1, max_size=3),
        min_size=1,
        max_size=4,
    ),
    ages=st.permutations(range(12)),
    limit=st.integers(1, 12),
)
def test_global_winners_ignore_offer_order(
    mounts: list[list[str]], ages: list[int], limit: int
) -> None:
    """Reverse mount order without changing the groups or their unique ages."""
    count = sum(map(len, mounts))
    winners = set(sorted(ages[:count], reverse=True)[:limit])
    for reverse in (False, True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = _populate(root, mounts, ages, reverse=reverse)
            _check_winners(root, files, limit, winners)


def _populate(
    root: Path, mounts: list[list[str]], ages: list[int], *, reverse: bool
) -> dict[int, tuple[Path, str, str]]:
    """Write each group with an age unique across all synthetic mounts.

    Returns
    -------
    dict[int, tuple[Path, str, str]]
        The fixture identity for each age, independent of the chosen order.
    """
    files = {}
    positions = range(len(mounts))
    for index, profiles in zip(
        positions[::-1] if reverse else positions, mounts, strict=True
    ):
        target = _target(root, f"m{index}")
        for profile in profiles:
            age = ages[len(files)]
            digit = format(age, "x")
            make_group(target, digit, OLD - age * DAY, profile)
            files[age] = (target, profile, digit)
    return files


def _check_winners(
    root: Path,
    files: dict[int, tuple[Path, str, str]],
    limit: int,
    winners: set[int],
) -> None:
    """Compare both plans, actual remover calls and surviving bytes by identity."""
    options: dict[str, object] = {
        "identity_getter": lambda path: synthetic_identity(path.parent),
        "lease_guard": LeaseRegistry(root / "leases"),
        "monotonic": lambda: 0.0,
    }
    all_groups = _sweep(root, **options).artefacts
    assert all_groups is not None, "no uncapped plan"
    assert {int(r.group.hash[0], 16) for r in all_groups.planned} == set(files), files
    with (
        mock.patch.object(
            artefact_preview,
            "GroupBudget",
            functools.partial(GroupBudget, max_groups=limit),
        ),
        mock.patch.object(
            group_execution, "remove_group", wraps=group_execution.remove_group
        ) as remove,
    ):
        preview = _sweep(root, **options).artefacts
        assert preview is not None, "no capped plan"
        assert {int(r.group.hash[0], 16) for r in preview.planned} == winners, preview
        _sweep(root, dry_run=False, prune_groups=True, **options)
    attempts = [int(call.args[0].group.hash[0], 16) for call in remove.call_args_list]
    assert sorted(attempts) == sorted(winners), attempts
    for age, (target, profile, digit) in files.items():
        _check_files(target, digit, retained=age not in winners, name=profile)
