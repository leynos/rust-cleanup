"""Qualify reclamation_effects against real disposable removal controls.

Shared fixtures drive the production guard and remover, compare the physical
survivor tree and require independent guard release. Delivery and audit tests
reuse these fixtures; no native Cargo or measured-byte claim follows.
"""

import contextlib
import dataclasses
import itertools
import os
import typing as typ
from pathlib import PurePosixPath
from unittest import mock

import pytest
import relisting_support as planning
from attempt_support import ORDER, Disturbed, attempt, failing
from hypothesis import given
from hypothesis import strategies as st
from reclamation_effects import Effects
from test_combined_sequence_support import released_guards
from test_group_survival_properties import _everything

from rust_cleanup import group_relisting, group_removal
from rust_cleanup.artefact_contracts import GroupDisposition
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus
from rust_cleanup.removal import delete_directory

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup, Member


def _group(root: Path, layout: GroupLayout) -> ArtefactGroup:
    """Write the certified fixture grammar and plan it through production code.

    Returns
    -------
    ArtefactGroup
        The sole real, guarded removal candidate.
    """
    target = root / "target"
    planning.write_unit(target, layout)
    (group,) = planning.planned(target, planning.invocation())
    assert group.entries == len(ORDER[layout]), (
        "the handwritten complete member count differs"
    )
    return group


def completed_record(record: object, layout: GroupLayout) -> GroupDisposition:
    """Require a real complete record with the handwritten member sequence.

    Returns
    -------
    GroupDisposition
        The original result, for example after a complete owned fixture removal.
    """
    assert isinstance(record, GroupDisposition), record
    assert record.state is GroupState.COMPLETED, record
    assert tuple(map(str, record.completed_members)) == ORDER[layout], record
    return record


def _run(
    group: ArtefactGroup,
    effects: Effects,
    home: Path,
    *,
    fault: tuple[int, BaseException] | tuple[int, BaseException, bool] | None = None,
) -> list[object]:
    """Retain the outer lease and independently rule out leaked holders.

    Returns
    -------
    list[object]
        The original attempt's delivered disposition, without a new projection.
    """
    status, lease = LeaseRegistry(home / "leases").try_exclusive(group.target)
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, "the fixture must hold the outer lease"
    reached: list[object] = []
    try:
        with lease, effects.group(group), pytest.MonkeyPatch.context() as patch:
            effects.watch(patch)
            if fault is not None:
                failing(patch, fault[0], fault[1], after=len(fault) == 3 and fault[2])
            attempt(
                group, reached, Disturbed(remove_for_real=True, kept=effects.record)
            )
    finally:
        released_guards(home, group.target)
    return reached


def _prefix(
    group: ArtefactGroup, before: dict, effects: Effects, expected: tuple[str, ...]
) -> None:
    """Compare both physical names and observer reports with a handwritten prefix."""
    remaining = _everything(group.target)
    assert set(before) - set(remaining) == set(expected), (
        "only the expected owned names may disappear"
    )
    assert remaining == {
        name: value for name, value in before.items() if name not in expected
    }, "surviving fixture entries must retain their identities and contents"
    (confirmed,) = effects.confirmed.values()
    assert tuple(map(str, confirmed)) == expected, (
        "confirmation must match the independent physical prefix"
    )


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_completed_effects_match_the_physical_complement(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Confirmed members, disposition and remaining names agree independently."""
    group = _group(tmp_path, layout)
    before = _everything(group.target)
    effects = Effects(clock=itertools.count(0, 100).__next__, limit=len(before))
    (record,) = _run(group, effects, tmp_path / "home")
    completed_record(record, layout)
    _prefix(group, before, effects, ORDER[layout])
    assert effects.first_file is not None, "a real file went"
    assert effects.first_group is not None, "a real completed group was delivered"
    assert effects.first_file < effects.first_group, "delivery follows removal"
    assert effects.first_whole is None, "retained target is not a whole removal"
    effects.require_consistent()


@pytest.mark.parametrize("layout", list(GroupLayout))
@given(step=st.integers(min_value=0, max_value=9))
def test_failed_unlinks_never_count_as_completed_groups(
    tmp_path_factory: pytest.TempPathFactory, layout: GroupLayout, step: int
) -> None:
    """A pre-syscall failure leaves exactly the successful prefix, if any."""
    tmp_path = tmp_path_factory.mktemp("effects")
    step %= len(ORDER[layout])
    group = _group(tmp_path, layout)
    before = _everything(group.target)
    effects = Effects(limit=len(_everything(group.target)))
    (record,) = _run(
        group,
        effects,
        tmp_path / "home",
        fault=(step, PermissionError("directed unlink")),
    )
    assert isinstance(record, GroupDisposition), record
    assert record.state is (GroupState.FAILED if step else GroupState.PRESERVED), record
    _prefix(group, before, effects, ORDER[layout][:step])
    assert (effects.first_file is not None) == bool(step), (
        "file timing requires at least one successful unlink"
    )
    assert effects.first_group is None, "a failed group supplies no completion time"
    effects.require_consistent()


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_cancellation_keeps_exception_identity_and_only_confirmed_effects(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """An interrupt's speculative last member cannot become a completed group."""
    group = _group(tmp_path, layout)
    before = _everything(group.target)
    effects = Effects(limit=len(_everything(group.target)))
    cancelled = KeyboardInterrupt("directed cancellation")
    with pytest.raises(KeyboardInterrupt) as caught:
        _run(group, effects, tmp_path / "home", fault=(1, cancelled))
    assert caught.value is cancelled, "the observer must preserve the original error"
    _prefix(group, before, effects, ORDER[layout][:1])
    assert effects.first_file is not None, "the earlier unlink returned normally"
    assert effects.first_group is None, "cancellation supplies no group completion"


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_no_op_return_and_completion_record_cannot_qualify(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: GroupLayout
) -> None:
    """A lying remover and terminal record fail the independent name probes."""
    group = _group(tmp_path, layout)
    before = _everything(group.target)
    effects = Effects(limit=len(_everything(group.target)))
    monkeypatch.setattr(group_removal, "_take", lambda *_args: None)
    _run(group, effects, tmp_path / "home")
    assert _everything(group.target) == before, "the seeded remover did nothing"
    assert effects.first_file is None, "a normal return is insufficient"
    assert effects.first_group is None, "the terminal word is insufficient"
    assert effects.uncertain["member-still-present"] > 0, (
        "the name probe must detect the seeded no-op"
    )
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


@pytest.mark.parametrize("interrupted", [False, True])
def test_whole_completion_needs_the_real_name_to_disappear(
    tmp_path: Path,
    *,
    interrupted: bool,
) -> None:
    """A false success is rejected before the actual deletion positive control."""
    target = tmp_path / "target"
    target.mkdir()
    (target / "output").write_bytes(b"owned")
    false = Effects(limit=2)
    false.whole(target, succeeded=True)
    assert false.first_whole is None, (
        "a false deleter success cannot establish completion time"
    )
    with pytest.raises(ValueError, match="uncertain reclamation"):
        false.require_consistent()
    error = KeyboardInterrupt("owned whole observation interruption")
    actual = Effects(
        limit=2, clock=mock.Mock(side_effect=[0, error if interrupted else 1])
    )
    registry = LeaseRegistry(tmp_path / "leases")
    status, lease = registry.try_exclusive(target)
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, status
    reacquired = False
    expectation = (
        pytest.raises(KeyboardInterrupt) if interrupted else contextlib.nullcontext()
    )
    with expectation as caught:
        try:
            with lease:
                actual.whole(target, succeeded=delete_directory(target))
        finally:
            status, again = registry.try_exclusive(target)
            assert status is LeaseStatus.ACQUIRED, status
            assert again is not None, status
            again.release()
            reacquired = True
    assert reacquired, "independent reacquisition was skipped after interruption"
    assert not target.exists(), "the positive control must physically remove the target"
    if interrupted:
        assert caught is not None, "the original observation interruption was lost"
        assert caught.value is error, (
            "independent cleanup replaced the original exception"
        )
        assert actual.first_whole is None, "interrupted observation supplied completion"
    else:
        assert actual.first_whole is not None, (
            "a real completed whole removal must supply its time"
        )
    actual.require_consistent()


def test_terminal_only_and_cross_identity_records_do_not_supply_completion(
    tmp_path: Path,
) -> None:
    """Equal hashes in different targets or grammars cannot share observations."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    effects = Effects(limit=len(_everything(group.target)))
    with effects.group(group):
        for other in (
            group,
            dataclasses.replace(group, target=tmp_path / "other/target"),
            dataclasses.replace(group, layout=GroupLayout.PER_UNIT),
        ):
            effects.record(
                GroupDisposition(
                    other,
                    GroupState.COMPLETED,
                    completed_members=(PurePosixPath(ORDER[GroupLayout.LEGACY][0]),),
                )
            )
    assert effects.first_group is None, (
        "terminal words alone cannot establish group completion"
    )
    assert effects.uncertain["completed-without-prefix"] == 3, (
        "all three unsupported completions must remain uncertain"
    )
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


@contextlib.contextmanager
def held_first_output(
    group: ArtefactGroup,
    home: Path,
) -> cabc.Generator[tuple[int, Path, Member]]:
    """Share real fixture admission and the first handwritten output boundary.

    Yields
    ------
    tuple[int, Path, Member]
        Held parent, owned output name and its original manifest identity.
    """
    status, lease = LeaseRegistry(home / "leases").try_exclusive(group.target)
    assert status is LeaseStatus.ACQUIRED, status
    assert lease is not None, status
    try:
        with lease, planning.guarded(group) as held:
            listing = group_relisting.relist(held, group, frozenset())
            member = next(
                (
                    m
                    for m in listing.members
                    if m.relative_path == ORDER[group.layout][0]
                ),
                None,
            )
            assert member is not None, "the handwritten first output is missing"
            path = group.target / member.relative_path
            parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                yield parent, path, member
            finally:
                os.close(parent)
    finally:
        released_guards(home, group.target)


@pytest.mark.parametrize("replacement", ["absent", "file", "link"])
def test_prior_absence_or_replacement_cannot_be_attributed_to_this_remover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, replacement: str
) -> None:
    """The expected inode must still occupy its name before the observed call."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    effects = Effects(limit=len(_everything(group.target)))
    monkeypatch.setattr(group_removal, "_take", lambda *_args: None)
    with held_first_output(group, tmp_path) as (parent, path, member):
        original = path.with_name(path.name + ".old")
        path.rename(original)
        match replacement:
            case "file":
                path.write_bytes(b"replacement")
            case "link":
                path.symlink_to(original.name)
        with effects.group(group):
            effects.watch(monkeypatch)
            group_removal._take(os.unlink, (parent, path.name), member, [])
    assert original.read_bytes() == b"x", "the prior inode must survive"
    assert effects.first_file is None, (
        "prior absence or replacement cannot supply unlink timing"
    )
    assert effects.uncertain["member-before"] == 1, (
        "the original inode must be independently checked before the call"
    )
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


@pytest.mark.parametrize("changed", ["bytes", "inode"])
def test_survivor_changes_invalidate_an_otherwise_completed_receipt(
    tmp_path: Path, changed: str
) -> None:
    """Correct removal counts cannot hide changed contents or a replaced lock."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    before = _everything(group.target)
    effects = Effects(limit=len(_everything(group.target)))
    _run(group, effects, tmp_path / "home")
    lock = group.target / "debug/.cargo-lock"
    if changed == "bytes":
        lock.write_bytes(b"changed")
    else:
        lock.rename(tmp_path / "previous-lock")
        lock.write_bytes(b"")
    with pytest.raises(AssertionError, match="surviving fixture entries"):
        _prefix(group, before, effects, ORDER[GroupLayout.LEGACY])
