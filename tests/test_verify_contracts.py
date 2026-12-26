"""The symbolic verification runner must never pass what it did not verify.

CrossHair exits 0 for a claim it could not confirm, for one whose precondition
it could not meet, and for a target it skipped, and exits 1 both for a
counterexample and for its own crash. Each report below is in the shape
crosshair-tool 0.0.118 prints.
"""

import dataclasses
import json
import time
import typing as typ

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scripts import contract_report as report_reader
from scripts import verify_contracts as runner

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from cmd_mox import CmdMox
    from cmd_mox.ipc import Invocation

# The double is armed by hand, after it has been told what to answer.
pytestmark = pytest.mark.cmd_mox(auto_lifecycle=False)
HARNESS = '''"""A harness."""


def held(usage: int) -> int:
    """Hold.

    post: __return__ == usage
    post: __return__ >= usage
    """
    return usage


def control(usage: int) -> int:
    """Refute.

    pre: usage == 0
    post: __return__ != usage
    """
    return usage
'''
FIRST, SECOND, PRE, CONTROL = 7, 8, 16, 17
TARGETS = (
    report_reader.Target(
        "held", (report_reader.Expect.CONFIRMED, report_reader.Expect.CONFIRMED)
    ),
    report_reader.Target("control", (report_reader.Expect.REFUTED,)),
)
CONFIRMED = "info: Confirmed over all paths."
NOT_CONFIRMED = "info: Not confirmed."
UNMET = "info: Unable to meet precondition."
REFUTED = "error: false when calling control(0) (which returns 0)"
CRASHED = "crosshair.util.CrossHairInternal: Attempted to assert a concrete boolean"


def _listing(*, checked: cabc.Sequence[str] = ("held", "control")) -> str:
    """Write a CrossHair target list.

    Returns
    -------
    str
        The JSON text of the list.
    """
    targets = [
        {"name": f"demo.{name}", "checked": name in checked, "reason": ""}
        for name in ("held", "control", "_helper")
    ]
    return json.dumps({"targets": targets})


def _printed(path: Path, **lines: str) -> str:
    """Write a CrossHair report for the sample harness.

    Returns
    -------
    str
        One line per claim that has a message.
    """
    messages = {"first": CONFIRMED, "second": CONFIRMED, "control": REFUTED} | lines
    numbers = {"first": FIRST, "second": SECOND, "control": CONTROL}
    return "".join(
        f"{path}:{numbers[key]}: {message}\n"
        for key, message in messages.items()
        if message
    )


@pytest.fixture
def harness(tmp_path: Path) -> report_reader.Harness:
    """Write a two-target harness to a temporary directory.

    Returns
    -------
    report_reader.Harness
        The harness and what each of its claims must come to.
    """
    path = tmp_path / "demo.py"
    path.write_text(HARNESS, encoding="utf-8")
    return report_reader.Harness(path, TARGETS)


def _run_against(
    cmd_mox: CmdMox,
    harness: report_reader.Harness,
    answer: cabc.Callable[[Invocation], tuple[str, str, int]],
    limits: runner.Limits | None = None,
) -> runner.Outcome:
    """Run the runner with ``crosshair`` replaced by ``answer``.

    Returns
    -------
    runner.Outcome
        The status and lines the run produced.
    """
    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()
    return runner.verify((harness,), limits or runner.Limits())


def _share(printed: str, name: str) -> str:
    """Keep of a whole-module report what a process for ``name`` would print.

    Returns
    -------
    str
        The report without the other target's lines.
    """
    others = (CONTROL, PRE) if name == "demo.held" else (FIRST, SECOND)
    return "".join(
        line
        for line in printed.splitlines(keepends=True)
        if not any(f".py:{number}:" in line for number in others)
    )


def _verify(
    cmd_mox: CmdMox,
    harness: report_reader.Harness,
    printed: tuple[int, str, str],
    *,
    listing: str | None = None,
) -> runner.Outcome:
    """Run the runner against a scripted CrossHair.

    Returns
    -------
    runner.Outcome
        The status and lines the run produced.
    """
    status, stdout, stderr = printed
    listed = _listing() if listing is None else listing

    def scripted(invocation: Invocation) -> tuple[str, str, int]:
        """Answer as CrossHair would.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and status.
        """
        if "--list_targets" in invocation.args:
            return listed, "", 0
        return _share(stdout, invocation.args[-1]), stderr, status

    outcome = _run_against(cmd_mox, harness, scripted)
    cmd_mox.verify()
    return outcome


def test_all_confirmed_with_refuted_control_succeeds(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """The only shape of report that is a success."""
    outcome = _verify(cmd_mox, harness, (1, _printed(harness.path), ""))

    assert outcome.status == report_reader.VERIFIED, outcome.lines


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        pytest.param({"second": NOT_CONFIRMED}, 2, id="not-confirmed"),
        pytest.param({"second": UNMET}, 2, id="precondition-unmet"),
        pytest.param({"second": ""}, 2, id="no-report"),
        pytest.param({"second": REFUTED}, 1, id="refuted"),
        pytest.param({"control": CONFIRMED}, 2, id="control-confirmed"),
        pytest.param({"second": "info: Something new."}, 2, id="unknown-message"),
        pytest.param(
            {"second": "error: TypeError: bad when calling held(0)"},
            2,
            id="harness-error",
        ),
    ],
)
def test_any_other_report_fails(
    cmd_mox: CmdMox,
    harness: report_reader.Harness,
    changes: dict[str, str],
    status: int,
) -> None:
    """One claim short of confirmed is never a pass."""
    outcome = _verify(cmd_mox, harness, (1, _printed(harness.path, **changes), ""))

    assert outcome.status == status, outcome.lines
    assert not any("target" in line for line in outcome.lines), "failed early"


@pytest.mark.parametrize(
    "printed",
    [
        pytest.param((1, "", f"Traceback\n{CRASHED}\n"), id="crash-exits-one"),
        pytest.param((2, "", "Could not import your code:\n"), id="import-failure"),
        pytest.param((0, "WARNING: Targets found, but none.\n", ""), id="nothing"),
    ],
)
def test_a_tool_failure_is_not_a_counterexample(
    cmd_mox: CmdMox, harness: report_reader.Harness, printed: tuple[int, str, str]
) -> None:
    """A broken run is reported as unverified, whatever status it exits with."""
    outcome = _verify(cmd_mox, harness, printed)

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines


def test_a_skipped_target_fails_and_is_named(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """CrossHair says nothing of a target it cannot read the types of."""
    listing = _listing(checked=("control",))

    outcome = _verify(
        cmd_mox, harness, (1, _printed(harness.path), ""), listing=listing
    )

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert any("held" in line and "skipped" in line for line in outcome.lines), (
        outcome.lines
    )


def test_an_optional_claim_may_stay_unconfirmed_but_not_be_refuted(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """A claim not required is printed as unverified, never as confirmed."""
    held = report_reader.Target(
        "held", (report_reader.Expect.CONFIRMED, report_reader.Expect.OPTIONAL)
    )
    optional = dataclasses.replace(harness, targets=(held, TARGETS[1]))

    outcome = _verify(
        cmd_mox, optional, (1, _printed(harness.path, second=NOT_CONFIRMED), "")
    )

    assert outcome.status == report_reader.VERIFIED, outcome.lines
    assert any("not verified" in line for line in outcome.lines), outcome.lines


def test_an_unmet_precondition_is_read_at_its_own_line(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """CrossHair names the precondition, not the claim it left unreached."""
    control = report_reader.Target("control", (report_reader.Expect.UNMET,))
    unmet = dataclasses.replace(harness, targets=(TARGETS[0], control))
    printed = _printed(harness.path, control="") + f"{harness.path}:{PRE}: {UNMET}\n"

    outcome = _verify(cmd_mox, unmet, (0, printed, ""))

    assert outcome.status == report_reader.VERIFIED, outcome.lines


def test_a_required_claim_left_unreached_fails(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """Reading an unmet precondition must not turn it into a pass."""
    printed = _printed(harness.path, control="") + f"{harness.path}:{PRE}: {UNMET}\n"

    outcome = _verify(cmd_mox, harness, (0, printed, ""))

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert any("precondition unmet" in line for line in outcome.lines), outcome.lines


def test_a_claim_count_that_drifts_from_the_harness_fails(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """A removed postcondition must not pass unnoticed."""
    held = report_reader.Target("held", (report_reader.Expect.CONFIRMED,) * 3)
    drifted = dataclasses.replace(harness, targets=(held, TARGETS[1]))

    outcome = _verify(cmd_mox, drifted, (1, _printed(harness.path), ""))

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines


def test_each_target_is_searched_on_its_own(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """One claim's search changes the next one's in the same CrossHair process."""
    asked: list[str] = []

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """List the targets, or confirm whatever is searched.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        if "--list_targets" in invocation.args:
            return _listing(), "", 0
        asked.append(invocation.args[-1])
        return _share(_printed(harness.path), asked[-1]), "", 1

    _run_against(cmd_mox, harness, answer)

    assert asked == ["demo.held", "demo.control"], asked


@settings(max_examples=60)
@given(
    verdicts=st.lists(
        st.sampled_from(list(report_reader.Verdict)), min_size=2, max_size=2
    )
)
def test_success_needs_every_required_claim_confirmed(
    verdicts: list[report_reader.Verdict],
) -> None:
    """No mixture of verdicts passes unless all required ones are confirmed."""
    claims = [(report_reader.Expect.CONFIRMED, verdict) for verdict in verdicts]

    status = report_reader.status_of(claims)

    assert (status == report_reader.VERIFIED) is (
        verdicts == [report_reader.Verdict.CONFIRMED] * 2
    ), f"{verdicts!r} gave {status}"


def test_a_hung_search_stops_at_the_wall_clock_limit(
    cmd_mox: CmdMox, harness: report_reader.Harness
) -> None:
    """Budgets count CPU seconds, so only the runner can end a stuck solver."""

    def hang(_invocation: Invocation) -> tuple[str, str, int]:
        """Outlast the limit, as a stuck solver would.

        Returns
        -------
        tuple[str, str, int]
            An empty answer, too late.
        """
        time.sleep(3)
        return "", "", 0

    outcome = _run_against(cmd_mox, harness, hang, runner.Limits(module=0.5))

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert any("wall-clock" in line for line in outcome.lines), outcome.lines


@pytest.mark.parametrize(
    "case",
    [(None, 0.0, "wall-clock"), ("", 60.0, "could not start")],
    ids=["spent run limit", "no crosshair"],
)
def test_a_search_that_cannot_start_is_not_verified(
    harness: report_reader.Harness,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str | None, float, str],
) -> None:
    """Nothing was verified, and nothing was refuted either."""
    path, run_limit, reason = case
    if path is not None:
        monkeypatch.setenv("PATH", path)

    outcome = runner.verify((harness,), runner.Limits(run=run_limit))

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert any(reason in line for line in outcome.lines), outcome.lines
