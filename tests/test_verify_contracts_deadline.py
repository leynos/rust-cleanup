"""A search that hangs is stopped at its wall-clock limit and vouches for nothing.

CrossHair's own budgets count CPU seconds, so only the runner can end a stuck
solver. A clock that moves only when told and a process double stand in for
real time here; ``tests/test_workload_baseline.py`` covers the stopping of a
real child by ``scripts/process_run.py``, which the runner uses by default.
"""

import time
import types
import typing as typ

import pytest

from scripts import contract_report as report_reader
from scripts import contract_source as contracts
from scripts import crosshair_process, process_run
from scripts import verify_contracts as runner
from tests.crosshair_double import trio_listing, write_trio

if typ.TYPE_CHECKING:
    from pathlib import Path

    from cuprum import CommandResult, ExecutionContext, SafeCmd


class _Searches:
    """CrossHair on a clock of its own: a second a search, unless one hangs."""

    def __init__(
        self, harness: contracts.Harness, hangs: str, refuted: str = ""
    ) -> None:
        """Answer for ``harness``, hanging on ``hangs`` and refuting ``refuted``."""
        self.harness, self.hangs, self.refuted = harness, hangs, refuted
        self.seconds = 100.0
        self.given: list[tuple[str, float]] = []

    def __call__(
        self, command: SafeCmd, *, timeout: float, context: ExecutionContext
    ) -> CommandResult:
        """Take the whole of ``timeout``, or a second and answer.

        Returns
        -------
        CommandResult
            What the command printed and how it ended.

        Raises
        ------
        TimeoutError
            For the search that hangs.
        """
        name = command.argv_with_program[-1]
        self.given.append((name, timeout))
        if name == self.hangs:
            self.seconds += timeout
            raise TimeoutError
        self.seconds += 1.0
        if "--list_targets" in command.argv_with_program:
            return _ended(0, trio_listing())
        function = name.removeprefix("trio.")
        line = contracts.read_harness(self.harness).post[function][0]
        refuted = function == self.refuted
        said = "error: false when calling" if refuted else "info: Confirmed over all"
        said += " it" if refuted else " paths."
        return _ended(int(refuted), f"{self.harness.path}:{line}: {said}\n")

    def launch(self) -> crosshair_process.Launch:
        """Give the launch that runs on this clock and these answers.

        Returns
        -------
        crosshair_process.Launch
            The launch to give ``verify``.
        """
        return crosshair_process.Launch(now=lambda: self.seconds, run=self)


def _ended(status: int, stdout: str) -> CommandResult:
    """Stand in for how a command ended.

    Returns
    -------
    CommandResult
        The parts of a result that the runner reads.
    """
    result = types.SimpleNamespace(exit_code=status, stdout=stdout, stderr="")
    return typ.cast("CommandResult", result)


@pytest.fixture
def trio(tmp_path: Path) -> contracts.Harness:
    """Give the harness of three targets.

    Returns
    -------
    contracts.Harness
        The harness, in a temporary directory.
    """
    return write_trio(tmp_path)


def test_a_hung_listing_stops_at_the_module_limit(trio: contracts.Harness) -> None:
    """Nothing is searched, and nothing passes."""
    searches = _Searches(trio, hangs="trio")

    outcome = runner.verify(
        (trio,), runner.Limits(module=30.0), launch=searches.launch()
    )

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert outcome.lines == ("not verified: trio: stopped at the wall-clock limit",), (
        outcome.lines
    )
    assert searches.given == [("trio", 30.0)], searches.given


@pytest.mark.parametrize("refuted", ["one", ""], ids=["refuted", "confirmed"])
def test_a_hung_target_spends_the_module_and_hides_no_other(
    trio: contracts.Harness, refuted: str
) -> None:
    """Each search gets what is left; a counterexample outranks the hang."""
    searches = _Searches(trio, hangs="trio.two", refuted=refuted)

    outcome = runner.verify(
        (trio,), runner.Limits(module=30.0), launch=searches.launch()
    )

    text = "\n".join(outcome.lines)
    assert outcome.status == (1 if refuted else 2), text
    assert f"{'refuted' if refuted else 'confirmed'}: trio.one" in text, text
    for name in ("two", "three"):
        assert f"not verified: trio.{name}: stopped at the wall-clock" in text, text
    wanted = [("trio", 30.0), ("trio.one", 29.0), ("trio.two", 28.0)]
    assert searches.given == wanted, searches.given


def test_the_run_limit_bounds_every_module(trio: contracts.Harness) -> None:
    """A later module gets only what the run has left, here nothing."""
    searches = _Searches(trio, hangs="trio.one")
    limits = runner.Limits(module=30.0, run=10.0)

    outcome = runner.verify((trio, trio), limits, launch=searches.launch())

    assert outcome.status == report_reader.UNVERIFIED, outcome.lines
    assert searches.given == [("trio", 10.0), ("trio.one", 9.0)], searches.given
    last = "not verified: trio: stopped at the wall-clock limit"
    assert outcome.lines[-1] == last, outcome.lines


def test_a_launch_is_by_default_on_the_real_clock_and_deadline() -> None:
    """The doubles above must replace what really runs."""
    launch = crosshair_process.Launch()

    real = (time.monotonic, process_run.run_within)
    assert (launch.now, launch.run) == real, launch
