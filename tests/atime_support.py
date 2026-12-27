"""Classify a mount's access times and record what Cargo does to them.

The classifier is a test implementation of design §11.7; production code has
none yet. A scenario backdates a built crate, does one thing, and records which
fingerprint files moved.
"""

import functools
import json
import os
import shutil
import tempfile
import time
import typing as typ
from pathlib import Path, PurePosixPath

import cargo_witness_support as support
import mount_entry
from cargo_witness_profile import layout_of

from rust_cleanup import artefact_contracts as contracts

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cargo_witness_support import Crate, Toolchain

ROOT = Path(__file__).parents[1]
RECORD = json.loads((ROOT / "docs/design/access-time-evidence.json").read_text("utf-8"))
BACKDATE_DAYS = 5
LIMIT_DAYS = 2
_LIBRARY = "debug/lib-probe/lib-probe"


def classify_sources(mount_id: int, mountinfo: str, flags: int) -> tuple[str, str]:
    """Class a mount from its ``mountinfo`` entry and ``statvfs`` flags.

    Returns
    -------
    tuple[str, str]
        The class, and the reason code when partial candidates are preserved.
    """
    matched = mount_entry.entry(mount_id, mountinfo)
    if matched is None:
        return "unavailable", "atime-mount-unmatched"
    options = matched[5].split(",")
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
            mount_id = mount_entry.mount_id(descriptor)
            flags = os.fstatvfs(descriptor).f_flag
        finally:
            os.close(descriptor)
        mountinfo = mount_entry.MOUNTINFO.read_text("utf-8")
    except OSError, IndexError, ValueError:
        return "unavailable", "atime-unreadable"
    return classify_sources(mount_id, mountinfo, flags)


def fingerprints(target: Path) -> dict[str, Path]:
    """List every fingerprint file of either layout under a name free of hashes.

    A unit is named for the file Cargo names after its target, such as
    ``lib-probe``; a file is ``<profile>/<unit>/<file>``.

    Returns
    -------
    dict[str, Path]
        Each file by that name.

    Raises
    ------
    ValueError
        If two files would have one name.
    """
    found: dict[str, Path] = {}
    directories = [
        *target.glob("*/.fingerprint/*"),
        *target.glob("*/build/*/*/fingerprint"),
    ]
    for directory in directories:
        files = sorted(directory.iterdir())
        unit = "+".join(
            path.name
            for path in files
            if not path.name.startswith(("dep-", "output-", "invoked."))
            and path.suffix != ".json"
        )
        profile = directory.relative_to(target).parts[0]
        for path in files:
            name = f"{profile}/{unit}/{path.name}"
            if name in found:
                msg = f"two fingerprint files are {name}: {found[name]}, {path}"
                raise ValueError(msg)
            found[name] = path
    return found


def own_directories(fingerprint: Path) -> list[Path]:
    """List the directories of one unit alone, given its fingerprint directory.

    Returns
    -------
    list[Path]
        The fingerprint directory in the legacy layout; the unit directory and
        its subdirectories in the per-unit layout.
    """
    if fingerprint.name != "fingerprint":
        return [fingerprint]
    unit = fingerprint.parent
    return [unit, *(path for path in unit.iterdir() if path.is_dir())]


def times(target: Path) -> dict[Path, tuple[int, int]]:
    """Read every fingerprint file's access and modification times by ``stat``.

    Returns
    -------
    dict[Path, tuple[int, int]]
        In nanoseconds.
    """
    return {
        path: (path.stat().st_atime_ns, path.stat().st_mtime_ns)
        for path in fingerprints(target).values()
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


def observe(target: Path, now: float) -> dict[str, typ.Any]:
    """Record which times are recent at ``now`` and what each age rule would keep.

    ``now`` is in seconds since the epoch: ``observe(target, time.time())``.

    Returns
    -------
    dict[str, typ.Any]
        Every fingerprint file, those whose ``atime`` or ``mtime`` moved, and
        the two decisions for the library's units together. Ours also counts
        the modification times of the units' own directories (design §11.2).
    """
    recent = now - LIMIT_DAYS * contracts.SECONDS_PER_DAY
    found = fingerprints(target)
    stats = {name: path.stat() for name, path in found.items()}
    moved = {
        field: sorted(
            name
            for name, seen in stats.items()
            if getattr(seen, f"st_{field}") > recent
        )
        for field in ("atime", "mtime")
    }
    # ``cargo doc`` alone writes no ``lib`` unit for the package itself.
    kinds = {PurePosixPath(name).parts[1] for name in found}
    kind = "lib-probe" if "lib-probe" in kinds else "doc-lib-probe"
    library = [name for name in found if PurePosixPath(name).parts[1] == kind]
    directories = {d for n in library for d in own_directories(found[n].parent)}
    use = contracts.UseEvidence(
        tuple((stats[n].st_atime, stats[n].st_mtime) for n in library),
        tuple(directory.stat().st_mtime for directory in directories),
    )
    last_used = use.last_used
    return (
        {"files": sorted(found)}
        | moved
        | {
            "upstream_keeps": any(stats[n].st_atime > recent for n in library),
            "ours_keeps": last_used is not None and last_used > recent,
        }
    )


def _no_op(command: str, crate: Crate, target: Path) -> Path:
    """Run a command whose units are already built.

    Returns
    -------
    Path
        The target to observe.
    """
    crate.cargo(command)
    return target


def _new_entry(_: Crate, target: Path) -> Path:
    """Add and remove an entry of the library's fingerprint directory.

    Only the directory's ``mtime`` moves: it alone can keep the unit.

    Returns
    -------
    Path
        The target to observe.
    """
    entry = fingerprints(target)[_LIBRARY].with_name("entry")
    entry.touch()
    entry.unlink()
    return target


def _read(_: Crate, target: Path) -> Path:
    """Read one fingerprint file.

    Returns
    -------
    Path
        The target to observe.
    """
    fingerprints(target)[_LIBRARY].read_bytes()
    return target


def _rewrite(_: Crate, target: Path) -> Path:
    """Write one file in place without reading it: where the two rules differ.

    Returns
    -------
    Path
        The target to observe.
    """
    path = fingerprints(target)[_LIBRARY]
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
    "new-entry": ("build", _new_entry),
}


def expected(mount_class: str, scenario: str, layout: str) -> dict[str, typ.Any]:
    """Read one record as it applies to a layout.

    Returns
    -------
    dict[str, typ.Any]
        The record; only the per-unit layout writes ``output-*`` files.
    """
    record = RECORD["classes"][mount_class][scenario]
    if layout == "per-unit":
        return record
    return {
        field: [n for n in value if not PurePosixPath(n).name.startswith("output-")]
        if isinstance(value, list)
        else value
        for field, value in record.items()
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
        # A directory of its own: one left by a killed run is not in the way.
        prefix = f"atime-{toolchain.name}-{name}-"
        directory = Path(tempfile.mkdtemp(prefix=prefix, dir=path))
        try:
            crate = support.Crate.create(directory, toolchain)
            crate.cargo(prepare)
            backdate(crate.path)
            target = act(crate, crate.path / "target")
            layout, seen = layout_of(target / "debug"), observe(target, time.time())
            if seen != expected(mount_class, name, layout):
                differing[name] = seen
        finally:
            shutil.rmtree(directory, ignore_errors=True)
    if differing:
        msg = f"{toolchain.name} on {mount_class}: {json.dumps(differing)}"
        raise RuntimeError(msg)
