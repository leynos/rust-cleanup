"""Challenge complete and unique delivery of observed reclamation outcomes.

Use reclamation_effects with the real removal fixtures from
test_reclamation_effects to distinguish full confirmation from forged prefixes,
duplicate terminals, crossed identities and exhausted observation budgets.
"""

import dataclasses
import os
import typing as typ
from pathlib import PurePosixPath

import pytest
from attempt_support import ORDER
from reclamation_effects import Effects
from test_group_survival_properties import _everything
from test_reclamation_effects import _group, _run, completed_record

from rust_cleanup.artefact_contracts import GroupDisposition
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.artefact_contracts import ArtefactGroup, Member


@pytest.fixture
def legacy_row(tmp_path: Path) -> tuple[ArtefactGroup, Effects]:
    """Bind the owned group and its declared physical observation budget.

    Returns
    -------
    tuple[ArtefactGroup, Effects]
        Fresh legacy fixture and a separate empty observer.
    """
    group = _group(tmp_path, GroupLayout.LEGACY)
    return group, Effects(limit=len(_everything(group.target)))


def uncompleted(effects: Effects) -> None:
    """Reject publication of a missing or uncertain completion witness."""
    assert effects.first_group is None, "an uncertain row supplied group completion"
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("deliver_failure", [False, True])
def test_a_failed_prefix_cannot_be_reported_as_a_completed_group(
    tmp_path: Path, layout: GroupLayout, *, deliver_failure: bool
) -> None:
    """The same real prefix cannot turn failure into completion."""
    group = _group(tmp_path, layout)
    effects = Effects(limit=len(_everything(group.target)))
    with pytest.MonkeyPatch.context() as patch:
        if not deliver_failure:
            patch.setattr(Effects, "record", lambda _self, _record: None)
        (failed,) = _run(
            group,
            effects,
            tmp_path / "home",
            fault=(1, PermissionError("owned failure")),
        )
    assert isinstance(failed, GroupDisposition), failed
    assert failed.state is GroupState.FAILED, failed
    assert len(failed.completed_members) == 1, failed
    effects.record(dataclasses.replace(failed, state=GroupState.COMPLETED, reason=None))
    assert effects.first_group is None, "a partial prefix was accepted as completion"
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_a_complete_group_cannot_be_delivered_twice(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """Duplicate delivery invalidates an otherwise positive receipt."""
    group = _group(tmp_path, layout)
    effects = Effects(limit=len(_everything(group.target)))
    (record,) = _run(group, effects, tmp_path / "home")
    assert isinstance(record, GroupDisposition), record
    assert effects.first_group is not None, "the first delivery must be positive"
    effects.record(record)
    assert effects.uncertain["duplicate-delivery"] == 1, "a second delivery disappeared"
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


@pytest.mark.parametrize("component", ["target", "profile", "layout", "hash"])
def test_a_genuine_confirmation_cannot_qualify_a_different_identity(
    tmp_path: Path, component: str, legacy_row: tuple[ArtefactGroup, Effects]
) -> None:
    """Every key component matters when a full genuine removal exists."""
    group, effects = legacy_row
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Effects, "record", lambda _self, _record: None)
        (record,) = _run(group, effects, tmp_path / "home")
    assert isinstance(record, GroupDisposition), record
    assert (
        tuple(map(str, effects.confirmed[next(iter(effects.confirmed))]))
        == ORDER[GroupLayout.LEGACY]
    ), "a genuine complete confirmation is required"
    replacement = {
        "target": tmp_path / "other/target",
        "profile": PurePosixPath("release"),
        "layout": GroupLayout.PER_UNIT,
        "hash": "f" * 16,
    }[component]
    other = dataclasses.replace(group, **{component: replacement})
    effects.record(dataclasses.replace(record, group=other))
    uncompleted(effects)


def test_member_budget_exhaustion_never_changes_actual_removal(tmp_path: Path) -> None:
    """A truncated observation blocks qualification while preserving the caller."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    effects = Effects(limit=1)
    (record,) = _run(group, effects, tmp_path / "home")
    completed_record(record, GroupLayout.LEGACY)
    assert effects.members == 1, "the observation exceeded its declared budget"
    assert effects.first_group is None, "a truncated observation supplied completion"
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


def test_group_budget_exhaustion_precedes_any_second_attempt(tmp_path: Path) -> None:
    """A second observation refuses before a caller can mutate its fixture."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    before = _everything(group.target)
    effects = Effects(limit=1)
    with effects.group(group):
        pass
    other = dataclasses.replace(group, hash="f" * 16)
    with (
        pytest.raises(ValueError, match="group observation budget exhausted"),
        effects.group(other),
    ):
        pytest.fail("the refused observation entered")
    assert _everything(group.target) == before, "budget refusal changed the fixture"


def test_terminal_record_storage_has_its_own_bound(tmp_path: Path) -> None:
    """Records for different keys cannot grow an unbounded observation set."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    effects = Effects(limit=1)
    for unit_hash in ("1" * 16, "2" * 16):
        effects.record(
            GroupDisposition(
                dataclasses.replace(group, hash=unit_hash),
                GroupState.PRESERVED,
                Reason.ACTIVE_BUILD,
            )
        )
    assert len(effects.delivered) == 1, "terminal storage exceeded its budget"
    assert effects.uncertain["terminal-budget"] == 1, "overflow was silently truncated"
    uncompleted(effects)


@pytest.mark.parametrize("layout", list(GroupLayout))
def test_cancellation_after_a_real_unlink_remains_uncertain(
    tmp_path: Path, layout: GroupLayout
) -> None:
    """The original interrupt escapes after an unconfirmed physical effect."""
    group = _group(tmp_path, layout)
    effects = Effects(limit=len(_everything(group.target)))
    error = KeyboardInterrupt("after owned unlink")
    with pytest.raises(KeyboardInterrupt) as caught:
        _run(group, effects, tmp_path / "home", fault=(1, error, True))
    assert caught.value is error, "the original interrupt was replaced"
    for name in ORDER[layout][:2]:
        assert not os.path.lexists(group.target / name), "the physical prefix changed"
    assert effects.members == 1, "an interrupted return counted as confirmation"
    assert effects.first_group is None, "an interrupted group became complete"
    assert effects.uncertain["member-call-interrupted"] == 1, "uncertainty disappeared"
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


def test_unreadable_post_unlink_metadata_cannot_qualify(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    legacy_row: tuple[ArtefactGroup, Effects],
) -> None:
    """A real removal with unavailable confirmation supplies no success timing."""
    group, effects = legacy_row
    original = Effects._member

    def unreadable(*_args: object, **_kwargs: object) -> typ.Never:
        """Refuse only the observer's confirmation metadata.

        Raises
        ------
        PermissionError
            The owned confirmation port is unavailable.
        """
        message = "owned metadata refusal"
        raise PermissionError(message)

    def observe(self: Effects, place: tuple[int, str], member: Member) -> None:
        """Keep production metadata intact, refusing only the post-call probe."""
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(os, "stat", unreadable)
            original(self, place, member)

    monkeypatch.setattr(Effects, "_member", observe)
    (record,) = _run(group, effects, tmp_path / "home")
    assert isinstance(record, GroupDisposition), record
    assert record.state is GroupState.COMPLETED, record
    assert effects.first_file is None, "unknown metadata supplied file success"

    assert effects.uncertain["member-inspection"] == len(ORDER[GroupLayout.LEGACY]), (
        effects.uncertain
    )
    uncompleted(effects)
