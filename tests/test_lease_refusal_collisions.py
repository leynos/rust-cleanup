"""Contracts for refusing a marker that names a lease file.

A caller can point ``--refusal-fd`` at a lease it inherited, acquired, or
duplicated. Writing the marker there would corrupt a registry lock file, and
the workload would inherit the same descriptor, so every such case is refused
before the marker is written.
"""

import os
import sys
import typing as typ

import pytest
from refusal_support import close_quietly, workspace

from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

__all__ = ["workspace"]


@pytest.mark.parametrize("duplicate", [False, True], ids=["same-number", "duplicated"])
def test_a_marker_that_names_a_lease_file_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    duplicate: bool,
) -> None:
    """A marker naming a lease file is refused, by number or by identity.

    ``os.dup`` returns a new number for the same open lock file, so the
    collision is detected by file identity rather than by number alone. The
    refusal happens before a resolution refusal could write the marker there.
    """
    registry = LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")
    status, lease = registry.acquire_shared(tmp_path / "outer-unit")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the unit"
    assert lease is not None, "an acquired lease returned no holder"
    marker = os.dup(lease.descriptor) if duplicate else lease.descriptor
    monkeypatch.setenv("RUST_CLEANUP_LEASE_FDS", str(lease.descriptor))
    try:
        status = main([
            "--refusal-fd",
            str(marker),
            "--",
            "cargo",
            "build",
            "--config",
            "build.target-dir=elsewhere",
        ])
        sizes = {
            lock.name: lock.stat().st_size for lock in registry.directory.glob("*.lock")
        }
    finally:
        if duplicate:
            os.close(marker)
        lease.release()

    assert status == EXIT_REFUSED, "a lease-named marker descriptor was accepted"
    assert all(size == 0 for size in sizes.values()), (
        "the refusal marker was written into a registry lock file"
    )
    assert "names a build-tree lease" in capsys.readouterr().err, (
        "the refusal did not explain the lease-named descriptor"
    )


def test_an_owned_lease_collision_is_refused_before_a_refusal_is_reported(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Acquisition may open the marker's file as an owned lease.

    The caller opens an existing registry lock file as the marker but does not
    list it in ``RUST_CLEANUP_LEASE_FDS``, so the early check passes. The
    launcher then acquires that same file as an owned lease, and a changed
    output set would report the refusal before the collision is noticed.
    """
    registry = LeaseRegistry(workspace.parent / "state" / "rust-cleanup" / "leases")
    registry.directory.mkdir(parents=True)
    lock = registry.directory / "existing.lock"
    lock.write_bytes(b"")
    marker = os.open(lock, os.O_WRONLY)
    # The lease gets its own descriptor for the same file, so releasing it
    # closes only that duplicate and not the caller's marker.
    monkeypatch.setattr(
        LeaseRegistry,
        "acquire_shared",
        lambda self, unit, *, wait=True: (
            LeaseStatus.ACQUIRED,
            Lease(os.dup(marker), unit, None),
        ),
    )
    monkeypatch.setattr(
        "rust_cleanup.lease_launch_execution.environment_changed",
        lambda *_arguments, **_keywords: _ChangedOutput(),
    )
    try:
        status = main([
            "--refusal-fd",
            str(marker),
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(0)",
        ])
        size = lock.stat().st_size
    finally:
        os.close(marker)

    assert status == EXIT_REFUSED, "an owned-lease collision was accepted"
    assert size == 0, "the refusal marker was written into the acquired lock file"
    assert "names a build-tree lease" in capsys.readouterr().err, (
        "the collision was not reported before the environment refusal"
    )


class _ChangedOutput:
    """A re-check refusal with a fixed message."""

    message = "refusing to start: Cargo's output directories changed"


def test_the_marker_descriptor_is_inheritable_before_launch(
    workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caller's own inheritable pipe still does not reach the workload.

    ``os.pipe`` descriptors start non-inheritable, which would let a launcher
    that leaks the marker still pass a naive test. Making the descriptor
    inheritable models a shell redirection and proves the launcher closes it.
    """
    read_end, write_end = os.pipe()
    # The CPython call is positional-only, so the boolean cannot be named.
    os.set_inheritable(write_end, True)  # ruff: ignore[boolean-positional-value-in-call]
    output = tmp_path / "child-descriptor"
    script = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "try:\n"
        "    os.fstat(int(sys.argv[1]))\n"
        "except OSError:\n"
        "    Path(sys.argv[2]).write_text('closed')\n"
    )
    try:
        status = main([
            "--refusal-fd",
            str(write_end),
            "--",
            sys.executable,
            "-c",
            script,
            str(write_end),
            str(output),
        ])
    finally:
        close_quietly(read_end)
        close_quietly(write_end)

    assert status == 0, "the workload did not run"
    assert output.read_text(encoding="utf-8") == "closed", (
        "the marker descriptor leaked into the workload"
    )
