"""Build the corpus trees, select from them, and install the pinned cargo-sweep.

``docs/design/upstream-corpus.json`` records trees, what cargo-sweep 0.8.0
selected from them, and what design §11.2 selects. The grouping here is a
reading of that section for the corpus, not a specification: roadmap 2.1.2 runs
the same data and replaces it.

Run as a script to install the pinned cargo-sweep below ``build/``.
"""

import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path, PurePosixPath

import cyclopts
from checked_run import run_checked
from cuprum import ExecutionContext, Program, ProgramCatalogue, ProjectSettings, sh

from rust_cleanup import artefact_contracts as contracts

ROOT = Path(__file__).parents[1]
CORPUS = json.loads((ROOT / "docs/design/upstream-corpus.json").read_text("utf-8"))
PINNED = CORPUS["cargo_sweep"]
BUILD = ROOT / "build"
BINARY = BUILD / "cargo-sweep/bin/cargo-sweep"
_STAMP = BUILD / "cargo-sweep/sha256"
CARGO = Program("cargo")
SWEEP = Program(str(BINARY))
CATALOGUE = ProgramCatalogue(
    projects=[ProjectSettings("upstream-corpus", (CARGO, SWEEP), (), ())]
)
app = cyclopts.App(help="Install the pinned cargo-sweep below build/.")
_HASHED = re.compile(r"[^.]*-([0-9a-fA-F]{16})(\..*)?")
_UNIT = re.compile(r"[0-9a-fA-F]{16}")
_WOULD_REMOVE = re.compile(r'Would remove: "(.+)"$', re.MULTILINE)
_UNIT_ENTRIES = {"fingerprint", "out", "run"}


def build_tree(tree: dict, project: Path, now: float) -> Path:
    """Write one corpus tree as a project whose target has the recorded times.

    Returns
    -------
    Path
        The target directory.
    """
    (project / "src").mkdir(parents=True)
    (project / "src/lib.rs").touch()
    (project / "Cargo.toml").write_text(
        '[package]\nname = "corpus"\nversion = "0.0.0"\n[workspace]\n', "utf-8"
    )
    target = project / "target"
    for name in tree.get("empty_directories", ()):
        (target / name).mkdir(parents=True)
    for name in tree["files"]:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    old = now - 30 * contracts.SECONDS_PER_DAY
    for path in target.rglob("*"):
        if path.is_dir():
            os.utime(path, (old, old))
    for name, ages in tree["files"].items():
        accessed, modified = ages if isinstance(ages, list) else (ages, ages)
        day = contracts.SECONDS_PER_DAY
        os.utime(target / name, (now - accessed * day, now - modified * day))
    return target


def _times(directory: Path) -> tuple[tuple[float, float], ...]:
    """Read the times of a fingerprint directory's regular files.

    Returns
    -------
    tuple[tuple[float, float], ...]
        Access and modification time of each.
    """
    stats = [path.stat() for path in directory.iterdir() if path.is_file()]
    return tuple((status.st_atime, status.st_mtime) for status in stats)


def _legacy(profile: Path, now: float, policy: contracts.ArtefactPolicy) -> list[Path]:
    """Select the members of the eligible legacy groups of a profile.

    Returns
    -------
    list[Path]
        The fingerprint directories and the entries sharing their hash.
    """
    groups: dict[str, list[Path]] = {}
    for directory in profile.glob(".fingerprint/*"):
        if match := _HASHED.fullmatch(directory.name):
            groups.setdefault(match[1], []).append(directory)
    selected = []
    for unit_hash, directories in groups.items():
        times = [_times(directory) for directory in directories]
        use = contracts.UseEvidence(
            tuple(pair for found in times for pair in found),
            tuple(directory.stat().st_mtime for directory in directories),
        )
        if not all(times) or not contracts.is_artefact_eligible(use, now, policy):
            continue
        selected += directories
        for container in ("build", "deps", "native", "."):
            for entry in (profile / container).glob("*"):
                match = _HASHED.fullmatch(entry.name)
                if match and match[1] == unit_hash:
                    selected.append(entry)
    return selected


def _per_unit(
    profile: Path, now: float, policy: contracts.ArtefactPolicy
) -> list[Path]:
    """Select the eligible units of the per-unit layout.

    Returns
    -------
    list[Path]
        The unit directories.
    """
    selected = []
    for unit in profile.glob("build/*/*"):
        entries = {path.name for path in unit.iterdir()} if unit.is_dir() else set()
        if not _UNIT.fullmatch(unit.name) or not entries <= _UNIT_ENTRIES:
            continue
        times = _times(unit / "fingerprint") if "fingerprint" in entries else ()
        if not times:
            continue
        own = [unit, *(unit / name for name in entries)]
        use = contracts.UseEvidence(times, tuple(path.stat().st_mtime for path in own))
        if contracts.is_artefact_eligible(use, now, policy):
            selected.append(unit)
    return selected


def select(target: Path, now: float) -> set[str]:
    """Apply the production age rule to the groups design §11.2 recognizes.

    Returns
    -------
    set[str]
        Selected entries, relative to the target.
    """
    policy = contracts.ArtefactPolicy(stale_after_days=CORPUS["stale_after_days"])
    selected = []
    for profile in (*target.glob("*"), *target.glob("*/*")):
        within = [profile, *profile.parents]
        inner = within[: within.index(target)]
        if any((path / ".rustc_info.json").exists() for path in inner):
            continue
        selected += _legacy(profile, now, policy) + _per_unit(profile, now, policy)
    return {str(PurePosixPath(path.relative_to(target))) for path in selected}


def upstream_select(project: Path, cargo: str) -> set[str]:
    """Ask the pinned cargo-sweep what it would remove from a corpus project.

    It is only ever run with ``--dry-run``, on a project below ``build/``, with
    the target named, because it asks ``cargo metadata`` where the target is
    and a user's configuration could answer with a real one.

    Returns
    -------
    set[str]
        Reported entries, relative to the project's target.

    Raises
    ------
    ValueError
        If the project, or anything reported, is outside the throwaway tree.
    RuntimeError
        If cargo-sweep logs an error, which leaves it exiting successfully, or
        does not say it examined the target: "nothing selected" would mean
        nothing.
    """
    target = project.resolve() / "target"
    if not target.is_relative_to(BUILD.resolve()):
        msg = f"cargo-sweep only runs below {BUILD}, not on {project}"
        raise ValueError(msg)
    # CARGO_TARGET_DIR outranks any configured target directory.
    environment = os.environ | {
        "CARGO": cargo,
        "CARGO_TARGET_DIR": str(target),
        "CARGO_NET_OFFLINE": "true",
    }
    days = str(CORPUS["stale_after_days"])
    sweep = sh.make(SWEEP, catalogue=CATALOGUE)
    words = ("sweep", "--time", days, "--dry-run", "-v", str(project))
    context = ExecutionContext(cwd=project, env=environment)
    output = run_checked(sweep(*words), timeout=120, context=context)
    examined = f'cleaning: "{target}" with remove_older_than'
    if "[ERROR]" in output or examined not in output:
        raise RuntimeError(output)
    reported = [Path(path) for path in _WOULD_REMOVE.findall(output)]
    if outside := [path for path in reported if not path.is_relative_to(target)]:
        msg = f"cargo-sweep looked outside the throwaway tree: {outside}"
        raise ValueError(msg)
    return {str(PurePosixPath(path.relative_to(target))) for path in reported}


def installed() -> bool:
    """Report whether the binary present was built from the pinned crate.

    Returns
    -------
    bool
        ``True`` when the stamp names the pinned checksum.
    """
    return (
        BINARY.is_file() and _STAMP.is_file() and _STAMP.read_text() == PINNED["sha256"]
    )


@app.default
def install() -> None:
    """Download, verify, and build the pinned cargo-sweep below ``build/``.

    The compiler output goes below ``build/`` too and is removed; the shared
    Cargo registry cache is kept.

    Raises
    ------
    SystemExit
        If the downloaded crate does not have the pinned checksum.
    """
    name = f"cargo-sweep-{PINNED['version']}"
    if installed():
        sys.stdout.write(f"{name} is already installed at {BINARY}\n")
        return
    sys.stdout.write(f"Installing {name} from crates.io into {BINARY.parent}\n")
    request = urllib.request.Request(
        f"https://static.crates.io/crates/cargo-sweep/{name}.crate",
        headers={"User-Agent": "rust-cleanup-tests"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:  # ruff: ignore[suspicious-url-open-usage] - fixed https URL.
        crate = response.read()
    if hashlib.sha256(crate).hexdigest() != PINNED["sha256"]:
        msg = f"{name}: the crate does not have the pinned checksum"
        raise SystemExit(msg)
    source, target = BUILD / "cargo-sweep-source", BUILD / "cargo-sweep-target"
    try:
        source.mkdir(parents=True, exist_ok=True)
        (source / "crate").write_bytes(crate)
        with tarfile.open(source / "crate") as archive:
            archive.extractall(source, filter="data")
        build = sh.make(CARGO, catalogue=CATALOGUE)(
            "install",
            "--locked",
            "--force",
            f"--path={source / name}",
            f"--root={BUILD / 'cargo-sweep'}",
            f"--target-dir={target}",
        )
        run_checked(build, echo=True)
        _STAMP.write_text(PINNED["sha256"])
    finally:
        shutil.rmtree(source, ignore_errors=True)
        shutil.rmtree(target, ignore_errors=True)


if __name__ == "__main__":
    app()
