"""Installed launcher strict-mode refusal keeps the descriptor marker contract.

This subprocess contract covers the CLI boundary that delegates to the real
lease launcher. It checks refusal output and proves the protected workload
never started when a legacy lease offer reaches strict custody mode.
"""

import contextlib
import subprocess  # ruff: ignore[suspicious-subprocess-import] - runs the installed entry point under test.
import sys
from pathlib import Path

import pytest
from refusal_support import LAUNCHER_TIMEOUT, MarkerPipe, marker_text, observed
from test_lease_printing import _NO_STDERR, _broken_pipe
from test_lease_workflow_support import launcher_environment

from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE
from rust_cleanup.lease_launcher import EXIT_REFUSED
from rust_cleanup.lease_refusal import RefusalClass


@pytest.mark.parametrize("diagnostic", ["working", "closed", "broken"])
def test_installed_strict_launcher_marks_refusal_without_running_workload(
    tmp_path: Path, marker_pipe: MarkerPipe, diagnostic: str
) -> None:
    """Strict refusal names the class and leaves the workload sentinel absent."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    sentinel = tmp_path / "workload-started"
    environment = launcher_environment(tmp_path, workspace)
    environment[LEASE_FDS_VARIABLE] = "2147483000"
    entry_point = Path(sys.executable).with_name("rust-cleanup-lease")
    command = [
        str(entry_point),
        "--refusal-fd",
        str(marker_pipe.write_end),
        "--lease-handoff",
        "v1",
        "--",
        sys.executable,
        "-c",
        f"from pathlib import Path; Path({str(sentinel)!r}).touch()",
    ]

    if diagnostic == "closed":
        command = [*_NO_STDERR, *command]
    with (
        (
            _broken_pipe()
            if diagnostic == "broken"
            else contextlib.nullcontext(subprocess.PIPE)
        ) as destination,
        subprocess.Popen(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed interpreter and script.
            command,
            cwd=workspace,
            env=environment,
            pass_fds=(marker_pipe.write_end,),
            stdout=subprocess.PIPE,
            stderr=destination,
        ) as launcher,
    ):
        stdout, stderr = launcher.communicate(timeout=LAUNCHER_TIMEOUT)

    assert launcher.returncode == EXIT_REFUSED, stderr
    assert not stdout, "diagnostic reached standard output"
    if diagnostic == "working":
        assert stderr, "positive diagnostic did not run"
    assert observed(marker_pipe, 128) == marker_text(RefusalClass.DESCRIPTOR_HANDOFF), (
        "the real launcher must identify its strict descriptor refusal"
    )
    assert not sentinel.exists(), "strict refusal must happen before workload start"
