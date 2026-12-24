"""Classify a mount's access times and record what Cargo does to them.

The classifier is a test implementation of design §11.7; production code has
none yet. A scenario backdates a built crate, does one thing, and records which
fingerprint files moved.
"""

import functools
import json
import os
import shutil
import time
import typing as typ
from pathlib import Path

import cargo_witness_support as support

from rust_cleanup import artefact_contracts as contracts

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cargo_witness_support import Crate, Toolchain

ROOT = Path(__file__).parents[1]
RECORD = json.loads((ROOT / "docs/design/access-time-evidence.json").read_text("utf-8"))
BACKDATE_DAYS = 5
LIMIT_DAYS = 2


def classify_sources(mount_id: int, mountinfo: str, flags: int) -> tuple[str, str]:
    """Class a mount from its ``mountinfo`` entry and ``statvfs`` flags.

    Returns
    -------
    tuple[str, str]
        The class, and the reason code when partial candidates are preserved.
    """
    entries = [line.split() for line in mountinfo.splitlines()]
    matched = [f for f in entries if f and f[0] == str(mount_id)]
    if len(matched) != 1:
        return "unavailable", "atime-mount-unmatched"
    options = matched[0][5].split(",")
    listed = "disabled" if "noatime" in options else None
    listed = listed or ("coalesced" if "relatime" in options else "strict")
    reported = "disabled" if flags & os.ST_NOATIME else None
    reported = reported or ("coalesced" if flags & os.ST_RELATIME else "strict")
    if listed != reported:
        return "unavailable", "atime-sources-disagree"
    return listed, "atime-disabled" if listed == "disabled" else ""


def preserves(mount_class: str) -> bool:
    """Report whether design §11.7 preserves partial candidates for a class.

    ``disabled`` protects what is only read: neither age rule sees such a use.

    Returns
    -------
    bool
        ``True`` for every class but ``strict`` and ``coalesced``.
    """
    return mount_class not in {"strict", "coalesced"}


def classify(directory: Path) -> tuple[str, str]:
    """Class the mount that holds a directory, without opening any file in it.

    Returns
    -------
    tuple[str, str]
        As :func:`classify_sources`.
    """
    try:
        descriptor = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = Path(f"/proc/self/fdinfo/{descriptor}").read_text("utf-8")
            flags = os.fstatvfs(descriptor).f_flag
        finally:
            os.close(descriptor)
        mount_id = int(info.split("mnt_id:")[1].split()[0])
        mountinfo = Path("/proc/self/mountinfo").read_text("utf-8")
    except OSError, IndexError, ValueError:
        return "unavailable", "atime-unreadable"
    return classify_sources(mount_id, mountinfo, flags)


def fingerprints(target: Path) -> dict[str, list[Path]]:
    """List the fingerprint files of each unit kind, in either layout.

    Returns
    -------
    dict[str, list[Path]]
        By the fingerprint directory's kind file, such as ``lib-probe``.
    """
    found: dict[str, list[Path]] = {}
    directories = [
        *target.glob("*/.fingerprint/*"),
        *target.glob("*/build/*/*/fingerprint"),
    ]
    for directory in directories:
        for path in directory.iterdir():
            found.setdefault(path.name, []).append(path)
    return found


def times(target: Path) -> dict[Path, tuple[int, int]]:
    """Read every fingerprint file's access and modification times by ``stat``.

    Returns
    -------
    dict[Path, tuple[int, int]]
        In nanoseconds.
    """
    return {
        path: (path.stat().st_atime_ns, path.stat().st_mtime_ns)
        for paths in fingerprints(target).values()
        for path in paths
    }


def backdate(crate: Path) -> None:
    """Make the build look five days old, and the sources older still.

    Sources newer than the outputs would make every command a rebuild.
    """
    now = time.time()
    target = crate / "target"
    for path in crate.rglob("*"):
        days = BACKDATE_DAYS + (0 if path.is_relative_to(target) else 1)
        old = now - days * contracts.SECONDS_PER_DAY
        os.utime(path, (old, old))


def observe(target: Path) -> dict[str, typ.Any]:
    """Record which times are recent and what each age rule would keep.

    Returns
    -------
    dict[str, typ.Any]
        Names whose ``atime`` or ``mtime`` moved, and the two decisions for the
        library's units together.
    """
    recent = time.time() - LIMIT_DAYS * contracts.SECONDS_PER_DAY
    found = fingerprints(target)
    stats = {name: [p.stat() for p in paths] for name, paths in found.items()}
    # ``cargo doc`` alone writes no ``lib`` unit for the package itself.
    unit = found.get("lib-probe") or found["doc-lib-probe"]
    library = [p.stat() for p in unit[0].parent.iterdir()]
    moved = {
        field: sorted(
            name
            for name, seen in stats.items()
            if any(getattr(s, f"st_{field}") > recent for s in seen)
        )
        for field in ("atime", "mtime")
    }
    return moved | {
        "upstream_keeps": any(s.st_atime > recent for s in library),
        "ours_keeps": any(max(s.st_atime, s.st_mtime) > recent for s in library),
    }


def _no_op(command: str, crate: Crate, target: Path) -> Path:
    """Run a command whose units are already built.

    Returns
    -------
    Path
        The target to observe.
    """
    crate.cargo(command)
    return target


def _read(_: Crate, target: Path) -> Path:
    """Read one fingerprint file.

    Returns
    -------
    Path
        The target to observe.
    """
    fingerprints(target)["lib-probe"][0].read_bytes()
    return target


def _rewrite(_: Crate, target: Path) -> Path:
    """Write one file in place without reading it: where the two rules differ.

    Returns
    -------
    Path
        The target to observe.
    """
    path = fingerprints(target)["lib-probe"][0]
    with path.open("r+b") as stream:
        stream.write(b"0")
    return target


def _build_after(
    change: cabc.Callable[[Crate, Path], None], crate: Crate, target: Path
) -> Path:
    """Change something, then build.

    Returns
    -------
    Path
        The target to observe.
    """
    change(crate, target)
    crate.cargo("build")
    return target


def _edit(crate: Crate, _: Path) -> None:
    """Change the source."""
    crate.edit()


def _lose_output(_: Crate, target: Path) -> None:
    """Delete the library's ``rlib``."""
    for path in target.glob("debug/**/libprobe-*.rlib"):
        path.unlink()


def _copy(_: Crate, target: Path) -> Path:
    """Copy the target as ``cp -a`` does, keeping times.

    Returns
    -------
    Path
        The copy.
    """
    copy = target.with_name("copied")
    shutil.copytree(target, copy)
    return copy


# Scenario: the command that prepares the crate, then the one thing done to it.
SCENARIOS: dict[str, tuple[str, cabc.Callable[[Crate, Path], Path]]] = {
    "read": ("build", _read),
    "build": ("build", functools.partial(_no_op, "build")),
    "check": ("check", functools.partial(_no_op, "check")),
    "test": ("test", functools.partial(_no_op, "test")),
    "doc": ("doc", functools.partial(_no_op, "doc")),
    "edit": ("build", functools.partial(_build_after, _edit)),
    "lost-output": ("build", functools.partial(_build_after, _lose_output)),
    "cp-a": ("build", _copy),
    "rewrite": ("build", _rewrite),
}


def check_records(path: Path, toolchain: Toolchain, mount_class: str) -> None:
    """Run every scenario below ``path`` and compare it with the record.

    Each prepares a crate, backdates it, does one thing, and observes.

    Raises
    ------
    RuntimeError
        If any observation differs, listing every one that does.
    """
    differing = {}
    for name, (prepare, act) in SCENARIOS.items():
        directory = path / f"{toolchain.name}-{name}"
        crate = support.Crate.create(directory, toolchain)
        crate.cargo(prepare)
        backdate(crate.path)
        seen = observe(act(crate, crate.path / "target"))
        for field in ("atime", "mtime"):
            seen[field] = [n for n in seen[field] if not n.startswith("output-")]
        if seen != RECORD["classes"][mount_class][name]:
            differing[name] = seen
        shutil.rmtree(directory)
    if differing:
        msg = f"{toolchain.name} on {mount_class}: {json.dumps(differing)}"
        raise RuntimeError(msg)
