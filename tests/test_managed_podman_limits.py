"""Discriminate controller headroom from a worker's effective resource caps."""

import contextlib
import functools
import os
import shutil
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import managed_podman_limits as limits
import managed_podman_worker as worker
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from managed_capability_budget import GIB
from test_managed_capability_budget import hierarchy as hierarchy

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket


@pytest.fixture
def admitted(hierarchy: tuple[Path, Path]) -> tuple[Path, Path]:
    """Extend the existing complete hierarchy with exactly 384 spare PIDs.

    Returns
    -------
    tuple
        Synthetic proc and unified mount roots.
    """
    proc, root = hierarchy
    (root / "cgroup.controllers").write_text("cpu memory pids")
    for folder in (root / "parent", root / "parent/child"):
        (folder / "pids.current").write_text("16")
        (folder / "pids.max").write_text("400")
    return proc, root


def test_pid_boundary(admitted: tuple[Path, Path]) -> None:
    """A constrained parent wins over unlimited child process capacity."""
    proc, root = admitted
    (root / "parent/child/pids.max").write_text("max")
    with mock.patch.object(shutil, "disk_usage", wraps=shutil.disk_usage) as reader:
        result = limits.capacity(root, (proc, root), proc=proc, root=root)
        reader.assert_called_once_with(root)
    assert result["ancestors"][1]["pids.max"] == "400", result
    (root / "parent/pids.current").write_text("17")
    with pytest.raises(ValueError, match="PID headroom"):
        limits.capacity(root, (proc,), proc=proc, root=root)


@pytest.mark.parametrize(
    "key", ["pids.max", "pids.current", "memory.current", "memory.max", "cpu.max"]
)
def test_unknown_parent(admitted: tuple[Path, Path], key: str) -> None:
    """Missing ancestor observations do not earn capacity."""
    proc, root = admitted
    (root / "parent" / key).unlink()
    with pytest.raises(ValueError, match="unavailable"):
        limits.capacity(root, (proc,), proc=proc, root=root)


def test_remote_device(admitted: tuple[Path, Path]) -> None:
    """Read the second device, and reject exactly 99 percent usage there."""
    proc, root = admitted
    other = mock.Mock()
    other.stat.return_value.st_dev = root.stat().st_dev + 1
    readings = [
        shutil.disk_usage(root),
        shutil._ntuple_diskusage(2000 * GIB, 1980 * GIB, 20 * GIB),
    ]
    with (
        mock.patch.object(shutil, "disk_usage", side_effect=readings),
        pytest.raises(ValueError, match="ninety-nine"),
    ):
        limits.capacity(root, (other,), proc=proc, root=root)


@pytest.mark.parametrize(
    ("key", "wrong"),
    [
        ("cpu.max", "300000 100000"),
        ("memory.max", str(2 * GIB)),
        ("memory.swap.max", "1"),
        ("pids.max", "257"),
    ],
)
def test_applied_controls(tmp_path: Path, key: str, wrong: str) -> None:
    """Change just one applied value while leaving the nominal recipe intact."""
    expected = {
        "cpu.max": "200000 100000",
        "memory.max": str(GIB),
        "memory.swap.max": "0",
        "pids.max": "256",
    }
    for name, value in expected.items():
        (tmp_path / name).write_text(value)
    assert limits.effective(tmp_path) == expected, "wrong worker evidence"
    (tmp_path / key).write_text(wrong)
    with pytest.raises(ValueError, match="wrong pilot"):
        limits.effective(tmp_path)
    (tmp_path / key).unlink()
    with pytest.raises(ValueError, match="unavailable"):
        limits.effective(tmp_path)


@pytest.mark.parametrize(
    ("counter", "bad", "reason"),
    [
        ("memory.max", str(3 * GIB - 1), "memory"),
        ("cpu.max", "199999 100000", "CPU"),
        ("pids.max", "399", "PID"),
    ],
)
def test_stricter_sibling(
    admitted: tuple[Path, Path], counter: str, bad: str, reason: str
) -> None:
    """The controller keeps its headroom while a worker parent loses its own."""
    proc, root = admitted
    sibling = root / "sibling"
    group = sibling / "unit"
    group.mkdir(parents=True)
    for name, value in {
        "memory.max": str(3 * GIB),
        "memory.current": str(GIB),
        "cpu.max": "200000 100000",
        "pids.current": "16",
        "pids.max": "400",
    }.items():
        (sibling / name).write_text(value)
    limits.worker_capacity(group, 123, root=root)
    (sibling / counter).write_text(bad)
    limits.capacity(root, (proc,), proc=proc, root=root)
    with pytest.raises(ValueError, match=reason):
        limits.worker_capacity(group, 123, root=root)
    (sibling / counter).unlink()
    with pytest.raises(ValueError, match="unavailable"):
        limits.worker_capacity(group, 123, root=root)


@pytest.fixture
def release_limits(
    admitted: tuple[Path, Path], condition: str, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, Path]:
    """Retain production worker checks against a synthetic mount.

    Returns
    -------
    tuple
        The release condition and observed unit directory.
    """
    _, root = admitted
    check = functools.partial(limits.worker_capacity, root=root)
    monkeypatch.setattr(limits, "worker_capacity", check)
    expect = worker._expect

    def tighten(channel: socket.socket, payload: bytes) -> None:
        """Remove one spare PID after the controller receives the ready packet."""
        expect(channel, payload)
        (root / "parent/pids.current").write_text("17")

    if condition == "ancestor":
        monkeypatch.setattr(worker, "_expect", tighten)
    return condition, root / "parent/child"


def _pollable(facts: dict) -> cabc.Callable[..., tuple[int, dict]]:
    """Return a fresh pollable handle for a synthetic process or scope.

    Returns
    -------
    Callable
        Acquisition double that delegates ownership to the real worker.
    """

    def acquire(
        *_args: object, retain: cabc.Callable[[int], None] | None = None
    ) -> tuple[int, dict]:
        """Supply a live event descriptor only for retained observations.

        Returns
        -------
        tuple
            A fresh binding for every original boundary.
        """
        if retain is None:
            return -1, facts
        descriptor = os.eventfd(0)
        retain(descriptor)
        return descriptor, facts.copy()

    return acquire


type Ancestor = tuple[int, int | None, int, int, int]
_FLOOR: Ancestor = (10, 0, 0, 0, 0)
_OFFSET = st.integers(-1, 2)
_ANCESTOR = st.tuples(
    st.integers(0, 65535),
    st.none() | _OFFSET,
    st.integers(0, 4 * GIB),
    _OFFSET,
    _OFFSET,
)


def _populate(group: Path, entry: Ancestor) -> None:
    """Place independent offsets around the three inclusive ancestor floors."""
    tasks, spare, used, memory, cpu = entry
    group.mkdir(mode=0o700)
    for name, value in {
        "pids.current": tasks,
        "pids.max": "max" if spare is None else tasks + 384 + spare,
        "memory.current": used,
        "memory.max": used + 2 * GIB + memory,
        "cpu.max": f"{200000 + cpu} 100000",
    }.items():
        (group / name).write_text(str(value))


def _expect_capacity(reason: str) -> contextlib.AbstractContextManager:
    """Select the specific required refusal, or permit only successful return.

    Returns
    -------
    AbstractContextManager
        An empty reason requires successful admission.
    """
    return (
        pytest.raises(ValueError, match=reason) if reason else contextlib.nullcontext()
    )


@given(st.lists(_ANCESTOR, min_size=1, max_size=4))
@example([(0, -1, 1, 0, 0), (1, None, 0, 0, 0)])
@example([(10, 0, 0, 0, 0)])
@example([_FLOOR] * 4)
@example([(10, -1, 0, 0, 0)] + [_FLOOR] * 3)
@example([_FLOOR, (10, -1, 0, 0, 0), _FLOOR, _FLOOR])
@example([(10, 0, 0, -1, 0)] + [_FLOOR] * 3)
@example([_FLOOR, (10, 0, 0, -1, 0), _FLOOR, _FLOOR])
@example([(10, 0, 0, 0, -1)] + [_FLOOR] * 3)
@example([_FLOOR, (10, 0, 0, 0, -1), _FLOOR, _FLOOR])
def test_ancestor_floors(entries: list[Ancestor]) -> None:
    """Admission depends on every ancestor, independent of hierarchy order."""
    pid = any(e[1] == -1 for e in entries)
    memory = any(e[3] < 0 for e in entries)
    cpu = any(e[4] < 0 for e in entries)
    # Controller resource checks precede PID checks. Worker checks run in reverse.
    controller = (
        "two GiB" if memory else "two available" if cpu else "PID" if pid else ""
    )
    worker_error = (
        "PID" if pid else "worker CPU" if cpu else "worker memory" if memory else ""
    )
    for order in (entries, entries[::-1]):
        with (
            tempfile.TemporaryDirectory() as directory,
            mock.patch.object(os, "sched_getaffinity", return_value={0, 1}),
            mock.patch.object(
                shutil,
                "disk_usage",
                return_value=shutil._ntuple_diskusage(20 * GIB, 0, 20 * GIB),
            ),
        ):
            root = Path(directory).resolve()
            (root / "cgroup.controllers").write_text("cpu memory pids")
            (root / "self").mkdir()
            (root / "self/mountinfo").write_text(
                f"1 0 0:1 / {root} rw - cgroup2 none rw\n"
            )
            (root / "meminfo").write_text("MemAvailable: 4194304 kB\n")
            group = root
            for entry in order:
                group /= "next"
                _populate(group, entry)
            (root / "self/cgroup").write_text(f"0::/{group.relative_to(root)}\n")
            (group / "unit").mkdir()
            with _expect_capacity(controller):
                limits.capacity(root, (), proc=root, root=root)
            with _expect_capacity(worker_error):
                limits.worker_capacity(group / "unit", 1, root=root)


@given(st.integers(1, 1000000), st.tuples(_OFFSET, _OFFSET, st.integers(0, 1), _OFFSET))
@example(100000, (0, 0, 0, 0))
def test_exact_caps(period: int, offsets: tuple[int, int, int, int]) -> None:
    """Neither stricter nor looser limits match the intended worker."""
    cpu, memory, swap, tasks = offsets
    with tempfile.TemporaryDirectory() as directory:
        group = Path(directory)
        expected = {
            "cpu.max": f"{2 * period + cpu} {period}",
            "memory.max": str(GIB + memory),
            "memory.swap.max": str(swap),
            "pids.max": str(256 + tasks),
        }
        for name, value in expected.items():
            (group / name).write_text(value)
        with _expect_capacity("wrong pilot" if any(offsets) else ""):
            assert limits.effective(group) == expected, expected
