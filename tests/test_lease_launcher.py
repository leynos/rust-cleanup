"""Contracts for the managed workload launcher.

The launcher takes shared leases before starting work, in a stable order, and
passes descriptors on so protection lasts for inheriting processes.
"""

import os
import sys
from pathlib import Path

import pytest
from test_lease_workflow_support import ChildBarrier, run_blocked_child

from rust_cleanup.lease_launcher import (
    EXIT_NOT_EXECUTABLE,
    EXIT_NOT_FOUND,
    EXIT_REFUSED,
    main,
)
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus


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
    """Keep Cargo configuration, state, and output variables out of the host."""
    monkeypatch.setenv("CARGO_HOME", str(tmp_path / "cargo-home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("CARGO_TARGET_DIR", raising=False)
    monkeypatch.delenv("CARGO_BUILD_TARGET_DIR", raising=False)
    monkeypatch.delenv("CARGO_BUILD_BUILD_DIR", raising=False)


def _registry(tmp_path: Path) -> LeaseRegistry:
    """Return the registry the launcher derives from the isolated state home.

    Returns
    -------
    LeaseRegistry
        The registry at the launcher's default location.
    """
    return LeaseRegistry(tmp_path / "state" / "rust-cleanup" / "leases")


def test_the_launcher_prints_the_resolved_units(
    workspace: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--print-units`` includes the target and every ancestor."""
    status = main(["--print-units"])

    assert status == 0, "the launcher reported a refusal"
    printed = capsys.readouterr().out.splitlines()
    assert str(workspace / "target") in printed, (
        "the launcher did not print the target unit"
    )
    assert str(workspace) in printed, "the launcher did not print an ancestor unit"


def test_an_unresolvable_invocation_is_refused_before_it_runs(
    workspace: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The real resolver refuses a config override instead of running."""
    status = main([
        "--",
        "cargo",
        "build",
        "--config",
        "build.target-dir=elsewhere",
    ])

    assert status == EXIT_REFUSED, "the launcher did not refuse"
    assert "--config" in capsys.readouterr().err, (
        "the refusal did not name the config override"
    )


def test_a_moved_working_directory_refuses_the_start(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A cwd renamed during the lease wait cannot be covered by the leases."""
    calls: list[int] = []

    def moved_cwd() -> Path:
        """Return the original directory once, then a different one.

        Returns
        -------
        pathlib.Path
            The workspace or its parent.
        """
        calls.append(1)
        return workspace if len(calls) == 1 else workspace.parent

    monkeypatch.setattr(Path, "cwd", moved_cwd)

    status = main(["--", sys.executable, "-c", "raise SystemExit(0)"])

    assert status == EXIT_REFUSED, "a moved working directory was not refused"
    assert len(calls) >= 2, "the working directory was never rechecked"
    assert "working directory changed" in capsys.readouterr().err, (
        "the refusal did not name the moved working directory"
    )


def test_a_missing_workload_command_is_refused(workspace: Path) -> None:
    """The launcher will not take leases for an empty workload."""
    assert main([]) == EXIT_REFUSED, "an empty workload was accepted"


def test_the_workload_runs_and_its_status_is_propagated(
    workspace: Path, tmp_path: Path
) -> None:
    """The wrapped command runs under the lease and its status is returned."""
    status = main(["--", sys.executable, "-c", "raise SystemExit(7)"])

    assert status == 7, "the workload's exit status was not propagated"
    assert _registry(tmp_path).directory.is_dir(), (
        "the launcher never contacted the derived registry"
    )


def test_the_launcher_publishes_its_descriptor_numbers(
    workspace: Path, tmp_path: Path
) -> None:
    """A supervisor can pass the inherited lease descriptors on explicitly."""
    output = tmp_path / "fds"
    script = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "fds = os.environ['RUST_CLEANUP_LEASE_FDS'].split(',')\n"
        "for descriptor in fds:\n"
        "    os.fstat(int(descriptor))\n"
        "Path(sys.argv[1]).write_text(','.join(fds))\n"
    )

    status = main(["--", sys.executable, "-c", script, str(output)])

    assert status == 0, "the workload did not run"
    assert output.read_text(encoding="utf-8").strip(), (
        "the launcher published no descriptor numbers"
    )


def test_an_unrecognized_executable_format_reports_status_126(
    workspace: Path, tmp_path: Path
) -> None:
    """A file without a shebang or ELF header reports the shell status."""
    script = tmp_path / "bad-format"
    script.write_text("this is not an executable format\n", encoding="utf-8")
    script.chmod(0o700)

    status = main(["--", str(script)])

    assert status == EXIT_NOT_EXECUTABLE, (
        "an ENOEXEC workload reported the wrong status"
    )


def test_inherited_lease_descriptors_reach_the_workload(
    workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A nested launcher passes an outer registry lock descriptor on."""
    registry = _registry(tmp_path)
    status, lease = registry.acquire_shared(tmp_path / "outer-unit")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the unit"
    assert lease is not None, "an acquired lease returned no holder"
    outer = lease.descriptor
    output = tmp_path / "fds"
    script = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "descriptors = os.environ['RUST_CLEANUP_LEASE_FDS']\n"
        "for value in descriptors.split(','):\n"
        "    os.fstat(int(value))\n"
        "Path(sys.argv[1]).write_text(descriptors)\n"
    )
    monkeypatch.setenv("RUST_CLEANUP_LEASE_FDS", str(outer))
    try:
        status = main(["--", sys.executable, "-c", script, str(output)])
    finally:
        lease.release()

    assert status == 0, "the nested launcher did not run the workload"
    reported = output.read_text(encoding="utf-8").split(",")
    assert str(outer) in reported, "the outer lease descriptor was dropped"


def test_a_missing_workload_reports_the_shell_status(workspace: Path) -> None:
    """A command that cannot be found reports the conventional status."""
    status = main(["--", "rust-cleanup-no-such-command"])

    assert status == EXIT_NOT_FOUND, "a missing command reported the wrong status"


def test_no_wait_refuses_a_tree_another_holder_owns(
    workspace: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A non-waiting launcher fails before it touches the tree."""
    registry = _registry(tmp_path)
    status, lease = registry.try_exclusive(workspace / "target")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the tree"
    assert lease is not None, "an acquired lease returned no holder"
    try:
        status = main([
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


def _fake_cargo(tmp_path: Path) -> tuple[Path, Path]:
    """Create a fake Cargo that records whether it was started.

    Returns
    -------
    tuple[pathlib.Path, pathlib.Path]
        The executable named ``cargo`` and its marker path.
    """
    marker = tmp_path / "cargo-started"
    executable = tmp_path / "bin" / "cargo"
    executable.parent.mkdir()
    executable.write_text(f'#!/bin/sh\ntouch "{marker}"\n', encoding="utf-8")
    executable.chmod(0o700)
    return executable, marker


@pytest.mark.parametrize(
    "arguments",
    [
        pytest.param(("setsid", "cargo", "build"), id="setsid-cargo"),
        pytest.param(
            ("bash", "-lc", "cargo build --target-dir /cache/ci/target"),
            id="shell-command",
        ),
        pytest.param(
            ("setsid", "bash", "-lc", "cargo build --target-dir /cache/ci/target"),
            id="setsid-shell-command",
        ),
    ],
)
def test_a_wrapper_hiding_cargo_refuses_before_the_workload_starts(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
) -> None:
    """A nested shell or process wrapper is refused before execution."""
    executable, marker = _fake_cargo(workspace.parent)
    monkeypatch.setenv(
        "PATH", os.pathsep.join((str(executable.parent), os.environ.get("PATH", "")))
    )

    status = main(["--", *arguments])

    assert status == EXIT_REFUSED, "the wrapped Cargo invocation was not refused"
    assert not marker.exists(), "the workload started despite the wrapper refusal"
    assert "unsupported wrapper" in capsys.readouterr().err, (
        "the refusal did not explain the unsupported wrapper"
    )


@pytest.mark.parametrize("source", ["configured", "environment"])
def test_an_alias_refuses_before_the_workload_starts(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    source: str,
) -> None:
    """A configured or environment alias is refused before execution."""
    executable, marker = _fake_cargo(workspace)
    if source == "configured":
        config = workspace / ".cargo"
        config.mkdir()
        (config / "config.toml").write_text(
            '[alias]\nci = "build --target-dir /cache/ci/target"\n',
            encoding="utf-8",
        )
    else:
        monkeypatch.setenv("CARGO_ALIAS_CI", "build --target-dir /cache/ci/target")

    status = main(["--", str(executable), "+stable", "ci"])

    assert status == EXIT_REFUSED, "the alias invocation was not refused"
    assert not marker.exists(), "the workload started despite the alias refusal"
    assert "alias" in capsys.readouterr().err, "the refusal did not name the alias"


def test_an_unused_alias_does_not_block_a_build(
    workspace: Path, tmp_path: Path
) -> None:
    """An alias that the invocation does not name leaves the build unaffected."""
    executable, marker = _fake_cargo(workspace)
    registry = LeaseRegistry(tmp_path / "injected")
    config = workspace / ".cargo"
    config.mkdir()
    (config / "config.toml").write_text('[alias]\nother = "build"\n', encoding="utf-8")

    status = main(["--", str(executable), "build"], lease_registry=registry)

    assert status == 0, "an unused alias blocked a normal build"
    assert marker.exists(), "the workload did not start"
    assert list(registry.directory.glob("*.lock")), (
        "the launcher did not acquire from the injected registry"
    )


def test_changed_output_settings_refuse_the_start(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Configuration changed during the lease wait cannot go unleased."""
    from lease_support import GrantedLease

    config_dir = workspace / ".cargo"
    config_dir.mkdir()
    acquired = {"count": 0}

    def acquire(
        self: LeaseRegistry, unit: Path, *, wait: bool = True
    ) -> tuple[LeaseStatus, GrantedLease]:
        """Redirect Cargo once, then grant every lease.

        Returns
        -------
        tuple[LeaseStatus, GrantedLease]
            An acquired disposable lease.
        """
        del self, unit, wait
        acquired["count"] += 1
        if acquired["count"] == 1:
            (config_dir / "config.toml").write_text(
                '[build]\ntarget-dir = "changed"\n', encoding="utf-8"
            )
        return LeaseStatus.ACQUIRED, GrantedLease()

    monkeypatch.setattr(LeaseRegistry, "acquire_shared", acquire)

    status = main(["--", sys.executable, "-c", "raise SystemExit(0)"])

    assert status == EXIT_REFUSED, "the changed output set was not refused"
    assert "changed" in capsys.readouterr().err, (
        "the refusal did not explain the changed output set"
    )


def test_a_busy_tree_is_waited_for_by_default(workspace: Path, tmp_path: Path) -> None:
    """The default launcher waits for the cleaner, then touches the tree."""
    registry = _registry(tmp_path)
    marker = tmp_path / "workload-ran"
    started = tmp_path / "launcher-started"
    status, lease = registry.try_exclusive(workspace / "target")
    assert status is LeaseStatus.ACQUIRED, "the fixture could not lease the tree"
    assert lease is not None, "an acquired lease returned no holder"
    script = (
        "from pathlib import Path\n"
        "import sys\n"
        "from rust_cleanup.lease_launcher import main\n"
        "Path(sys.argv[1]).write_text('started')\n"
        "raise SystemExit(main(['--', sys.executable, '-c', "
        "'import sys; from pathlib import Path; "
        'Path(sys.argv[1]).write_text("ran")\', sys.argv[2]]))\n'
    )
    run_blocked_child(
        [sys.executable, "-c", script, str(started), str(marker)],
        ChildBarrier(marker, started),
        lease,
    )
