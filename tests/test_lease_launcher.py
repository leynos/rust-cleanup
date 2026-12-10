"""Contracts for the managed workload launcher.

The launcher is where a build takes its shared lease: it resolves Cargo's
output directories before starting work, acquires every unit in a stable
order, and passes the descriptors into the workload so the lease lasts as long
as any process that inherited it. These cases drive the command line against
real temporary workspaces and real child processes.
"""

import sys
import typing as typ

import pytest
from test_lease_workflow_support import run_blocked_child

from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_launcher import EXIT_NOT_FOUND, EXIT_REFUSED, main
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

_UNRESOLVABLE = "cannot resolve the workspace"


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create an isolated workspace and make it the launcher's cwd.

    Returns
    -------
    pathlib.Path
        The workspace root.
    """
    root = tmp_path / "ws"
    root.mkdir()
    (root / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
    monkeypatch.chdir(root)
    return root


@pytest.fixture(autouse=True)
def _isolated_cargo_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep Cargo configuration and output variables out of the host."""
    monkeypatch.setenv("CARGO_HOME", str(tmp_path / "cargo-home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CARGO_TARGET_DIR", raising=False)
    monkeypatch.delenv("CARGO_BUILD_TARGET_DIR", raising=False)
    monkeypatch.delenv("CARGO_BUILD_BUILD_DIR", raising=False)


def test_the_launcher_prints_the_resolved_units(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``--print-units`` exposes the identity without running anything."""
    status = main(["--print-units"])

    assert status == 0, "the launcher reported a refusal"
    assert capsys.readouterr().out.strip() == str(workspace / "target"), (
        "the launcher printed a different unit"
    )


def test_an_unresolvable_invocation_is_refused_before_it_runs(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An identity failure stops the workload instead of running unleased."""

    def refuse(*_arguments: object, **_keywords: object) -> None:
        """Fail the way an unresolvable Cargo invocation does.

        Raises
        ------
        LeaseIdentityError
            Always.
        """
        raise LeaseIdentityError(_UNRESOLVABLE)

    monkeypatch.setattr("rust_cleanup.lease_launcher.build_lease_units", refuse)

    status = main(["--", sys.executable, "-c", "print('must not run')"])

    assert status == EXIT_REFUSED, "the launcher did not refuse"
    assert _UNRESOLVABLE in capsys.readouterr().err, (
        "the refusal did not name the resolution failure"
    )


def test_a_missing_workload_command_is_refused(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The launcher will not take leases for an empty workload."""
    assert main([]) == EXIT_REFUSED, "an empty workload was accepted"


def test_the_workload_runs_and_its_status_is_propagated(
    workspace: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The wrapped command runs under the lease and its status is returned."""
    registry = tmp_path / "leases"

    status = main([
        "--registry",
        str(registry),
        "--",
        sys.executable,
        "-c",
        "raise SystemExit(7)",
    ])

    assert status == 7, "the workload's exit status was not propagated"
    assert registry.is_dir(), "the launcher never contacted the lease registry"


def test_a_missing_workload_reports_the_shell_status(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A command that cannot be found reports the conventional status."""
    status = main(["--", "rust-cleanup-no-such-command"])

    assert status == EXIT_NOT_FOUND, "a missing command reported the wrong status"


def test_no_wait_refuses_a_tree_another_holder_owns(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A non-waiting launcher fails before it touches the tree."""
    registry = LeaseRegistry(tmp_path / "leases")
    status, lease = registry.try_exclusive(workspace / "target")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the tree"
    assert lease is not None, "an acquired lease returned no holder"
    try:
        status = main([
            "--registry",
            str(registry.directory),
            "--no-wait",
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(0)",
        ])
    finally:
        lease.release()

    assert status == EXIT_REFUSED, "the busy tree was not refused"
    assert "refusing to start" in capsys.readouterr().err, (
        "the refusal did not explain itself"
    )


def test_a_busy_tree_is_waited_for_by_default(
    workspace: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The default launcher waits for the cleaner, then touches the tree."""
    registry = LeaseRegistry(tmp_path / "leases")
    marker = tmp_path / "workload-ran"
    status, lease = registry.try_exclusive(workspace / "target")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the tree"
    assert lease is not None, "an acquired lease returned no holder"
    script = (
        "from pathlib import Path\n"
        "import sys\n"
        "from rust_cleanup.lease_launcher import main\n"
        "raise SystemExit(main(['--registry', sys.argv[1], '--', sys.executable, "
        "'-c', 'import sys; from pathlib import Path; "
        'Path(sys.argv[1]).write_text("ran")\', sys.argv[2]]))\n'
    )
    run_blocked_child(
        [sys.executable, "-c", script, str(registry.directory), str(marker)],
        marker,
        lease,
    )
