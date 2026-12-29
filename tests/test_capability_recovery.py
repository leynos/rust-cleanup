"""Challenge failed-start recovery without invoking any host commands."""

import asyncio
import os
import types
import typing as typ
from unittest import mock

import managed_capability_fixture as fixture
import managed_capability_lifetime as lifetime
import managed_capability_precreation as precreation
import pytest
from managed_capability_commands import Commands

if typ.TYPE_CHECKING:
    from pathlib import Path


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


@pytest.mark.parametrize("mode", [0o755, 0o750])
def test_copied_home_mode_refuses_before_assigning_account_authority(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: int,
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
    if mode == 0o750:
        with pytest.raises(ValueError, match="unavailable copied fixture evidence"):
            fixture._account(commands)
        assert commands.uid is None, "inaccessible home gained account authority"
    else:
        observed = fixture._account(commands)
        assert commands.uid == os.getuid(), (
            "readable home did not bind its synthetic UID"
        )
        assert observed["home"] == str(home), "the owned home observation changed"
    execution.assert_called_once()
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
