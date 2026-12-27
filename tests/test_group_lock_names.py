"""A file named like one of Cargo's locks keeps its group, as none may be removed."""

import typing as typ

import group_removal_support as removal
import pytest
import relisting_support as planning
from profile_guard_support import held_guard

from rust_cleanup.artefact_vocabulary import PreservationReason as Reason

if typ.TYPE_CHECKING:
    from pathlib import Path

OUT = f"debug/build/p-{planning.HASH}/out/deep"


def test_a_lock_named_file_in_a_unit_is_planned_nowhere(tmp_path: Path) -> None:
    """Planned, it would be refused by the remover at every run."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    (target / OUT / ".cargo-ok-lock").touch()

    assert not planning.planned(target, planning.invocation()), "planned"
    answer = planning.checked(planning.as_listed(group))

    assert answer == Reason.UNRECOGNIZED_UNIT_ENTRY, answer


def test_a_lock_named_file_made_after_planning_keeps_the_group(tmp_path: Path) -> None:
    """The second look refuses what planning did not see."""
    target = tmp_path / "target"
    group = planning.one_legacy(target)
    (target / OUT / ".cargo-ok-lock").touch()

    answer = planning.checked(group)

    assert answer == Reason.REVALIDATION_CHANGED, answer


@pytest.mark.parametrize(
    "name", [".cargo-ok", ".cargo_vcs_info.json", "Cargo.lock", "cargo-lock"]
)
def test_what_cargo_or_a_build_script_writes_is_not_a_lock(
    tmp_path: Path, name: str
) -> None:
    """A crate's sources copied into an output directory stay removable."""
    target = tmp_path / "target"
    planning.one_legacy(target)
    (target / OUT / name).touch()

    assert planning.planned(target, planning.invocation()), name


def test_the_remover_refuses_a_listing_that_holds_one(tmp_path: Path) -> None:
    """The last line, for a listing that nothing else has judged."""
    profile = removal.make_unit(tmp_path / "target")
    (profile / "unit/.cargo-lock").touch()

    with held_guard(profile.parent) as held:
        answer, unchanged = removal.refused(removal.listed(held))

    assert answer == (Reason.REVALIDATION_CHANGED, []), answer
    assert unchanged, "something changed"
