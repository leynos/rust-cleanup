"""Observe pilot headroom separately from the supervised worker's hard limits."""

import os
import shutil
from pathlib import Path

import managed_capability_budget as budget
from installed_contract import require
from installed_lane_results import small

_CONTROLLERS = {"cpu", "memory", "pids"}
_HEADROOM = 384
_TASKS = 256
_CPUS = 2


def _value(group: Path, name: str) -> str:
    """Read a complete counter, for example a parent's current process count.

    Returns
    -------
    str
        The bounded kernel value without its final newline.
    """
    return small(group / name, 4096).decode("ascii").strip()


def _processes(root: Path, ancestors: list[dict]) -> None:
    """Add observed PID headroom to each non-root capacity record."""
    require(
        _CONTROLLERS.issubset(_value(root, "cgroup.controllers").split()),
        "missing pilot controllers",
    )
    for entry in ancestors:
        group = Path(entry["path"])
        if group == root:
            continue
        current = budget._decimal(_value(group, "pids.current"))
        maximum = _value(group, "pids.max")
        entry.update({"pids.current": current, "pids.max": maximum})
        if maximum != "max":
            require(
                budget._decimal(maximum) - current >= _HEADROOM,
                "insufficient PID headroom",
            )


def capacity(
    checkout: Path,
    locations: tuple[Path, ...],
    *,
    proc: Path = Path("/proc"),
    root: Path = Path("/sys/fs/cgroup"),
) -> dict:
    """Check all pilot devices and controller ancestors before release.

    Returns
    -------
    dict
        Bounded observations, including one usage reading per distinct device.
    """
    observed = budget.observe(checkout, proc=proc, root=root)
    _processes(root, observed["ancestors"])
    facts = observed["facts"]
    fields = ("total", "used", "free")
    devices = {checkout.stat().st_dev: {k: facts[k] for k in fields}}
    for location in locations:
        device = location.stat().st_dev
        if device in devices:
            continue
        disk = shutil.disk_usage(location)
        reading = {k: getattr(disk, k) for k in fields}
        budget.require_budget(facts | reading)
        devices[device] = reading
    return observed | {"devices": devices}


def effective(group: Path) -> dict[str, str]:
    """Check the actual worker boundary before authorizing any operation.

    Returns
    -------
    dict
        Raw settings. For example, a quota of 200000 per 100000 is two CPUs.
    """
    values = {
        key: _value(group, key)
        for key in ("cpu.max", "memory.max", "memory.swap.max", "pids.max")
    }
    quota, period = map(budget._decimal, values["cpu.max"].split())
    require(period > 0 and quota == _CPUS * period, "wrong pilot CPU limit")
    require(
        budget._decimal(values["memory.max"]) == budget.GIB, "wrong pilot memory limit"
    )
    require(budget._decimal(values["memory.swap.max"]) == 0, "wrong pilot swap limit")
    require(budget._decimal(values["pids.max"]) == _TASKS, "wrong pilot process limit")
    return values


def worker_capacity(
    group: Path, pid: int, *, root: Path = Path("/sys/fs/cgroup")
) -> None:
    """Apply admission floors above the capped worker, including a sibling slice.

    For example, a two-CPU unit under a one-CPU parent cannot be admitted.
    The service itself has a separate, deliberately smaller hard memory cap.
    """
    require(
        root in group.parents and group.resolve(strict=True) == group,
        "unknown worker hierarchy",
    )
    ancestors = [
        budget._read_limits(parent, root)
        for parent in group.parents
        if parent.is_relative_to(root)
    ]
    _processes(root, ancestors)
    memory = 2 * budget.GIB
    cpus = len(os.sched_getaffinity(pid))
    for item in ancestors:
        memory, cpus = budget._apply_limits(memory, cpus, item)
    require(cpus >= _CPUS, "insufficient worker CPU capacity")
    require(memory >= 2 * budget.GIB, "insufficient worker memory capacity")
