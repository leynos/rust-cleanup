"""A forked custodian reports setup and arm failures to its owner.

The parent reaps its own child and reads its bounded diagnostic, so a
failure in the child cannot be mistaken for successful preparation.
"""

import contextlib
import dataclasses as dc
import os
import select
import signal
import time
import typing as typ

import pytest
from custody_support import track_custody_process
from fault_support import fail_with_os_error
from lease_support import held_shared_lease
from test_lease_workflow_support import BARRIER_TIMEOUT

from rust_cleanup import lease_custody
from rust_cleanup.custody_policy import OfferKind
from rust_cleanup.custody_process import PROCESS
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _recording_to(report_path: Path) -> cabc.Callable[[str], None]:
    """Record each category in a file that survives the close loop.

    Returns
    -------
    collections.abc.Callable[[str], None]
        A reporter that opens the file afresh for every category.
    """

    def record_category(category: str) -> None:
        """Append one bounded category."""
        with report_path.open("a", encoding="utf-8") as report:
            report.write(category + "\n")

    return record_category


@pytest.mark.parametrize("failure", ["setup", "arm"])
def test_child_failure_status_is_nonzero_and_owned(
    tmp_path: Path, failure: str
) -> None:
    """The caller reaps only its custodian and observes its failure status."""
    registry, _, lease = held_shared_lease(tmp_path)
    report_path = tmp_path / "custody.log"

    process = dc.replace(
        PROCESS,
        setsid=fail_with_os_error("session setup failed")
        if failure == "setup"
        else PROCESS.setsid,
        report=_recording_to(report_path),
    )

    process, children = track_custody_process(process)
    try:
        peer = lease_custody.start_custodian(
            OfferKind.ABSENT, registry.directory, lease.descriptors, process=process
        ).channel
        assert peer is not None, "valid held lease starts the custodian"
        with peer:
            if failure == "arm":
                peer.sendall(b"rejected")
        assert len(children) == 1, "only the child from this offer is waited for"
        waited_pid, wait_status = os.waitpid(children[0], 0)
        assert waited_pid == children[0], "the test reaped its own custodian"
        assert os.WIFEXITED(wait_status), "the custodian exits through its status path"
        assert os.WEXITSTATUS(wait_status) != 0, "failure status must reach the parent"
        categories = report_path.read_text(encoding="utf-8").splitlines()
        assert categories == (
            ["offer-accepted", "arm-rejected"]
            if failure == "arm"
            else ["custody-failed"]
        ), "the child must record only its bounded lifecycle failure categories"
    finally:
        lease.release()
        for child in children:
            with contextlib.suppress(ChildProcessError):
                os.waitpid(child, os.WNOHANG)


def _await_report(report_path: Path, category: str) -> None:
    """Wait, within a bound, for the custodian to record one category."""
    deadline = time.monotonic() + BARRIER_TIMEOUT
    while not (report_path.exists() and category in report_path.read_text("utf-8")):
        assert time.monotonic() < deadline, f"custodian never reported {category}"
        time.sleep(0.01)


def _is_at_end_of_file(descriptor: int) -> bool:
    """Report, without blocking, whether no process still holds the write end.

    Returns
    -------
    bool
        Whether a read would report end-of-file now.
    """
    readable, _, _ = select.select([descriptor], [], [], 0)
    return bool(readable) and os.read(descriptor, 1) == b""


def test_the_custodian_keeps_only_its_control_endpoint_and_locks(
    tmp_path: Path,
) -> None:
    """Inherited pipes, a refusal marker included, are closed before custody."""
    registry, unit, lease = held_shared_lease(tmp_path)
    report_path = tmp_path / "custody.log"

    process, children = track_custody_process(
        dc.replace(PROCESS, report=_recording_to(report_path))
    )
    pipes = {name: os.pipe() for name in ("unrelated pipe", "refusal marker")}
    try:
        peer = lease_custody.start_custodian(
            OfferKind.ABSENT, registry.directory, lease.descriptors, process=process
        ).channel
        assert peer is not None, "valid held lease starts the custodian"
        with peer:
            for _, write_end in pipes.values():
                os.close(write_end)
            lease.release()
            # Reported after the close loop, so the checks below cannot race it.
            _await_report(report_path, "offer-accepted")
            for name, (read_end, _) in pipes.items():
                assert _is_at_end_of_file(read_end), f"the custodian kept the {name}"
            assert registry.try_exclusive(unit)[0] is LeaseStatus.BUSY, (
                "the custodian must keep the lock descriptors"
            )
            peer.sendall(b"rejected")
            assert os.waitpid(children[0], 0)[0] == children[0], "reaped its own"
        categories = report_path.read_text(encoding="utf-8").splitlines()
        assert categories == ["offer-accepted", "arm-rejected"], (
            "the custodian must still read its control endpoint"
        )
    finally:
        lease.release()
        for read_end, _ in pipes.values():
            os.close(read_end)
        for child in children:
            with contextlib.suppress(ChildProcessError):
                if os.waitpid(child, os.WNOHANG) == (0, 0):
                    # One that kept the peer's endpoint would never exit.
                    os.kill(child, signal.SIGKILL)
                    os.waitpid(child, 0)
