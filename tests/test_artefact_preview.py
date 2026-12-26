"""The preview pass of a dry run, through the sweep.

Each tree is built on the disk and its expected groups are written by hand.
"""

import dataclasses
import errno
import functools
import itertools
import os
import time
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from conftest import (
    InactiveBuilds,
    RecordingSink,
    build_run,
    make_target,
    synthetic_identity,
)
from ext4_support import requires_git
from fallback_support import partial_target
from git_repo_support import init_repository
from lease_support import RefusingLeases

from rust_cleanup import artefact_preview, atime_mounts, cleanup_scan_roots
from rust_cleanup.artefact_contracts import ArtefactPolicy
from rust_cleanup.artefact_inventory import GroupBudget
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.observability import EventEmitter
from rust_cleanup.reclaim import BuildStatus, LeaseStatus
from rust_cleanup.state import StateStore

if typ.TYPE_CHECKING:
    from rust_cleanup import CleanupOutcome

NOW = time.time()
DAY = 86400
OLD = NOW - 30 * DAY
RECENT = NOW - 60
# The sizes of the files of one group, by hand: 5, 2 and 9 bytes.
GROUP_BYTES = 16
_SERIAL = itertools.count()
_BUSY = mock.Mock(detect=lambda _path: BuildStatus.ACTIVE)


def make_group(
    target: Path, digit: str = "a", used: float = OLD, profile: str = "debug"
) -> str:
    """Return the hash of a legacy group written as last used at ``used``.

    Returns
    -------
    str
        The group's hash.
    """
    unit = digit * 16
    base = target / profile
    fingerprint = base / ".fingerprint" / f"p-{unit}"
    files = {
        fingerprint / "lib-p": "12345",
        fingerprint / "lib-p.json": "{}",
        base / "deps" / f"libp-{unit}.rlib": "123456789",
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for lock in (".cargo-lock", ".cargo-build-lock"):
        (base / lock).touch()
        os.utime(base / lock, (used, used))
    for path in (*files, fingerprint):
        os.utime(path, (used, used))
    return unit


def _target(tmp_path: Path, name: str, activity: float = RECENT) -> Path:
    """Return a new target under the root; a recent one is kept whole.

    Returns
    -------
    pathlib.Path
        The target.
    """
    return make_target(tmp_path / "root", name, activity)


def _sweep(tmp_path: Path, **overrides: object) -> CleanupOutcome:
    """Return the outcome of a dry run over the root, with the real walk.

    Returns
    -------
    rust_cleanup.CleanupOutcome
        What it found.
    """
    options: dict[str, typ.Any] = {
        "state_store": StateStore(tmp_path / f"state-{next(_SERIAL)}.json"),
        "active_build_detector": InactiveBuilds(),
        "usage_getter": lambda _path: 1.0,
        "identity_getter": lambda _path: synthetic_identity(tmp_path),
        "now": NOW,
        "dry_run": True,
    }
    options.update(overrides)
    return cleanup_scan_roots((tmp_path / "root",), build_run(**options))


def _preview(tmp_path: Path, **overrides: object) -> artefact_preview.ArtefactPreview:
    """Return the preview that :func:`_sweep` found.

    Returns
    -------
    rust_cleanup.artefact_preview.ArtefactPreview
        The preview.
    """
    preview = _sweep(tmp_path, **overrides).artefacts
    assert preview is not None, "a dry run previews"
    return preview


def _found(preview: artefact_preview.ArtefactPreview) -> tuple[list, dict, dict]:
    """Return what was planned, kept, and not examined.

    Returns
    -------
    tuple[list, dict, dict]
        Each planned group as its project and first hash digit, then the counts.
    """
    planned = [
        (record.group.target.parent.name, record.group.hash[0])
        for record in preview.planned
    ]
    return planned, dict(preview.preserved), dict(preview.unexamined)


def test_a_recent_target_has_its_old_groups_planned(tmp_path: Path) -> None:
    """``INV-recent``: the group's age decides, not the target's activity."""
    target = _target(tmp_path, "one")
    make_group(target, "a")
    make_group(target, "b", NOW - DAY - 60)

    preview = _preview(tmp_path)

    assert _found(preview) == ([("one", "a")], {}, {}), preview
    assert preview.estimated_bytes == GROUP_BYTES, preview
    one_day = ArtefactPolicy(stale_after_days=1)
    config = dataclasses.replace(DEFAULT_CONFIG, artefacts=one_day)
    younger = _preview(tmp_path, config=config)
    assert _found(younger) == ([("one", "a"), ("one", "b")], {}, {}), younger


def test_a_target_planned_whole_yields_no_group(tmp_path: Path) -> None:
    """``INV-disjoint``: the same target, made recent, yields its group."""
    target = _target(tmp_path, "one", OLD)
    make_group(target)

    whole = _sweep(tmp_path)

    assert whole.planned_deletions == (target,), whole
    assert whole.artefacts == artefact_preview.ArtefactPreview(), whole.artefacts
    os.utime(target / "build.o", (RECENT, RECENT))
    assert _found(_preview(tmp_path)) == ([("one", "a")], {}, {}), "the control"


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        ({"active_build_detector": _BUSY}, Reason.ACTIVE_BUILD),
        ({"lease_guard": RefusingLeases(LeaseStatus.BUSY)}, Reason.LEASE_HELD),
        ({"lease_guard": RefusingLeases(LeaseStatus.UNKNOWN)}, Reason.LEASE_UNKNOWN),
    ],
    ids=["build", "held", "unknown"],
)
def test_a_withheld_unit_plans_nothing(
    tmp_path: Path, state: dict[str, object], reason: Reason
) -> None:
    """``INV-veto``: its groups are counted under why."""
    make_group(_target(tmp_path, "one"))

    preview = _preview(tmp_path, **state)

    assert _found(preview) == ([], {reason: 1}, {}), preview
    assert _found(_preview(tmp_path)) == ([("one", "a")], {}, {}), "the control"


def test_a_whole_target_withholds_its_unit(tmp_path: Path) -> None:
    """``INV-veto``: a lease on the unit covers the target removed whole."""
    make_target(tmp_path / "root" / "target", "stale", OLD)
    kept = make_target(tmp_path / "root" / "target", "kept", RECENT)
    make_group(kept)

    preview = _preview(tmp_path)

    assert _found(preview) == ([], {Reason.WHOLE_TARGET_IN_UNIT: 1}, {}), preview


def test_only_groups_that_could_be_removed_take_the_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``INV-budget``: a withheld unit's older group takes no place."""
    monkeypatch.setattr(
        artefact_preview, "GroupBudget", functools.partial(GroupBudget, max_groups=1)
    )
    held = _target(tmp_path, "held")
    make_group(held, "a", OLD - DAY)
    make_group(_target(tmp_path, "newer"), "b", OLD + DAY)
    make_group(_target(tmp_path, "older"), "c", OLD)
    detector = InactiveBuilds()
    detect = lambda path: BuildStatus.ACTIVE if path == held else BuildStatus.FREE  # ruff: ignore[lambda-assignment] - one line.
    monkeypatch.setattr(detector, "detect", detect)

    preview = _preview(tmp_path, active_build_detector=detector)

    expected = {Reason.ACTIVE_BUILD: 1, Reason.RUN_GROUP_CAP: 1}
    assert _found(preview) == ([("older", "c")], expected, {}), preview


def test_what_is_kept_is_counted(tmp_path: Path) -> None:
    """A group short of a lock, and more strays than the inventory lists."""
    target = _target(tmp_path, "one")
    make_group(target, "a")
    make_group(target, "b", profile="release")
    (target / "release" / ".cargo-build-lock").unlink()
    for number in range(70):
        (target / "debug" / "deps" / f"stray-{number}").touch()

    preview = _preview(tmp_path)

    kept = {Reason.GUARD_LOCK_MISSING: 1}
    assert _found(preview) == ([("one", "a")], kept, {}), preview
    assert preview.skipped_entries == 70, preview


def test_an_unreadable_target_is_not_examined(tmp_path: Path) -> None:
    """It is counted apart, and the exit status is unchanged."""
    target = _target(tmp_path, "one")
    make_group(target)
    shut = target / "debug" / "shut"
    shut.mkdir(mode=0o000)
    if os.access(shut, os.R_OK):
        pytest.skip("this user reads any directory")

    outcome = _sweep(tmp_path)
    shut.chmod(0o700)

    assert outcome.artefacts is not None, outcome
    unexamined = {Reason.INVENTORY_UNAVAILABLE: 1}
    assert outcome.artefacts.unexamined == unexamined, outcome.artefacts
    assert not outcome.artefacts.planned, outcome.artefacts
    assert not outcome.unresolved_pressure, outcome


_UNMEASURED = mock.Mock(side_effect=OSError(errno.EIO, "no usage"))


@pytest.mark.parametrize(
    "blind",
    [{"usage_getter": _UNMEASURED}, {"activity_getter": lambda _path: RECENT}],
    ids=["unmeasured", "adapter"],
)
def test_without_evidence_no_group_is_planned(
    tmp_path: Path, blind: dict[str, object]
) -> None:
    """Usage unknown, or an adapter with nothing walked behind it."""
    make_group(_target(tmp_path, "one"))

    preview = _preview(tmp_path, **blind)

    assert _found(preview) == ([], {}, {Reason.INVENTORY_UNAVAILABLE: 1}), preview


@requires_git
def test_a_target_read_normally_is_not_examined(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its access times are no evidence; its neighbour's are."""
    repository = init_repository(tmp_path / "root" / "repository")
    partial = partial_target(repository)
    (partial / "fresh").touch()
    make_group(_target(tmp_path, "one"), "b")
    opened = os.open

    def refusing(path: Path, flags: int, *rest: int, **named: int) -> int:
        """Return the descriptor, unless the flag is asked for under ``partial``.

        Returns
        -------
        int
            The descriptor.

        Raises
        ------
        PermissionError
            For a refused request.
        """
        if flags & os.O_NOATIME and Path(path).is_relative_to(partial):
            raise PermissionError(errno.EPERM, "not the owner", str(path))
        return opened(path, flags, *rest, **named)

    monkeypatch.setattr(os, "open", refusing)

    preview = _preview(tmp_path)

    refused = {Reason.ATIME_EVIDENCE_READ_REFUSED: 1}
    assert _found(preview) == ([("one", "b")], {}, refused), preview


def test_a_mount_without_access_times_is_named_in_no_event(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the table says ``noatime``; the mount is named, in no event."""
    make_group(_target(tmp_path, "one"))
    table = tmp_path / "mountinfo"
    lines = Path("/proc/self/mountinfo").read_bytes()
    table.write_bytes(lines.replace(b"relatime", b"noatime"))
    monkeypatch.setattr(atime_mounts, "MOUNTINFO", table)
    sink = RecordingSink()

    preview = _preview(tmp_path, events=EventEmitter(sink=sink))

    points = [Path(os.fsdecode(line.split()[4])) for line in lines.splitlines()]
    above = [point for point in points if tmp_path.resolve().is_relative_to(point)]
    holding = max(above, key=lambda point: len(point.parts))
    assert preview.disabled_mounts == ((holding, Reason.ATIME_SOURCES_DISAGREE),), (
        preview
    )
    assert preview.preserved == {Reason.ATIME_SOURCES_DISAGREE: 1}, preview
    assert str(tmp_path) not in repr(sink.records), sink.records


@pytest.mark.parametrize(
    "off",
    [
        {"dry_run": False},
        {
            "config": dataclasses.replace(
                DEFAULT_CONFIG, artefacts=ArtefactPolicy(enabled=False)
            )
        },
    ],
    ids=["real", "disabled"],
)
def test_no_group_is_collected_unless_a_dry_run_asks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, off: dict[str, object]
) -> None:
    """``INV-real-run``: and the enabled dry run of the same tree does collect."""
    make_group(_target(tmp_path, "one"))
    collected: list[Path] = []
    collector = artefact_preview.ArtefactCollector
    monkeypatch.setattr(
        artefact_preview,
        "ArtefactCollector",
        lambda target: collected.append(target) or collector(target),
    )

    assert _sweep(tmp_path, **off).artefacts is None, off
    assert not collected, collected
    _sweep(tmp_path)
    assert collected, "the control"


def test_a_preview_changes_no_state_event_or_access_time(tmp_path: Path) -> None:
    """``INV-no-write`` and ``INV-events``: compared with the preview off."""
    target = _target(tmp_path, "one")
    make_group(target)
    fingerprint = target / "debug" / ".fingerprint" / f"p-{'a' * 16}" / "lib-p"
    before = fingerprint.stat().st_atime_ns
    seen: list[list[dict[str, object]]] = []
    for enabled in (True, False):
        sink = RecordingSink()
        config = dataclasses.replace(
            DEFAULT_CONFIG, artefacts=ArtefactPolicy(enabled=enabled)
        )
        _sweep(
            tmp_path,
            config=config,
            events=EventEmitter(sink=sink),
            correlation="run",
            monotonic=lambda: 0.0,
        )
        seen.append(sink.records)

    assert seen[0] == seen[1], seen
    assert seen[0], "the control: events were emitted"
    assert fingerprint.stat().st_atime_ns == before, "an access time moved"
    assert not list(tmp_path.glob("state-*.json")), "mode state was written"
