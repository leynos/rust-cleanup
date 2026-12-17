"""Contracts naming each launcher refusal class on a caller's descriptor.

The launcher exits 2 for every refusal, and a workload can exit 2 as well, so
a status alone cannot say whether the workload ever started. Each case here
drives the launcher in-process through one refusal class and asserts exactly
that class appears on the caller's pipe, with nothing else written.
"""

import os
import sys
import typing as typ
from unittest import mock

from lease_arrangement import (
    exclusive_tree,
    incompatible_registry,
    redirect_output_on_acquisition,
)
from refusal_support import WORKLOAD_EXIT_2, MarkerPipe, marker_text, observed

from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_refusal import RefusalClass
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest

_WORKLOAD = ("-c", WORKLOAD_EXIT_2)


def _refused(marker_pipe: MarkerPipe, refusal: RefusalClass, *arguments: str) -> None:
    """Run the launcher with ``arguments`` and assert it named ``refusal``."""
    status = main(["--refusal-fd", str(marker_pipe.write_end), *arguments])

    assert status == EXIT_REFUSED, "the launcher did not refuse"
    assert observed(marker_pipe) == marker_text(refusal), (
        f"the {refusal.value} refusal was not named on the caller's descriptor"
    )


def test_an_unresolved_invocation_names_its_refusal(
    workspace: Path, marker_pipe: MarkerPipe, capsys: pytest.CaptureFixture[str]
) -> None:
    """A config override is refused as ``unresolved`` on the caller's pipe."""
    _refused(
        marker_pipe,
        RefusalClass.UNRESOLVED,
        "--",
        "cargo",
        "build",
        "--config",
        "build.target-dir=elsewhere",
    )

    assert "--config" in capsys.readouterr().err, (
        "the refusal stopped explaining itself on standard error"
    )


def test_an_empty_workload_names_its_refusal(
    workspace: Path, marker_pipe: MarkerPipe
) -> None:
    """A missing workload command is refused as ``unresolved`` before leasing."""
    _refused(marker_pipe, RefusalClass.UNRESOLVED)


def test_an_unusable_registry_names_its_refusal(
    workspace: Path, tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """An incompatible registry is refused as ``registry-unavailable``."""
    incompatible_registry(tmp_path)

    _refused(
        marker_pipe,
        RefusalClass.REGISTRY_UNAVAILABLE,
        "--",
        sys.executable,
        *_WORKLOAD,
    )


def test_a_busy_tree_names_its_refusal(
    workspace: Path, tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """A non-waiting refusal reports ``busy`` rather than a registry fault."""
    registry = LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")
    with exclusive_tree(registry, workspace / "target"):
        _refused(
            marker_pipe,
            RefusalClass.BUSY,
            "--no-wait",
            "--",
            sys.executable,
            *_WORKLOAD,
        )


def test_changed_output_settings_name_their_refusal(
    workspace: Path, marker_pipe: MarkerPipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A re-check failure after acquisition reports ``environment-changed``."""
    redirect_output_on_acquisition(monkeypatch, workspace / ".cargo")

    _refused(
        marker_pipe,
        RefusalClass.ENVIRONMENT_CHANGED,
        "--",
        sys.executable,
        *_WORKLOAD,
    )


def test_a_failed_descriptor_hand_off_names_its_refusal(
    workspace: Path, marker_pipe: MarkerPipe
) -> None:
    """A lease descriptor that cannot be inherited reports its own class."""
    from fault_support import refuse_set_inheritable

    with mock.patch.object(os, "set_inheritable", refuse_set_inheritable):
        _refused(
            marker_pipe,
            RefusalClass.DESCRIPTOR_HANDOFF,
            "--",
            sys.executable,
            *_WORKLOAD,
        )


def test_a_workload_status_2_writes_no_marker(
    workspace: Path, marker_pipe: MarkerPipe
) -> None:
    """A workload that exits 2 is passed through without claiming a refusal."""
    status = main([
        "--refusal-fd",
        str(marker_pipe.write_end),
        "--",
        sys.executable,
        *_WORKLOAD,
    ])

    assert status == 2, "the workload's own status was not propagated"
    assert not observed(marker_pipe), (
        "a workload status was reported as a launcher refusal"
    )


def test_the_workload_does_not_inherit_the_marker_descriptor(
    workspace: Path, tmp_path: Path, marker_pipe: MarkerPipe
) -> None:
    """The marker descriptor is closed in the workload, not passed on."""
    output = tmp_path / "child-descriptor"
    script = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "try:\n"
        "    os.fstat(int(sys.argv[1]))\n"
        "except OSError:\n"
        "    Path(sys.argv[2]).write_text('closed')\n"
    )

    status = main([
        "--refusal-fd",
        str(marker_pipe.write_end),
        "--",
        sys.executable,
        "-c",
        script,
        str(marker_pipe.write_end),
        str(output),
    ])

    assert status == 0, "the workload did not run"
    assert output.read_text(encoding="utf-8") == "closed", (
        "the marker descriptor leaked into the workload"
    )
