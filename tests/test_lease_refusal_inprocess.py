"""In-process contracts for the refusal marker's validation and reporting.

The subprocess suites prove what a caller observes; these cases run the same
production code in the test process so its branches are measured, and pin the
delivery-failure paths that a real child cannot reach deterministically.
"""

import argparse
import os
import sys
import typing as typ

import pytest
from fault_support import refuse_set_inheritable
from refusal_support import Bench, state_registry
from report_pipe_support import ReportPipe, report_pipe

from rust_cleanup.lease_launcher import (
    EXIT_REFUSED,
    EXIT_REPORT_FAILED,
    main,
)
from rust_cleanup.lease_refusal import (
    RefusalChannel,
    RefusalClass,
    refusal_descriptor,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def in_process(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> Bench:
    """Make the bench workspace and environment the test process's own.

    Returns
    -------
    Bench
        The bench whose workspace is now the working directory.
    """
    monkeypatch.chdir(bench.workspace)
    for name in tuple(os.environ):
        if name not in bench.environment:
            monkeypatch.delenv(name)
    for name, value in bench.environment.items():
        monkeypatch.setenv(name, value)
    return bench


def _launch(pipe: ReportPipe, *arguments: str) -> int:
    """Run the production ``main`` with ``pipe`` as the refusal descriptor.

    Returns
    -------
    int
        The launcher's status.
    """
    return main(["--refusal-fd", str(pipe.writer), *arguments])


def _assert_refusal(bench: Bench, line: bytes, *arguments: str) -> None:
    """Assert the launcher refuses with status 2, reports ``line``, and stops."""
    with report_pipe() as pipe:
        status = _launch(pipe, *arguments)

        assert status == EXIT_REFUSED, "the refusal status changed"
        assert pipe.lines() == line, "the refusal class was not reported"
    assert not bench.workload_started, "the workload started"


def test_a_write_end_is_accepted() -> None:
    """The write end of a fresh pipe validates as itself."""
    with report_pipe() as pipe:
        assert refusal_descriptor(str(pipe.writer)) == pipe.writer, (
            "a valid write end was not accepted"
        )


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        pytest.param("x1", "not a descriptor number", id="not-a-number"),
        pytest.param("-4", "not a descriptor number", id="negative"),
        pytest.param("\u0664", "not a descriptor number", id="non-ascii-digit"),
        pytest.param("2", "3 or higher", id="standard-stream"),
        pytest.param("99999999999999999999", "not open", id="out-of-range"),
        pytest.param("987", "not open", id="closed"),
    ],
)
def test_an_unusable_number_is_rejected(value: str, reason: str) -> None:
    """Malformed, reserved, and closed descriptors are refused with a reason."""
    with pytest.raises(argparse.ArgumentTypeError, match=reason):
        refusal_descriptor(value)


def test_the_read_end_and_a_file_are_rejected(tmp_path: Path) -> None:
    """Only the write end of a pipe can carry the marker."""
    with (
        report_pipe() as pipe,
        pytest.raises(argparse.ArgumentTypeError, match="write end"),
    ):
        refusal_descriptor(str(pipe.reader))
    descriptor = os.open(tmp_path / "plain", os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        with pytest.raises(argparse.ArgumentTypeError, match="not a pipe"):
            refusal_descriptor(str(descriptor))
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("refusal", list(RefusalClass))
def test_a_report_is_one_line_with_the_class_token(refusal: RefusalClass) -> None:
    """Each class is delivered as its token and a newline, nothing else."""
    with report_pipe() as pipe:
        assert RefusalChannel(pipe.writer).report(refusal), "delivery was refused"

        assert pipe.lines() == f"{refusal.value}\n".encode("ascii"), (
            "the wire format drifted from the documented line"
        )


def test_a_failed_write_is_reported_not_raised(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A vanished reader makes delivery fail with a stderr explanation."""
    with report_pipe() as pipe:
        pipe.close_reader()

        delivered = RefusalChannel(pipe.writer).report(RefusalClass.BUSY)

    assert not delivered, "a broken pipe was reported as delivered"
    assert f"descriptor {pipe.writer}" in capsys.readouterr().err, (
        "the channel failure did not name the descriptor"
    )


def test_a_short_write_is_not_delivery(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A partly written line cannot be trusted, so it is not retried."""
    monkeypatch.setattr(os, "write", lambda _descriptor, _data: 2)

    delivered = RefusalChannel(7).report(RefusalClass.UNRESOLVED)

    assert not delivered, "a short write was reported as delivered"
    assert "partly written" in capsys.readouterr().err, (
        "the short write was not explained"
    )


def test_an_unresolved_invocation_is_marked_and_refused(in_process: Bench) -> None:
    """Resolution refusal maps to ``unresolved`` with status 2."""
    _assert_refusal(
        in_process, b"unresolved\n", "--", "cargo", "build", "--config", "a=b"
    )


def test_print_units_marks_only_a_resolution_refusal(
    in_process: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    """The pre-check lists units quietly and marks an unresolved invocation."""
    with report_pipe() as pipe:
        assert _launch(pipe, "--print-units", "--", "cargo", "build") == 0, (
            "the pre-check refused a resolvable invocation"
        )
        assert str(in_process.workspace / "target") in capsys.readouterr().out, (
            "the pre-check printed no target unit"
        )
        assert _launch(pipe, "--print-units", "--", "cargo", "--config", "a=b") == (
            EXIT_REFUSED
        ), "the pre-check accepted a config override"
        assert pipe.lines() == b"unresolved\n", "the pre-check marked the wrong thing"


@pytest.mark.parametrize(
    ("status", "line"),
    [
        pytest.param(LeaseStatus.BUSY, b"busy\n", id="busy"),
        pytest.param(LeaseStatus.UNKNOWN, b"registry-unavailable\n", id="unknown"),
    ],
)
def test_an_acquisition_refusal_names_its_class(
    in_process: Bench,
    monkeypatch: pytest.MonkeyPatch,
    status: LeaseStatus,
    line: bytes,
) -> None:
    """A live holder is busy; every other refusal is an unavailable registry."""
    monkeypatch.setattr(
        LeaseRegistry, "acquire_shared", lambda *_a, **_k: (status, None)
    )
    _assert_refusal(in_process, line, "--", "cargo", "build")


def test_a_changed_output_set_is_marked(
    in_process: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Configuration rewritten after the first acquisition is a changed set."""
    monkeypatch.delenv("CARGO_TARGET_DIR")
    real = LeaseRegistry.acquire_shared
    config = in_process.workspace / ".cargo"

    def acquire_then_reconfigure(
        self: LeaseRegistry, unit: Path, *, wait: bool = True
    ) -> tuple[LeaseStatus, object]:
        """Acquire for real, then redirect Cargo's target.

        Returns
        -------
        tuple[LeaseStatus, object]
            The real acquisition outcome.
        """
        result = real(self, unit, wait=wait)
        config.mkdir(exist_ok=True)
        (config / "config.toml").write_text(
            '[build]\ntarget-dir = "changed"\n', encoding="utf-8"
        )
        return result

    monkeypatch.setattr(LeaseRegistry, "acquire_shared", acquire_then_reconfigure)
    _assert_refusal(in_process, b"environment-changed\n", "--", "cargo", "build")


def test_a_lease_that_cannot_be_inherited_is_marked(
    in_process: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A newly acquired lease that cannot be handed over is refused."""
    monkeypatch.setattr(os, "set_inheritable", refuse_set_inheritable)
    _assert_refusal(in_process, b"descriptor-handoff\n", "--", "cargo", "build")


def test_an_inherited_lease_that_cannot_be_inherited_is_marked(
    in_process: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A valid outer lease that cannot be handed over is refused."""
    real = os.set_inheritable
    status, outer = LeaseRegistry(state_registry(in_process.root)).acquire_shared(
        in_process.root / "outer"
    )
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the unit"
    assert outer is not None, "an acquired lease returned no holder"
    monkeypatch.setenv("RUST_CLEANUP_LEASE_FDS", str(outer.descriptor))

    def refuse_outer(descriptor: int, *rest: bool) -> None:
        """Fail only for the outer lease's descriptor."""
        if descriptor == outer.descriptor:
            refuse_set_inheritable()
        real(descriptor, *rest)

    monkeypatch.setattr(os, "set_inheritable", refuse_outer)
    try:
        _assert_refusal(in_process, b"descriptor-handoff\n", "--", "cargo", "build")
    finally:
        outer.release()


def test_an_undeliverable_refusal_exits_one(
    in_process: Bench, capsys: pytest.CaptureFixture[str]
) -> None:
    """A refusal the caller cannot hear is a failure, not a quiet status 2."""
    with report_pipe() as pipe:
        pipe.close_reader()

        status = _launch(pipe, "--", "cargo", "build", "--config", "a=b")

    assert (status, in_process.workload_started) == (EXIT_REPORT_FAILED, False), (
        "a lost refusal kept the refusal status or started the workload"
    )
    assert "cannot report the refusal" in capsys.readouterr().err, (
        "the delivery failure was not explained"
    )


def test_a_workload_exit_writes_nothing(in_process: Bench) -> None:
    """A workload's own status 2 is not a refusal and leaves the pipe empty."""
    with report_pipe() as pipe:
        status = _launch(pipe, "--", sys.executable, "-c", "raise SystemExit(2)")

        assert status == EXIT_REFUSED, "the workload's status was not propagated"
        assert pipe.lines() == b"", "a workload exit was reported as a refusal"
