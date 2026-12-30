"""Keep forgotten capability-command mocks from reaching live host programmes."""

import functools
from pathlib import Path
from unittest import mock

import managed_capability_commands as commands_module
import pytest
from cuprum import Program
from installed_capture import captured, python_command
from managed_capability_commands import Commands


def test_default_capability_launcher_cannot_reach_the_host(tmp_path: Path) -> None:
    """Assert the test barrier before attempting even the disabled programme."""
    launcher = Path(str(commands_module.ENV))
    assert launcher.parent.name.startswith("forbidden-capability"), (
        "the suite inherited the privileged capability launcher"
    )
    assert not launcher.exists(), "the forbidden launcher unexpectedly exists"
    selected = Commands(
        tmp_path, "123", "1", execution=commands_module.bounded_execution
    )
    with pytest.raises(FileNotFoundError):
        selected.create()
    assert selected.observations[0]["status"] == "unknown", (
        "an unstarted command appeared successful"
    )


@pytest.mark.parametrize("programme", ["/usr/bin/env", "/usr/bin/python3"])
def test_real_adapter_requires_hosted_authority_before_command_construction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    programme: str,
) -> None:
    """Even a missing authority guard cannot execute a command in this control."""
    rejected = mock.Mock(side_effect=AssertionError("unadmitted command constructed"))
    monkeypatch.setattr(commands_module, "ENV", Program(programme))
    monkeypatch.setattr(commands_module, "sh", mock.Mock(make=rejected))
    with pytest.raises(ValueError, match="admitted or explicit fake port"):
        Commands(tmp_path, "123", "1").create()
    rejected.assert_not_called()


def test_a_stale_old_execution_mock_cannot_enable_the_default_port(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Plant the obsolete mock while trapping construction independently of it."""
    stale = mock.Mock(side_effect=TimeoutError)
    rejected = mock.Mock(side_effect=AssertionError("stale mock allowed construction"))
    monkeypatch.setattr(commands_module, "run_without_output", stale)
    monkeypatch.setattr(commands_module, "sh", mock.Mock(make=rejected))
    with pytest.raises(ValueError, match="admitted or explicit fake port"):
        Commands(tmp_path, "123", "1").create()
    stale.assert_not_called()
    rejected.assert_not_called()


def test_a_fresh_child_without_pytest_plugins_still_has_no_execution_port(
    tmp_path: Path,
) -> None:
    """Subprocess and collection-time imports cannot inherit a real execution port."""
    from cuprum import ExecutionContext

    tests = Path(__file__).parent
    script = """
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path[:0] = sys.argv[1:3]
import managed_capability_commands as commands
def refuse(*args, **kwargs):
    raise AssertionError('command constructed before grant')
commands.sh = SimpleNamespace(make=refuse)
commands.Commands(Path.cwd(), '123', '1').create()
"""
    result = captured(
        python_command()("-I", "-c", script, str(tests), str(tests.parent)),
        ExecutionContext(cwd=tmp_path),
        seconds=3,
    )
    assert result.exit_code != 0, "a child import enabled the real port"
    assert "admitted or explicit fake port" in (result.stderr or ""), (
        "the child failed for an unrelated reason"
    )
    assert (result.stderr or "").splitlines()[-1] == (
        "ValueError: capability execution requires an admitted or explicit fake port"
    ), "the child constructed a command or failed outside the default guard"


@pytest.mark.parametrize("fault", ["missing", "mismatch", "substitution"])
def test_cmdmox_fake_port_cannot_fall_through_to_any_executable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Invalid mock ownership or matching fails before the execution trap."""
    import capability_command_support as support
    from cmd_mox import CmdMox

    trapped = mock.Mock(side_effect=AssertionError("invalid mock executed"))
    monkeypatch.setattr(support, "bounded_execution", trapped)
    with CmdMox(verify_on_exit=False) as controller:
        selected = Commands(tmp_path, "123", "1")
        selected.execution = support.intercepted_execution(controller, monkeypatch)
        if fault != "missing":
            controller.mock("fixture-env").with_args("wrong").returns()
        controller.replay()
        if fault == "substitution":
            shim = Path(str(commands_module.ENV))
            shim.unlink()
            shim.write_text("unexecuted substitute", encoding="ascii")
        with pytest.raises(
            ValueError, match=r"CmdMox capability launcher|capability mock"
        ):
            selected.create()
    trapped.assert_not_called()


def _synthetic_driver(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str | None,
) -> tuple[dict, Commands, mock.Mock]:
    """Prepare labelled inputs and a command trap for the driver-ordering test.

    Returns
    -------
    tuple
        Context, disabled command adapter and a trap that never runs a programme.
    """
    import json

    import managed_capability as capability

    context = json.loads(
        (Path(__file__).parent / "fixtures/managed-capability/context.json").read_text(
            encoding="utf-8"
        )
    )
    source, hosting = context["source"], context["hosting"]
    selected = Commands(tmp_path, "123", "1")
    trapped = mock.Mock(
        side_effect=AssertionError("synthetic driver executed a command")
    )
    monkeypatch.setattr(capability, "bounded_execution", trapped)
    monkeypatch.setattr(capability, "Commands", mock.Mock(return_value=selected))
    monkeypatch.setattr(
        capability,
        "_task",
        mock.Mock(
            side_effect=ValueError("synthetic task failure")
            if fault == "task"
            else None,
            return_value=(tmp_path, context),
        ),
    )
    monkeypatch.setattr(
        capability.wheel,
        "_revision",
        mock.Mock(
            side_effect=ValueError("synthetic revision failure")
            if fault == "revision"
            else None,
            return_value="c" * 40,
        ),
    )
    (tmp_path / "capability-api.json").write_text("{}", encoding="ascii")
    (tmp_path / "before-head.json").write_text(
        json.dumps({
            "head": "b" * 40 if fault == "head" else source,
            "base": hosting["base"],
        }),
        encoding="ascii",
    )

    for name in ("source", "audit", "controller"):
        monkeypatch.setattr(
            capability.precreation,
            name,
            lambda *_args, _name=name, **_kwargs: (
                _assert_pregrant(selected, fault, "fixture-" + _name)
                or {"synthetic_precreation": _name}
            ),
        )
    monkeypatch.setattr(capability.packet, "result", mock.Mock())
    return context, selected, trapped


def _assert_pregrant(selected: Commands, fault: str | None, stage: str) -> None:
    """Observe the disabled port at each injected pre-grant boundary.

    Raises
    ------
    ValueError
        When this row injects a pre-grant failure.
    """
    assert selected.execution is None, "execution was enabled before admission ended"
    if fault == stage:
        message = f"synthetic {stage} failure"
        raise ValueError(message)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "task",
        "revision",
        "job",
        "head",
        "task-budget",
        "home-budget",
        "controller",
        "lifecycle",
        "fixture-source",
        "fixture-audit",
        "fixture-controller",
    ],
)
def test_driver_grants_only_after_prechecks_and_revokes_after_every_outcome(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str | None,
) -> None:
    """Synthetic admission and lifecycle ports expose grant ordering and revocation."""
    import managed_capability as capability

    context, selected, trapped = _synthetic_driver(tmp_path, monkeypatch, fault)
    source = context["source"]

    precheck = functools.partial(_assert_pregrant, selected, fault)

    def verify(*_args: object) -> dict:
        """Check synthetic job admission with the execution port still disabled.

        Returns
        -------
        dict
            Labelled synthetic job facts for this ordering test only.
        """
        precheck("job")
        return {"synthetic_job": True}

    def resources(path: Path) -> dict:
        """Check both resource observations before any privileged port is enabled.

        Returns
        -------
        dict
            Labelled synthetic resources, never qualification evidence.
        """
        precheck({tmp_path: "task-budget", Path("/home"): "home-budget"}[path])
        return {"synthetic_resource": str(path)}

    original_read = capability.small

    def read(path: Path, limit: int) -> bytes:
        """Observe disabled input/controller reads without replacing their bytes.

        Returns
        -------
        bytes
            Actual bounded file content used only by this synthetic driver test.
        """
        precheck("controller" if path == Path("/proc/self/cgroup") else "input")
        return original_read(path, limit)

    def lifecycle(commands: Commands, _receipt: dict) -> None:
        """Simulate an admitted lifecycle or an interruption in its recovery.

        Raises
        ------
        KeyboardInterrupt
            When this row simulates an interrupted owned recovery.
        """
        assert callable(commands.execution), "admitted lifecycle had no explicit port"
        if fault == "lifecycle":
            raise KeyboardInterrupt

    monkeypatch.setattr(capability.hosting_identity, "verify", verify)
    monkeypatch.setattr(capability, "observe", resources)
    monkeypatch.setattr(capability, "small", read)
    monkeypatch.setattr(capability.lifetime, "execute", lifecycle)
    if fault:
        failure = KeyboardInterrupt if fault == "lifecycle" else ValueError
        with pytest.raises(failure):
            capability.execute(source, {})
    else:
        assert capability.execute(source, {}) == tmp_path, "the synthetic task changed"
    assert selected.execution is None, "the lifecycle leaked its execution authority"
    trapped.assert_not_called()


@pytest.mark.parametrize("fault", ["existing", "mode", "link", "kind"])
def test_disabled_launcher_task_rejects_unsafe_setup(
    tmp_path: Path, fault: str
) -> None:
    """A substituted task cannot install an executable default test launcher."""
    import isolation_support as isolation

    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    match fault:
        case "existing":
            (private / "missing-env").write_text("unexecuted", encoding="ascii")
        case "mode":
            private.chmod(0o755)
        case "link":
            alias = tmp_path / "alias"
            alias.symlink_to(private, target_is_directory=True)
            private = alias
        case "kind":
            private.rmdir()
            private.write_text("unexecuted", encoding="ascii")
    with pytest.raises(ValueError, match="disabled capability"):
        isolation._validate_capability_task(private)
    assert Commands(tmp_path, "123", "1").execution is None, (
        "fixture setup failure enabled a command port"
    )


def test_disabled_launcher_fixture_restores_its_binding_on_teardown(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Nested fixture teardown restores its caller while leaving execution denied."""
    import isolation_support as isolation

    before = commands_module.ENV
    import installed_wheel as wheel

    original_env, original_catalogue = wheel.ENV, wheel.CATALOGUE
    private = tmp_path_factory.mktemp("nested-capability")
    with isolation._capability_launcher_binding(private):
        assert commands_module.ENV is not before, "the nested isolation did not start"
        assert wheel.ENV is original_env, (
            "capability isolation changed the wheel launcher"
        )
        assert wheel.CATALOGUE is original_catalogue, "the wheel catalogue changed"
    assert commands_module.ENV is before, "teardown leaked its launcher binding"
    assert Commands(Path.cwd(), "123", "1").execution is None, (
        "fixture teardown enabled execution"
    )


@pytest.mark.parametrize(
    "fault", [None, "handler", "passthrough", "args", "consumed", "absent"]
)
def test_matching_mock_policy_has_no_executable_fallback(fault: str | None) -> None:
    """Accept an exact static mock and refuse each independent bypass condition."""
    from capability_command_support import _matching_mock

    command = python_command()("-V")
    double = mock.Mock(
        handler=None,
        passthrough_mode=False,
        expectation=mock.Mock(args=["-V"], count=1),
        invocations=[],
    )
    controller = mock.Mock(mocks={"fixture-env": double})
    match fault:
        case "handler":
            double.handler = mock.Mock()
        case "passthrough":
            double.passthrough_mode = True
        case "args":
            double.expectation.args = ["wrong"]
        case "consumed":
            double.invocations = [None]
        case "absent":
            controller.mocks = {}
    if fault is None:
        assert _matching_mock(controller, command) is None, "valid mock was refused"
    else:
        with pytest.raises(ValueError, match="missing or mismatched capability mock"):
            _matching_mock(controller, command)
