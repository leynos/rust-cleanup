"""Measure today's whole-target sweep on a generated workload.

``make baseline`` generates targets below ``build/``, sweeps them for real in a
child process with private XDG directories, appends what it saw to
``docs/design/cleanup-baseline.json``, and removes the tree. Figures are
observations of one machine, not limits.

The child (``--child``) deletes, so it refuses every tree but one this script
generated for it: see :func:`baseline_admission.admit`.

``--share DIR`` only reads a target, and reports how much of it lies under
build script run units, which partial cleanup preserves.
"""

import collections
import datetime as dt
import functools
import json
import math
import os
import platform
import resource
import shutil
import sys
import tempfile
import time
import typing as typ
from pathlib import Path

import baseline_admission as admission
import baseline_record
import baseline_share
import cyclopts
import mount_entry
import sweep_events
from checked_run import run_checked
from cuprum import ExecutionContext, Program, ProgramCatalogue, ProjectSettings, sh

from rust_cleanup import cli, render
from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.diagnostics import CleanupOutcome
    from rust_cleanup.run import CleanupRun

ROOT = Path(__file__).parents[1]
RECORD = ROOT / "docs/design/cleanup-baseline.json"
AGE_DAYS = 30
# Targets and files per target. Removal is durable, so a busy disk takes many
# minutes for one default run.
SIZES = {"default": (100, 250), "large": (2000, 500)}
REPEATS = 3
# The measured child is this script under this interpreter.
PYTHON = Program(sys.executable)
CATALOGUE = ProgramCatalogue(
    projects=[ProjectSettings("workload-baseline", (PYTHON,), (), ())]
)
app = cyclopts.App(help=__doc__)


def generate(tree: Path, targets: int, files: int) -> None:
    """Write old, recognizable Cargo targets below ``tree``."""
    old = time.time() - AGE_DAYS * 86400
    for index in range(targets):
        target = tree / f"project-{index}" / "target"
        unit = f"probe-{index:016x}"
        for directory in (f"debug/.fingerprint/{unit}", "debug/deps"):
            (target / directory).mkdir(parents=True)
        (target / "CACHEDIR.TAG").write_text(
            "Signature: 8a477f597d28d172789f06886806bc55\n", "utf-8"
        )
        (target / ".rustc_info.json").write_text("{}", "utf-8")
        (target / f"debug/.fingerprint/{unit}/lib-probe").write_text("x", "utf-8")
        for number in range(files):
            (target / f"debug/deps/{unit}-{number}.o").write_bytes(b"x")
        for path in [*target.rglob("*"), target, target.parent]:
            os.utime(path, (old, old))


def outcome_counts(outcome: CleanupOutcome) -> dict[str, int]:
    """Count what became of each target, by reason.

    Returns
    -------
    dict[str, int]
        ``deleted``, each preserve reason, each reason a planned deletion was
        not attempted, ``omitted`` ones, and ``failed`` deletions.
    """
    counts = collections.Counter(outcome.protection_reasons)
    for filesystem in outcome.filesystems:
        counts["deleted"] += filesystem.deleted
        counts.update(item.decision for item in filesystem.unprocessed)
        counts["failed"] += filesystem.failed
    counts.update(f"omitted: {item.reason}" for item in outcome.omissions)
    return {name: count for name, count in sorted(counts.items()) if count}


def _measure(tree: Path, token: str, environ: cabc.Mapping[str, str]) -> None:
    """Sweep ``tree`` in this process and print what an audit hook saw.

    ``environ`` must be this process's own, which the sweep reads; it is what
    :func:`baseline_admission.admit` checks.

    The patch of ``render.render_outcome`` and the audit hook are never undone:
    ``--child`` runs this once, in a process that then exits. ``cli.main`` takes
    no observer of its outcome, and adding one is production work.

    Raises
    ------
    RuntimeError
        If a listing or a removal could not be placed.
    """
    admission.admit(tree, token, environ)
    tally = sweep_events.Tally(tree)
    tally.watch_deletion_pass()
    tally.watch_snapshots()
    uncertain: list[int] = []
    outcomes: dict[str, int] = {}
    modes: list[str] = []
    rendered = render.render_outcome

    def capture(run: CleanupRun, outcome: CleanupOutcome, *, verbose: bool) -> None:
        """Keep the sweep's own account, then print it as usual."""
        outcomes.update(outcome_counts(outcome))
        modes.extend(item.selected_mode.value for item in outcome.filesystems)
        uncertain.extend(item.uncertain_inspections for item in outcome.filesystems)
        rendered(run, outcome, verbose=verbose)

    render.render_outcome = capture  # ty: ignore[invalid-assignment] - same signature.
    sys.addaudithook(tally.hook)
    status = cli.main([str(tree)])
    seconds = time.monotonic() - tally.started
    if tally.unplaced:
        msg = f"cannot place {len(tally.unplaced)} events: {tally.unplaced[0]}"
        raise RuntimeError(msg)
    first = tally.first_removal
    result = {
        "planning_scans": tally.planning_scans,
        "process_scans": tally.process_scans,
        "uncertain_inspections": sum(uncertain),
        "uncertain_snapshots": tally.uncertain_snapshots,
        "status": status,
        "outcomes": outcomes,
        "modes": modes,
        "seconds_to_first_removal": None if first is None else round(first, 3),
        "seconds_total": round(seconds, 3),
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    sys.stdout.write("\n" + json.dumps(result) + "\n")


def context(directory: Path) -> dict[str, typ.Any]:
    """Describe what a measurement ran on without identifying the machine.

    Returns
    -------
    dict[str, typ.Any]
        Kernel series, filesystem type, CPU count, and memory rounded to a
        power of two.
    """
    gib = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    return {
        "kernel": ".".join(platform.release().split(".")[:2]),
        "filesystem": mount_entry.filesystem_type(directory),
        "cpus": os.cpu_count(),
        "memory_gib": 2 ** round(math.log2(gib)),
    }


def in_child(script: str, build: cabc.Callable[[Path, dict[str, str]], None]) -> dict:
    """Generate a tree, measure it in a child running ``script``, and remove it.

    ``build`` is given the tree and the child's environment, which it may add to.

    Returns
    -------
    dict
        What the measured child saw.
    """
    admission.WORK.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=admission.WORK.resolve()))
    tree = work / "tree"
    try:
        private = admission.environment(work / "xdg", os.environ)
        build(tree, private)
        words = (script, "--child", str(tree), "--token", admission.mark(tree))
        child = sh.make(PYTHON, catalogue=CATALOGUE)(*words)
        # ``private`` holds all of this environment, so the child gets just it.
        context = ExecutionContext(env=private)
        output = run_checked(child, timeout=3600, context=context)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return json.loads(output.strip().splitlines()[-1])


def _sweep_once(size: str) -> dict:
    """Generate, sweep, and remove one workload.

    Returns
    -------
    dict
        What the measured child saw.
    """
    targets, files = SIZES[size]

    def build(tree: Path, private: dict[str, str]) -> None:
        """Check the configuration, then write the targets."""
        admission.check_roots(load_config(default_config_path(private)), tree)
        generate(tree, targets, files)

    return in_child(__file__, build)


def run(size: str) -> dict:
    """Measure one workload ``REPEATS`` times.

    Returns
    -------
    dict
        The observation to append.
    """
    targets, files = SIZES[size]
    # Before any sweep: failing to say what the run is on must cost nothing.
    admission.WORK.mkdir(parents=True, exist_ok=True)
    seen = context(admission.WORK)
    runs = [_sweep_once(size) for _ in range(REPEATS)]
    return {
        "date": dt.datetime.now(dt.UTC).date().isoformat(),
        "size": size,
        "targets": targets,
        "files_per_target": files,
        "context": seen,
        "repeats": len(runs),
        "runs": runs,
    }


@app.default
def main(
    *,
    large: bool = False,
    share: Path | None = None,
    child: Path | None = None,
    token: str = "",
) -> None:
    """Run the workload, the measured child, or the share report.

    Parameters
    ----------
    large
        Measure the large workload instead of the default one.
    share
        Only report the share of this target under build script run units.
    child
        Sweep this generated tree as the measured child.
    token
        The token in the child's tree.
    """
    if child:
        _measure(child, token, os.environ)
    elif share:
        baseline_share.print_share(share)
    else:
        measure = functools.partial(run, "large" if large else "default")
        entry = baseline_record.record_measurement(RECORD, ROOT, measure)
        sys.stdout.write(json.dumps(entry, indent=2) + "\n")


if __name__ == "__main__":
    app()
