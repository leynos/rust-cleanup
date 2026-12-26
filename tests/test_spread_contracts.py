"""The spread searches each claim at every size and believes only all of them."""

import dataclasses
import os
import typing as typ

import pytest

from scripts import contract_report as report_reader
from scripts import spread_contracts as spread

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox
    from cmd_mox.ipc import Invocation

pytest_plugins = ("tests.crosshair_double",)
pytestmark = [
    pytest.mark.cmd_mox(auto_lifecycle=False),
    pytest.mark.usefixtures("let_the_stub_answer"),
]
HARNESS = 'def one(n):\n    """\n    post: True\n    """\n'
# Written out here, so that a change to the script's sizes is noticed.
SIZES = [*range(6, 83, 4), 67, 79, 83, 87]
DOUBLE = ("CMOX_IPC_SOCKET", "CMOX_IPC_TIMEOUT")


@pytest.fixture
def harness(tmp_path: Path) -> report_reader.Harness:
    """Write a harness of one required claim.

    Returns
    -------
    report_reader.Harness
        The harness.
    """
    path = tmp_path / "solo.py"
    path.write_text(HARNESS, encoding="utf-8")
    once = (report_reader.Expect.CONFIRMED,)
    return report_reader.Harness(path, (report_reader.Target("one", once),))


def _search(
    cmd_mox: CmdMox, harness: report_reader.Harness, fails_at: int | None, said: str
) -> tuple[list[int], int]:
    """Spread the claim against a double that fails at one size.

    Returns
    -------
    tuple[list[int], int]
        How many variables each search received, and the status.
    """
    received: list[int] = []

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """Count the variables, and fail the search that has ``fails_at`` variables.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        received.append(len(invocation.env))
        assert "CALLERS_OWN" not in invocation.env, "the caller's variable got in"
        fails = len(invocation.env) == fails_at
        message = said if fails else "info: Confirmed over all paths."
        # A healthy CrossHair exits 1 for a counterexample and 0 otherwise.
        return f"{harness.path}:3: {message}\n", "", int(": error:" in f": {message}")

    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()
    return received, spread.spread((harness,), None).status


def test_every_size_is_searched(
    cmd_mox: CmdMox, harness: report_reader.Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A claim qualifies after one search for each size and no fewer."""
    monkeypatch.setitem(os.environ, "CALLERS_OWN", "set")
    shipped = len(spread.runner.environment("")) - len(DOUBLE)
    assert shipped == min(SIZES), f"{shipped} variables cannot be made fewer"
    # Leave room for the double's own, so that each size is met exactly.
    monkeypatch.setattr(spread.runner, "PASSED", ("PATH", *DOUBLE))

    received, status = _search(cmd_mox, harness, None, "")

    assert status == report_reader.VERIFIED, status
    assert sorted(received) == sorted(SIZES), received


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("info: Not confirmed.", report_reader.UNVERIFIED),
        ("error: false when calling one(0)", report_reader.REFUTED),
    ],
    ids=["gave up", "counterexample"],
)
def test_a_claim_stops_at_its_first_failure(
    cmd_mox: CmdMox, harness: report_reader.Harness, said: str, expected: int
) -> None:
    """No later size is tried, and the status says what kind of failure it was."""
    failing = spread.SIZES[3]

    received, status = _search(cmd_mox, harness, failing, said)

    assert status == expected, status
    assert len(received) == 4, received


def test_an_unknown_claim_is_refused(harness: report_reader.Harness) -> None:
    """A misspelt name must not pass for a claim that qualified."""
    outcome = spread.spread((harness,), ["solo.two"])

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines


@pytest.mark.parametrize("way", ["no claim named", "no required target"])
def test_a_run_that_searched_nothing_is_not_verified(
    harness: report_reader.Harness, capsys: pytest.CaptureFixture[str], way: str
) -> None:
    """An empty choice must not exit as though every claim had qualified."""
    optional = report_reader.Target("one", (report_reader.Expect.OPTIONAL,))
    unrequired = dataclasses.replace(harness, targets=(optional,))
    named = way == "no claim named"

    outcome = spread.spread((harness if named else unrequired,), [] if named else None)

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert "no claim chosen" in capsys.readouterr().err, "nothing was said"


def test_the_command_takes_no_claim_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An inherited variable must not narrow what is qualified."""
    monkeypatch.setitem(os.environ, "INPUT_CLAIM", "solo.one")
    asked: list[list[str] | None] = []

    def note(_harnesses: object, claims: list[str] | None) -> spread.runner.Outcome:
        """Record the choice of claims.

        Returns
        -------
        spread.runner.Outcome
            A clean result.
        """
        asked.append(claims)
        return spread.runner.Outcome(report_reader.VERIFIED, ())

    monkeypatch.setattr(spread, "spread", note)
    for arguments in ([], ["--claim", "solo.one"]):
        with pytest.raises(SystemExit):
            spread.app(arguments)

    assert asked == [None, ["solo.one"]], asked
