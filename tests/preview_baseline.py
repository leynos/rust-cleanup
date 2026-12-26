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
import re
import resource
import statistics
import sys
import time
import typing as typ
from pathlib import Path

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
    baseline.admit(tree, token, os.environ)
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


def summarize(runs: list[dict[str, dict]]) -> dict[str, dict]:
    """Give each case's counts, and each figure as smallest, median, largest.

    Returns
    -------
    dict[str, dict]
        By case.
    """
    cases = {}
    for case in CASES:
        seen = [run[case] for run in runs]
        counted = ("groups_planned", "groups_preserved", "planning_scans")
        cases[case] = {name: seen[0][name] for name in counted}
        for name in FIGURES:
            values = [result[name] for result in seen]
            cases[case][name] = [min(values), statistics.median(values), max(values)]
    return cases


def record() -> None:
    """Run the cases in turn, three times, and append what they cost."""
    document = json.loads(baseline.RECORD.read_text("utf-8"))
    revision = baseline.measured_revision()
    baseline.WORK.mkdir(parents=True, exist_ok=True)
    seen = baseline.context(baseline.WORK)
    runs = [{case: _run_case(case) for case in CASES} for _ in range(3)]
    entry = {
        "revision": revision,
        "date": dt.datetime.now(dt.UTC).date().isoformat(),
        "targets": TARGETS,
        "units_per_target": UNITS,
        "build_trees": BUILD_TREES,
        "repeats": len(runs),
        "context": seen,
        "cases": summarize(runs),
    }
    document.setdefault("previews", []).append(entry)
    text = json.dumps(document, indent=2) + "\n"
    # Keep each smallest, median, largest on one line.
    text = re.sub(r"\[\s+([\d.]+),\s+([\d.]+),\s+([\d.]+)\s+\]", r"[\1, \2, \3]", text)
    baseline.RECORD.write_text(text, "utf-8")
    sys.stdout.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        _measure(Path(sys.argv[2]), sys.argv[4])
    else:
        record()
