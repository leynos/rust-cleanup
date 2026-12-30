"""Challenge result and no-follow guards in the test-only effect observer.

These owned fixtures reuse test_reclamation_effects and real profile guards.
A dangling replacement must remain present evidence after an actual unlink;
following it would fabricate absence. No unknown referent is accessed.
"""

import os
import typing as typ

import pytest
from fault_support import fail_with_os_error
from reclamation_effects import Effects
from test_reclamation_effects import _group, held_first_output

from rust_cleanup import group_removal
from rust_cleanup.artefact_vocabulary import GroupLayout

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from rust_cleanup.artefact_contracts import Member


def test_a_false_whole_result_cannot_confirm_an_already_absent_target(
    tmp_path: Path,
) -> None:
    """Name absence cannot turn a reported deletion failure into success."""
    effects = Effects()
    effects.whole(tmp_path / "absent", succeeded=False)
    assert effects.first_whole is None, "a false result cannot supply completion"


def test_a_dangling_replacement_is_still_present_after_the_real_unlink(
    tmp_path: Path,
) -> None:
    """The no-follow postcondition must see the link rather than its absent referent."""
    group = _group(tmp_path, GroupLayout.LEGACY)
    effects = Effects(limit=group.entries)

    def replace(
        remove: cabc.Callable[..., None],
        place: tuple[int, str],
        member: Member,
        done: list[PurePosixPath],
    ) -> None:
        """Perform the real unlink, then plant an owned dangling replacement."""
        original(remove, place, member, done)
        os.symlink("owned-absent-referent", place[1], dir_fd=place[0])

    with (
        held_first_output(group, tmp_path) as (parent, path, member),
        pytest.MonkeyPatch.context() as patch,
        effects.group(group),
    ):
        original = group_removal._take
        patch.setattr(group_removal, "_take", replace)
        effects.watch(patch)
        group_removal._take(os.unlink, (parent, path.name), member, [])
    assert path.is_symlink(), "the replacement must physically remain"
    assert effects.first_file is None, "a surviving replacement supplied file timing"
    assert effects.members == 0, "a surviving replacement supplied member confirmation"
    assert effects.uncertain["member-still-present"] == 1, effects.uncertain
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()


def test_unavailable_whole_metadata_cannot_confirm_completion(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unavailable name probe cannot stand in for observed absence."""
    effects = Effects()
    target = tmp_path / "owned-target"
    with monkeypatch.context() as patch:
        patch.setattr(type(target), "lstat", fail_with_os_error("owned whole metadata"))
        effects.whole(target, succeeded=True)
    assert effects.first_whole is None, "unavailable metadata supplied completion"
    assert effects.uncertain["whole-inspection"] == 1, effects.uncertain
    with pytest.raises(ValueError, match="uncertain reclamation"):
        effects.require_consistent()
