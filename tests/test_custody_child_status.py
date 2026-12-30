"""A forked custodian reports setup and arm failures to its owner.

The parent reaps its own child and reads its bounded diagnostic, so a
failure in the child cannot be mistaken for successful preparation.
"""

import contextlib
import dataclasses as dc
import os
import typing as typ

import pytest
from custody_support import track_custody_process
from fault_support import fail_with_os_error
from lease_support import held_shared_lease

from rust_cleanup import lease_custody
from rust_cleanup.custody_policy import OfferKind
from rust_cleanup.custody_process import PROCESS

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("failure", ["setup", "arm"])
def test_child_failure_status_is_nonzero_and_owned(
    tmp_path: Path, failure: str
) -> None:
    """The caller reaps only its custodian and observes its failure status."""
    registry, _, lease = held_shared_lease(tmp_path)
    report_path = tmp_path / "custody.log"

    def record_category(category: str) -> None:
        """Append one bounded category after unrelated descriptors close."""
        with report_path.open("a", encoding="utf-8") as report:
            report.write(category + "\n")

    process = dc.replace(
        PROCESS,
        setsid=fail_with_os_error("session setup failed")
        if failure == "setup"
        else PROCESS.setsid,
        report=record_category,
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
