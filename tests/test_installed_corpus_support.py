"""Independent member closures for installed corpus trials (roadmap 3.2.3)."""

import dataclasses
import time
import typing as typ
from pathlib import Path

import upstream_corpus_support as corpus
from installed_support import Mode
from test_cargo_witness_atime import _require_moving_times
from test_installed_files import note, snapshot, unchanged

from rust_cleanup.atime_mounts import MountClassifier
from rust_cleanup.discovery import decline_reason

if typ.TYPE_CHECKING:
    from installed_support import Case, Observation
    from test_installed_files import FileMap

LOCKS = (".cargo-build-lock", ".cargo-lock")
FINGERPRINT = "debug/.fingerprint/probe-4ee1367aad25fba0"
LIB = "debug/deps/libprobe-4ee1367aad25fba0.rlib"
MODERN = "debug/build/probe/850868ef81ac941c"
LEGACY = (
    FINGERPRINT,
    LIB,
    "debug/deps/libprobe-4ee1367aad25fba0.rmeta",
    "debug/deps/probe-4ee1367aad25fba0.d",
)
BOTH = ("debug", "release")


@dataclasses.dataclass(frozen=True, slots=True)
class Expected:
    """At most one completed group. Its first root names it in CLI output."""

    roots: tuple[str, ...] = ()
    entries: int = 0
    profiles: tuple[str, ...] = ("debug",)
    planning: int = 0
    reason: str = ""
    busy: str = ""


NO_OUTPUT = "it has no output to remove"
TABLE = {
    "legacy-names": Expected(LEGACY, 8),
    "age-limit": Expected(planning=2, reason=NO_OUTPUT),
    "one-hash-two-fingerprints": Expected(),
    "orphans": Expected(),
    "empty-fingerprint": Expected(),
    "rewritten-unread": Expected(),
    "custom-and-triple-profiles": Expected(
        profiles=("bench-opt", "x86_64-unknown-linux-gnu/release"),
        planning=2,
        reason=NO_OUTPUT,
    ),
    "nested-target-root": Expected(profiles=("nested/debug",)),
    "per-unit-names": Expected((MODERN,), 6),
    "one-hash-two-profiles": Expected((FINGERPRINT, LIB), 6, BOTH),
    "legacy-containers": Expected(
        (
            FINGERPRINT,
            "debug/build/probe-4ee1367aad25fba0",
            "debug/native/probe-4ee1367aad25fba0",
        ),
        8,
    ),
    "mixed-profile": Expected((MODERN,), 6, planning=1, reason=NO_OUTPUT),
}


def prepare(tree: dict, project: Path, now: float, expected: Expected) -> Path:
    """Add only outer admission markers, a recent output and absent locks.

    Returns
    -------
    Path
        The still-equivalent target for installed acceptance.
    """
    assert project.resolve(strict=True) == project, project
    assert not any(project.iterdir()), project
    for name in (*tree["files"], *tree.get("empty_directories", ())):
        assert name, "empty corpus name"
        assert not Path(name).is_absolute(), name
        assert ".." not in Path(name).parts, name
    target = corpus.build_tree(tree, project, now)
    selected = set(tree["ours_selected"])
    assert corpus.select(target, now) == selected, tree["name"]
    (target / "CACHEDIR.TAG").touch(exist_ok=False)
    (target / "recent-sentinel").write_bytes(b"retain this whole target")
    for profile in expected.profiles:
        for lock in LOCKS:
            path = target / profile / lock
            if not path.exists():
                path.touch(exist_ok=False)
            assert path.is_file(), path
            assert not path.is_symlink(), path
    assert decline_reason(target) is None, target
    assert corpus.select(target, now) == selected, tree["name"]
    assert set(expected.roots) <= selected, tree["name"]
    return target


def closure(target: Path, expected: Expected, before: FileMap) -> frozenset[Path]:
    """Expand independently recorded roots into the exact directory entries.

    Returns
    -------
    frozenset
        Names the installed mutation must remove.
    """
    roots = tuple(target / name for name in expected.roots)
    assert all(p in before for p in roots), roots
    members = frozenset(
        p for p in before if any(p.is_relative_to(root) for root in roots)
    )
    assert len(members) == expected.entries, members
    return members


def group_events(result: Observation, planned: int) -> list[dict[str, object]]:
    """Require complete correlated spans, including inventory on idle runs.

    Returns
    -------
    list
        Ordered start and finish records for the reached stages.
    """
    operations = ("artefact_inventory", "artefact_deletion")
    first, last = (e for e in result.events if e["operation"] == "filesystem_decision")
    rows = [e for e in result.events if e["operation"] in operations]
    reached = operations if planned else operations[:1]
    assert [(e["operation"], e["lifecycle"]) for e in rows] == [
        (name, phase) for name in reached for phase in ("start", "finish")
    ], rows
    assert first["correlation"] == last["correlation"], last
    for event in rows:
        assert event["correlation"] == first["correlation"], event
        assert event["dry_run"] is False, event
    assert all(e["outcome"] == "completed" for e in rows[1::2]), rows
    assert rows[1]["groups_outside_mode"] == 0, rows[1]
    assert rows[1]["groups_planned"] == planned, rows[1]
    return rows


def spans(result: Observation, expected: Expected) -> None:
    """Check correlated planning and terminal counts, including idle plans."""
    planned = int(bool(expected.roots)) + int(bool(expected.busy))
    rows = group_events(result, planned)
    assert rows[1]["groups_preserved"] == expected.planning, rows[1]
    assert rows[1]["targets_unexamined"] == 0, rows[1]
    if planned:
        completed = int(bool(expected.roots))
        assert rows[-1]["groups_completed"] == completed, rows[-1]
        assert rows[-1]["groups_preserved"] == int(bool(expected.busy)), rows[-1]
        assert rows[-1]["groups_failed"] == 0, rows[-1]
        assert rows[-1]["completed_member_paths"] == expected.entries, rows[-1]
        assert rows[-1]["affected_retained_targets"] == completed, rows[-1]


def _controls(case: Case, expected: Expected, before: FileMap) -> None:
    """Require both read-only controls to keep all timestamps and members."""
    preview = case.invoke(Mode.PREVIEW)
    unchanged(before, snapshot(case))
    disabled = case.invoke(Mode.DISABLED)
    unchanged(before, snapshot(case))
    assert "Artefact groups:" not in disabled.stdout, disabled.stdout
    planned = [
        line.strip()
        for line in preview.stdout.splitlines()
        if line.strip().startswith("Planned group, not removed: ")
    ]
    names = [*expected.roots[:1], *([expected.busy] if expected.busy else [])]
    assert len(planned) == len(names), planned
    for name in names:
        prefix = f"Planned group, not removed: {case.target / name} ("
        assert any(line.startswith(prefix) for line in planned), planned
    summary = (
        f"Old groups eligible for guarded removal: {len(names)}, "
        f"in {int(bool(names))} kept target(s)"
    )
    assert summary in preview.stdout, preview.stdout
    if expected.planning:
        assert f"{expected.planning}: {expected.reason}" in preview.stdout, (
            preview.stdout
        )


def trial(case: Case, name: str, expected: Expected, now: float) -> None:
    """Require exact physical and reported effects on the disposable copy."""
    before = snapshot(case)
    assert MountClassifier().classify(case.target).preservation_reason is None, (
        case.target
    )
    _require_moving_times(case.root)
    removed = closure(case.target, expected, before)
    _controls(case, expected, before)
    result = case.invoke(Mode.CLEANUP)
    unchanged(before, snapshot(case), removed)
    if name == "age-limit":
        assert 0 <= time.time() - now < 60, "age boundary expired, recreate this case"
    spans(result, expected)
    lines = [line.strip() for line in result.stdout.splitlines()]
    completed = [s for s in lines if s.startswith("Group completed: ")]
    assert completed == [
        f"Group completed: {case.target / p}" for p in expected.roots[:1]
    ], completed
    paths = [
        Path(s.removeprefix("Removed member: "))
        for s in lines
        if s.startswith("Removed member: ")
    ]
    assert len(paths) == expected.entries, paths
    assert set(paths) == removed, paths
    planned = int(bool(expected.roots)) + int(bool(expected.busy))
    kept = expected.planning + int(bool(expected.busy))
    assert (
        f"Artefact groups: {planned} planned, {len(completed)} completed, "
        f"0 failed, {kept} preserved."
    ) in lines, lines
    assert (
        f"Member paths removed: {expected.entries} in {len(completed)} "
        "retained target(s)"
    ) in lines, lines
    if expected.reason:
        stage = "execution" if expected.busy else "planning"
        assert f"Preserved during {stage} ({kept}): {expected.reason}" in lines, lines
    note(
        corpus=name,
        roots=expected.roots,
        removed_entries=expected.entries,
        command_seconds=result.seconds,
        status=result.status,
    )
