"""What the measured child counts, and the record it writes."""

import json
import re
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the measured child with a driver.
import sys
import typing as typ

import pytest
import workload_baseline as baseline

if typ.TYPE_CHECKING:
    from pathlib import Path


_RUN_FIELDS = {
    "status",
    "outcomes",
    "modes",
    "planning_scans",
    "process_scans",
    "uncertain_inspections",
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
import workload_baseline as baseline
from rust_cleanup import active_build, deletion_checks, reclaim

tree, token, extra = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
planning = sys.argv[4]

def detect(self, target):
    # What planning may list besides the tree: a thread table through its
    # descriptor, or, with no name at all, the working directory.
    if planning == "task":
        descriptor = os.open("/proc/self/task", os.O_DIRECTORY)
        os.listdir(descriptor)
        os.close(descriptor)
    elif planning == "unnamed":
        os.listdir()
    return reclaim.BuildStatus.FREE

def protection(self, plan, candidate):
    for _ in range(extra):
        os.listdir(candidate.path)
    print("re-checked", file=sys.stderr)
    return deletion_checks.Protection("active-build", inspection_incomplete=True)

deletion_checks.DeletionChecks.protection = protection
# An uncertain reading of this host's processes would keep the target at
# planning, and there would be no deletion pass to measure.
active_build.ProcActiveBuildDetector.detect = detect
baseline.WORK = tree.parents[1]
baseline._measure(tree, token)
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
            baseline.mark(tree),
            str(extra),
            planning,
        ],
        capture_output=True,
        check=True,
        cwd=baseline.ROOT / "tests",
        env=baseline.environment(work / "xdg"),
        text=True,
        timeout=60,
    )
    assert "re-checked" in child.stderr, "the deletion pass never ran"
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
            assert set(run) == _RUN_FIELDS, "run fields"
            # 3 is pressure that the sweep could not resolve: the disk was full
            # before the workload was written.
            assert run["status"] in {0, 3}, "the sweep failed"
            assert run["outcomes"].get("deleted"), "nothing was removed"
            assert sum(run["outcomes"].values()) == record["targets"], "unaccounted"
            assert not [k for k in run["outcomes"] if k.startswith("failed")], run
