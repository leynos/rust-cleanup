"""Exercise installed lane admission without installing or launching a wheel."""

import base64
import hashlib
import io
import json
import os
import typing as typ
import zipfile
from unittest import mock

import installed_support as support
import installed_wheel as wheel
import pytest
from installed_stubs import private_stage, stub_launcher

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox, Invocation

SOURCE = "b" * 40
INFO = "rust_cleanup-0.1.0.dist-info"
SCRIPTS = {
    "rust-cleanup": "rust_cleanup:main",
    "rust-cleanup-lease": "rust_cleanup.lease_launcher:main",
}


def _archive(stage: Path) -> str:
    """Generate only synthetic bytes, never an executable installation.

    Returns
    -------
    str
        The digest of the fixture.
    """
    members = {
        "rust_cleanup/__init__.py": b"# fixture\n",
        f"{INFO}/METADATA": b"Name: rust-cleanup\nVersion: 0.1.0\n",
        f"{INFO}/entry_points.txt": (
            "[console_scripts]\n" + "".join(f"{k}={v}\n" for k, v in SCRIPTS.items())
        ).encode(),
    }
    archive = stage / "wheels/test.whl"
    archive.parent.mkdir()
    site = stage / ".venv/lib/python3.14/site-packages"
    rows = []
    with zipfile.ZipFile(archive, "x") as destination:
        for name, contents in members.items():
            destination.writestr(name, contents)
            digest = base64.urlsafe_b64encode(hashlib.sha256(contents).digest())
            rows.append(
                f"{name},sha256={digest.rstrip(b'=').decode()},{len(contents)}\n"
            )
            file = site / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(contents)
        rows.append(f"{INFO}/RECORD,,\n")
        destination.writestr(f"{INFO}/RECORD", "".join(rows))
    return hashlib.sha256(archive.read_bytes()).hexdigest()


@pytest.fixture
def artefact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> wheel.Wheel:
    """Keep all paths in a private synthetic checkout.

    Returns
    -------
    Wheel
        A synthetic wheel with non-functional scripts.
    """
    stage = private_stage(tmp_path, monkeypatch)
    monkeypatch.setattr(wheel, "_revision", lambda _: "c" * 40)
    (tmp_path / "rust_cleanup").mkdir()
    (tmp_path / "rust_cleanup/__init__.py").write_bytes(b"# fixture\n")
    scripts = "".join(f'{k}="{v}"\n' for k, v in SCRIPTS.items())
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="rust-cleanup"\nversion="0.1.0"\n[project.scripts]\n' + scripts
    )
    folder = stage / ".venv/bin"
    folder.mkdir(parents=True)
    (folder / "python").write_bytes(b"fixture")
    for name, entry in SCRIPTS.items():
        path = folder / name
        path.write_text(
            f"#!{folder}/python\n"
            + wheel.CONSOLE_BODY.format(module=entry.partition(":")[0], function="main")
        )
        path.chmod(0o700)
    return wheel.Wheel(stage, SOURCE, _archive(stage), "c" * 40)


@pytest.fixture
def candidate(artefact: wheel.Wheel) -> support.Candidate:
    """Use the same checks as actual acceptance, with synthetic Git and mounts.

    Returns
    -------
    Candidate
        A checked fixture.
    """
    return support.Candidate(
        artefact.stage,
        SOURCE,
        artefact.wheel_sha256,
        artefact.runtime,
        support._stage(artefact.stage),
        artefact.verify(),
    )


@pytest.mark.parametrize("change", ["wheel", "entry", "source", "record", "extra"])
def test_mismatch_is_refused(artefact: wheel.Wheel, change: str) -> None:
    """A valid pin cannot mask a changed archive, executable or import."""
    path = artefact.stage / "wheels/test.whl"
    match change:
        case "wheel":
            path.write_bytes(b"bad")
        case "entry":
            (artefact.stage / ".venv/bin/rust-cleanup").write_text("#!/bin/false\n")
        case "source":
            (wheel.REPO / "rust_cleanup/__init__.py").write_text("# changed")
        case "extra":
            (path.parent / "extra.whl").touch()
        case _:
            data = io.BytesIO()
            with (
                zipfile.ZipFile(path) as original,
                zipfile.ZipFile(data, "w") as edited,
            ):
                for name in original.namelist():
                    edited.writestr(
                        name, original.read(name).replace(b"sha256=", b"sha255=")
                    )
            with pytest.raises(ValueError, match="wrong RECORD"):
                wheel._members(data.getvalue(), INFO)
            return
    with pytest.raises(ValueError, match=r"digest|console script|source|too many"):
        artefact.verify()


def _decision(*, dry: bool) -> tuple[str, str]:
    """Provide matching events with dry_run only on the decision start.

    Returns
    -------
    tuple
        The two mock streams.
    """
    action = "Would delete" if dry else "Deleted"
    common = {"operation": "filesystem_decision", "mode": "normal", "correlation": "a"}
    rows = [
        common | {"lifecycle": "start", "dry_run": dry},
        common
        | {
            "lifecycle": "finish",
            "outcome": "completed",
            "scanned": 1,
            "protected": 1,
            "eligible": 0,
            "deleted": 0,
            "failed": 0,
        },
    ]
    return (
        f"{action} 0 of 1 target directories\n",
        "".join(support.EVENT + json.dumps(r) + "\n" for r in rows),
    )


@pytest.mark.parametrize("mode", list(support.Mode))
def test_command_boundary(
    candidate: support.Candidate,
    mode: support.Mode,
    monkeypatch: pytest.MonkeyPatch,
    cmd_mox: CmdMox,
) -> None:
    """No inherited HOME, Cargo or Python overrides may reach the process."""
    calls = []

    def respond(invocation: Invocation) -> tuple[str, str, int]:
        """Collect arguments without executing an installed command.

        Returns
        -------
        tuple
            Synthetic output streams and success.
        """
        calls.append(tuple(invocation.args))
        return (*_decision(dry=mode is support.Mode.PREVIEW), 0)

    cmd_mox.stub(stub_launcher(monkeypatch)).runs(respond)
    with candidate.case() as case:
        case.target.mkdir()
        case.bind_target()
        seen = case.invoke(mode)
        assert seen.status == 0, seen.stderr
        env = case.environment()
        del env["CARGO_HOME"]
        expected = (
            "-i",
            *(f"{k}={v}" for k, v in sorted(env.items())),
            str(candidate.stage / ".venv/bin/rust-cleanup"),
            "--config",
            str(case.root / "config.toml"),
            "--verbose",
            *mode.value,
            str(case.project),
        )
        assert calls == [expected], calls
    assert not case.root.exists(), "successful fixture remained"


@pytest.mark.parametrize(
    "change", ["link", "target", "mount", "marker", "unbound", "config"]
)
def test_unsafe_case_retained(
    candidate: support.Candidate, change: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No child or teardown may act on a redirected or uncertain case."""
    monkeypatch.setattr(wheel, "checked", lambda *_: pytest.fail("unexpected launch"))
    outside = candidate.stage / "outside"
    outside.mkdir()
    guard = outside / "precious"
    guard.write_bytes(b"retained")

    def attempt() -> None:
        """Apply one scope substitution and attempt a launch."""
        with candidate.case() as case:
            roots.append(case.root)
            case.target.mkdir()
            if change != "unbound":
                case.bind_target()
            match change:
                case "link":
                    path = case.root / "HOME"
                    path.rmdir()
                    path.symlink_to(outside, target_is_directory=True)
                case "target":
                    case.target.rename(case.root / "old")
                    case.target.mkdir()
                case "mount":
                    monkeypatch.setattr(
                        support, "mount_reason", lambda _: "mount-point"
                    )
                case "marker":
                    (case.root / support.baseline_admission.MARKER).write_text(
                        "changed"
                    )
                case "config":
                    (case.root / "config.toml").write_text("[scan]\nroots = ['/']")
            case.invoke(support.Mode.CLEANUP)

    roots = []
    with pytest.raises(ValueError, match=r"HOME|target|mount|marker|config"):
        attempt()
    assert roots[0].is_dir(), "failed case was discarded"
    assert guard.read_bytes() == b"retained", "outside guard changed"


def test_rebind_after_clean(candidate: support.Candidate) -> None:
    """An intentional full clean may remove the target between two builds."""
    with candidate.case() as case:
        case.check()
        case.target.mkdir()
        case.check()
        case.bind_target()
        case.bind_target()
        case.prepare_clean()
        case.target.rmdir()
        case.check()
        case.target.mkdir()
        case.bind_target()


def test_checkout_import_rejected(
    artefact: wheel.Wheel, cmd_mox: CmdMox, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A successful Python probe must actually import from this wheel."""
    probe_data = {
        "isolated": 1,
        "prefix": str(artefact.stage / ".venv"),
        "python": "3.14.0",
        "module": str(wheel.REPO / "rust_cleanup/__init__.py"),
        "version": "0.1.0",
    }
    cmd_mox.stub(stub_launcher(monkeypatch)).returns(stdout=json.dumps(probe_data))
    with pytest.raises(ValueError, match="unexpected runtime import"):
        artefact.probe()


@pytest.mark.parametrize(
    "change", ["dry", "correlation", "mode", "duplicate", "missing", "usage", "count"]
)
def test_incomplete_observation(change: str) -> None:
    """A superficially successful summary cannot override a bad decision span."""
    output, diagnostics = _decision(dry=True)
    first, last = (
        json.loads(row.removeprefix(support.EVENT)) for row in diagnostics.splitlines()
    )
    events = (first, last)
    match change:
        case "dry":
            first.pop("dry_run")
        case "correlation":
            last["correlation"] = "different"
        case "mode":
            last["mode"] = "critical"
        case "duplicate":
            events += (last,)
        case "missing":
            events = (first,)
        case "count":
            last["failed"] = False
        case _:
            last["outcome"] = "failed"
    result = support.Observation(output, diagnostics, events, 0.2, 0)
    with pytest.raises(ValueError, match=r"decision|values to unpack|failed"):
        result.validate(support.Mode.PREVIEW)


@pytest.mark.parametrize("change", ["commit", "dirty"])
def test_source_pin(
    change: str, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox
) -> None:
    """A wheel cannot be attributed to a stale revision or a dirty checkout."""

    def git(invocation: Invocation) -> tuple[str, str, int]:
        """Stand in for isolated Git.

        Returns
        -------
        tuple
            The simulated revision or changed files.
        """
        words = invocation.args
        if "rev-parse" in words:
            return (SOURCE + "\n" + "a" * 40 + "\n", "", 0)
        assert "status" in words, words
        return (" M rust_cleanup/cli.py\n", "", 0)

    cmd_mox.stub(stub_launcher(monkeypatch)).runs(git)
    with pytest.raises(
        ValueError, match="wrong source" if change == "commit" else "dirty"
    ):
        wheel._revision("f" * 40 if change == "commit" else SOURCE)


@pytest.mark.parametrize("pin", [*support.PINS, "RUST_CLEANUP_INSTALLED_ADMISSION"])
def test_partial_selection_fails(pin: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """A selected candidate with missing evidence fails even on an xdist worker."""
    for key in support.PINS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(pin, "configured")
    with pytest.raises(ValueError, match="incomplete installed candidate"):
        support.require_candidate()


@pytest.mark.parametrize("mode", [support.Mode.PREVIEW, support.Mode.DISABLED])
def test_no_new_span_outside_execution(mode: support.Mode) -> None:
    """Rollback and dry-run have no new group stage even if the target is kept."""
    output, diagnostics = _decision(dry=mode is support.Mode.PREVIEW)
    events = tuple(
        json.loads(row.removeprefix(support.EVENT)) for row in diagnostics.splitlines()
    )
    events += ({"operation": "artefact_inventory", "lifecycle": "start"},)
    result = support.Observation(output, diagnostics, events, 0.2, 0)
    with pytest.raises(ValueError, match="unexpected group operation"):
        result.validate(mode)


def test_installed_wheel_identity() -> None:
    """Check the selected wheel, installed interpreter and both entry points."""
    admitted = support.require_candidate()
    admitted.check_stage()
    assert admitted.verify() == admitted.pins, "installed command changed"


@pytest.mark.parametrize("runtime", ["", "wrong", "a" * 40, "c" * 40])
def test_runtime_pin_precedes_probe(
    artefact: wheel.Wheel, monkeypatch: pytest.MonkeyPatch, runtime: str
) -> None:
    """Only the committed runtime may reach the installed probe."""
    values = (str(artefact.stage), SOURCE, artefact.wheel_sha256, runtime)
    pins = dict(zip(support.PINS, values, strict=True))
    calls = []
    monkeypatch.setattr(wheel.Wheel, "probe", lambda _: calls.append(True) or {})
    with mock.patch.dict(os.environ, pins, clear=True):
        if runtime == "c" * 40:
            assert support.require_candidate().pins[0] == runtime, "wrong tree"
            assert calls == [True], "probe not reached"
        else:
            with pytest.raises(ValueError, match=r"incomplete|runtime pin"):
                support.require_candidate()
            assert not calls, "probed the wrong runtime"
