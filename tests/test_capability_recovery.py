"""Challenge failed-start recovery without invoking any host commands.

The copied CLI fixture uses the active interpreter and traps external
operations. test_actual_capability_cli_keeps_refusals_public checks the
diagnostic and retired entry points under both project and coverage Python.
test_copied_cli_rejects_a_mismatched_interpreter checks that the real
installed command still enforces its interpreter guard. Neither test grants
permission to start a service.
"""

import asyncio
import json
import os
import shutil
import sys
import types
import typing as typ
from pathlib import Path
from unittest import mock

import managed_capability_fixture as fixture
import managed_capability_lifetime as lifetime
import managed_capability_precreation as precreation
import pytest
from cuprum import ExecutionContext
from installed_capture import captured, python_command
from installed_retirement_fixture import copy_command
from managed_capability_commands import Commands

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


@pytest.mark.parametrize(
    ("failure", "original"),
    [
        (ValueError, None),
        (KeyboardInterrupt, None),
        (asyncio.CancelledError, None),
        (TypeError, None),
        (TypeError, KeyboardInterrupt()),
        (TypeError, asyncio.CancelledError()),
    ],
)
def test_recovery_reaches_slice_and_linger_despite_failure_or_interruption(
    failure: type[BaseException],
    original: BaseException | None,
) -> None:
    """Every owned action runs, while the first applicable interruption survives."""
    selected = mock.Mock(spec=Commands)
    error = failure("service stop")
    selected.unit = mock.Mock(side_effect=[error, None])
    selected.manager = mock.Mock(side_effect=OSError("manager stop"))
    receipt = {"status": "failed", "service_start_attempted": True}
    if failure is ValueError:
        lifetime._recover(selected, receipt, original=original)
    else:
        expected = original if original is not None else error
        with pytest.raises(type(expected)) as caught:
            lifetime._recover(selected, receipt, original=original)
        assert caught.value is expected, "recovery replaced the original exception"
    assert selected.mock_calls[:2] == [
        mock.call.unit("stop"),
        mock.call.unit("stop-slice"),
    ], "recovery failed to attempt its owned service and slice in order"
    assert selected.mock_calls[2:] == [
        mock.call.manager("stop"),
        mock.call.linger(enabled=False),
    ], "an earlier failure suppressed the remaining manager and linger actions"
    assert receipt["recovery"] == [
        failure.__name__,
        "command-returned",
        "OSError",
        "command-returned",
    ], "recovery lost an actual attempt or claimed a failed one returned"
    assert receipt["status"] == "failed", "recovery changed the failed attempt's status"
    assert "retirement" not in receipt, "recovery commands became retirement evidence"


def test_recovery_does_not_stop_an_unattempted_service_or_slice() -> None:
    """No fixed unit stop is authorized before this fixture attempted its start."""
    selected = mock.Mock(spec=Commands)
    receipt = {"status": "failed"}
    lifetime._recover(selected, receipt)
    assert selected.mock_calls == [
        mock.call.manager("stop"),
        mock.call.linger(enabled=False),
    ], "recovery targeted a unit whose start was never attempted"
    assert receipt["recovery"] == ["command-returned", "command-returned"], (
        "the earlier failure lost its two remaining recovery attempts"
    )


@pytest.mark.parametrize(
    ("mode", "attribute"),
    [(0o755, None), (0o750, None), (0o755, "directory"), (0o755, "marker")],
)
def test_copied_home_mode_refuses_before_assigning_account_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: int,
    attribute: str | None,
) -> None:
    """Real owned home permissions use the consumer rule before UID assignment.

    Fresh-account validation is explicitly synthetic; the execution port is
    trapped and cannot create a real account, even if a lookup patch drifts.
    """
    home = tmp_path / "home"
    home.mkdir(mode=0o755)
    home.chmod(mode)
    marker = home / precreation.MARKER
    marker.write_bytes(precreation.CONTENT)
    marker.chmod(0o644)
    if attribute is not None:
        try:
            os.setxattr(
                home if attribute == "directory" else marker,
                "user.rust_cleanup_fixture",
                b"must-not-be-read",
            )
        except OSError:
            pytest.skip("native user xattrs unavailable on this fixture filesystem")
    values = mock.Mock(side_effect=AssertionError("attribute value read"))
    monkeypatch.setattr(precreation.os, "getxattr", values)
    execution = mock.Mock(return_value=types.SimpleNamespace(exit_code=0))
    commands = Commands(tmp_path, "123", "1", execution=execution, source_binding={})
    account = types.SimpleNamespace(
        pw_name=commands.name,
        pw_uid=os.getuid(),
        pw_gid=os.getgid(),
        pw_dir=str(home),
    )
    monkeypatch.setattr(fixture.pwd, "getpwall", mock.Mock(return_value=[]))
    monkeypatch.setattr(fixture.grp, "getgrall", mock.Mock(return_value=[]))
    monkeypatch.setattr(fixture.pwd, "getpwnam", mock.Mock(return_value=account))
    monkeypatch.setattr(fixture.os.path, "lexists", mock.Mock(return_value=False))
    monkeypatch.setattr(fixture, "_new_account", mock.Mock())
    monkeypatch.setattr(fixture, "_new_group", mock.Mock())
    monkeypatch.setattr(precreation, "recheck", mock.Mock())
    if mode == 0o750 or attribute is not None:
        reason = (
            "unavailable copied fixture evidence"
            if attribute is None
            else f"unknown fixture {attribute} attributes"
        )
        with pytest.raises(ValueError, match=reason) as refusal:
            fixture._account(commands)
        if attribute is not None:
            assert '"redacted":1' in str(refusal.value), (
                "native attribute diagnostic was not emitted"
            )
        assert commands.uid is None, "refused home gained account authority"
    else:
        observed = fixture._account(commands)
        assert commands.uid == os.getuid(), (
            "readable home did not bind its synthetic UID"
        )
        assert observed["home"] == str(home), "the owned home observation changed"
    execution.assert_called_once()
    values.assert_not_called()
    assert home.stat().st_mode & 0o777 == mode, "validation widened home permissions"


@pytest.mark.parametrize("failure", [KeyboardInterrupt, asyncio.CancelledError])
def test_execute_preserves_inflight_interrupt_after_unexpected_recovery_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: type[BaseException],
) -> None:
    """The real finally path supplies its original interruption to recovery."""
    selected = mock.Mock(spec=Commands, uid=123)
    selected.unit = mock.Mock(side_effect=[TypeError("adapter"), None])
    original = failure("start interrupted")
    monkeypatch.setattr(
        fixture, "_account", mock.Mock(return_value={"home": str(tmp_path)})
    )
    monkeypatch.setattr(lifetime, "observe", mock.Mock(return_value={}))
    monkeypatch.setattr(lifetime, "small", mock.Mock(return_value=b"0::/controller"))

    def interrupted_start(_commands: Commands, current: dict, _stack: object) -> None:
        """Record the attempted service before interrupting the lifecycle."""
        current["service_start_attempted"] = True
        raise original

    monkeypatch.setattr(lifetime, "_start", interrupted_start)
    receipt = {"status": "failed"}
    with pytest.raises(failure) as caught:
        lifetime.execute(selected, receipt)
    assert caught.value is original, "recovery replaced the in-flight interruption"
    assert selected.mock_calls[-2:] == [
        mock.call.manager("stop"),
        mock.call.linger(enabled=False),
    ], "an in-flight interruption suppressed manager or linger recovery"
    assert len(receipt["recovery"]) == 4, "recovery skipped an owned action"
    assert receipt["status"] == "failed", "recovery changed the failed result"


@pytest.mark.parametrize("kind", ["directory", "marker"])
def test_attribute_refusal_reports_only_bounded_public_labels(
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    """Untrusted names cannot become public log text, even for known attributes."""
    names = [
        *sorted(precreation._ATTRIBUTE_LABELS),
        "user.private\n" * 100,
        "user.\udcff",
        "unknown",
    ]
    listing = mock.Mock(return_value=names)
    monkeypatch.setattr(precreation.os, "listxattr", listing)
    with pytest.raises(
        ValueError, match=f"unknown fixture {kind} attributes: "
    ) as caught:
        precreation._no_attributes(0, kind)
    text = str(caught.value)
    detail = json.loads(text.split(": ", 1)[1])
    assert detail["names"] == sorted(precreation._ATTRIBUTE_LABELS)[:4], (
        "public labels changed"
    )
    assert detail["omitted_known"] == 3, "omitted labels were hidden"
    assert detail["redacted"] == 3, "unknown names were not counted as redacted"
    assert len(text.encode("ascii")) <= 560, "encoded refusal exceeded its bound"
    assert text.isprintable(), "a diagnostic can inject a control character or log line"
    assert "private" not in text, "an untrusted attribute name escaped redaction"
    listing.assert_called_once_with(0)


@pytest.mark.parametrize(
    "fault", ["empty", "listing", "formatting", "oversized", "controls"]
)
def test_attribute_diagnostic_failure_cannot_change_the_refusal(
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Only an empty successful listing passes; failed diagnostics never do."""
    listing = mock.Mock(return_value=[] if fault == "empty" else ["user.private"])
    monkeypatch.setattr(precreation.os, "listxattr", listing)
    match fault:
        case "empty":
            assert precreation._no_attributes(0, "marker") is None, (
                "empty evidence was refused"
            )
        case "listing":
            listing.configure_mock(side_effect=OSError("unavailable attributes"))
            with pytest.raises(OSError, match="unavailable attributes"):
                precreation._no_attributes(0, "marker")
        case _:
            replacement = mock.Mock(side_effect=RuntimeError("formatter unavailable"))
            if fault != "formatting":
                replacement = mock.Mock(
                    return_value="x" * 2048 if fault == "oversized" else "\n"
                )
            monkeypatch.setattr(precreation.json, "dumps", replacement)
            with pytest.raises(
                ValueError, match="unknown fixture marker attributes: unavailable"
            ):
                precreation._no_attributes(0, "marker")
    listing.assert_called_once_with(0)


@pytest.fixture
def copied_cli(tmp_path: Path) -> Path:
    """Copy the actual CLI closure and a child-local trap wrapper.

    Returns
    -------
    Path
        A synthetic private-root runner, never an installed qualification.
    """
    root = tmp_path / "project"
    root.mkdir()
    command = copy_command(root)
    for helper in Path(__file__).parent.glob("managed*.py"):
        shutil.copyfile(helper, command.parent / helper.name)
    runner = command.with_name("capability_cli_fixture.py")
    runner.write_text(
        """
import runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import managed_capability as capability
import managed_capability_precreation as precreation
import installed_capture as capture
for name, module in tuple(sys.modules.items()):
    if name.startswith(('installed', 'managed', 'checked_run', 'baseline_admission')):
        assert Path(module.__file__).parent == Path(__file__).parent, name
print('PREFIX=' + sys.prefix, flush=True)
def trap(*_args, **_kwargs):
    raise AssertionError('CHILD COMMAND TRAP')
capability.Commands = capability.bounded_execution = trap
capability._prepare_fixture = capability.wheel._revision = trap
capability.packet.publish = capture.captured = capture.logged = trap
phase = sys.argv[1]
if phase == 'diagnostic':
    precreation.os.listxattr = lambda _fd: [
        'system.posix_acl_access', 'user.MUST_NOT_LOG']
    def refuse(*_args, **_kwargs):
        precreation._no_attributes(0, 'directory')
    capability.execute = refuse
    phase = 'capability'
sys.argv = [str(Path(__file__).with_name('installed_qualification.py')),
            '--source', 'a' * 40, '--phase', phase]
runpy.run_path(sys.argv[0], run_name='__main__')
""",
        encoding="utf-8",
    )
    return runner


@pytest.mark.parametrize("phase", ["diagnostic", "capability", "publish-capability"])
def test_actual_capability_cli_keeps_refusals_public(
    copied_cli: Path, phase: str, snapshot: SnapshotAssertion
) -> None:
    """The copied real entry point reaches each intended refusal before commands."""
    result = captured(
        python_command()("-I", str(copied_cli), phase),
        ExecutionContext(cwd=copied_cli.parent),
        seconds=5,
    )
    output = (result.stdout or "") + (result.stderr or "")
    assert result.exit_code != 0, "an intended CLI refusal became success"
    assert not any(
        marker in output for marker in ("CHILD COMMAND TRAP", "MUST_NOT_LOG")
    ), output
    assert [line for line in output.splitlines() if line.startswith("PREFIX=")] == [
        "PREFIX=" + sys.prefix
    ], "the child escaped the exact active prefix"
    refusal = (result.stderr or "").rsplit("ValueError: ", 1)[-1].strip()
    assert refusal == snapshot, "the stable refusal contract changed"
    if phase == "diagnostic":
        label, detail = refusal.split(": ", 1)
        assert label == "unknown fixture directory attributes", "refusal path missed"
        assert json.loads(detail) == {
            "names": ["system.posix_acl_access"],
            "omitted_known": 0,
            "redacted": 1,
        }, "public labels or private-name accounting changed"
    else:
        assert refusal == "bare-host capability disabled; use the Podman pilot", (
            "the CLI did not reach the explicit host-route refusal"
        )


def test_copied_cli_rejects_a_mismatched_interpreter(copied_cli: Path) -> None:
    """The private test arrangement must not weaken the real interpreter guard."""
    (copied_cli.parents[1] / ".venv").unlink()
    result = captured(
        python_command()("-I", str(copied_cli), "capability"),
        ExecutionContext(cwd=copied_cli.parent),
        seconds=5,
    )
    assert result.exit_code != 0, "wrong-prefix command succeeded"
    assert "use the locked project Python" in (result.stderr or ""), "guard bypassed"


@pytest.mark.parametrize("phase", ["execute", "publish"])
def test_direct_driver_refuses_before_constructing_commands(
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
) -> None:
    """Neither direct dispatch nor publication can grant a real execution port."""
    import managed_capability as capability

    trap = mock.Mock(side_effect=AssertionError("retired host dispatcher reached"))
    monkeypatch.setattr(capability, "Commands", trap)
    monkeypatch.setattr(capability, "_prepare_fixture", trap)
    monkeypatch.setattr(capability.wheel, "_revision", trap)
    with pytest.raises(ValueError, match="bare-host capability disabled"):
        getattr(capability, phase)("a" * 40, {"QUALIFICATION_MODE": "capability"})
    trap.assert_not_called()
