#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "cyclopts>=5.9,<6",
#     "cuprum>=0.1.0,<0.2",
#     "crosshair-tool==0.0.118",
#     "z3-solver==5.5.0.0",
# ]
# ///
"""Search the symbolic contracts with CrossHair and report what was verified.

CrossHair's exit status cannot say that: it is 0 for a claim it could not
confirm and for a target it skipped, and 1 both for a counterexample and for
its own crash. This runner asks which targets CrossHair will analyse, requires
an explicit report for every postcondition, and treats anything else as not
verified.

Exit status: 0 when every required claim is confirmed and every control is
rejected, 1 for a counterexample, 2 for anything unverified or broken.

The claims are in ``tests/contracts/`` and :mod:`scripts.contract_manifest`
lists them; :mod:`scripts.contract_search` searches a harness,
:mod:`scripts.contract_report` judges what CrossHair prints, and
:mod:`scripts.crosshair_process` runs it under a deadline.
``make verify-contracts`` and the "Verify contracts" workflow run this script.
"""

import os
import sys
from pathlib import Path

import cyclopts

# Run as a file, Python puts scripts/ on the path, not the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import crosshair_process
from scripts.contract_manifest import HARNESSES, MANIFEST, ROOT
from scripts.contract_report import (
    REFUTED,
    UNVERIFIED,
    VERIFIED,
    judge,
    render,
    versions,
)
from scripts.contract_search import (
    PER_CONDITION,
    PER_PATH,
    Limits,
    Outcome,
    search_harness,
)
from scripts.contract_source import Harness, UnverifiedError, read_harness

__all__ = ["HARNESSES", "MANIFEST", "ROOT", "Limits", "Outcome", "app", "verify"]

_LAST = {VERIFIED: "verified", REFUTED: "REFUTED", UNVERIFIED: "NOT VERIFIED"}


def _searchable(harnesses: tuple[Harness, ...], source: Path) -> bool:
    """Check that there is something to search in the requested tree.

    Returns
    -------
    bool
        False for an empty manifest, missing package or split search path.
    """
    if not harnesses or not all(harness.targets for harness in harnesses):
        return False
    # Without a package in ``source``, the installed one would be searched.
    package = source / "rust_cleanup" / "__init__.py"
    return package.is_file() and os.pathsep not in str(source)


def _verify_one(
    harness: Harness,
    source: Path,
    deadline: float,
    launch: crosshair_process.Launch,
) -> tuple[list[str], int]:
    """Search one harness and set its claims against what was reported.

    Returns
    -------
    tuple[list[str], int]
        One line per claim or fault, and the status of the module.
    """
    try:
        parsed = read_harness(harness)
        reports, faults = search_harness(parsed, source, deadline, launch)
        claims, status = judge(parsed, reports)
    except UnverifiedError as fault:
        return [f"not verified: {harness.path.stem}: {fault}"], UNVERIFIED
    if faults and status == VERIFIED:
        status = UNVERIFIED
    return render(claims) + faults, status


def verify(
    harnesses: tuple[Harness, ...],
    limits: Limits,
    source: Path = ROOT,
    launch: crosshair_process.Launch | None = None,
) -> Outcome:
    """Search every harness and describe each claim.

    Parameters
    ----------
    harnesses : tuple[Harness, ...]
        The modules to search.
    limits : Limits
        Wall-clock limits for each module and for the whole run.
    source : Path
        The directory ``rust_cleanup`` is imported from.
    launch : crosshair_process.Launch | None
        The clock, variables and CrossHair to use; this process's by default.

    Returns
    -------
    Outcome
        ``REFUTED`` if any required claim has a counterexample, else
        ``UNVERIFIED`` if anything went unverified, else ``VERIFIED``; and one
        line per claim or fault.
    """
    launch = launch or crosshair_process.Launch()
    run_ends = launch.now() + limits.run
    lines: list[str] = []
    statuses = [VERIFIED]
    if not _searchable(harnesses, source):
        return Outcome(UNVERIFIED, (f"not verified: nothing to search in {source}",))
    for harness in harnesses:
        deadline = min(run_ends, launch.now() + limits.module)
        described, status = _verify_one(harness, source, deadline, launch)
        lines += described
        statuses.append(status)
    worst = REFUTED if REFUTED in statuses else max(statuses)
    return Outcome(worst, tuple(lines))


def _header(limits: Limits) -> str:
    """Word what a run searches with, to print before its long search.

    Returns
    -------
    str
        The interpreter and tool versions, and the budgets.
    """
    return (
        f"{versions()}\n"
        f"per condition {PER_CONDITION} CPU s, per path {PER_PATH} CPU s; "
        f"wall clock: module {limits.module} s, run {limits.run} s"
    )


def _last_line(status: int, chosen: tuple[Harness, ...]) -> str:
    """Word the verdict of a run, saying so if it searched only part.

    Returns
    -------
    str
        The last line a run prints.

    Examples
    --------
    >>> _last_line(VERIFIED, MANIFEST)
    'verified'
    """
    if len(chosen) == len(MANIFEST):
        return _LAST[status]
    searched = ", ".join(harness.path.stem for harness in chosen)
    return f"{_LAST[status]} (partial run: searched only {searched})"


# No configuration from the environment: an inherited variable must not narrow a
# run, or point it at another tree, and still have it say "verified".
app = cyclopts.App()


@app.default
def run(
    *,
    module: list[str] | None = None,
    source: Path = ROOT,
    module_limit: float = 600.0,
    run_limit: float = 1500.0,
) -> int:
    """Verify the contracts.

    Parameters
    ----------
    module
        Search only the harnesses with these names; the default is all.
    source
        Directory holding the ``rust_cleanup`` to search.
    module_limit
        Wall-clock seconds allowed to one harness.
    run_limit
        Wall-clock seconds allowed to the whole run.

    Returns
    -------
    int
        The exit status.
    """
    chosen = tuple(h for h in MANIFEST if module is None or h.path.stem in module)
    if len(chosen) != len(set(module or (h.path.stem for h in MANIFEST))):
        print(f"Unknown harness in {module}", file=sys.stderr)
        return UNVERIFIED
    limits = Limits(module_limit, run_limit)
    try:
        print(_header(limits))
    except UnverifiedError as fault:
        print(fault, file=sys.stderr)
        print(_last_line(UNVERIFIED, chosen))
        return UNVERIFIED
    outcome = verify(chosen, limits, source.resolve())
    print(*outcome.lines, sep="\n")
    print(_last_line(outcome.status, chosen))
    return outcome.status


if __name__ == "__main__":
    app()
