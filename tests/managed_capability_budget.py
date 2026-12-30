"""Read the compiler-free capability probe's actual resource boundaries.

These observations admit only a small disposable hosted fixture. They neither
acquire compiler admission nor qualify any native workload. Existing installed
admission owns hosting and disk survey; this helper adds ancestor memory and
CPU limits without mutating a host or widening the production runtime.
"""

import os
import re
import shutil
from pathlib import Path

from installed_contract import require
from installed_lane_results import small

GIB = 1024**3
MIN_CPUS = 2
MOUNT_FIELDS = 6
MEMORY_FIELDS = 2


def require_budget(facts: dict) -> None:
    """Refuse unavailable resources at the reviewed numeric boundaries.

    For example, exactly twelve GiB free is sufficient, whereas exactly
    ninety-nine percent disk usage is not. This predicate grants no token.
    """
    names = {"total", "used", "free", "memory_available", "cpus"}
    require(set(facts) == names, "incomplete capability resource facts")
    require(
        all(type(value) is int and value >= 0 for value in facts.values()),
        "invalid capability resource facts",
    )
    require(
        facts["total"] > 0 and facts["used"] + facts["free"] <= facts["total"],
        "inconsistent capability disk facts",
    )
    require(facts["free"] >= 12 * GIB, "capability needs twelve GiB free")
    require(
        facts["used"] * 100 < facts["total"] * 99,
        "capability disk usage must be below ninety-nine percent",
    )
    require(facts["memory_available"] >= 2 * GIB, "capability needs two GiB memory")
    require(facts["cpus"] >= MIN_CPUS, "capability needs two available CPUs")


def _decimal(text: str) -> int:
    """Parse one bounded unsigned kernel counter.

    Returns
    -------
    int
        For example, ``"2048"`` becomes 2048; signs and extra records refuse.
    """
    require(re.fullmatch(r"[0-9]{1,20}", text) is not None, "invalid kernel counter")
    return int(text)


def _hierarchy(proc: Path, root: Path) -> list[Path]:
    """Require a complete unified mount before interpreting ancestor limits.

    Returns
    -------
    list[Path]
        The current cgroup through the real hierarchy root. A hidden mount
        root or unsupported namespace refuses instead of inventing capacity.
    """
    _unified_mount(proc, root)
    require((root / "cgroup.controllers").is_file(), "missing unified controllers")
    lines = small(proc / "self/cgroup", 65536).decode("ascii").splitlines()
    require(len(lines) == 1 and lines[0].startswith("0::/"), "unknown process cgroup")
    relative = lines[0][4:]
    require(
        not relative
        or all(part not in {"", ".", ".."} for part in relative.split("/")),
        "invalid process cgroup path",
    )
    current = root / relative
    require(current.resolve(strict=True) == current, "redirected process cgroup")
    return [
        current,
        *(parent for parent in current.parents if parent.is_relative_to(root)),
    ]


def _unified_mount(proc: Path, root: Path) -> None:
    """Reject hidden or conflicting mounts before interpreting the limit chain."""
    mounts = []
    for line in small(proc / "self/mountinfo", 1024**2).decode("ascii").splitlines():
        before, separator, after = line.partition(" - ")
        fields = before.split()
        if not separator:
            continue
        if len(fields) >= MOUNT_FIELDS and fields[4] == str(root):
            mounts.append((fields[3], after.split()[0]))
    require(mounts == [("/", "cgroup2")], "unavailable complete cgroup hierarchy")


def observe(
    checkout: Path, *, proc: Path = Path("/proc"), root: Path = Path("/sys/fs/cgroup")
) -> dict:
    """Read disk, memory and every visible unified ancestor's CPU constraint.

    Returns
    -------
    dict
        Validated facts and the raw limiting observations. For example, a
        parent's remaining memory can refuse a plentiful host-wide reading.
    """
    memory = _available_memory(proc)
    cpus = len(os.sched_getaffinity(0))
    observations = []
    for group in _hierarchy(proc, root):
        item = _read_limits(group, root)
        memory, cpus = _apply_limits(memory, cpus, item)
        observations.append(item)
    disk = shutil.disk_usage(checkout)
    facts = {
        "total": disk.total,
        "used": disk.used,
        "free": disk.free,
        "memory_available": memory,
        "cpus": cpus,
    }
    require_budget(facts)
    return {"facts": facts, "ancestors": observations}


def _available_memory(proc: Path) -> int:
    """Read the single bounded host-wide available-memory observation.

    Returns
    -------
    int
        Bytes, still subject to every applicable ancestor constraint.
    """
    available = [
        line.split()[1:]
        for line in small(proc / "meminfo", 65536).decode("ascii").splitlines()
        if line.startswith("MemAvailable:")
    ]
    require(
        len(available) == 1 and len(available[0]) == MEMORY_FIELDS,
        "missing available memory",
    )
    require(available[0][1] == "kB", "unknown available memory units")
    return _decimal(available[0][0]) * 1024


def _read_limits(group: Path, root: Path) -> dict:
    """Record a complete ancestor or the actual unlimited hierarchy root.

    Returns
    -------
    dict
        Raw CPU/memory limits; missing non-root controllers refuse.
    """
    item = {"path": str(group)}
    for name in ("memory.max", "cpu.max"):
        path = group / name
        if group == root and not path.exists():
            item[name] = "hierarchy-root"
            continue
        item[name] = small(path, 4096).decode("ascii").strip()
        if name == "memory.max":
            item["memory.current"] = str(
                _decimal(small(group / "memory.current", 4096).decode("ascii").strip())
            )
    return item


def _apply_limits(memory: int, cpus: int, item: dict) -> tuple[int, int]:
    """Apply the stricter observed ancestor without replacing fresh evidence.

    Returns
    -------
    tuple[int, int]
        Remaining bytes and whole effective CPUs.
    """
    if item["memory.max"] not in {"hierarchy-root", "max"}:
        memory = min(
            memory,
            max(0, _decimal(item["memory.max"]) - _decimal(item["memory.current"])),
        )
    if item["cpu.max"] != "hierarchy-root":
        quota, period = item["cpu.max"].split()
        denominator = _decimal(period)
        require(denominator > 0, "invalid CPU quota period")
        if quota != "max":
            cpus = min(cpus, _decimal(quota) // denominator)
    return memory, cpus
