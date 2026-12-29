"""Exercise fixed commands, actual local primitives and injected fault histories.

Only the live pidfd test reads this pytest process. Ordinary temporary files
stand in for cgroup events in population/identity tests. The lifecycle rig is
explicitly injected; no test creates an account or starts a user manager.
None of these controls substitutes for the actual hosted fixture witness.
"""

import collections.abc as cabc
import contextlib
import copy
import json
import os
import pwd
import types
from pathlib import Path
from unittest import mock

import managed_capability_fixture as fixture
import managed_capability_lifetime as lifetime
import pytest
import pytest_bdd
from managed_capability_commands import Commands

FIXTURES = Path(__file__).parent / "fixtures/managed-capability"


@pytest.mark.parametrize("lost", [False, True])
def test_account_collision_or_lost_create_does_not_grant_ownership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, lost: bool
) -> None:
    """An existing name or uncertain creation must not adopt a later account."""
    selected = Commands(tmp_path, "123", "1")
    initial = (
        [] if lost else [types.SimpleNamespace(pw_name=selected.name, pw_uid=50001)]
    )
    monkeypatch.setattr(fixture.pwd, "getpwall", lambda: initial)
    monkeypatch.setattr(fixture.grp, "getgrall", lambda: [])
    # This fault history concerns creation, not the host's existing home names.
    absent = {
        f"/home/{selected.name}": False,
        f"/var/lib/systemd/linger/{selected.name}": False,
    }
    monkeypatch.setattr(fixture.os.path, "lexists", absent.__getitem__)
    creation = mock.Mock(
        side_effect=TimeoutError if lost else AssertionError("collision adopted")
    )
    monkeypatch.setattr(Commands, "create", creation)
    lookup = mock.Mock(side_effect=AssertionError("unknown creation adopted"))
    monkeypatch.setattr(fixture.pwd, "getpwnam", lookup)
    with pytest.raises(TimeoutError if lost else ValueError):
        fixture._account(selected)
    lookup.assert_not_called()
    assert creation.call_count == int(lost), "the selected creation fault was skipped"
    assert selected.uid is None, "uncertain creation granted account ownership"


def test_live_original_pidfd_reads_this_owned_process() -> None:
    """A real local pidfd is live, with the actual UID/start/cgroup observations."""
    pid = os.getpid()
    membership = Path("/proc/self/cgroup").read_text(encoding="utf-8").strip()[3:]
    unit = {
        "MainPID": str(pid),
        "InvocationID": "1" * 32,
        "ControlGroup": membership,
        "ActiveState": "active",
    }
    with contextlib.ExitStack() as stack:
        descriptor, observed = fixture._process(stack, unit, os.getuid())
        assert observed["pid"] == pid, "real original PID was lost"
        assert observed["pidfd_checks"][0]["events"] == [], (
            "live original process appeared retired"
        )
        assert not fixture._poll(descriptor), (
            "a stop-free test process was called retired"
        )


@pytest.mark.parametrize("owner", ["current", "different-uid", "different-gid"])
def test_created_home_requires_actual_owner(tmp_path: Path, owner: str) -> None:
    """Actual directory ownership must match the account, not only its pathname."""
    info = tmp_path.stat()
    uid = info.st_uid + (owner == "different-uid")
    gid = info.st_gid + (owner == "different-gid")
    account = pwd.struct_passwd((
        "synthetic",
        "x",
        uid,
        gid,
        "",
        str(tmp_path),
        "/usr/sbin/nologin",
    ))
    if owner == "current":
        observed = fixture._home(account)
        assert observed["inode"] == info.st_ino, (
            "home identity did not use the actual directory"
        )
    else:
        with pytest.raises(ValueError, match="private home identity"):
            fixture._home(account)


def test_recovery_attempts_every_action_after_command_errors() -> None:
    """One failed recovery action cannot hide another still-owned stop obligation."""
    selected = mock.Mock(spec=Commands)
    selected.unit = mock.Mock(side_effect=RuntimeError("unit deadline"))
    selected.manager = mock.Mock(side_effect=OSError("manager unavailable"))
    selected.linger = mock.Mock(side_effect=ValueError("linger unavailable"))
    receipt = {"service_start_attempted": True}
    lifetime._recover(selected, receipt)
    assert selected.unit.call_args_list == [
        mock.call("stop"),
        mock.call("stop-slice"),
    ], "recovery omitted the owned service or slice"
    selected.manager.assert_called_once_with("stop")
    selected.linger.assert_called_once_with(enabled=False)
    assert receipt["recovery"] == [
        "RuntimeError",
        "RuntimeError",
        "OSError",
        "ValueError",
    ], "recovery omitted an action"


def test_replaced_directory_is_preserved_as_unknown(tmp_path: Path) -> None:
    """Actual directory substitution fails original-name validation without removal."""
    owned, saved = tmp_path / "owned", tmp_path / "saved"
    owned.mkdir()
    info = owned.stat()
    observed = {"path": str(owned), "device": info.st_dev, "inode": info.st_ino}
    owned.rename(saved)
    owned.mkdir()
    marker = owned / "protected"
    marker.write_text("replacement")
    with pytest.raises(ValueError, match="replaced fixture"):
        fixture._same_scope(observed)
    assert marker.read_text(encoding="utf-8") == "replacement", (
        "replacement material was changed"
    )
    assert saved.is_dir(), "original directory was removed"


class Rig:
    """Inject one directed lifecycle fault while retaining the real controller order."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, failure: str | None) -> None:
        """Install explicit fake service observations and one-shot failure actions."""
        self.failure, self.fired, self.events = failure, False, []
        self.reference = json.loads(
            (FIXTURES / "result.json").read_text(encoding="utf-8")
        )
        self.commands = mock.Mock(spec=Commands)
        self.commands.name = self.reference["account"]["name"]
        self.commands.uid = self.reference["account"]["uid"]
        self.shows, self.unit_shows, self.processes, self.scopes, self.empties = (
            0,
            0,
            0,
            0,
            0,
        )
        self.commands.linger = mock.Mock(
            side_effect=lambda *, enabled: self.step("enable" if enabled else "disable")
        )
        self.commands.manager = mock.Mock(side_effect=self.manager)
        self.commands.unit = mock.Mock(side_effect=self.unit)
        monkeypatch.setattr(
            fixture, "_account", lambda _: copy.deepcopy(self.reference["account"])
        )
        monkeypatch.setattr(
            lifetime,
            "observe",
            lambda _: copy.deepcopy(self.reference["resources"]["home"]),
        )
        monkeypatch.setattr(fixture, "_process", self.process)
        monkeypatch.setattr(fixture, "_scope", self.scope)
        monkeypatch.setattr(
            fixture,
            "_poll",
            lambda fd, *_, **__: (
                self.step("manager-exit" if fd == 1 else "service-exit") or True
            ),
        )
        monkeypatch.setattr(fixture, "_empty", self.empty)
        monkeypatch.setattr(fixture, "_same_scope", lambda _: None)
        monkeypatch.setattr(
            fixture, "_linger_absent", lambda _: self.step("linger-absent")
        )

    def step(self, name: str) -> None:
        """Raise only the selected first fault, allowing recovery to be observed.

        Raises
        ------
        ValueError
            On the selected one-shot injected fault.
        """
        self.events.append(name)
        if self.failure == name and not self.fired:
            self.fired = True
            raise ValueError("injected " + name)

    def manager(self, action: str) -> str:
        """Report the injected original manager or stopped state.

        Returns
        -------
        str
            Explicit synthetic property text, never an actual service query.
        """
        if action == "show":
            self.shows += 1
            self.step("manager-show" + str(self.shows))
            values = (
                self.reference["manager"]["unit"]
                if self.shows == 1
                else {
                    "MainPID": "0",
                    "InvocationID": "",
                    "ControlGroup": "",
                    "ActiveState": "inactive",
                }
            )
            return "".join(key + "=" + value + "\n" for key, value in values.items())
        self.step("manager-" + action)
        return ""

    def unit(self, action: str) -> str:
        """Observe the fixed injected service action and its selected failure.

        Returns
        -------
        str
            Synthetic property output for show, otherwise an empty response.
        """
        if action == "show":
            self.unit_shows += 1
            self.step("unit-show" + str(self.unit_shows))
            return "".join(
                key + "=" + value + "\n"
                for key, value in self.reference["service"]["unit"].items()
            )
        self.step("unit-" + action)
        return ""

    def process(self, *_: object) -> tuple[int, dict]:
        """Supply an injected held task without opening a descriptor.

        Returns
        -------
        tuple
            A rig-local identifier and labelled synthetic observations.
        """
        self.processes += 1
        self.step("process" + str(self.processes))
        return self.processes, copy.deepcopy(
            self.reference["manager" if self.processes == 1 else "service"]
        )

    def scope(self, *_: object) -> tuple[int, dict]:
        """Supply only a labelled synthetic scope for controller ordering tests.

        Returns
        -------
        tuple
            A rig-local identifier and the selected synthetic scope record.
        """
        self.scopes += 1
        self.step("scope" + str(self.scopes))
        return self.scopes, copy.deepcopy(
            self.reference["scopes"][[2, 0, 1][self.scopes - 1]]
        )

    def empty(self, _: object) -> None:
        """Withhold the selected retirement observation even after successful stops."""
        self.empties += 1
        self.step("empty" + str(self.empties))


@pytest.mark.parametrize(
    "failure",
    [
        "enable",
        "manager-start",
        "manager-show1",
        "process1",
        "scope1",
        "unit-start",
        "unit-show1",
        "process2",
        "scope2",
        "scope3",
        "unit-show2",
        "unit-stop",
        "unit-stop-slice",
        "service-exit",
        "empty1",
        "manager-stop",
        "disable",
        "manager-show2",
        "manager-exit",
        "linger-absent",
        "empty2",
    ],
)
def test_each_uncertain_lifecycle_stage_recovers_without_success(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Each failure preserves the failed state and attempts every owned stop."""
    rig, receipt = Rig(monkeypatch, failure), {}
    with pytest.raises(ValueError, match="injected"):
        lifetime.execute(rig.commands, receipt)
    assert rig.fired, "negative control never reached its defective history"
    assert "retirement" not in receipt, "failed original retirement became success"
    assert rig.events[-2:] == ["manager-stop", "disable"], (
        "recovery omitted owned actions"
    )
    assert len(receipt["recovery"]) in {2, 4}, "recovery did not retain its outcomes"


def test_positive_lifecycle_reaches_verified_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The injected positive control actually reaches every final observation."""
    rig, receipt = Rig(monkeypatch, None), {}
    lifetime.execute(rig.commands, receipt)
    assert all(receipt["retirement"].values()), "positive finalization did not run"
    assert rig.events[-3:] == ["manager-exit", "linger-absent", "empty2"], (
        "final evidence was not rechecked"
    )
    assert "recovery" not in receipt, "successful fixture required error recovery"


@pytest_bdd.scenario(
    "features/managed_capability.feature", "A returned stop is insufficient"
)
def test_returned_stop_is_not_retirement() -> None:
    """Run the behavioural withheld-population negative control."""


@pytest_bdd.given(
    "an owned ordinary events fixture still reports populated",
    target_fixture="held_scope",
)
def held_scope(tmp_path: Path) -> cabc.Iterator[tuple[int, dict]]:
    """Hold a real temporary file, explicitly standing in for kernel events.

    Yields
    ------
    tuple
        Its original descriptor and actual directory identity.
    """
    path = tmp_path / "events"
    path.write_text("populated 1\n")
    info = tmp_path.stat()
    descriptor = os.open(path, os.O_RDONLY)
    try:
        yield (
            descriptor,
            {"path": str(tmp_path), "device": info.st_dev, "inode": info.st_ino},
        )
    finally:
        os.close(descriptor)


@pytest_bdd.when(
    "retirement is checked after a reported successful stop", target_fixture="refusal"
)
def check_retirement(held_scope: tuple[int, dict]) -> pytest.ExceptionInfo[ValueError]:
    """Call the real population guard without changing the original held file.

    Returns
    -------
    pytest.ExceptionInfo
        The actual refusal; a vacuous success fails this step immediately.
    """
    with pytest.raises(ValueError, match="boundary not retired") as error:
        fixture._empty([held_scope])
    return error


@pytest_bdd.then("capability remains unqualified by the actual population guard")
def assert_refused(refusal: pytest.ExceptionInfo[ValueError]) -> None:
    """Require the non-vacuous refusal, without claiming a real cgroup witness."""
    refusal.match(r"^fixture boundary not retired$")
