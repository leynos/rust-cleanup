"""Discriminate controller headroom from a worker's effective resource caps."""

import functools
import os
import shutil
import typing as typ
from unittest import mock

import managed_podman_limits as limits
import managed_podman_worker as worker
import pytest
from managed_capability_budget import GIB
from test_managed_capability_budget import hierarchy as hierarchy

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket
    from pathlib import Path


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
