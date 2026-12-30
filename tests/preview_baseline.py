"""Measure a dry run with the artefact preview, on a generated workload.

``python tests/preview_baseline.py`` generates targets below ``build/``, shared
among build trees and holding old groups, runs each case in turn in a child
process with private XDG directories, appends the figures to the ``previews`` of
``docs/design/cleanup-baseline.json``, and removes the trees. Nothing is removed
by the runs themselves: all are dry runs.

``vetoed`` keeps the last target of every build tree old, so that it is planned
whole and every record held for its tree is dropped. ``vetoed-interleaved``
gives the roots round the trees, so that all trees are open at once.
"""

import datetime as dt
import json
import os
import resource
import statistics
import sys
import time
import typing as typ
from pathlib import Path

import baseline_admission as admission
import baseline_record
import sweep_events
import workload_baseline as baseline

from rust_cleanup import cli, render_artefacts

if typ.TYPE_CHECKING:
    from rust_cleanup.artefact_preview import ArtefactPreview

TARGETS, UNITS, BUILD_TREES = 300, 40, 25
CASES = ("off", "preview", "vetoed", "vetoed-interleaved")
FIGURES = ("cpu_seconds", "seconds_total", "peak_rss_kib")
_CASE = "BASELINE_PREVIEW"
_TAG = "Signature: 8a477f597d28d172789f06886806bc55\n"


def generate(tree: Path, targets: int, units: int, *, vetoed: bool) -> None:
    """Write targets with old groups, shared among ``BUILD_TREES`` build trees.

    Each is recently used, and so kept, except that with ``vetoed`` the last of
    every build tree is left old.
    """
    old = time.time() - baseline.AGE_DAYS * 86400
    for index in range(targets):
        build_tree = tree / f"tree-{index % BUILD_TREES}" / "target"
        profile = build_tree / f"project-{index}" / "target" / "debug"
        (profile / "deps").mkdir(parents=True)
        for number in range(units):
            unit = f"{index:08x}{number:08x}"
            members = profile / f".fingerprint/p-{unit}"
            members.mkdir(parents=True)
            for name in ("lib-p", "lib-p.json", "dep-lib-p", "output", "stamp"):
                (members / name).write_text("x", "utf-8")
            (profile / f"deps/libp-{unit}.rlib").write_bytes(b"x")
        for lock in (".cargo-lock", ".cargo-build-lock"):
            (profile / lock).touch()
        (profile.parent / "CACHEDIR.TAG").write_text(_TAG, "utf-8")
        for path in [*profile.rglob("*"), profile]:
            os.utime(path, (old, old))
        if not (vetoed and index >= targets - BUILD_TREES):
            (profile.parent / "recent").touch()


def command(tree: Path, case: str) -> list[str]:
    """Give the command line of a case, with each project as its own root.

    Project numbers go round the build trees, so numeric order interleaves them
    and order by build tree keeps each whole.

    Returns
    -------
    list[str]
        Arguments of ``rust-cleanup``.
    """
    projects = sorted(
        tree.glob("tree-*/target/project-*"),
        key=lambda path: int(path.name.removeprefix("project-")),
    )
    if not case.endswith("interleaved"):
        projects.sort(key=lambda path: path.parents[1].name)
    off = ["--no-artefacts"] if case == "off" else []
    return ["--dry-run", *off, *map(str, projects)]


def _measure(tree: Path, token: str) -> None:
    """Run one case's dry run in this process and print what it cost.

    The audit hook and the patch of the renderer are never undone: this runs
    once, in a process that then exits.
    """
    admission.admit(tree, token, os.environ)
    tally = sweep_events.Tally(tree)
    tally.watch_snapshots()
    counts = {"groups_planned": 0, "groups_preserved": 0}
    rendered = render_artefacts.render_preview

    def capture(preview: ArtefactPreview, *, verbose: bool) -> None:
        """Count the groups, then print as usual."""
        counts["groups_planned"] = len(preview.planned)
        counts["groups_preserved"] = sum(preview.preserved.values())
        rendered(preview, verbose=verbose)

    render_artefacts.render_preview = capture  # ty: ignore[invalid-assignment] - same signature.
    sys.addaudithook(tally.hook)
    status = cli.main(command(tree, os.environ[_CASE]))
    used = resource.getrusage(resource.RUSAGE_SELF)
    result = counts | {
        "status": status,
        "planning_scans": tally.planning_scans,
        "cpu_seconds": round(used.ru_utime + used.ru_stime, 3),
        "seconds_total": round(time.monotonic() - tally.started, 3),
        "peak_rss_kib": used.ru_maxrss,
    }
    sys.stdout.write("\n" + json.dumps(result) + "\n")


def _run_case(case: str) -> dict:
    """Generate, measure, and remove one case's workload.

    Returns
    -------
    dict
        What the measured child saw.
    """

    def build(tree: Path, private: dict[str, str]) -> None:
        """Name the case to the child, and write its targets."""
        private[_CASE] = case
        generate(tree, TARGETS, UNITS, vetoed=case.startswith("vetoed"))

    return baseline.in_child(__file__, build)


def _counts(result: dict) -> dict[str, int]:
    """Extract counts only for successful previews.

    Returns
    -------
    dict[str, int]
        The structural work represented by one timing sample.

    Raises
    ------
    ValueError
        If the sweep did not succeed.
    """
    status = result.get("status")
    if status == cli.UNRESOLVED_PRESSURE_EXIT_STATUS:
        msg = "unresolved pressure during preview measurement"
        raise ValueError(msg)
    if type(status) is not int or status != 0:
        msg = f"invalid preview status {status!r}"
        raise ValueError(msg)
    names = ("groups_planned", "groups_preserved", "planning_scans")
    return {name: result[name] for name in names}


def summarize(runs: list[dict[str, dict]]) -> dict[str, dict]:
    """Give each case's counts, and each figure as smallest, median, largest.

    Returns
    -------
    dict[str, dict]
        By case.

    Raises
    ------
    ValueError
        If a sweep failed or repeats measured different work.
    """
    cases: dict[str, dict] = {}
    for case in CASES:
        seen = [run[case] for run in runs]
        counts = _counts(seen[0])
        if any(_counts(result) != counts for result in seen[1:]):
            msg = f"preview counts changed between repeats of {case}"
            raise ValueError(msg)
        cases[case] = counts
        for name in FIGURES:
            values = [result[name] for result in seen]
            cases[case][name] = [min(values), statistics.median(values), max(values)]
    return cases


def _observe() -> dict[str, typ.Any]:
    """Run the cases in turn, three times.

    Returns
    -------
    dict[str, typing.Any]
        The entry to record, without its revision.
    """
    admission.WORK.mkdir(parents=True, exist_ok=True)
    seen = baseline.context(admission.WORK)
    runs = [{case: _run_case(case) for case in CASES} for _ in range(3)]
    return {
        "date": dt.datetime.now(dt.UTC).date().isoformat(),
        "targets": TARGETS,
        "units_per_target": UNITS,
        "build_trees": BUILD_TREES,
        "repeats": len(runs),
        "context": seen,
        "cases": summarize(runs),
    }


def record() -> None:
    """Measure the cases, and append what they cost to the record's ``previews``."""
    entry = baseline_record.record_measurement(
        baseline.RECORD, baseline.ROOT, _observe, "previews"
    )
    sys.stdout.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        _measure(Path(sys.argv[2]), sys.argv[4])
    else:
        record()
