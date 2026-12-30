"""Pin real group reports independently of whole-target output."""

import dataclasses
import typing as typ
from pathlib import Path, PurePosixPath

import pytest
from test_artefact_preview_output import _record

from rust_cleanup.artefact_preview import ArtefactPreview
from rust_cleanup.artefact_reporting import project
from rust_cleanup.artefact_vocabulary import GroupState, PreservationReason
from rust_cleanup.render_artefacts import render_groups

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


@pytest.mark.parametrize("verbose", [False, True])
def test_report_partial_failure(
    capsys: pytest.CaptureFixture[str], snapshot: SnapshotAssertion, *, verbose: bool
) -> None:
    """One failed operation and one stopped follower account for two slots."""
    first, second = (
        _record("/kept\nname", "pkg-" + digit * 16, 8, 4096) for digit in "ab"
    )
    reason = PreservationReason.REMOVAL_FAILED
    frozen = ArtefactPreview(
        planned=(first, second),
        preserved={PreservationReason.ATIME_DISABLED: 3},
        disabled_mounts=((Path("/cache\tpoint"), PreservationReason.ATIME_DISABLED),),
        unexamined={PreservationReason.INVENTORY_UNAVAILABLE: 1},
        skipped_entries=4,
        judged_at=1.0,
    )
    records = (
        dataclasses.replace(
            first,
            state=GroupState.FAILED,
            reason=reason,
            completed_members=(PurePosixPath(first.group.roots[-1]),),
        ),
        dataclasses.replace(second, state=GroupState.PRESERVED, reason=reason),
    )
    render_groups(project(frozen, records), records, verbose=verbose)

    out, err = capsys.readouterr()
    lines = out.splitlines()
    assert (
        lines[0] == "Artefact groups: 2 planned, 0 completed, 1 failed, 4 preserved."
    ), out
    assert lines[1] == "  Member paths removed: 1 in 1 retained target(s)", out
    assert all(word not in out for word in ("4096", "freed", "/kept\nname")), out
    assert (r"/kept\nname/debug/deps/" in out) == verbose, out
    assert r"/cache\tpoint" in out, out
    assert err.count("Warning") == 1, err
    assert (out.splitlines(), err.splitlines()) == snapshot, "check human report"


def test_refusal_after_removal_error(capsys: pytest.CaptureFixture[str]) -> None:
    """Even a failure before the first unlink needs a warning."""
    first = _record("/kept", "pkg-" + "a" * 16, 8, 4096)
    frozen = ArtefactPreview(planned=(first,), judged_at=1.0)
    refusal = dataclasses.replace(
        first, state=GroupState.PRESERVED, reason=PreservationReason.REMOVAL_FAILED
    )
    records = (refusal,)
    render_groups(project(frozen, records), records, verbose=False)

    out, err = capsys.readouterr()
    assert "0 failed, 1 preserved" in out, out
    assert "Member paths removed: 0" in out, out
    assert "Warning" in err, err
