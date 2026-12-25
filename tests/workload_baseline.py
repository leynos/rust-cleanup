"""Measure today's whole-target sweep on a generated workload.

``make baseline`` generates targets below ``build/``, sweeps them for real in a
child process with private XDG directories, appends what it saw to
``docs/design/cleanup-baseline.json``, and removes the tree. Figures are
observations of one machine, not limits.

The child (``--child``) deletes, so it refuses every tree but one this script
generated for it: see :func:`admit`.

``--share DIR`` only reads a target, and reports how much of it lies under
build script run units, which partial cleanup preserves.
"""

import collections
import datetime as dt
import json
import math
import os
import platform
import resource
import secrets
import shutil
import sys
import tempfile
import time
import typing as typ
from pathlib import Path

import cyclopts
import mount_entry
import sweep_events
from checked_run import run_checked
from cuprum import ExecutionContext, Program, ProgramCatalogue, ProjectSettings, sh

from rust_cleanup import cli, render
from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.diagnostics import CleanupOutcome
    from rust_cleanup.run import CleanupRun

ROOT = Path(__file__).parents[1]
RECORD = ROOT / "docs/design/cleanup-baseline.json"
WORK = ROOT / "build/baseline"
AGE_DAYS = 30
# Targets and files per target. Removal is durable, so a busy disk takes many
# minutes for one default run.
SIZES = {"default": (100, 250), "large": (2000, 500)}
REPEATS = 3
_PRIVATE = ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR")
MARKER = ".baseline-token"
GIT = Program("git")
# The measured child is this script under this interpreter.
PYTHON = Program(sys.executable)
CATALOGUE = ProgramCatalogue(
    projects=[ProjectSettings("workload-baseline", (GIT, PYTHON), (), ())]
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


def check_roots(config: CleanupConfig, tree: Path) -> None:
    """Refuse a configuration that names any root but the generated tree.

    Raises
    ------
    ValueError
        If ``[scan] roots`` names another directory.
    """
    others = [str(r) for r in config.scan.roots or () if Path(r) != tree]
    if others:
        msg = f"refusing to measure: the configuration also names {others}"
        raise ValueError(msg)


def environment(private: Path) -> dict[str, str]:
    """Give the measured sweep configuration and state of its own.

    Returns
    -------
    dict[str, str]
        This environment with private XDG directories.
    """
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.environ | dict.fromkeys(_PRIVATE, str(private))


def mark(tree: Path) -> str:
    """Write into a generated tree the token that lets the child sweep it.

    Returns
    -------
    str
        The token, which only the child is told.
    """
    token = secrets.token_hex(16)
    with (tree / MARKER).open("x", encoding="utf-8") as stream:
        stream.write(token)
    return token


def admit(tree: Path, token: str, environment: cabc.Mapping[str, str]) -> None:
    """Refuse to sweep anything but a marked tree with private configuration.

    Raises
    ------
    ValueError
        If the tree is not ``<run>/tree`` below this script's work directory
        with no symbolic link on the way, its marker does not hold ``token``,
        an XDG directory is not the run's own, or the configuration names
        another root.
    """
    if tree != tree.resolve() or (tree.name, tree.parents[1]) != (
        "tree",
        WORK.resolve(),
    ):
        msg = f"refusing to sweep: {tree} is not a tree the harness generated"
        raise ValueError(msg)
    marker = tree / MARKER
    marked = marker.is_file() and not marker.is_symlink()
    if not (token and marked and marker.read_text("utf-8") == token):
        msg = f"refusing to sweep: {tree} has no marker with the given token"
        raise ValueError(msg)
    private = tree.parent / "xdg"
    if private.is_symlink() or any(
        environment.get(name) != str(private) for name in _PRIVATE
    ):
        msg = "refusing to sweep: the XDG directories are not the private ones"
        raise ValueError(msg)
    check_roots(load_config(default_config_path(environment)), tree)


def build_script_share(target: Path) -> float:
    """Report the share of a target's bytes under build script run units.

    Returns
    -------
    float
        Between 0 and 1, in either layout.
    """
    target = target.resolve()
    units: set[Path] = set()
    for marker in target.rglob("run-build-script-*"):
        if not marker.is_file(follow_symlinks=False):
            continue
        run = marker.parent
        if run.name == "fingerprint":
            units.add(run.parent)  # per-unit: the fingerprint is inside
        else:
            # Legacy: the fingerprint directory is named for its ``build``
            # sibling, and both are the unit's.
            units |= {run, run.parent.parent / "build" / run.name}

    # A unit root that is a link, or lies past one, would count files elsewhere.
    units = {unit for unit in units if unit.resolve() == unit}

    def size(directory: Path) -> int:
        """Add up the regular files below a directory.

        Returns
        -------
        int
            Bytes, not following links.
        """
        found = directory.rglob("*")
        return sum(p.lstat().st_size for p in found if p.is_file(follow_symlinks=False))

    total = size(target)
    return sum(size(unit) for unit in units) / total if total else 0.0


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


def _measure(tree: Path, token: str) -> None:
    """Sweep ``tree`` in this process and print what an audit hook saw.

    Raises
    ------
    RuntimeError
        If a listing or a removal could not be placed.
    """
    admit(tree, token, os.environ)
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


def _sweep_once(size: str) -> dict:
    """Generate, sweep, and remove one workload.

    Returns
    -------
    dict
        What the measured child saw.
    """
    targets, files = SIZES[size]
    WORK.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=WORK.resolve()))
    tree = work / "tree"
    try:
        private = environment(work / "xdg")
        check_roots(load_config(default_config_path(private)), tree)
        generate(tree, targets, files)
        words = (__file__, "--child", str(tree), "--token", mark(tree))
        child = sh.make(PYTHON, catalogue=CATALOGUE)(*words)
        # ``private`` holds all of this environment, so the child gets just it.
        context = ExecutionContext(env=private)
        output = run_checked(child, timeout=3600, context=context)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return json.loads(output.strip().splitlines()[-1])


def run(size: str) -> dict:
    """Measure one workload ``REPEATS`` times.

    Returns
    -------
    dict
        The observation to append.
    """
    targets, files = SIZES[size]
    # Before any sweep: failing to say what the run is on must cost nothing.
    WORK.mkdir(parents=True, exist_ok=True)
    seen = context(WORK)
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


def measured_revision() -> str:
    """Name the commit whose code a run measures.

    Returns
    -------
    str
        The full hash of ``HEAD``.

    Raises
    ------
    ValueError
        If the sweep or the harness differs from it, so no commit names them.
    """
    git = sh.make(GIT, catalogue=CATALOGUE)
    changed, head = (
        run_checked(git("-C", str(ROOT), *words)).strip()
        for words in (
            ("status", "--porcelain", "--", "rust_cleanup", "tests"),
            ("rev-parse", "HEAD"),
        )
    )
    if changed:
        msg = f"commit before measuring; these differ from HEAD:\n{changed}"
        raise ValueError(msg)
    return head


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
        _measure(child, token)
    elif share:
        sys.stdout.write(f"{build_script_share(share):.3f}\n")
    else:
        record = json.loads(RECORD.read_text("utf-8"))
        revision = measured_revision()
        observed = run("large" if large else "default")
        record["records"].append({"revision": revision} | observed)
        RECORD.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
        sys.stdout.write(json.dumps(record["records"][-1], indent=2) + "\n")


if __name__ == "__main__":
    app()
