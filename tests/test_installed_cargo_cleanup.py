"""Observe the installed cleaner against the independent Cargo filesystem oracle."""

import os
import re
import stat
import time
import typing as typ
from pathlib import Path

import cargo_removal_support as removal
from installed_support import Mode
from test_cargo_witness_atime import _require_moving_times
from test_installed_cargo_port import digest
from test_installed_corpus_support import group_events
from test_installed_files import note, snapshot, unchanged

from rust_cleanup.atime_mounts import MountClassifier

if typ.TYPE_CHECKING:
    from installed_support import Case, Observation
    from test_installed_files import FileMap

DAY = 86_400 * 10**9


def _verify_legacy(profile: Path, owned: frozenset[Path], suffix: str) -> None:
    """Reject legacy members outside a hash-named entry or output."""
    for path in owned:
        parts = path.relative_to(profile).parts
        head = (
            parts[1]
            if parts[0] in {".fingerprint", "build", "deps", "native"}
            else parts[0]
        )
        assert re.fullmatch(rf"[^.]+-{suffix}(?:\..*)?", head), path


def closure(profile: Path, unit: removal.Unit) -> frozenset[Path]:
    """Reject broad hash glob matches beyond the actual unit's grammar.

    Returns
    -------
    frozenset
        Owned regular members and empty directories expected to disappear.
    """
    suffix = unit.name.rsplit("-", 1)[1]
    assert re.fullmatch(r"[0-9a-f]{16}", suffix), unit.name
    owned = frozenset([*unit.members, *removal.own_directories(profile, unit)])
    assert unit.fingerprint in owned, unit.name
    assert any(not p.is_relative_to(unit.fingerprint) for p in unit.members), unit.name
    if unit.fingerprint.name == "fingerprint":
        root = unit.fingerprint.parent
        assert root.name == suffix, unit.name
        assert root.parent.parent == profile / "build", unit.name
        assert all(p.is_relative_to(root) for p in owned), unit.name
    else:
        _verify_legacy(profile, owned, suffix)
    return owned


def _retime(path: Path, expected: os.stat_result, access: int, modified: int) -> None:
    """Set times through the original verified inode and check its live name."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        assert os.path.samestat(os.fstat(descriptor), expected), path
        os.utime(descriptor, ns=(access, modified))
        observed = path.lstat()
        assert os.path.samestat(observed, expected), path
        assert (observed.st_atime_ns, observed.st_mtime_ns) == (access, modified), path
    finally:
        os.close(descriptor)


def _age_paths(
    profile: Path, unit: removal.Unit, before: FileMap
) -> tuple[list[Path], list[Path]]:
    """Isolate evidence before writing any timestamps.

    Returns
    -------
    tuple
        Single-link fingerprint files and the owned directories.
    """
    owned = closure(profile, unit)
    dirs = sorted(p for p in owned if stat.S_ISDIR(before[p].st_mode))
    files = sorted(p for p in unit.members if p.parent == unit.fingerprint)
    assert files, unit.name
    assert dirs, unit.name
    assert all(before[p].st_nlink == 1 for p in files), unit.name
    return files, dirs


def _latest(files: list[Path], dirs: list[Path]) -> int:
    """Read back the A2 evidence from the live paths.

    Returns
    -------
    int
        Latest file access or file or directory modification, in nanoseconds.
    """
    times = [p.lstat().st_mtime_ns for p in dirs + files]
    times.extend(p.lstat().st_atime_ns for p in files)
    return max(times)


def age(profile: Path, unit: removal.Unit, before: FileMap, control: str) -> None:
    """Backdate only A2 evidence, then restore a single channel in controls."""
    files, dirs = _age_paths(profile, unit, before)
    now = time.time_ns()
    old = now - 5 * DAY
    chosen = {"atime": files[0], "mtime": files[0], "directory": unit.fingerprint}.get(
        control
    )
    for path in [*files, *dirs]:
        expected = before[path]
        access = expected.st_atime_ns if path in dirs else old
        selected = path == chosen
        if selected and control == "atime":
            access = now
        modified = now if selected and control != "atime" else old
        _retime(path, expected, access, modified)
    latest = _latest(files, dirs)
    assert latest == (now if chosen else old), control
    note(unit=unit.name, evidence=control, latest_ns=latest)


def _executable_units(units: list[removal.Unit], before: FileMap) -> list[removal.Unit]:
    """Select independent output-bearing controls.

    Returns
    -------
    list
        At least three executable units in witness order.
    """
    candidates = [
        u
        for u in units
        if u.kind in {"test-lib", "test-bin", "test-integration-test", "bin"}
        and any(
            not p.is_relative_to(u.fingerprint) and before[p].st_mode & 0o111
            for p in u.members
        )
    ]
    assert len(candidates) >= 3, "need independent output-bearing controls"
    return candidates


def controls(
    profile: Path, library: removal.Unit, generated: Path, before: FileMap
) -> None:
    """Keep a stale run script and three independent recently used units."""
    units = removal.units(profile)
    runs = [u for u in units if u.kind == "run-build-script" and generated in u.members]
    assert len(runs) == 1, runs
    assert generated.is_file(), generated
    run = runs[0]
    candidates = _executable_units(units, before)
    seen = set(closure(profile, library))
    for unit, kind in zip(
        [run, *candidates[:3]], ("run", "atime", "mtime", "directory"), strict=True
    ):
        paths = closure(profile, unit)
        assert seen.isdisjoint(paths), seen & paths
        seen.update(paths)
        age(profile, unit, before, kind)


def verify_counts(result: Observation, count: int) -> None:
    """Match the deletion receipt to the inventory and removed path count."""
    row = group_events(result, planned=1)[-1]
    assert row["groups_completed"] == 1, row
    assert row["groups_failed"] == 0, row
    assert row["groups_preserved"] == 0, row
    assert row["affected_retained_targets"] == 1, row
    assert row["completed_member_paths"] == count, row


def _verify_result(result: Observation, root: Path, expected: frozenset[Path]) -> None:
    """Check all completed paths and the correlated deletion receipt."""
    lines = [line.strip() for line in result.stdout.splitlines()]
    assert f"Group completed: {root}" in lines, lines
    assert f"Member paths removed: {len(expected)} in 1 retained target(s)" in lines, (
        lines
    )
    names = [
        Path(line.removeprefix("Removed member: "))
        for line in lines
        if line.startswith("Removed member: ")
    ]
    assert len(names) == len(expected), names
    assert set(names) == expected, names
    verify_counts(result, len(expected))


def _prepare(
    profile: Path,
    unit: removal.Unit,
    generated: Path | None,
    initial: FileMap,
) -> tuple[frozenset[Path], dict[Path, str]]:
    """Create mixed-age evidence beside the protected outputs.

    Returns
    -------
    tuple
        The required deletion set and digests of the retained final outputs.
    """
    expected = closure(profile, unit)
    assert expected <= initial.keys(), expected - initial.keys()
    finals = [
        profile / n
        for n in (
            "probe",
            "libprobe.rlib",
            "libfixed.a",
            "libshared.so",
            "examples/demo",
        )
    ]
    retained = [*finals, generated] if generated is not None else []
    assert all(path in initial and path not in expected for path in retained), retained
    digests = {p: digest(p) for p in retained}
    if generated is not None:
        controls(profile, unit, generated, initial)
    orphan = profile / "unknown-witness"
    with orphan.open("xb") as stream:
        stream.write(b"unrecognized")
    os.utime(orphan, (1, 1), follow_symlinks=False)
    age(profile, unit, initial, "positive")
    return expected, digests


def _lines(output: str, prefix: str) -> list[str]:
    """Keep only receipt lines with this exact leading label.

    Returns
    -------
    list
        Matching lines in invocation order.
    """
    return [
        line for line in map(str.strip, output.splitlines()) if line.startswith(prefix)
    ]


def _verify_preview(preview: Observation, root: Path, *, has_generated: bool) -> None:
    """Identify the planned unit and expose inspection evidence on a veto."""
    assert (
        "Old groups eligible for guarded removal: 1, in 1 kept target(s)"
        in preview.stdout
    ), (
        preview.stdout,
        [
            event
            for event in preview.events
            if event["operation"] in {"active_build_inspection", "filesystem_decision"}
            and event["lifecycle"] == "finish"
        ],
    )
    planned = _lines(preview.stdout, "Planned group, not removed: ")
    assert len(planned) == 1, planned
    assert planned[0].startswith(f"Planned group, not removed: {root} ("), planned
    if has_generated:
        assert "a build might not restore this kind of file" in preview.stdout, (
            preview.stdout
        )


def exercise(
    case: Case, profile: Path, unit: removal.Unit, generated: Path | None = None
) -> frozenset[Path]:
    """Check preview, rollback and exact installed effects in that order.

    Returns
    -------
    frozenset
        Names to check again immediately after ordinary recovery.
    """
    initial = snapshot(case)
    mount = MountClassifier().classify(case.target)
    assert mount.preservation_reason is None, mount
    _require_moving_times(case.root)
    root = (
        unit.fingerprint.parent
        if unit.fingerprint.name == "fingerprint"
        else unit.fingerprint
    )
    expected, digests = _prepare(profile, unit, generated, initial)
    with (case.target / "recent-sentinel").open("xb") as stream:
        stream.write(b"recent")
    baseline = snapshot(case)
    preview = case.invoke(Mode.PREVIEW)
    unchanged(baseline, snapshot(case))
    _verify_preview(preview, root, has_generated=generated is not None)
    disabled = case.invoke(Mode.DISABLED)
    assert "Artefact groups:" not in disabled.stdout, disabled.stdout
    unchanged(baseline, snapshot(case))
    result = case.invoke(Mode.CLEANUP)
    _verify_result(result, root, expected)
    unchanged(baseline, snapshot(case), expected)
    assert all(digest(p) == value for p, value in digests.items()), (
        "retained output changed"
    )
    note(
        preserved=_lines(result.stdout, "Preserved during planning"),
        originals={
            str(p.relative_to(case.target)): [
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_nlink,
            ]
            for p, info in baseline.items()
            if p in digests or p in expected
        },
    )
    note(
        mount_id=case.mount_id,
        mode=mount.atime_class.value,
        planned=str(root.relative_to(case.target)),
        removed=sorted(str(p.relative_to(case.target)) for p in expected),
        retained={
            str(p.relative_to(case.target)): value for p, value in digests.items()
        },
        cleanup_seconds=[item.seconds for item in (preview, disabled, result)],
    )
    return expected
