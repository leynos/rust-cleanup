"""What the measured child counts, and the record it writes."""

import contextlib
import json
import os
import re
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the measured child with a driver.
import sys
import typing as typ

import baseline_admission as admission
import baseline_record
import baseline_share
import mount_entry
import preview_baseline
import pytest
import workload_baseline as baseline

from rust_cleanup import atime_mounts, cli

if typ.TYPE_CHECKING:
    from pathlib import Path


_RUN_FIELDS = {
    "status",
    "outcomes",
    "modes",
    "planning_scans",
    "process_scans",
    "uncertain_inspections",
    "uncertain_snapshots",
    "seconds_to_first_removal",
    "seconds_total",
    "peak_rss_kib",
}
CONTEXT_FIELDS = {"kernel", "filesystem", "cpus", "memory_gib"}


# Run the measured child with its pre-deletion re-check replaced: it makes the
# given number of extra scans and keeps the target, so nothing is removed.
_DRIVER = """
import os, sys
from pathlib import Path
import baseline_admission as admission
import workload_baseline as baseline
from rust_cleanup import active_build, deletion_checks, reclaim

tree, token, extra = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
planning = sys.argv[4]

uncertain = [planning == "uncertain"]
scan = active_build.ProcActiveBuildDetector._scan

def scripted(self, *args):
    scan(self, *args)
    self._uncertain = uncertain[0]

def detect(self, target):
    # What planning may list besides the tree: a thread table through its
    # descriptor, or, with no name at all, the working directory.
    if planning == "task":
        descriptor = os.open("/proc/self/task", os.O_DIRECTORY)
        os.listdir(descriptor)
        os.close(descriptor)
    elif planning == "unnamed":
        os.listdir()
    return reclaim.BuildStatus.UNCERTAIN if self.uncertain else reclaim.BuildStatus.FREE

def protection(self, plan, candidate):
    for _ in range(extra):
        os.listdir(candidate.path)
    if planning == "recheck":
        uncertain[0] = True
        self.detector_factory()
    print("re-checked", file=sys.stderr)
    return deletion_checks.Protection("active-build", inspection_incomplete=True)

deletion_checks.DeletionChecks.protection = protection
# An uncertain reading of this host's processes would keep the target at
# planning, and there would be no deletion pass to measure.
active_build.ProcActiveBuildDetector._scan = scripted
active_build.ProcActiveBuildDetector.detect = detect
admission.WORK = tree.parents[1]
baseline._measure(tree, token, os.environ)
"""


def _measured(work: Path, extra: int, planning: str = "") -> dict[str, typ.Any]:
    """Measure a one-target tree whose deletion pass scans ``extra`` times more.

    Returns
    -------
    dict[str, typing.Any]
        What the child reported.
    """
    tree = work / "tree"
    baseline.generate(tree, 1, 1)
    child = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - this interpreter, a fixed driver.
        [
            sys.executable,
            "-c",
            _DRIVER,
            str(tree),
            admission.mark(tree),
            str(extra),
            planning,
        ],
        capture_output=True,
        check=True,
        cwd=baseline.ROOT / "tests",
        env=admission.environment(work / "xdg", os.environ),
        text=True,
        timeout=60,
    )
    ran = "re-checked" in child.stderr
    assert ran == (planning != "uncertain"), "the deletion pass ran, or did not"
    return json.loads(child.stdout.strip().splitlines()[-1])


def test_planning_ends_when_the_deletion_pass_begins(tmp_path: Path) -> None:
    """Scans made before the first removal, but after planning, are not counted."""
    work = tmp_path.resolve() / "work"

    plain = _measured(work / "plain", 0)
    scanning = _measured(work / "scanning", 25)

    assert plain["planning_scans"] > 0, "planning was not seen"
    assert scanning["planning_scans"] == plain["planning_scans"], "counted as planning"
    assert set(plain) == _RUN_FIELDS, "the record's shape is not what is measured"
    assert plain["uncertain_inspections"] == 1, "the uncertain reading was lost"


def test_a_listing_through_a_descriptor_is_counted_where_it_belongs(
    tmp_path: Path,
) -> None:
    """A thread table is neither a planning walk nor a process snapshot."""
    work = tmp_path.resolve() / "work"

    plain = _measured(work / "plain", 0)
    listed = _measured(work / "listed", 0, "task")

    for kind in ("planning_scans", "process_scans"):
        assert listed[kind] == plain[kind] > 0, kind


def test_a_listing_that_cannot_be_placed_stops_the_measurement(
    tmp_path: Path,
) -> None:
    """A count that might belong anywhere is not recorded."""
    with pytest.raises(subprocess.CalledProcessError) as stopped:
        _measured(tmp_path.resolve() / "work", 0, "unnamed")

    assert "cannot place" in stopped.value.stderr, stopped.value.stderr


@pytest.mark.parametrize(
    ("planning", "seen"),
    [
        ("uncertain", {"planning": 1, "deletion": 0}),
        ("recheck", {"planning": 0, "deletion": 1}),
    ],
)
def test_an_uncertain_snapshot_is_counted_in_its_pass(
    planning: str, seen: dict[str, int], tmp_path: Path
) -> None:
    """The record says why a target was kept, and at which stage."""
    measured = _measured(tmp_path.resolve() / "work", 0, planning)

    assert measured["uncertain_snapshots"] == seen, "counted elsewhere"


def _assert_accounted(run: dict[str, typ.Any], targets: int) -> None:
    """Require a run that swept, or says why it could not.

    Nothing removed is a result only when the planning snapshot was uncertain,
    which protects every target.
    """
    # 3 is pressure that the sweep could not resolve: the disk was full before
    # the workload was written.
    assert run["status"] in {0, 3}, "the sweep failed"
    blind = run.get("uncertain_snapshots", {}).get("planning")
    assert run["outcomes"].get("deleted") or blind, "nothing was removed"
    assert sum(run["outcomes"].values()) == targets, "unaccounted"
    assert not [k for k in run["outcomes"] if k.startswith("failed")], run


@pytest.mark.parametrize(
    ("snapshots", "accepted"),
    [({"planning": 1, "deletion": 0}, True), ({"planning": 0, "deletion": 1}, False)],
)
def test_a_run_that_removed_nothing_needs_an_uncertain_planning_snapshot(
    snapshots: dict[str, int],
    accepted: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - a parameter of the case.
) -> None:
    """Any other run that removed nothing measured no sweep."""
    run = {"status": 3, "outcomes": {"active-build": 2}}
    run["uncertain_snapshots"] = snapshots

    if accepted:
        _assert_accounted(run, 2)
        return
    with pytest.raises(AssertionError, match="nothing was removed"):
        _assert_accounted(run, 2)


def test_the_baseline_record_has_the_shape_the_measurement_writes() -> None:
    """A record must say what it ran on, and account for every target."""
    records = json.loads(baseline.RECORD.read_text("utf-8"))["records"]
    assert records, "nothing was recorded"
    for record in records:
        fields = "revision date size targets files_per_target context repeats runs"
        assert set(record) == set(fields.split()), "fields"
        assert re.fullmatch(r"[0-9a-f]{40}", record["revision"]), "revision"
        assert set(record["context"]) == CONTEXT_FIELDS, "context"
        assert record["repeats"] == len(record["runs"]) > 1, "repeats"
        for run in record["runs"]:
            # Records made before snapshots were counted do not have them.
            assert set(run) | {"uncertain_snapshots"} == _RUN_FIELDS, "run fields"
            _assert_accounted(run, record["targets"])
    for run in records[-1]["runs"]:
        assert "uncertain_snapshots" in run, "the newest record counts snapshots"


@pytest.mark.parametrize(
    "run_unit",
    [
        ("build/a-0123456789abcdef", ".fingerprint/a-0123456789abcdef"),
        ("build/a/0123456789abcdef", "build/a/0123456789abcdef/fingerprint"),
    ],
    ids=["legacy", "per-unit"],
)
def test_the_share_under_build_script_run_units(
    run_unit: tuple[str, str], tmp_path: Path
) -> None:
    """Bytes of run units count against the whole target, in either layout."""
    unit, fingerprint = (tmp_path / "debug" / part for part in run_unit)
    (unit / "out").mkdir(parents=True)
    fingerprint.mkdir(parents=True, exist_ok=True)
    (unit / "out/gen.rs").write_bytes(b"x" * 30)
    (fingerprint / "run-build-script-build-script-build").write_bytes(b"x" * 10)
    (tmp_path / "debug/other").write_bytes(b"x" * 60)

    assert baseline_share.build_script_share(tmp_path) == pytest.approx(0.4), "share"


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ("debug/build/a/0123456789abcdef/out/run-build-script-generated", 1.0),
        ("debug/build/a/0123456789abcdef/out/.fingerprint/b/run-build-script-b", 1.0),
        # A legacy unit named as the per-unit package directory holds that unit.
        ("debug/.fingerprint/a/run-build-script-b", 1.0),
    ],
    ids=["generated-output", "nested-build", "overlapping-units"],
)
def test_the_share_counts_each_file_of_a_cargo_unit_once(
    marker: str, expected: float, tmp_path: Path
) -> None:
    """Only Cargo's fingerprint places mark a unit, and it never exceeds one."""
    unit = tmp_path / "debug/build/a/0123456789abcdef"
    real = unit / "fingerprint/run-build-script-build-script-build"
    for path, size in ((real, 10), (tmp_path / marker, 30)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * size)

    assert baseline_share.build_script_share(tmp_path) == pytest.approx(expected), (
        marker
    )


@pytest.mark.parametrize("linked", ["output", "marker"])
def test_a_link_is_not_a_file_of_a_run_unit(linked: str, tmp_path: Path) -> None:
    """A link's size is not counted, and a linked marker marks no unit."""
    unit = tmp_path / "debug/build/a/0123456789abcdef"
    (unit / "fingerprint").mkdir(parents=True)
    marker = unit / "fingerprint/run-build-script-build-script-build"
    elsewhere = tmp_path / "debug/elsewhere"
    elsewhere.write_bytes(b"x" * 100)
    if linked == "marker":
        marker.symlink_to(elsewhere)
        (unit / "output").write_bytes(b"x" * 100)
    else:
        marker.write_bytes(b"x" * 100)
        (unit / "output").symlink_to(elsewhere)

    share = baseline_share.build_script_share(tmp_path)

    assert share == pytest.approx(0.5 if linked == "output" else 0.0), "share"


def refused_run(message: str) -> None:
    """Require that a measurement stops with ``message``."""
    with pytest.raises(ValueError, match=message):
        baseline.run("default")


def test_the_filesystem_is_found_by_mount_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A device number that no entry lists, as on a subvolume, is no matter."""
    descriptor = os.open(tmp_path, os.O_DIRECTORY)
    try:
        wanted = atime_mounts.mount_id(descriptor)
    finally:
        os.close(descriptor)
    table = tmp_path / "mountinfo"
    table.write_text(
        f"{wanted + 1} 1 0:998 / /other rw - ext4 /dev/sda rw\n"
        f"{wanted} 1 0:999 / /mnt rw shared:1 - btrfs /dev/loop0 rw\n",
        "utf-8",
    )
    monkeypatch.setattr(mount_entry, "MOUNTINFO", table)

    context = baseline.context(tmp_path)

    assert context["filesystem"] == "btrfs", "wrong entry"
    assert set(context) == CONTEXT_FIELDS, "the record's context is not this"


def test_an_unmatched_mount_stops_the_run_before_any_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure to say what the run is on must cost nothing."""
    table = tmp_path / "mountinfo"
    table.write_text("", "utf-8")
    monkeypatch.setattr(mount_entry, "MOUNTINFO", table)
    monkeypatch.setattr(admission, "WORK", tmp_path / "work")
    swept: list[str] = []
    monkeypatch.setattr(baseline, "_sweep_once", swept.append)

    refused_run("no single mountinfo entry")

    assert not swept, "a sweep ran first"


@pytest.mark.parametrize(
    ("fingerprint", "linked", "expected"),
    [
        (".fingerprint/a-0123456789abcdef", "build/a-0123456789abcdef", 0.25),
        (".fingerprint/a-0123456789abcdef", "build", 0.25),
        ("build/a/0123456789abcdef/fingerprint", "build/a/0123456789abcdef", 0.0),
    ],
)
def test_nothing_is_counted_through_a_linked_directory(
    fingerprint: str, linked: str, expected: float, tmp_path: Path
) -> None:
    """A unit root that is a link, or lies past one, leads out of the target."""
    target, outside = tmp_path / "outside/../target", tmp_path / "outside"
    for held in ("a-0123456789abcdef", "fingerprint"):
        (outside / held).mkdir(parents=True)
        (outside / held / "run-build-script-x").write_bytes(b"x" * 1000)
    (target / "debug" / linked).parent.mkdir(parents=True)
    (target / "debug" / linked).symlink_to(outside)
    (target / "debug/other").write_bytes(b"x" * 30)
    if linked not in fingerprint:
        (target / "debug" / fingerprint).mkdir(parents=True)
        (target / "debug" / fingerprint / "run-build-script-x").write_bytes(b"x" * 10)
    assert baseline_share.build_script_share(target) == pytest.approx(expected), "share"


def test_a_measurement_is_appended_to_the_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The record keeps what it held, and gains the run under its revision."""
    record = tmp_path / "record.json"
    record.write_text('{"note": "kept", "records": [{"revision": "old"}]}', "utf-8")
    monkeypatch.setattr(baseline, "RECORD", record)
    monkeypatch.setattr(baseline_record, "measured_revision", lambda _: "new")
    monkeypatch.setattr(baseline, "run", lambda size: {"size": size})

    with contextlib.suppress(SystemExit):  # how the command line ends
        baseline.app([])

    added = {"revision": "new", "size": "default"}
    kept = {"note": "kept", "records": [{"revision": "old"}, added]}
    assert record.read_text("utf-8") == json.dumps(kept, indent=2) + "\n", "record"
    assert capsys.readouterr().out == json.dumps(added, indent=2) + "\n", "printed"


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    "expected",
    [
        ("off", "Would delete 0 of 6 target directories\n"),
        ("preview", "a later release could remove: 90, in 6 kept target(s)"),
        ("vetoed", "60: a whole target in this build tree is to be removed"),
        ("vetoed-interleaved", "60: a whole target in this build tree"),
    ],
)
def test_the_preview_workload_plans_and_drops_as_it_says(
    expected: tuple[str, str],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A veto at a tree's last target drops the records of the others."""
    case, line = expected
    monkeypatch.setattr(preview_baseline, "BUILD_TREES", 2)
    vetoed = case.startswith("vetoed")
    preview_baseline.generate(tmp_path, 6, 15, vetoed=vetoed)

    assert cli.main(preview_baseline.command(tmp_path, case)) == 0, "it failed"

    said = capsys.readouterr().out
    assert line in said, said
    assert ("Artefact preview" in said) is (case != "off"), said
