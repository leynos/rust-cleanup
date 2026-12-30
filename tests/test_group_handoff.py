"""Carry ordinary revalidation verdicts into actual held-handle removal."""

import os
import typing as typ
from unittest import mock

import pytest
import relisting_support as planning

from rust_cleanup import group_relisting
from rust_cleanup.artefact_vocabulary import GroupLayout, PreservationReason
from rust_cleanup.group_relisting import CheckedGroup, revalidate
from rust_cleanup.group_removal import remove_group

if typ.TYPE_CHECKING:
    from pathlib import Path, PurePosixPath


@pytest.mark.parametrize("layout", list(GroupLayout))
@pytest.mark.parametrize("case", ["supported", "changed", "provisional"])
def test_normal_verdict_controls_actual_removal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, layout: GroupLayout, case: str
) -> None:
    """A real accepted snapshot removes files; both refused partitions preserve."""
    target = tmp_path / "target"
    planning.write_unit(target, layout)
    (group,) = planning.planned(target, planning.invocation())
    originals = {
        target / name.format(p="debug", h=planning.HASH)
        for name in planning.UNITS[layout]
    }
    inside = target / (
        f"debug/.fingerprint/p-{planning.HASH}/inside"
        if layout is GroupLayout.LEGACY
        else f"debug/build/p/{planning.HASH}/fingerprint/inside"
    )
    before = None
    if case != "supported":
        before = planning.fingerprint_child(inside)
        names = mock.Mock(wraps=group_relisting._names_below)
        monkeypatch.setattr(group_relisting, "_names_below", names)
        if case == "provisional":
            group = planning.as_listed(group)
    completed: list[PurePosixPath] = []
    with planning.guarded(group) as held:
        checked = revalidate(held, group, planning.invocation())
        if case != "supported":
            assert not isinstance(checked, CheckedGroup), (
                "refusal returned a capability"
            )
        with mock.patch.object(os, "unlink", wraps=os.unlink) as unlink:
            if isinstance(checked, CheckedGroup):
                result = remove_group(checked, completed)
            else:
                result = checked
            if case != "supported":
                unlink.assert_not_called()
    if case == "supported":
        assert isinstance(checked, CheckedGroup), "supported hand-off was refused"
        assert result is None, result
        assert completed, "the positive control reclaimed nothing"
        assert all(not path.exists() for path in originals), "an output survived"
        assert all((target / "debug" / name).exists() for name in planning._LOCKS), (
            "a shared lock was removed"
        )
    else:
        expected = (
            PreservationReason.REVALIDATION_CHANGED
            if case == "changed"
            else PreservationReason.UNWITNESSED_KIND
        )
        assert result is expected, result
        assert not completed, "a refused hand-off reported removal"
        assert all(path.exists() for path in originals), "a refused output was removed"
        assert all(
            call.args[1] != str(inside.relative_to(target / group.profile))
            for call in names.call_args_list
        ), "enumerated the judged unsupported child"
        assert inside.stat().st_atime_ns == before, "judged atime changed"
        assert (inside / "unowned").read_bytes() == b"preserve", "unknown data changed"
