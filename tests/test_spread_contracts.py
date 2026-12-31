"""The spread searches each claim at every size and believes only all of them.

These cover ``scripts/spread_contracts.py``, with ``crosshair`` doubled as in
``tests/crosshair_double.py``, and how ``make spread-contracts`` passes it a
claim.
"""

import dataclasses
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - drives make's dry run.
import types
import typing as typ

import pytest

from scripts import contract_manifest, contract_search, crosshair_process
from scripts import contract_report as report_reader
from scripts import contract_source as contracts
from scripts import spread_contracts as spread
from tests.crosshair_double import stubbed_launch

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cmd_mox import CmdMox
    from cmd_mox.ipc import Invocation
    from cuprum import CommandResult, SafeCmd

pytestmark = pytest.mark.cmd_mox(auto_lifecycle=False)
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
    cmd_mox: CmdMox,
    harness: contracts.Harness,
    failure: tuple[int | None, str],
    launch: crosshair_process.Launch | None = None,
) -> tuple[list[int], int]:
    """Spread the claim against a double that fails at one size.

    Returns
    -------
    tuple[list[int], int]
        How many variables each search received, and the status.
    """
    fails_at, said = failure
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
    launch = launch or stubbed_launch()
    return received, spread.spread((harness,), None, launch).status


def test_every_size_is_searched(
    cmd_mox: CmdMox, harness: contracts.Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A claim qualifies after one search for each size and no fewer."""
    monkeypatch.setitem(os.environ, "CALLERS_OWN", "set")
    shipped = len(contract_search.environment("", stubbed_launch())) - len(DOUBLE)
    assert shipped == min(SIZES), f"{shipped} variables cannot be made fewer"
    # Leave room for the double's own, so that each size is met exactly.
    launch = crosshair_process.Launch(scripts=None, passed=("PATH", *DOUBLE))

    received, status = _search(cmd_mox, harness, (None, ""), launch)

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

    received, status = _search(cmd_mox, harness, (failing, said))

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


def test_a_run_that_names_no_claim_searches_every_required_one() -> None:
    """Qualifying one claim must not pass for qualifying them all."""
    searched: list[str] = []

    def silent(command: SafeCmd, **_: object) -> CommandResult:
        """Note the claim asked for and report nothing, which ends its search.

        Returns
        -------
        CommandResult
            A search that printed nothing.
        """
        searched.append(command.argv_with_program[-1])
        result = types.SimpleNamespace(exit_code=0, stdout="", stderr="")
        return typ.cast("CommandResult", result)

    launch = crosshair_process.Launch(run=silent)

    outcome = spread.spread(contract_manifest.MANIFEST, None, launch)

    expected = sorted(
        f"{module.path.stem}.{target.function}"
        for module in contract_manifest.MANIFEST
        if module.path.stem != "control_contracts"
        for target in module.targets
    )
    assert sorted(searched) == expected, searched
    assert outcome.status == report_reader.UNVERIFIED, outcome.lines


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


def test_no_claim_is_taken_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An inherited variable must not narrow a run."""
    one = "pressure_contracts.critical_is_held"
    monkeypatch.setitem(os.environ, "INPUT_CLAIM", one)

    _, unnamed, _ = spread.app.parse_args([])
    _, named, _ = spread.app.parse_args(["--claim", one])

    assert unnamed.arguments == {}, unnamed.arguments
    assert named.arguments == {"claim": [one]}, named.arguments


@pytest.mark.parametrize(
    ("status", "word"),
    [
        (report_reader.VERIFIED, "qualified"),
        (report_reader.REFUTED, "REFUTED"),
        (report_reader.UNVERIFIED, "NOT QUALIFIED"),
    ],
)
def test_a_narrowed_run_is_not_read_as_a_whole_one(status: int, word: str) -> None:
    """The last line counts what was searched, unless that was everything."""
    required = list(spread.required_claims(contract_manifest.MANIFEST))
    one = required[0]

    assert spread._last_line(status, None) == word, "a whole run was marked"
    assert spread._last_line(status, required) == word, "a whole run was marked"
    narrowed = f"{word} (partial run: 1 of {len(required)} claims)"
    assert spread._last_line(status, [one]) == narrowed, "not marked"


@pytest.mark.skipif(shutil.which("make") is None, reason="make is not installed")
def test_make_takes_a_claim_from_its_command_line_only() -> None:
    """Make imports the caller's variables, and an inherited one must not narrow."""
    env = {k: v for k, v in os.environ.items() if k != "MAKEFLAGS"} | {"CLAIM": "a.b"}
    planned = [
        subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed words.
            ["make", "-n", "spread-contracts", *given],  # ruff: ignore[start-process-with-partial-path] - make comes from PATH.
            cwd=contract_manifest.ROOT,
            check=True,
            capture_output=True,
            env=env,
            text=True,
        ).stdout
        for given in ((), ("CLAIM=c.d",))
    ]

    assert "--claim" not in planned[0], planned[0]
    assert '--claim "c.d"' in planned[1], planned[1]
