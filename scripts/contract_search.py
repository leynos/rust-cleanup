"""Search a harness, or one claim of it, with CrossHair.

The budgets, the environment and the commands of a search, shared by
:mod:`scripts.verify_contracts` and :mod:`scripts.spread_contracts`, with the
``Limits`` they allow a search and the ``Outcome`` they give. Nothing here
prints or judges; :mod:`scripts.crosshair_process` runs the process.
"""

import dataclasses
import functools
import os
import tempfile
import typing as typ

from scripts import crosshair_process
from scripts.contract_report import Verdict, read_report
from scripts.contract_source import (
    Harness,
    ParsedHarness,
    UnverifiedError,
    check_targets,
)

if typ.TYPE_CHECKING:
    from pathlib import Path

# CPU seconds, so a slower machine explores as much as a faster one in the end.
PER_CONDITION = 60
# Z3's limit on each query is wall-clock, unlike CrossHair's other budgets, and
# is half of this value. The default, the square root of PER_CONDITION, gives a
# query under four seconds, which a loaded machine can spend. A margin, not a
# cure: a query can still run out of time and leave its claim unconfirmed.
PER_PATH = 30
_CHECK_OPTIONS = ("--report_all", f"--per_condition_timeout={PER_CONDITION}")
# Set for every search, beside the caller's variables that a launch passes on.
FIXED = {"LANG": "C.UTF-8", "PYTHONHASHSEED": "0"}


@dataclasses.dataclass(frozen=True, slots=True)
class Limits:
    """Wall-clock seconds, for a solver that never returns spends no CPU budget."""

    module: float = 600.0
    run: float = 1500.0


@dataclasses.dataclass(frozen=True, slots=True)
class Outcome:
    """The status of a run and the lines that explain it."""

    status: int
    lines: tuple[str, ...]


def environment(search_path: str, launch: crosshair_process.Launch) -> dict[str, str]:
    """Give the variables of a search, the same number for every caller.

    Returns
    -------
    dict[str, str]
        The environment CrossHair is started with.

    Examples
    --------
    >>> launch = crosshair_process.Launch(inherited={"PATH": "/bin", "OWN": "1"})
    >>> sorted(environment("/tree", launch))
    ['HOME', 'LANG', 'PATH', 'PYTHONHASHSEED', 'PYTHONPATH', 'TMPDIR']
    """
    fallback = tempfile.gettempdir()
    passed = {name: launch.inherited.get(name, fallback) for name in launch.passed}
    return passed | FIXED | {"PYTHONPATH": search_path}


def search_path(harness: Harness | ParsedHarness, source: Path) -> str:
    """Give the ``PYTHONPATH`` of a search over ``harness``.

    Returns
    -------
    str
        The production source, then the harness's own directory.
    """
    return os.pathsep.join((str(source), str(harness.path.parent)))


def claim_arguments(
    name: str, options: tuple[str, ...] = _CHECK_OPTIONS
) -> tuple[str, ...]:
    """Give the ``crosshair`` arguments that check ``name``.

    Returns
    -------
    tuple[str, ...]
        The arguments, with the budgets of a claim unless options are given.
    """
    limit = f"--per_path_timeout={PER_PATH}"
    return ("check", *options, limit, "--analysis_kind=PEP316", name)


def _commands(
    harness: ParsedHarness,
) -> tuple[tuple[str, ...], dict[str, tuple[str, ...]]]:
    """Build the commands of a harness's search.

    Returns
    -------
    tuple[tuple[str, ...], dict[str, tuple[str, ...]]]
        The arguments that list its targets, and those that check each
        function, by its name.
    """
    module = harness.path.stem
    listing = claim_arguments(module, ("--list_targets", "--json"))
    checks = {
        target.function: claim_arguments(f"{module}.{target.function}")
        for target in harness.targets
    }
    return listing, checks


def _check_listing(harness: ParsedHarness, answer: tuple[int, str, str]) -> None:
    """Require CrossHair to list every declared target as one it will check.

    Raises
    ------
    UnverifiedError
        If the listing failed or differs from the manifest.
    """
    status, stdout, stderr = answer
    if status != 0 or stderr:
        message = f"could not list targets:\n{stderr[-2000:]}"
        raise UnverifiedError(message)
    check_targets(harness, stdout)


def search_harness(
    harness: ParsedHarness,
    source: Path,
    deadline: float,
    launch: crosshair_process.Launch,
) -> tuple[dict[int, tuple[Verdict, str]], list[str]]:
    """List a harness's targets and then check each one's contracts.

    Each target has a CrossHair process to itself: in a shared one, the search
    of one claim changes how the next ones go, and claims that are confirmed
    alone are not. A listing that fails, or differs from the manifest, ends the
    harness's search with ``UnverifiedError``.

    Returns
    -------
    tuple[dict[int, tuple[Verdict, str]], list[str]]
        The verdict and report line for each postcondition's source line, and
        a line for each target whose search gave none.
    """
    setting = crosshair_process.Setting(
        source, environment(search_path(harness, source), launch), deadline
    )
    run_one = functools.partial(
        crosshair_process.run_crosshair, setting=setting, launch=launch
    )
    listing, checks = _commands(harness)
    _check_listing(harness, run_one(listing))
    reports: dict[int, tuple[Verdict, str]] = {}
    faults: list[str] = []
    for function, arguments in checks.items():
        try:
            reports |= read_report(harness, function, run_one(arguments))
        except UnverifiedError as fault:
            faults.append(f"not verified: {arguments[-1]}: {fault}")
    return reports, faults
