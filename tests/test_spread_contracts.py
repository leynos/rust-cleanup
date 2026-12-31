"""The spread searches each claim at every size and believes only all of them.

These cover ``scripts/spread_contracts.py``, with ``crosshair`` doubled as in
``tests/crosshair_double.py``, and how ``make spread-contracts`` passes it a
claim.
"""

import dataclasses
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - drives make's dry run.
import typing as typ

import pytest

from scripts import contract_report as report_reader
from scripts import contract_source as contracts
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
def harness(tmp_path: Path) -> contracts.Harness:
    """Write a harness of one required claim.

    Returns
    -------
    contracts.Harness
        The harness.
    """
    path = tmp_path / "solo.py"
    path.write_text(HARNESS, encoding="utf-8")
    once = (contracts.Expect.CONFIRMED,)
    return contracts.Harness(path, (contracts.Target("one", once),))


def _search(
    cmd_mox: CmdMox, harness: contracts.Harness, fails_at: int | None, said: str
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
    cmd_mox: CmdMox, harness: contracts.Harness, monkeypatch: pytest.MonkeyPatch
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
    cmd_mox: CmdMox, harness: contracts.Harness, said: str, expected: int
) -> None:
    """No later size is tried, and the status says what kind of failure it was."""
    failing = spread.SIZES[3]

    received, status = _search(cmd_mox, harness, failing, said)

    assert status == expected, status
    assert len(received) == 4, received


@pytest.mark.parametrize(
    "content", [None, b"def broken(", b"\xff", b"def another(): pass"]
)
def test_a_broken_harness_cannot_qualify(
    harness: contracts.Harness, content: bytes | None
) -> None:
    """A missing, malformed or undecodable source fails before a search."""
    if content is None:
        harness.path.unlink()
    else:
        harness.path.write_bytes(content)

    outcome = spread.spread((harness,), None)

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    expected = (
        "claim count" if content == b"def another(): pass" else "cannot read harness"
    )
    assert expected in outcome.lines[0], outcome.lines


def test_an_unknown_claim_is_refused(harness: contracts.Harness) -> None:
    """A misspelt name must not pass for a claim that qualified."""
    outcome = spread.spread((harness,), ["solo.two"])

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines


@pytest.mark.parametrize("way", ["no claim named", "no required target"])
def test_a_run_that_searched_nothing_is_not_verified(
    harness: contracts.Harness, capsys: pytest.CaptureFixture[str], way: str
) -> None:
    """An empty choice must not exit as though every claim had qualified."""
    optional = contracts.Target("one", (contracts.Expect.OPTIONAL,))
    unrequired = dataclasses.replace(harness, targets=(optional,))
    named = way == "no claim named"

    outcome = spread.spread((harness if named else unrequired,), [] if named else None)

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert "no claim chosen" in capsys.readouterr().err, "nothing was said"


def test_the_command_says_what_it_did(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No inherited claim is taken, and a narrowed run is not read as a whole one."""
    one = "pressure_contracts.critical_is_held"
    monkeypatch.setitem(os.environ, "INPUT_CLAIM", one)
    asked: list[list[str] | None] = []

    codes = {True: report_reader.VERIFIED, False: report_reader.REFUTED}

    monkeypatch.setattr(
        spread,
        "spread",
        lambda _, claims: (
            asked.append(claims) or spread.runner.Outcome(codes[claims is None], ())
        ),
    )
    said = []
    for arguments in ([], ["--claim", one]):
        with pytest.raises(SystemExit):
            spread.app(arguments)
        said.append(capsys.readouterr().out.splitlines())

    total = len(spread.required_claims(spread.runner.MANIFEST))
    assert asked == [None, [one]], asked
    assert said[0][-1] == "qualified", said[0]
    assert said[1][-1] == f"REFUTED (partial run: 1 of {total} claims)", said[1]
    assert said[0][0].startswith("Python "), said[0]
    assert "crosshair-tool 0." in said[0][0], said[0]


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_takes_a_claim_from_its_command_line_only() -> None:
    """Make imports the caller's variables, and an inherited one must not narrow."""
    env = {k: v for k, v in os.environ.items() if k != "MAKEFLAGS"} | {"CLAIM": "a.b"}
    planned = [
        subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed words.
            ["make", "-n", "spread-contracts", *given],  # ruff: ignore[start-process-with-partial-path] - make comes from PATH.
            cwd=spread.runner.ROOT,
            check=True,
            capture_output=True,
            env=env,
            text=True,
        ).stdout
        for given in ((), ("CLAIM=c.d",))
    ]

    assert "--claim" not in planned[0], planned[0]
    assert '--claim "c.d"' in planned[1], planned[1]
