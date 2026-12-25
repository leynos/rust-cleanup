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

import argparse
import collections
import datetime as dt
import json
import math
import os
import platform
import resource
import secrets
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs this script as the measured child.
import sys
import tempfile
import time
import typing as typ
from pathlib import Path

import mount_entry

from rust_cleanup import cli, reclamation, render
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
_REMOVALS = {"os.remove", "os.rmdir", "shutil.rmtree"}
_PRIVATE = ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR")
MARKER = ".baseline-token"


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
    runs = [p.parent for p in target.rglob("run-build-script-*") if p.is_file()]
    units = {
        run.parent
        if run.name == "fingerprint"
        # Legacy: the fingerprint directory is named for its ``build`` sibling.
        else run.parent.parent / "build" / run.name
        for run in runs
    }

    def size(directory: Path) -> int:
        """Add up the regular files below a directory.

        Returns
        -------
        int
            Bytes, not following links.
        """
        return sum(p.lstat().st_size for p in directory.rglob("*") if p.is_file())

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


def _watch_for_the_deletion_pass() -> list[bool]:
    """Note when the sweep starts to carry its plan out: planning ends there.

    Returns
    -------
    list[bool]
        Empty until the pass begins.
    """
    begun: list[bool] = []
    reclaimed = reclamation.Reclaimer.reclaim

    def reclaim(
        reclaimer: reclamation.Reclaimer, plan: reclamation.FilesystemPlan
    ) -> None:
        """Mark the boundary, then carry the plan out."""
        begun.append(True)
        reclaimed(reclaimer, plan)

    reclamation.Reclaimer.reclaim = reclaim  # ty: ignore[invalid-assignment] - same signature.
    return begun


def _measure(tree: Path, token: str) -> None:
    """Sweep ``tree`` in this process and print what an audit hook saw."""
    admit(tree, token, os.environ)
    seen = {"planning_scans": 0, "process_scans": 0, "uncertain_inspections": 0}
    first: list[float] = []
    deleting = _watch_for_the_deletion_pass()
    started = time.monotonic()

    def hook(event: str, arguments: tuple) -> None:
        """Count directory scans and time the first removal."""
        path = str(arguments[0]) if arguments else ""
        removal = event in _REMOVALS and path.startswith(str(tree))
        if event in {"os.scandir", "os.listdir"}:
            kind = "process_scans" if path.startswith("/proc") else "planning_scans"
            # The deletion pass re-checks each target before it removes it.
            if kind == "process_scans" or not deleting:
                seen[kind] += 1
        elif removal and not first:
            first.append(time.monotonic() - started)

    outcomes: dict[str, int] = {}
    modes: list[str] = []
    rendered = render.render_outcome

    def capture(run: CleanupRun, outcome: CleanupOutcome, *, verbose: bool) -> None:
        """Keep the sweep's own account, then print it as usual."""
        outcomes.update(outcome_counts(outcome))
        modes.extend(item.selected_mode.value for item in outcome.filesystems)
        seen["uncertain_inspections"] += sum(
            item.uncertain_inspections for item in outcome.filesystems
        )
        rendered(run, outcome, verbose=verbose)

    render.render_outcome = capture  # ty: ignore[invalid-assignment] - same signature.
    sys.addaudithook(hook)
    status = cli.main([str(tree)])
    seconds = time.monotonic() - started
    result = seen | {
        "status": status,
        "outcomes": outcomes,
        "modes": modes,
        "seconds_to_first_removal": round(first[0], 3) if first else None,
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
        child = [sys.executable, __file__, "--child", str(tree)]
        output = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - this script, on the generated tree.
            [*child, "--token", mark(tree)],
            capture_output=True,
            check=True,
            env=private,
            text=True,
            timeout=3600,
        ).stdout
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


def main() -> None:
    """Run the workload, the measured child, or the share report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large", action="store_true")
    parser.add_argument("--share", type=Path)
    parser.add_argument("--child", type=Path)
    parser.add_argument("--token", default="")
    options = parser.parse_args()
    if options.child:
        _measure(options.child, options.token)
    elif options.share:
        sys.stdout.write(f"{build_script_share(options.share):.3f}\n")
    else:
        record = json.loads(RECORD.read_text("utf-8"))
        record["records"].append(run("large" if options.large else "default"))
        RECORD.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
        sys.stdout.write(json.dumps(record["records"][-1], indent=2) + "\n")


if __name__ == "__main__":
    main()
