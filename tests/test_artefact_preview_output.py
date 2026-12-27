"""The lines a dry run prints for old artefact groups.

Expected lines are written by hand from the two samples of the 2.2.2 plan.
"""

import os
import time
import typing as typ
from pathlib import Path, PurePosixPath
from unittest import mock

import pytest
from conftest import InactiveBuilds, make_target
from test_artefact_preview import DAY, OLD, RECENT, make_group

from rust_cleanup import cli
from rust_cleanup.active_build import ProcActiveBuildDetector
from rust_cleanup.artefact_contracts import (
    ArtefactGroup,
    GroupDisposition,
    GroupLayout,
    GroupState,
)
from rust_cleanup.artefact_preview import ArtefactPreview
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.render_artefacts import PHRASES, render_preview

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

_HEADING = (
    "Artefact preview: this release removes none of these. "
    "It removes only whole targets."
)
_NOTHING = (
    _HEADING,
    "  Old groups a later release could remove: 0, in 0 kept target(s)",
    "  Estimated size of those files: 0 B (not a measure of space freed)",
    "  Old groups it would keep, by reason: 0",
    "  Entries not recognized as groups, and kept: 0",
)
_SUMMARY = (
    _HEADING,
    "  Old groups a later release could remove: 3, in 2 kept target(s)",
    "  Estimated size of those files: 3.2 GiB (not a measure of space freed)",
    "  Old groups it would keep, by reason: 28",
    "    22: a build might not restore this kind of file",
    "    3: a build lock file is missing",
    "    3: over the limit of one run for one build tree",
    "  Entries not recognized as groups, and kept: 4",
)


def _planned(*targets: str) -> tuple:
    """Stand in for one planned group in each named target.

    Returns
    -------
    tuple
        One record for each name.
    """
    return tuple(mock.Mock(group=mock.Mock(target=Path(name))) for name in targets)


def test_the_summary_reads_as_the_plan_shows_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Reasons come largest first, and equal counts by phrase."""
    preview = ArtefactPreview(
        judged_at=time.time(),
        planned=_planned("/a", "/a", "/b"),
        preserved={
            Reason.GUARD_LOCK_MISSING: 3,
            Reason.BATCH_GROUP_CAP: 3,
            Reason.UNWITNESSED_KIND: 22,
        },
        skipped_entries=4,
        estimated_bytes=3_435_973_837,
    )

    render_preview(preview, verbose=False)

    lines = capsys.readouterr().out.splitlines()
    assert lines == list(_SUMMARY), "the summary changed"


@pytest.mark.parametrize(
    ("unexamined", "why"),
    [
        (
            {Reason.INVENTORY_UNAVAILABLE: 1},
            "1 (part of this build tree, or its disk usage, could not be read)",
        ),
        (
            {Reason.INVENTORY_UNAVAILABLE: 1, Reason.ATIME_EVIDENCE_READ_REFUSED: 2},
            (
                "3 (2: its access times could not be read without changing them; "
                "1: part of this build tree, or its disk usage, could not be read)"
            ),
        ),
    ],
    ids=["one-reason", "two-reasons"],
)
def test_a_target_not_examined_never_looks_clean(
    capsys: pytest.CaptureFixture[str], unexamined: dict[Reason, int], why: str
) -> None:
    """Its own line says how many, and that the figures leave them out."""
    render_preview(ArtefactPreview(unexamined=unexamined, judged_at=0.0), verbose=False)

    line = f"  Targets not examined: {why}; their groups are not counted above"
    assert line in capsys.readouterr().out.splitlines(), "no such line"


def test_every_reason_has_its_own_phrase() -> None:
    """A new reason cannot reach the output without one."""
    assert set(PHRASES) == set(Reason), "a reason has no phrase"
    assert len(set(PHRASES.values())) == len(PHRASES), "two reasons read alike"


def _record(target: str, root: str, days: int, size: int) -> GroupDisposition:
    """Make a planned record last used ``days`` ago.

    Returns
    -------
    GroupDisposition
        The record.
    """
    group = ArtefactGroup(
        Path(target),
        PurePosixPath("debug"),
        root[-16:],
        GroupLayout.LEGACY,
        time.time() - days * DAY - 60,
        (f"debug/.fingerprint/{root}", f"debug/deps/lib{root}.rlib"),
    )
    return GroupDisposition(group, GroupState.PLANNED, estimated_bytes=size)


def test_verbose_names_each_target_and_group(
    capsys: pytest.CaptureFixture[str], snapshot: SnapshotAssertion
) -> None:
    """A target's line precedes its groups, though units interleave them."""
    first = _record("work/app/target", "serde-4ee1367aad25fba0", 9, 1_468_006)
    other = _record("work/lib/target", "log-0123456789abcdef", 1, 2048)
    again = _record("work/app/target", "syn-fedcba9876543210", 3, 16)
    preview = ArtefactPreview(
        judged_at=time.time(),
        planned=(first, other, again),
        preserved={Reason.ACTIVE_BUILD: 5, Reason.ATIME_DISABLED: 3},
        unexamined={Reason.INVENTORY_UNAVAILABLE: 1},
        estimated_bytes=1_470_070,
        disabled_mounts=((Path("mnt/cache"), Reason.ATIME_DISABLED),),
    )

    render_preview(preview, verbose=True)

    assert capsys.readouterr().out == snapshot, "the verbose preview changed"


def _run(root: Path, *options: str) -> None:
    """Run a dry run of ``root`` through the command, with no live build."""
    argv = ["--dry-run", "--config", str(root / "missing.toml"), *options, str(root)]
    with mock.patch.object(
        ProcActiveBuildDetector, "snapshot", return_value=InactiveBuilds()
    ):
        assert cli.main(argv) == 0, "the dry run failed"


@pytest.mark.usefixtures("isolate_xdg")
def test_an_awkward_name_stays_on_one_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``INV-names``: a newline, an escape, and a byte not UTF-8 are escaped."""
    name = os.fsdecode(b"a\nb\x1b\xff")
    made = make_target(tmp_path, "plain", RECENT)
    group = make_group(made, "a", OLD)
    made.parent.rename(tmp_path / name)

    _run(tmp_path, "--verbose")

    shown = f"{tmp_path}/a\\nb\\x1b\\xff/target"
    lines = capsys.readouterr().out.splitlines()
    assert f"  Target {shown}: 1 old group(s), about 16 B" in lines, lines
    assert (
        f"  Planned group, not removed: {shown}/debug/.fingerprint/p-{group} "
        "(not used for 30 days)"
    ) in lines, lines


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize("verbose", [(), ("--verbose",)], ids=["plain", "verbose"])
def test_the_preview_follows_todays_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], verbose: tuple[str, ...]
) -> None:
    """``INV-output``: today's lines are first and unchanged, or are alone."""
    make_group(make_target(tmp_path, "one", RECENT), "a", OLD)

    _run(tmp_path, *verbose, "--no-artefacts")
    today = capsys.readouterr().out.splitlines()
    _run(tmp_path, *verbose)
    lines = capsys.readouterr().out.splitlines()

    assert today[-1] == "Would delete 0 of 1 target directories", today
    assert lines[: len(today) + 1] == [*today, _HEADING], lines


@pytest.mark.usefixtures("isolate_xdg")
def test_nothing_old_is_said_as_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A kept target with no old group still gets every summary line."""
    make_group(make_target(tmp_path, "one", RECENT), "a", RECENT)

    _run(tmp_path)

    lines = capsys.readouterr().out.splitlines()
    assert lines[-5:] == list(_NOTHING), lines


def _held(tree: Path) -> dict[Path, tuple[int, int, int]]:
    """Give each file's size, write time, and access time.

    Returns
    -------
    dict[pathlib.Path, tuple[int, int, int]]
        By path.
    """
    found = {path: path.stat() for path in tree.rglob("*") if path.is_file()}
    return {p: (s.st_size, s.st_mtime_ns, s.st_atime_ns) for p, s in found.items()}


def _reads_move_times(directory: Path) -> bool:
    """Read an old file made for the purpose, and say whether its time moved.

    Returns
    -------
    bool
        ``False`` on a ``noatime`` mount, for one.
    """
    probe = directory / "atime-control"
    probe.write_bytes(b"x")
    os.utime(probe, (1, 1))
    probe.read_bytes()
    return probe.stat().st_atime_ns > 10**9


@pytest.mark.usefixtures("isolate_xdg")
def test_the_preview_writes_and_reads_no_file_of_a_group(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``INV-no-write``: and reading one of the files afterwards does show."""
    target = make_target(tmp_path, "one", RECENT)
    make_group(target, "a", OLD)
    before = _held(target / "debug")

    _run(tmp_path, "--verbose")

    assert "Planned group, not removed" in capsys.readouterr().out, "no preview"
    assert _held(target / "debug") == before, "a file was written or read"
    if not _reads_move_times(tmp_path):
        pytest.skip("a read moves no access time here, so none could be seen")
    next(target.rglob("lib-p")).read_bytes()
    assert _held(target / "debug") != before, "the control: a read shows"
