"""One target's search must neither hide another's result nor speak for it.

Each target has a CrossHair process to itself, so a process can fail, or hang,
beside others that found something.
"""

import dataclasses
import json
import os
import time
import typing as typ

import pytest

from scripts import contract_report as report_reader
from scripts import verify_contracts as runner

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox
    from cmd_mox.ipc import Invocation

# The double is armed by hand, after it has been told what to answer.
pytest_plugins = ("tests.crosshair_double",)
pytestmark = [
    pytest.mark.cmd_mox(auto_lifecycle=False),
    pytest.mark.usefixtures("let_the_stub_answer"),
]
NAMES = ("one", "two", "three")
TRIO = "".join(
    f'''def {name}(usage: int) -> int:
    """Claim.

    post: __return__ == usage
    """
    return usage


'''
    for name in NAMES
)
CONFIRMED = "info: Confirmed over all paths."
REFUTED = "error: false when calling one(0) (which returns 1)"
# What the second target's process does instead of reporting.
FAILURES = {
    "exits two": ("", "Could not import your code:", 2),
    "killed": ("", "", 137),
    "crashes": ("", "Traceback\ncrosshair.util.CrossHairInternal\n", 1),
    "says nothing": ("", "", 0),
    "hangs": None,
}


@pytest.fixture
def trio(tmp_path: Path) -> report_reader.Harness:
    """Write a harness of three targets, each with one required claim.

    Returns
    -------
    report_reader.Harness
        The harness.
    """
    path = tmp_path / "trio.py"
    path.write_text(TRIO, encoding="utf-8")
    once = (report_reader.Expect.CONFIRMED,)
    return report_reader.Harness(
        path, tuple(report_reader.Target(name, once) for name in NAMES)
    )


def _line(harness: report_reader.Harness, name: str, message: str) -> str:
    """Write what CrossHair prints about the claim of ``name``.

    Returns
    -------
    str
        One report line.
    """
    number = report_reader.claim_lines(harness.path)[name][0]
    return f"{harness.path}:{number}: {message}\n"


def _listing() -> str:
    """Write the CrossHair target list.

    Returns
    -------
    str
        The JSON text of the list.
    """
    return json.dumps({
        "targets": [{"name": f"trio.{name}", "checked": True} for name in NAMES]
    })


@pytest.mark.parametrize("failure", FAILURES)
@pytest.mark.parametrize("refuted", [True, False], ids=["refuted", "confirmed"])
def test_a_failing_target_hides_no_other(
    cmd_mox: CmdMox, trio: report_reader.Harness, failure: str, *, refuted: bool
) -> None:
    """Every target is tried, and a counterexample outranks what went unverified."""

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """Answer for the target asked, and fail as told for the second.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        if "--list_targets" in invocation.args:
            return _listing(), "", 0
        name = invocation.args[-1].removeprefix("trio.")
        if name != "two":
            message = REFUTED if refuted and name == "one" else CONFIRMED
            return _line(trio, name, message), "", int(message == REFUTED)
        if FAILURES[failure] is None:
            time.sleep(6)
        return FAILURES[failure] or ("", "", 0)

    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()

    outcome = runner.verify((trio,), runner.Limits(module=4.0))

    text = "\n".join(outcome.lines)
    assert outcome.status == (1 if refuted else 2), text
    assert f"{'refuted' if refuted else 'confirmed'}: trio.one" in text, text
    assert "confirmed: trio.two" not in text, text
    last = "not verified: trio.three" if failure == "hangs" else "confirmed: trio.three"
    assert last in text, text


def test_each_target_is_searched_on_its_own_with_the_path_limit(
    cmd_mox: CmdMox, trio: report_reader.Harness
) -> None:
    """One process a target, and Z3 given longer than the default allows it.

    The default gives a query about four wall-clock seconds, which a loaded
    machine can spend.
    """
    commands: list[list[str]] = []

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """List the targets, or confirm whatever is searched.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        commands.append(invocation.args)
        if "--list_targets" in invocation.args:
            return _listing(), "", 0
        name = invocation.args[-1].removeprefix("trio.")
        return _line(trio, name, CONFIRMED), "", 0

    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()

    runner.verify((trio,), runner.Limits())

    asked = [command[-1] for command in commands[1:]]
    assert asked == ["trio.one", "trio.two", "trio.three"], commands
    assert all("--per_path_timeout=30" in command for command in commands), commands


def test_a_counterexample_outranks_an_unverified_module(
    cmd_mox: CmdMox, trio: report_reader.Harness
) -> None:
    """A later module that cannot be searched does not hide an earlier refutation."""
    drifted = dataclasses.replace(trio, targets=trio.targets[:1])

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """List the targets, or refute whichever claim is searched.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        if "--list_targets" in invocation.args:
            return _listing(), "", 0
        name = invocation.args[-1].removeprefix("trio.")
        return _line(trio, name, REFUTED), "", 1

    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()

    outcome = runner.verify((trio, drifted), runner.Limits())

    assert outcome.status == report_reader.REFUTED, outcome.lines


@pytest.mark.parametrize(
    "case",
    [("two", 1), (None, -9)],
    ids=["another's line", "killed by a signal"],
)
def test_a_process_is_heard_only_about_its_own_target(
    trio: report_reader.Harness, case: tuple[str | None, int]
) -> None:
    """Evidence about one target cannot come from another's search."""
    about, status = case
    printed = _line(trio, about, CONFIRMED) if about else ""

    with pytest.raises(report_reader.UnverifiedError):
        report_reader.read_report(trio, "one", (status, printed, ""))


def test_a_search_does_not_inherit_the_callers_environment(
    cmd_mox: CmdMox,
    trio: report_reader.Harness,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every caller gives CrossHair the same variables, whatever their own are.

    How many there are has decided whether a claim was confirmed.
    """
    monkeypatch.setitem(os.environ, "CALLERS_OWN", "1")
    seen: list[set[str]] = []

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """List the targets, or confirm whatever is searched.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        seen.append({n for n in invocation.env if not n.startswith("CMOX_")})
        if "--list_targets" in invocation.args:
            return _listing(), "", 0
        name = invocation.args[-1].removeprefix("trio.")
        return _line(trio, name, CONFIRMED), "", 0

    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()

    outcome = runner.verify((trio,), runner.Limits())

    assert outcome.status == 0, outcome.lines
    allowed = {"PATH", "HOME", "TMPDIR", "LANG", "PYTHONHASHSEED", "PYTHONPATH"}
    assert seen == [allowed] * 4, seen


@pytest.mark.parametrize(
    ("status", "message", "stderr"),
    [
        (1, CONFIRMED, ""),
        (0, REFUTED, ""),
        (1, "", ""),
        (0, CONFIRMED, "Z3 gave up"),
        (1, REFUTED, "crosshair.util.CrossHairInternal"),
    ],
    ids=[
        "1 unexplained",
        "0 with a counterexample",
        "1 and silent",
        "noise beside a confirmation",
        "noise beside a counterexample",
    ],
)
def test_a_report_must_agree_with_how_the_process_ended(
    trio: report_reader.Harness, status: int, message: str, stderr: str
) -> None:
    """A healthy CrossHair is silent on stderr and exits 1 only to refute."""
    printed = _line(trio, "one", message) if message else ""

    with pytest.raises(report_reader.UnverifiedError):
        report_reader.read_report(trio, "one", (status, printed, stderr))
