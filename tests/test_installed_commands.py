"""Check private Cargo command admission without invoking a compiler."""

import typing as typ

import cargo_witness_support as witness
import installed_support as support
import pytest
import test_installed_cargo_port as port
from installed_stubs import private_stage, stub_launcher

if typ.TYPE_CHECKING:
    import pathlib

    from cmd_mox import CmdMox, Invocation
    from syrupy.assertion import SnapshotAssertion


@pytest.fixture
def private_candidate(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> support.Candidate:
    """Bind only the disposable stage, without an executable or installation.

    Returns
    -------
    Candidate
        A private scope for the Cargo command port.
    """
    stage = private_stage(tmp_path, monkeypatch)
    return support.Candidate(
        stage, "uninstalled", "no-wheel", "no-tree", support._stage(stage), ()
    )


def _tool(root: pathlib.Path) -> witness.Toolchain:
    """Create non-existent tools inside a test tree.

    Returns
    -------
    Toolchain
        A stub for exercising command composition.
    """
    return witness.Toolchain("1.100.1", root / "cargo", root / "rustc", "test-host")


def test_private_cargo_boundary(
    private_candidate: support.Candidate,
    monkeypatch: pytest.MonkeyPatch,
    cmd_mox: CmdMox,
    snapshot: SnapshotAssertion,
) -> None:
    """Capture the isolated launcher, deadline, tool, single job and output paths."""
    calls = []

    def respond(invocation: Invocation) -> tuple[str, str, int]:
        """Capture one command and separate its diagnostic stream.

        Returns
        -------
        tuple
            Synthetic process output and status.
        """
        calls.append(tuple(invocation.args))
        return "records", "diagnostics", 0

    cmd_mox.stub(stub_launcher(monkeypatch)).runs(respond)
    with private_candidate.case() as case:
        tool = _tool(case.root)
        assert port.cargo(case, tool, ("check",)) == "records", "mixed streams"
        (argv,) = calls
        assert argv[0] == "-i", argv
        index = argv.index("/usr/bin/timeout")
        assert argv[index + 3] == str(tool.cargo), argv
        assert argv[index + 4 : index + 7] == ("check", "--offline", "-j1"), argv
        observed = (
            "<timeout>",
            *argv[index + 1 : index + 3],
            "<cargo>",
            *argv[index + 4 :],
        )
        assert observed == snapshot, observed
        env = dict(item.split("=", 1) for item in argv[1:index])
        assert env["CARGO_BUILD_JOBS"] == "1", env
        assert env["CARGO_NET_OFFLINE"] == "true", env
        assert (
            env["CARGO_TARGET_DIR"] == env["CARGO_BUILD_BUILD_DIR"] == str(case.target)
        ), env
        assert env["HOME"] == str(case.root / "HOME"), env


@pytest.mark.parametrize(
    "override",
    ["RUSTFLAGS", "RUSTC_WRAPPER", "CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_BUILD_DIR"],
)
def test_override_prevents_admission(
    private_candidate: support.Candidate, override: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The opt-in cannot silently drop an inherited compiler or path setting."""
    for key, value in {
        "RUSTUP_AUTO_INSTALL": "0",
        witness.MODE_VARIABLE: "required",
        "RUST_CLEANUP_INSTALLED_ADMISSION": "unmanaged-serial",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("PYTEST_XDIST_WORKER", raising=False)
    monkeypatch.delenv(witness.EXTRA_VARIABLE, raising=False)
    monkeypatch.setenv(override, "unexpected")
    monkeypatch.setattr(port.shutil, "which", lambda _: None)
    with (
        private_candidate.case() as case,
        pytest.raises(AssertionError, match=override),
    ):
        port.admission(case)


@pytest.mark.parametrize(
    "words", [("clean", "--target-dir", "unapproved"), ("run",), ("test", "-j8")]
)
def test_reject_unreviewed_arguments(
    private_candidate: support.Candidate, words: tuple[str, ...]
) -> None:
    """An argument outside the finite matrix must never be dispatched."""
    with (
        private_candidate.case() as case,
        pytest.raises(ValueError, match="unexpected Cargo arguments"),
    ):
        port.cargo(case, _tool(case.root), words)
