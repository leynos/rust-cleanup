"""Check capability resource refusal without starting a service or compiler.

Synthetic proc/cgroup trees establish parsing and ancestor-limit contracts.
They do not claim actual mount, hosting or kernel qualification. Real reads
and private service observations belong to the explicitly hosted phase.
"""

import itertools
import shutil
from pathlib import Path

import managed_capability_budget as budget
import pytest
from hypothesis import given
from hypothesis import strategies as st

GIB = 1024**3
ENOUGH = {
    "total": 100 * GIB,
    "used": 88 * GIB,
    "free": 12 * GIB,
    "memory_available": 2 * GIB,
    "cpus": 2,
}


def test_exact_inclusive_resource_floors_are_sufficient() -> None:
    """Disk, memory and CPU floors are inclusive; no compiler grant follows."""
    assert budget.require_budget(ENOUGH) is None, "exact resource floors refused"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"free": 12 * GIB - 1}, "twelve GiB"),
        ({"memory_available": 2 * GIB - 1}, "two GiB"),
        ({"cpus": 1}, "two available CPUs"),
        ({"total": 2000 * GIB, "used": 1980 * GIB, "free": 20 * GIB}, "below"),
        ({"total": 0}, "inconsistent"),
        ({"free": 100 * GIB}, "inconsistent"),
        ({"used": -1}, "invalid"),
        ({"cpus": True}, "invalid"),
        ({"memory_available": 2.0 * GIB}, "invalid"),
        ({"extra": 1}, "incomplete"),
    ],
)
def test_independent_resource_refusals(change: dict, reason: str) -> None:
    """One unavailable or malformed observation cannot qualify the probe."""
    with pytest.raises(ValueError, match=reason):
        budget.require_budget(ENOUGH | change)


def test_strict_disk_boundary_accepts_one_byte_less_used() -> None:
    """The strict percentage uses integer arithmetic at the exact boundary."""
    facts = ENOUGH | {"total": 2000 * GIB, "used": 1980 * GIB - 1, "free": 20 * GIB}
    assert budget.require_budget(facts) is None, "integer strict boundary refused"


@given(
    st.tuples(st.integers(12, 90), st.integers(0, 10)),
    st.tuples(st.integers(2, 32), st.integers(0, 32)),
    st.integers(2, 64),
)
def test_improving_admitted_resources_preserves_admission(
    disk: tuple[int, int], memory: tuple[int, int], cpus: int
) -> None:
    """More free space/memory/CPUs cannot invalidate an already valid budget."""
    free, extra = disk
    available, added_memory = memory
    original = {
        "total": 100 * GIB,
        "used": (100 - free) * GIB,
        "free": free * GIB,
        "memory_available": available * GIB,
        "cpus": cpus,
    }
    budget.require_budget(original)
    improved = original | {
        "free": (free + extra) * GIB,
        "used": (100 - free - extra) * GIB,
        "memory_available": (available + added_memory) * GIB,
        "cpus": cpus + extra,
    }
    assert budget.require_budget(improved) is None, "improved admitted facts refused"


@pytest.fixture
def hierarchy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Create a complete reported unified hierarchy with two limited ancestors.

    Returns
    -------
    tuple[Path, Path]
        The synthetic proc and cgroup roots; neither is a real kernel mount.
    """
    proc, root = tmp_path / "proc", tmp_path / "cgroup"
    (proc / "self").mkdir(parents=True)
    (root / "parent/child").mkdir(parents=True)
    (proc / "self/cgroup").write_text("0::/parent/child\n")
    (proc / "self/mountinfo").write_text(f"1 0 0:1 / {root} rw - cgroup2 none rw\n")
    (proc / "meminfo").write_text(f"MemAvailable: {8 * GIB // 1024} kB\n")
    (root / "cgroup.controllers").write_text("cpu memory\n")
    for group in (root / "parent", root / "parent/child"):
        (group / "memory.max").write_text(str(6 * GIB))
        (group / "memory.current").write_text(str(GIB))
        (group / "cpu.max").write_text("400000 100000\n")
    monkeypatch.setattr(budget.os, "sched_getaffinity", lambda _: set(range(8)))
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _: shutil._ntuple_diskusage(100 * GIB, 50 * GIB, 50 * GIB),
    )
    return proc, root


def test_all_ancestors_limit_reported_host_capacity(
    hierarchy: tuple[Path, Path],
) -> None:
    """A plentiful host and child cannot hide a tighter parent constraint."""
    proc, root = hierarchy
    (root / "parent/memory.current").write_text(str(4 * GIB))
    (root / "parent/cpu.max").write_text("250000 100000\n")
    observed = budget.observe(root, proc=proc, root=root)
    assert observed["facts"]["memory_available"] == 2 * GIB, "parent memory omitted"
    assert observed["facts"]["cpus"] == 2, "parent CPU quota omitted"
    paths = [Path(item["path"]) for item in observed["ancestors"]]
    assert paths[0] == root / "parent/child", "current cgroup was omitted"
    assert paths[-1] == root, "hierarchy root was omitted"
    assert all(child.parent == parent for child, parent in itertools.pairwise(paths)), (
        "ancestor evidence skipped or repeated a level"
    )


@pytest.mark.parametrize(
    ("file", "text", "reason"),
    [
        ("parent/memory.current", str(6 * GIB), "two GiB"),
        ("parent/cpu.max", "199999 100000", "two available CPUs"),
        ("parent/cpu.max", "max 0", "quota period"),
        ("parent/memory.max", "-1", "kernel counter"),
        ("parent/memory.current", "unknown", "kernel counter"),
    ],
)
def test_unavailable_ancestor_refuses(
    hierarchy: tuple[Path, Path], file: str, text: str, reason: str
) -> None:
    """Malformed and exhausted ancestors both preserve the unqualified state."""
    proc, root = hierarchy
    (root / file).write_text(text)
    with pytest.raises(ValueError, match=reason):
        budget.observe(root, proc=proc, root=root)


@pytest.mark.parametrize(
    "path", ["/parent/../parent/child", "//parent/child", "/parent//child"]
)
def test_ambiguous_membership_refuses(hierarchy: tuple[Path, Path], path: str) -> None:
    """Traversal and noncanonical membership cannot hide an ancestor."""
    proc, root = hierarchy
    (proc / "self/cgroup").write_text("0::" + path + "\n")
    with pytest.raises(ValueError, match="cgroup path"):
        budget.observe(root, proc=proc, root=root)


def test_hidden_mount_ancestors_are_unavailable(hierarchy: tuple[Path, Path]) -> None:
    """A bind-mounted subtree cannot stand in for the complete limit chain."""
    proc, root = hierarchy
    (proc / "self/mountinfo").write_text(
        f"1 0 0:1 /hidden {root} rw - cgroup2 none rw\n"
    )
    with pytest.raises(ValueError, match="complete cgroup hierarchy"):
        budget.observe(root, proc=proc, root=root)
