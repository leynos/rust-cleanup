"""What a preview does with what it cannot read, tell, or hold.

Each case is a tree built on the disk, with its expected counts written by hand.
"""

import gc
import os
import typing as typ
from unittest import mock

import pytest
from conftest import make_target
from test_artefact_preview import (
    RECENT,
    _found,
    _preview,
    _target,
    make_group,
)
from test_artefact_preview_output import _run

from rust_cleanup.artefact_contracts import ArtefactGroup
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.reclaim import BuildStatus
from rust_cleanup.render_artefacts import render_preview

if typ.TYPE_CHECKING:
    from pathlib import Path

# 1e19 ns, in 2286: more than a signed 64-bit count of nanoseconds holds, and
# a time that ext4 and tmpfs both keep.
FAR_NS = 10**19


@pytest.mark.usefixtures("isolate_xdg")
def test_a_file_dated_past_64_bits_of_nanoseconds_stops_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """D9: the status and the whole-target lines are those of no preview."""
    target = make_target(tmp_path, "one", RECENT)
    unit = make_group(target, "a")
    output = target / "debug" / "deps" / f"libp-{unit}.rlib"
    os.utime(output, ns=(FAR_NS, FAR_NS))
    if output.stat().st_mtime_ns != FAR_NS:
        pytest.skip("this file system does not keep so late a time")

    _run(tmp_path, "--verbose", "--no-artefacts")
    today = capsys.readouterr().out.splitlines()
    _run(tmp_path, "--verbose")
    lines = capsys.readouterr().out.splitlines()

    def timeless(found: list[str]) -> list[str]:
        """Drop the lines that hold a duration.

        Returns
        -------
        list[str]
            The others.
        """
        return [line for line in found if "duration" not in line]

    assert timeless(lines[: len(today)]) == timeless(today), lines
    assert any("Planned group, not removed" in line for line in lines), lines


def test_a_build_that_unknown_activity_hides_still_withholds_the_unit(
    tmp_path: Path,
) -> None:
    """``INV-veto``: what could not be judged may hold a build."""
    shared = tmp_path / "root" / "target"
    blind = make_target(shared, "blind", RECENT)
    (blind / "unreadable").symlink_to("nowhere")
    make_group(make_target(shared, "kept", RECENT))
    detect = lambda path: BuildStatus.ACTIVE if path == blind else BuildStatus.FREE  # ruff: ignore[lambda-assignment] - one line.

    preview = _preview(tmp_path, active_build_detector=mock.Mock(detect=detect))

    kept = {Reason.INVENTORY_UNAVAILABLE: 1}
    assert _found(preview) == ([], kept, kept), preview
    (blind / "unreadable").unlink()
    assert _found(_preview(tmp_path)) == ([("kept", "a")], {}, {}), "the control"


def test_a_settled_unit_releases_its_records(tmp_path: Path) -> None:
    """D10: only units still open hold records."""
    make_group(_target(tmp_path, "one"))
    make_group(_target(tmp_path, "two"))
    judged: list[Path] = []
    alive: list[int] = []

    def detect(path: Path) -> BuildStatus:
        """Withhold the first unit, and count its records at the second.

        Returns
        -------
        BuildStatus
            Active for the first target alone.
        """
        judged.append(path)
        if len(judged) == 1:
            return BuildStatus.ACTIVE
        gc.collect()
        alive.append(
            sum(
                isinstance(found, ArtefactGroup) and found.target == judged[0]
                for found in gc.get_objects()
            )
        )
        return BuildStatus.FREE

    preview = _preview(tmp_path, active_build_detector=mock.Mock(detect=detect))

    assert preview.preserved == {Reason.ACTIVE_BUILD: 1}, "no unit was withheld"
    assert alive == [0], f"records of a settled unit are held: {alive}"


@pytest.mark.parametrize("status", [BuildStatus.ACTIVE, BuildStatus.UNCERTAIN])
def test_a_build_reason_claims_no_more_than_is_known(
    status: BuildStatus, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An inspection that could not tell gives the same reason as a build."""
    make_group(_target(tmp_path, "one"))
    detector = mock.Mock(detect=lambda _path: status)

    render_preview(_preview(tmp_path, active_build_detector=detector), verbose=False)

    lines = capsys.readouterr().out.splitlines()
    assert "    1: a build may be using this build tree" in lines, lines
