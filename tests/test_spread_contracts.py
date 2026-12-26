"""The spread searches each claim at every size and believes only all of them."""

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
        How many padding variables each search was given, and the status.
    """
    padding: list[int] = []

    def answer(invocation: Invocation) -> tuple[str, str, int]:
        """Note the padding, and fail the search that has ``fails_at`` variables.

        Returns
        -------
        tuple[str, str, int]
            Standard output, standard error, and the status.
        """
        padding.append(sum(name.startswith("ZZ_") for name in invocation.env))
        assert "CALLERS_OWN" not in invocation.env, "the caller's variable got in"
        fails = len(invocation.env) == fails_at
        message = said if fails else "info: Confirmed over all paths."
        return f"{harness.path}:3: {message}\n", "", 0

    cmd_mox.stub("crosshair").runs(answer)
    cmd_mox.replay()
    return padding, spread.spread((harness,), None).status


def test_every_size_is_searched(
    cmd_mox: CmdMox, harness: report_reader.Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A claim qualifies after one search for each size and no fewer."""
    monkeypatch.setitem(os.environ, "CALLERS_OWN", "set")

    padding, status = _search(cmd_mox, harness, None, "")

    assert status == report_reader.VERIFIED, status
    assert len(set(spread.SIZES)) == 24, spread.SIZES
    assert {6, 82, 67, 79, 83, 87} <= set(spread.SIZES), spread.SIZES
    assert padding == [
        max(0, size - len(spread.runner.environment(""))) for size in spread.SIZES
    ], padding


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

    padding, status = _search(cmd_mox, harness, failing, said)

    assert status == expected, status
    assert len(padding) == 4, padding


def test_an_unknown_claim_is_refused(harness: report_reader.Harness) -> None:
    """A misspelt name must not pass for a claim that qualified."""
    outcome = spread.spread((harness,), ["solo.two"])

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines


def test_a_run_that_searched_nothing_is_not_verified(
    harness: report_reader.Harness, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty choice must not exit as though every claim had qualified."""
    outcome = spread.spread((harness,), [])

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert "no claim chosen" in capsys.readouterr().err, "nothing was said"
