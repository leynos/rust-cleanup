"""Compatibility and channel contracts for the launcher's refusal marker.

The marker is opt-in. These cases pin what must not change - the workload's
own statuses, ``--print-units``, default waiting, and usage errors - and what
happens when the reporting pipe itself is unusable.
"""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - it starts the launcher under test.
import sys
import time
import typing as typ

import pytest
from refusal_support import (
    FD_PLACEHOLDER,
    LAUNCH_TIMEOUT,
    Bench,
    console_script,
    exclusive_holder,
    state_registry,
)

if typ.TYPE_CHECKING:
    from pathlib import Path

REFUSED = 2
CHANNEL_FAILED = 1
WAIT_GRACE_SECONDS = 1.0

# Records what the workload inherited: the lease descriptors it was told about
# must be open, and the caller's reporting descriptor must not be.
WORKLOAD = """
import json, os, sys
from pathlib import Path
sentinel, refusal_fd, status = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
leased = os.environ["RUST_CLEANUP_LEASE_FDS"].split(",")
for descriptor in leased:
    os.fstat(int(descriptor))
try:
    os.fstat(refusal_fd)
    refusal_open = True
except OSError:
    refusal_open = False
Path(sentinel).write_text(json.dumps({
    "leased": leased,
    "refusal_open": refusal_open,
    "refusal_listed": str(refusal_fd) in leased,
}))
raise SystemExit(status)
"""


@pytest.mark.parametrize("workload_status", [0, 1, 2, 126, 127, 255])
def test_a_workload_exit_leaves_the_pipe_empty(
    bench: Bench, workload_status: int
) -> None:
    """A workload that ran is never mistaken for a refusal, whatever it returns."""
    # The workload is told the reporting descriptor's number so it can prove
    # that the launcher did not pass it on.
    run = bench.run((
        "--",
        sys.executable,
        "-c",
        WORKLOAD,
        str(bench.sentinel),
        FD_PLACEHOLDER,
        str(workload_status),
    ))

    assert run.status == workload_status, run.stderr
    assert run.pipe == b"", "a workload exit was reported as a refusal"
    seen = json.loads(bench.sentinel.read_text(encoding="utf-8"))
    assert seen["leased"], "the workload received no lease descriptors"
    assert not seen["refusal_open"], "the workload inherited the reporting pipe"
    assert not seen["refusal_listed"], "the reporting pipe was published as a lease"


def test_print_units_succeeds_without_touching_the_registry(bench: Bench) -> None:
    """The pre-check prints its units, writes no marker, and takes no lease."""
    run = bench.run(("--print-units", "--", "cargo", "build"))

    assert run.status == 0, run.stderr
    assert run.pipe == b"", "a successful pre-check wrote a refusal"
    assert not state_registry(bench.root).exists(), "the pre-check touched the registry"


def test_print_units_reports_an_unresolved_invocation(bench: Bench) -> None:
    """The pre-check marks only its resolution refusal."""
    run = bench.run((
        "--print-units",
        "--",
        "cargo",
        "build",
        "--config",
        "build.target-dir=elsewhere",
    ))

    assert (run.status, run.pipe) == (REFUSED, b"unresolved\n"), run.stderr
    assert not state_registry(bench.root).exists(), "the pre-check touched the registry"


def test_a_refusal_without_the_option_is_unchanged(bench: Bench) -> None:
    """Callers that never opt in see the old status and diagnostic only."""
    run = bench.run(
        ("--", "cargo", "build", "--config", "build.target-dir=elsewhere"),
        option=False,
    )

    assert run.status == REFUSED, "the refusal status changed"
    assert "--config" in run.stderr, "the refusal diagnostic changed"
    assert run.pipe == b"", "an unrequested marker was written"


def test_a_missing_workload_is_a_usage_error_without_a_marker(bench: Bench) -> None:
    """No workload is the caller's mistake, not a launcher refusal."""
    run = bench.run(())

    assert (run.status, run.pipe) == (REFUSED, b""), run.stderr
    assert "no workload" in run.stderr, "the usage error lost its diagnostic"


@pytest.mark.parametrize(
    "command", [("--", "rust-cleanup-no-such-command"), ("--", "/")]
)
def test_executable_errors_keep_their_statuses_without_a_marker(
    bench: Bench, command: tuple[str, ...]
) -> None:
    """A missing or unrunnable executable is the workload's failure."""
    run = bench.run(command)

    assert run.status in {126, 127}, run.stderr
    assert run.pipe == b"", "an executable error was reported as a refusal"


def _usage_error(bench: Bench, value: str, extra_fds: tuple[int, ...] = ()) -> None:
    """Assert ``value`` is rejected up front, before anything resolves or runs."""
    run = bench.run(
        ("--refusal-fd", value, "--", "cargo", "build"),
        option=False,
        extra_fds=extra_fds,
    )

    assert run.status == REFUSED, run.stderr
    assert "--refusal-fd" in run.stderr, "the usage error did not name the option"
    assert run.pipe == b"", "a usage error wrote a marker"
    assert not bench.sentinel.exists(), "the workload started despite the usage error"
    assert not state_registry(bench.root).exists(), "a lease was taken before the check"


@pytest.mark.parametrize("value", ["abc", "-1", "+4", "", "2", "1", "0", "999"])
def test_a_malformed_or_unopened_descriptor_is_a_usage_error(
    bench: Bench, value: str
) -> None:
    """Non-numbers, standard streams, and closed descriptors are rejected."""
    _usage_error(bench, value)


def test_a_read_only_pipe_is_a_usage_error(bench: Bench) -> None:
    """The caller must hand over the write end, not the read end."""
    reader, writer = os.pipe()
    try:
        _usage_error(bench, str(reader), extra_fds=(reader,))
    finally:
        os.close(reader)
        os.close(writer)


def test_a_regular_file_is_a_usage_error(bench: Bench, tmp_path: Path) -> None:
    """Only a pipe can carry the marker; a file would go stale."""
    descriptor = os.open(tmp_path / "marker", os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        _usage_error(bench, str(descriptor), extra_fds=(descriptor,))
    finally:
        os.close(descriptor)


def test_a_vanished_reader_fails_the_launch_without_running_the_workload(
    bench: Bench,
) -> None:
    """A refusal that cannot be delivered is an error, not a silent status 2."""
    run = bench.run(
        ("--", "cargo", "build", "--config", "build.target-dir=elsewhere"),
        reader_open=False,
    )

    started = bench.sentinel.exists()
    assert (run.status, started) == (CHANNEL_FAILED, False), run.stderr
    assert "refusal" in run.stderr, "the channel failure was not reported"


def test_a_vanished_reader_does_not_affect_a_workload_that_runs(bench: Bench) -> None:
    """The channel is written only on refusal, so a dead reader is harmless."""
    run = bench.run(("--", "cargo", "build"), reader_open=False)

    assert (run.status, bench.sentinel.exists()) == (0, True), run.stderr


def test_the_option_does_not_change_default_waiting(bench: Bench) -> None:
    """A busy tree is waited for, then the workload runs with an empty pipe."""
    reader, writer = os.pipe()
    try:
        with subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed argv under test.
            [*console_script(), "--refusal-fd", str(writer), "--", "cargo", "build"],
            cwd=bench.workspace,
            env=bench.environment,
            pass_fds=(writer,),
            stderr=subprocess.PIPE,
        ) as launcher:
            os.close(writer)
            with exclusive_holder(bench):
                time.sleep(WAIT_GRACE_SECONDS)
                assert launcher.poll() is None, "the launcher did not wait"
                assert not bench.sentinel.exists(), "the workload ran while leased"
            launcher.wait(timeout=LAUNCH_TIMEOUT)
        pipe = os.read(reader, 64)
    finally:
        os.close(reader)

    assert launcher.returncode == 0, "the waiting launcher did not finish"
    assert pipe == b"", "waiting wrote a marker"
    assert bench.sentinel.exists(), "the workload did not run after the wait"
