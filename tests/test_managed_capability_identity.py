"""Reject conflicting capability API facts before any privileged operation.

All metadata here is explicitly synthetic. These checks complement, and never
substitute for, an actual hosted run and independent API/packet readback.
"""

import base64
import grp
import json
import os
import pwd
import typing as typ
from pathlib import Path
from unittest import mock

import installed_qualification as entry
import managed_capability_fixture as fixture
import managed_capability_identity as identity
import pytest
import yaml
from capability_command_support import intercepted_execution
from installed_stubs import change_field
from managed_capability_commands import Commands

if typ.TYPE_CHECKING:
    from cmd_mox import CmdMox

FIXTURES = Path(__file__).parent / "fixtures/managed-capability"


@pytest.mark.parametrize(
    "change",
    [None, (0, "foreign"), (2, 0), (2, 1001), (5, "/home/foreign"), (6, "/bin/sh")],
)
def test_created_identity_cannot_reuse_or_substitute_an_account(
    monkeypatch: pytest.MonkeyPatch,
    change: tuple[int, object] | None,
) -> None:
    """Observed account metadata must describe a fresh UID and the fixed home."""
    values = [
        "rccaptest",
        "x",
        max(os.getuid() + 1, 50001),
        50001,
        "",
        "/home/rccaptest",
        "/usr/sbin/nologin",
    ]
    if change is not None:
        values[change[0]] = change[1]
    account = pwd.struct_passwd(values)
    existing = [
        pwd.struct_passwd((
            "existing",
            "x",
            1001,
            1001,
            "",
            "/home/existing",
            "/bin/sh",
        ))
    ]
    monkeypatch.setattr(fixture.pwd, "getpwuid", lambda _: account)
    if change is None:
        assert fixture._new_account("rccaptest", account, existing) is None, (
            "fresh identity refused"
        )
    else:
        with pytest.raises(ValueError, match="created account identity"):
            fixture._new_account("rccaptest", account, existing)


@pytest.mark.parametrize("change", ["none", "name", "gid", "members"])
def test_private_group_cannot_adopt_an_existing_or_foreign_group(
    monkeypatch: pytest.MonkeyPatch,
    change: str,
) -> None:
    """Injected group observations must match the fresh account exclusively."""
    account = pwd.struct_passwd((
        "rccaptest",
        "x",
        50001,
        50001,
        "",
        "/home/rccaptest",
        "/usr/sbin/nologin",
    ))
    observed = grp.struct_group((
        "foreign" if change == "name" else "rccaptest",
        "x",
        1001 if change == "gid" else 50001,
        ["foreign"] if change == "members" else [],
    ))
    monkeypatch.setattr(fixture.grp, "getgrnam", lambda _: observed)
    existing = [grp.struct_group(("existing", "x", 1001, []))]
    if change == "none":
        assert fixture._new_group("rccaptest", account, existing) is None, (
            "fresh group refused"
        )
    else:
        with pytest.raises(ValueError, match="private account group"):
            fixture._new_group("rccaptest", account, existing)


@pytest.fixture
def inputs() -> tuple[dict, dict, bytes]:
    """Read fresh synthetic API and context inputs for each mutation.

    Returns
    -------
    tuple
        Context, API records and their original workflow bytes.
    """
    context = json.loads((FIXTURES / "context.json").read_text(encoding="utf-8"))
    metadata = json.loads((FIXTURES / "metadata.json").read_text(encoding="utf-8"))
    return context, metadata, base64.b64decode(metadata["workflow"]["content"])


def test_exact_selected_hosted_identity_is_admitted(
    inputs: tuple[dict, dict, bytes],
) -> None:
    """An exact synthetic identity supplies a job reference, never a grant."""
    context, metadata, workflow = inputs
    observed = identity.verify(
        context["source"], context["hosting"], metadata, workflow
    )
    assert observed == {
        "job": 456,
        "runner": "GitHub Actions synthetic",
        "mode": "capability",
    }, "exact synthetic identity did not join"


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("run", "id"), 124),
        (("run", "run_attempt"), 2),
        (("run", "head_sha"), "f" * 40),
        (("run", "event"), "push"),
        (("run", "repository", "private"), True),
        (("run", "head_repository", "full_name"), "unknown/fork"),
        (("run", "path"), ".github/workflows/other.yml"),
        (("commit", "sha"), "f" * 40),
        (("commit", "parents"), []),
        (("pr", "labels"), []),
        (("pr", "user", "login"), "unknown"),
        (("pr", "head", "repo", "full_name"), "unknown/fork"),
        (("pr", "head", "sha"), "f" * 40),
        (("pr", "state"), "closed"),
        (("workflow", "sha"), "f" * 40),
        (("jobs", "total_count"), 2),
        (("jobs", "jobs", 0, "labels"), ["self-hosted", "ubuntu-24.04"]),
        (("jobs", "jobs", 0, "runner_group_name"), "private"),
        (("jobs", "jobs", 0, "runner_name"), "unknown"),
        (("jobs", "jobs", 0, "id"), True),
        (("jobs", "jobs", 0, "head_sha"), "f" * 40),
    ],
)
def test_conflicting_api_fact_refuses(
    inputs: tuple[dict, dict, bytes], path: tuple, value: object
) -> None:
    """Each independent identity or selection mismatch stops admission."""
    context, metadata, workflow = inputs
    change_field(metadata, path, value)
    with pytest.raises(ValueError, match=r"\S"):
        identity.verify(context["source"], context["hosting"], metadata, workflow)


@pytest.mark.parametrize(
    "number", ["", "0", "\uff11\uff12\uff13", "1/2", "1\n", str(2**64)]
)
def test_run_identifiers_are_bounded_ascii(
    inputs: tuple[dict, dict, bytes], number: str
) -> None:
    """Unicode, traversal, missing and overflowing IDs never become command inputs."""
    context, metadata, workflow = inputs
    context["hosting"]["run_id"] = number
    with pytest.raises(ValueError, match="run identity"):
        identity.verify(context["source"], context["hosting"], metadata, workflow)


def test_executing_workflow_must_equal_checked_source(
    inputs: tuple[dict, dict, bytes],
) -> None:
    """A valid API blob for different bytes cannot authorize this candidate."""
    context, metadata, workflow = inputs
    with pytest.raises(ValueError, match="workflow bytes"):
        identity.verify(
            context["source"], context["hosting"], metadata, workflow + b"changed"
        )


def test_capability_workflow_routes_away_from_native_steps() -> None:
    """Actual workflow guards keep capability and unmanaged execution disjoint."""
    path = Path(__file__).parents[1] / identity.WORKFLOW
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    job = data["jobs"]["installed-recovery"]
    triggers = data[True]  # PyYAML parses the unquoted workflow key "on" as true.
    assert "labeled" in triggers["pull_request"]["types"], "label trigger lost"
    mode = triggers["workflow_dispatch"]["inputs"]["mode"]
    assert mode["default"] == "unmanaged", mode
    assert mode["options"] == ["unmanaged", "capability"], mode
    assert job["if"] == (
        "github.event.action != 'labeled' || "
        "github.event.label.name == 'qualification:capability-only'"
    ), "unexpected label gate"
    assert job["env"]["QUALIFICATION_MODE"] == (
        "${{ (contains(github.event.pull_request.labels.*.name, "
        "'qualification:capability-only') "
        "|| inputs.mode == 'capability') && 'capability' || 'unmanaged' }}"
    ), "manual and label routes must select the same refusal"
    steps = {step["name"]: step for step in job["steps"] if "name" in step}
    assert job["runs-on"] == "ubuntu-24.04", "capability needs the declared fresh VM"
    for name in ("Provision exact toolchains", "Qualify installed candidate serially"):
        assert steps[name]["if"] == "env.QUALIFICATION_MODE == 'unmanaged'", (
            "native step can follow a capability-only attempt"
        )
    for name in (
        "Bind compiler-free capability to public Actions metadata",
        "Observe and retire compiler-free private fixture",
    ):
        assert steps[name]["if"] == "env.QUALIFICATION_MODE == 'capability'", (
            "privileged fixture is not explicitly selected"
        )
    execute = steps["Observe and retire compiler-free private fixture"]
    assert "env" not in execute, "workflow credentials reached the fixture step"
    assert "--phase capability" not in execute["run"], (
        "workflow can create a host account"
    )
    assert "exit 3" in execute["run"], "retired host route did not fail visibly"
    curate = steps["Curate bounded evidence even after failure"]["run"]
    assert "--phase publish-capability" in curate, (
        "capability evidence reused unmanaged publication"
    )


@pytest.mark.parametrize("status", [0, 7])
def test_actual_command_port_is_clean_and_fixed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cmd_mox: CmdMox, status: int
) -> None:
    """CmdMox intercepts the real bounded Cuprum boundary before any sudo call."""
    selected = Commands(tmp_path, "123", "1")
    selected.execution = intercepted_execution(cmd_mox, monkeypatch)
    cmd_mox.mock("fixture-env").with_args(
        "-i",
        "LANG=C.UTF-8",
        "PATH=/usr/bin:/bin",
        "/usr/bin/sudo",
        "-n",
        "--",
        "/usr/sbin/useradd",
        "--create-home",
        "--skel",
        str(tmp_path / "tests/fixtures/managed-capability/home-skeleton"),
        "--home-dir",
        f"/home/{selected.name}",
        "--user-group",
        "--shell",
        "/usr/sbin/nologin",
        selected.name,
    ).returns(exit_code=status, stdout="actual output\n", stderr="actual diagnostic\n")
    if status:
        with pytest.raises(ValueError, match="command failed"):
            selected.create()
    else:
        selected.create()
    assert selected.observations[0]["status"] == status, (
        "actual command failure was hidden"
    )
    assert selected.observations[0]["stdout"] is None, (
        "discarded output was represented as captured evidence"
    )
    assert selected.observations[0]["stderr"] is None, (
        "discarded stderr was claimed as observed"
    )
    assert selected.observations[0]["output"] == "discarded", (
        "discard policy was omitted"
    )


@pytest.mark.parametrize("outcome", [None, ValueError, KeyboardInterrupt])
def test_capability_cli_never_dispatches_native_after_any_outcome(
    monkeypatch: pytest.MonkeyPatch, outcome: type[BaseException] | None
) -> None:
    """The actual entry-point dispatch stays in capability on success/error/cancel."""
    import installed_lane_run as lane
    import managed_capability as capability

    selected = mock.Mock(side_effect=outcome, return_value=Path("/synthetic"))
    native = mock.Mock(side_effect=AssertionError("native continuation"))
    monkeypatch.setattr(capability, "execute", selected)
    monkeypatch.setattr(lane, "execute", native)
    monkeypatch.setattr(entry.sys, "prefix", str(entry.ROOT / ".venv"))
    previous = os.umask(0o077)
    try:
        if outcome:
            with pytest.raises(outcome):
                entry.main("a" * 40, phase="capability")
        else:
            entry.main("a" * 40, phase="capability")
    finally:
        os.umask(previous)
    selected.assert_called_once()
    native.assert_not_called()


def test_capability_dispatch_retains_real_interpreter_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Synthetic dispatch setup must not weaken the production locked-Python guard."""
    import managed_capability as capability

    selected = mock.Mock(side_effect=AssertionError("unlocked capability execution"))
    monkeypatch.setattr(capability, "execute", selected)
    monkeypatch.setattr(entry.sys, "prefix", "/synthetic/system-python")
    with pytest.raises(ValueError, match="locked project Python"):
        entry.main("a" * 40, phase="capability")
    selected.assert_not_called()


@pytest.mark.parametrize("unit", [False, True], ids=["manager", "service"])
def test_inspection_commands_retain_bounded_raw_streams(
    tmp_path: Path, *, unit: bool
) -> None:
    """Both actual show dispatches select bounded capture rather than discard."""
    execution = mock.Mock(
        return_value=mock.Mock(
            exit_code=0, stdout="raw unit evidence", stderr="warning"
        )
    )
    selected = Commands(tmp_path, "123", "1", uid=50001, execution=execution)
    output = selected.unit("show") if unit else selected.manager("show")
    assert output == "raw unit evidence", "show lost actual raw output"
    assert selected.observations[0]["output"] == "captured", "show selected discard"
    assert selected.observations[0]["stderr"] == "warning", (
        "show lost actual diagnostics"
    )
    execution.assert_called_once()
    assert execution.call_args.args[2] == "capture", "show selected a non-capture port"


def test_exit_only_timeout_keeps_creation_unknown(
    tmp_path: Path,
) -> None:
    """Discarded streams cannot turn a timed-out creation into owned success."""
    discarded = mock.Mock(side_effect=TimeoutError)
    selected = Commands(tmp_path, "123", "1", execution=discarded)
    with pytest.raises(TimeoutError):
        selected.create()
    assert selected.uid is None, "uncertain creation granted ownership"
    assert selected.observations[0]["status"] == "unknown", (
        "timeout became a known exit"
    )
    assert selected.observations[0]["output"] == "discarded", (
        "discard policy was omitted"
    )
    assert selected.observations[0]["stdout"] is None, (
        "timeout invented output evidence"
    )
    assert discarded.call_args.args[2] == "creation", "creation selected another mode"


def test_exit_only_refuses_line_observers_before_creation(
    tmp_path: Path,
) -> None:
    """Discard must share capture's pre-spawn refusal of unbounded line observers."""
    from cuprum import observe

    discarded = mock.Mock(side_effect=AssertionError("observed creation launched"))
    selected = Commands(tmp_path, "123", "1", execution=discarded)
    with (
        observe(lambda _event: None),
        pytest.raises(ValueError, match="unbounded qualification line observer"),
    ):
        selected.create()
    discarded.assert_not_called()
