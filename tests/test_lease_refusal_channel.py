"""Contracts for the refusal channel's own edges.

The marker line is the only thing a wrapper trusts, so its shape is pinned
here: bounded, single-line, and named by class. The descriptor argument is the
other half: a value that cannot carry the marker is a usage error at parse
time, not a silent no-op reported later as a workload status.
"""

import argparse
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it runs the launcher under test.
import sys
import time
import typing as typ

import pytest
from refusal_support import (
    LAUNCHER_TIMEOUT,
    MARKER_LIMIT,
    MarkerPipe,
    close_quietly,
    workspace,
)
from test_lease_workflow_support import LAUNCHER

from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
    descriptor_argument,
    marker_line,
)
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

__all__ = ["workspace"]


# The documented protocol, written out rather than derived from the enum, so a
# renamed class fails here instead of silently changing what wrappers parse.
_DOCUMENTED_MARKERS = {
    RefusalClass.UNRESOLVED: b"refusal=unresolved\n",
    RefusalClass.REGISTRY_UNAVAILABLE: b"refusal=registry-unavailable\n",
    RefusalClass.BUSY: b"refusal=busy\n",
    RefusalClass.ENVIRONMENT_CHANGED: b"refusal=environment-changed\n",
    RefusalClass.DESCRIPTOR_HANDOFF: b"refusal=descriptor-handoff\n",
}


def test_every_marker_line_is_bounded() -> None:
    """Each class names itself in one short line."""
    for refusal_class in RefusalClass:
        line = marker_line(refusal_class)
        assert line.endswith(b"\n"), f"{refusal_class} wrote no terminator"
        assert line.count(b"\n") == 1, f"{refusal_class} wrote more than one line"
        assert len(line) <= MARKER_LIMIT, f"{refusal_class} wrote an unbounded marker"


def test_every_marker_line_matches_the_documented_protocol() -> None:
    """The marker vocabulary is pinned to what the users' guide promises."""
    assert set(_DOCUMENTED_MARKERS) == set(RefusalClass), (
        "the enum and the documented classes disagree"
    )
    for refusal_class, expected in _DOCUMENTED_MARKERS.items():
        assert marker_line(refusal_class) == expected, (
            f"{refusal_class} no longer matches the documented marker"
        )


def test_a_caller_that_did_not_opt_in_is_not_a_failure() -> None:
    """The channel reports success when no descriptor was supplied."""
    assert RefusalChannel().announce(RefusalClass.UNRESOLVED), (
        "an opt-out channel reported a failed marker"
    )


def test_an_unwritable_descriptor_reports_a_failed_marker(
    marker_pipe: MarkerPipe,
) -> None:
    """A closed write end is reported rather than silently accepted."""
    channel = RefusalChannel(marker_pipe.write_end)
    os.close(marker_pipe.write_end)

    assert not channel.announce(RefusalClass.UNRESOLVED), (
        "an unwritable marker descriptor was accepted"
    )


def test_a_full_unread_pipe_does_not_block_the_marker() -> None:
    """A caller that never reads its pipe does not stall the refusal.

    A blocking write into a full pipe would hold the launcher, and its leases,
    until the caller read. The bounded readiness check makes that write fail
    like any other unwritable descriptor instead.
    """
    read_end, write_end = os.pipe()
    os.set_blocking(write_end, False)
    try:
        while True:
            try:
                os.write(write_end, b"x" * 4096)
            except BlockingIOError:
                break
        # The launcher receives a blocking descriptor, as a shell would give
        # it, so only the bound can keep the write from hanging.
        os.set_blocking(write_end, True)
        channel = RefusalChannel(write_end)

        started = time.monotonic()
        announced = channel.announce(RefusalClass.UNRESOLVED)

        assert not announced, "a full unread pipe accepted the marker"
        assert time.monotonic() - started < 5.0, (
            "the marker write outlived its deadline"
        )
    finally:
        close_quietly(read_end)
        close_quietly(write_end)


def test_an_oversized_listed_lease_does_not_crash_the_marker(
    workspace: Path, marker_pipe: MarkerPipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lease number too large for a C int cannot name an open lease.

    ``RUST_CLEANUP_LEASE_FDS`` is caller input; an oversized entry must be
    treated as unreadable rather than escaping as ``OverflowError``.
    """
    monkeypatch.setenv("RUST_CLEANUP_LEASE_FDS", str(2**200))

    status = main([
        "--refusal-fd",
        str(marker_pipe.write_end),
        "--",
        "cargo",
        "build",
        "--config",
        "build.target-dir=elsewhere",
    ])

    assert status == EXIT_REFUSED, "an oversized lease descriptor crashed the check"


def test_a_marker_whose_reader_is_gone_is_reported(
    workspace: Path, marker_pipe: MarkerPipe, capsys: pytest.CaptureFixture[str]
) -> None:
    """A lost marker is reported on standard error while the refusal still stops."""
    os.close(marker_pipe.read_end)

    status = main([
        "--refusal-fd",
        str(marker_pipe.write_end),
        "--",
        "cargo",
        "build",
        "--config",
        "build.target-dir=elsewhere",
    ])

    assert status == EXIT_REFUSED, "the launcher did not refuse"
    assert "cannot write the refusal marker" in capsys.readouterr().err, (
        "the failed marker was not reported"
    )


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        pytest.param("not-a-number", "not a descriptor", id="not-a-number"),
        pytest.param("1", "standard stream", id="standard-stream"),
        pytest.param("0", "standard stream", id="standard-input"),
        pytest.param(str(2**64 + 1), "out of range", id="beyond-the-c-int-range"),
    ],
)
def test_an_unsuitable_descriptor_argument_is_a_usage_error(
    value: str, reason: str
) -> None:
    """A descriptor that cannot carry a marker is rejected by the parser."""
    with pytest.raises(argparse.ArgumentTypeError, match=reason):
        descriptor_argument(value)


def test_a_read_only_descriptor_is_rejected(marker_pipe: MarkerPipe) -> None:
    """A pipe's read end cannot carry the marker."""
    with pytest.raises(argparse.ArgumentTypeError, match="not open for writing"):
        descriptor_argument(str(marker_pipe.read_end))


def test_a_closed_descriptor_is_rejected(marker_pipe: MarkerPipe) -> None:
    """A descriptor number that is not open cannot carry the marker."""
    close_quietly(marker_pipe.write_end)

    with pytest.raises(argparse.ArgumentTypeError, match="not open"):
        descriptor_argument(str(marker_pipe.write_end))


def test_a_rejected_descriptor_argument_stops_the_launcher() -> None:
    """The installed command exits 2 for an unusable ``--refusal-fd`` value."""
    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [sys.executable, "-c", LAUNCHER, "--refusal-fd", "1", "--", "true"],
        timeout=LAUNCHER_TIMEOUT,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 2, "an unusable descriptor was not a usage error"
    assert b"standard stream" in completed.stderr, (
        "the parser did not explain the rejected descriptor"
    )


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
        "rust_cleanup.lease_launcher.environment_changed",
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
