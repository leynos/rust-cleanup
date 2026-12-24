"""Measure today's whole-target sweep on a generated workload.

``make baseline`` generates targets below ``build/``, sweeps them for real in a
child process with private XDG directories, appends what it saw to
``docs/design/cleanup-baseline.json``, and removes the tree. Figures are
observations of one machine, not limits.

``--share DIR`` only reads a target, and reports how much of it lies under
build script run units, which partial cleanup preserves.
"""

import argparse
import datetime as dt
import json
import os
import resource
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs this script as the measured child.
import sys
import tempfile
import time
import typing as typ
from pathlib import Path

from rust_cleanup import cli
from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    from rust_cleanup.config import CleanupConfig

ROOT = Path(__file__).parents[1]
RECORD = ROOT / "docs/design/cleanup-baseline.json"
WORK = ROOT / "build/baseline"
AGE_DAYS = 30
# Targets and files per target; the default takes about a minute in all.
SIZES = {"default": (400, 250), "large": (2000, 500)}
_REMOVALS = {"os.remove", "os.rmdir", "shutil.rmtree"}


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
    names = ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR")
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    return os.environ | dict.fromkeys(names, str(private))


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


def _measure(tree: Path) -> None:
    """Sweep ``tree`` in this process and print what an audit hook saw."""
    seen = {"planning_scans": 0, "process_scans": 0}
    first: list[float] = []
    started = time.monotonic()

    def hook(event: str, arguments: tuple) -> None:
        """Count directory scans and time the first removal."""
        path = str(arguments[0]) if arguments else ""
        removal = event in _REMOVALS and path.startswith(str(tree))
        if event in {"os.scandir", "os.listdir"}:
            kind = "process_scans" if path.startswith("/proc") else "planning_scans"
            # Scans made while removing are not planning.
            if kind == "process_scans" or not first:
                seen[kind] += 1
        elif removal and not first:
            first.append(time.monotonic() - started)

    sys.addaudithook(hook)
    status = cli.main([str(tree)])
    seconds = time.monotonic() - started
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result = seen | {
        "status": status,
        "seconds_to_first_removal": round(first[0], 3) if first else None,
        "seconds_total": round(seconds, 3),
        "peak_rss_kib": peak,
    }
    sys.stdout.write("\n" + json.dumps(result) + "\n")


def run(size: str) -> dict:
    """Generate, sweep, and remove one workload.

    Returns
    -------
    dict
        The observation to append.
    """
    targets, files = SIZES[size]
    WORK.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=WORK))
    tree = work / "tree"
    try:
        private = environment(work / "xdg")
        check_roots(load_config(default_config_path(private)), tree)
        generate(tree, targets, files)
        output = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - this script, on the generated tree.
            [sys.executable, __file__, "--child", str(tree)],
            capture_output=True,
            check=True,
            env=private,
            text=True,
            timeout=1800,
        ).stdout
        left = sum((p / "target").exists() for p in tree.glob("project-*"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    observed = json.loads(output.strip().splitlines()[-1])
    return {
        "date": dt.datetime.now(dt.UTC).date().isoformat(),
        "size": size,
        "targets": targets,
        "files_per_target": files,
        "targets_removed": targets - left,
        **observed,
    }


def main() -> None:
    """Run the workload, the measured child, or the share report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large", action="store_true")
    parser.add_argument("--share", type=Path)
    parser.add_argument("--child", type=Path)
    options = parser.parse_args()
    if options.child:
        _measure(options.child)
    elif options.share:
        sys.stdout.write(f"{build_script_share(options.share):.3f}\n")
    else:
        record = json.loads(RECORD.read_text("utf-8"))
        record["records"].append(run("large" if options.large else "default"))
        RECORD.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
        sys.stdout.write(json.dumps(record["records"][-1], indent=2) + "\n")


if __name__ == "__main__":
    main()
