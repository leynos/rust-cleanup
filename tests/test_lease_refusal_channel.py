"""Contracts for the refusal channel's own edges.

The marker line is the only thing a wrapper trusts, so its shape is pinned
here: bounded, single-line, and named by class. The descriptor argument is the
other half: a value that cannot carry the marker is a usage error at parse
time, not a silent no-op reported later as a workload status.
"""

import argparse
import io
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


def test_a_marker_duplicating_stdout_is_a_usage_error(
    workspace: Path, tmp_path: Path
) -> None:
    """A marker that shares stdout would let the workload forge a refusal.

    ``9>&1`` passes the number check, but the workload still has stdout open,
    so a program printing ``refusal=busy`` would look like a launcher refusal.
    """
    duplicated = os.dup(1)
    script = tmp_path / "launcher"
    script.write_text(
        "import os, sys\n"
        "from rust_cleanup.lease_launcher import main\n"
        f"os.dup2(1, {duplicated})\n"
        f"raise SystemExit(main(['--refusal-fd', '{duplicated}']))\n",
        encoding="utf-8",
    )

    completed = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
        [sys.executable, str(script)],
        cwd=workspace,
        timeout=LAUNCHER_TIMEOUT,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == EXIT_REFUSED, (
        "a marker duplicating stdout was accepted"
    )
    assert b"shares a standard stream" in completed.stderr, (
        "the parser did not name the shared standard stream"
    )


def test_a_refusal_survives_a_closed_standard_error(
    workspace: Path, marker_pipe: MarkerPipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An embedding caller may close standard error; the status still returns."""
    closed = io.StringIO()
    closed.close()
    monkeypatch.setattr("sys.stderr", closed)

    status = main([
        "--refusal-fd",
        str(marker_pipe.write_end),
        "--",
        "cargo",
        "build",
        "--config",
        "build.target-dir=elsewhere",
    ])

    assert status == EXIT_REFUSED, "a closed standard error swallowed the refusal"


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
