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

The claims are in ``tests/contracts/`` and ``MANIFEST`` lists them;
:mod:`scripts.contract_report` judges what CrossHair prints, and
:mod:`scripts.crosshair_process` runs it under a deadline. ``make verify-contracts``
and the "Verify contracts" workflow run this script.
"""

import dataclasses
import functools
import os
import sys
import tempfile
from importlib import metadata
from pathlib import Path

import cyclopts

# Run as a file, Python puts scripts/ on the path, not the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import crosshair_process
from scripts.contract_report import (
    REFUTED,
    UNVERIFIED,
    VERIFIED,
    Verdict,
    judge,
    read_report,
    render,
)
from scripts.contract_source import (
    Expect,
    Harness,
    ParsedHarness,
    Target,
    UnverifiedError,
    check_targets,
    read_harness,
)

ROOT = Path(__file__).resolve().parents[1]
HARNESSES = ROOT / "tests" / "contracts"
# CPU seconds, so a slower machine explores as much as a faster one in the end.
PER_CONDITION = 60
# Z3's limit on each query is wall-clock, unlike CrossHair's other budgets, and
# is half of this value. The default, the square root of PER_CONDITION, gives a
# query under four seconds, which a loaded machine can spend. A margin, not a
# cure: a query can still run out of time and leave its claim unconfirmed.
PER_PATH = 30
_BUDGET = f"--per_condition_timeout={PER_CONDITION}"
_LAST = {VERIFIED: "verified", REFUTED: "REFUTED", UNVERIFIED: "NOT VERIFIED"}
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


_ONE, _TWO, _THREE = ((Expect.CONFIRMED,) * count for count in (1, 2, 3))
MANIFEST = (
    Harness(
        HARNESSES / "control_contracts.py",
        (
            Target("narrow_counterexample", (Expect.REFUTED,)),
            Target("unsatisfiable_precondition", (Expect.UNMET,)),
        ),
    ),
    Harness(
        HARNESSES / "default_table_contracts.py",
        (
            Target("entry_below_80", _ONE),
            Target("entry_from_80_below_95", _ONE),
            Target("entry_from_95", _ONE),
            Target("pressure_below_75", _ONE),
            Target("pressure_from_75_below_95", _ONE),
            Target("pressure_from_95", _ONE),
            Target("critical_from_90", _ONE),
            Target("critical_from_75_below_90", _ONE),
            Target("critical_below_75", _ONE),
        ),
    ),
    Harness(
        HARNESSES / "pressure_contracts.py",
        (
            Target("initial_is_critical_at_watermark", _ONE),
            Target("initial_is_not_critical_between", _ONE),
            Target("initial_is_normal_below", _ONE),
            Target("initial_is_not_normal_at_watermark", _ONE),
            Target("entry_from_normal", _ONE),
            Target("entry_from_pressure", _ONE),
            Target("critical_is_held", _ONE),
            Target("below_both_from_normal", _ONE),
            Target("between_entries_from_normal", _ONE),
            Target("below_entry_from_pressure", _ONE),
            Target("critical_is_dropped", _ONE),
            Target("normal_again_from_pressure", _ONE),
            Target("below_exit_from_critical", _ONE),
            Target("from_exit_up_from_critical", _ONE),
            Target("cutoff_follows_mode", _ONE),
            Target("watermark_follows_mode", _ONE),
        ),
    ),
    Harness(
        HARNESSES / "retention_contracts.py",
        (
            Target("eligibility_of_special_ages", _THREE),
            Target("recovery_needs_a_reading", _ONE),
            Target("older_than_the_cutoff", _ONE),
            Target("not_older_than_the_cutoff", _ONE),
            Target("endless_and_unordered_activity", _ONE),
            Target("endless_and_unordered_cutoffs", _ONE),
        ),
    ),
)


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


def claim_arguments(name: str, *options: str) -> tuple[str, ...]:
    """Give the ``crosshair`` arguments that check ``name``.

    Returns
    -------
    tuple[str, ...]
        The arguments, with the budgets of a claim unless options are given.
    """
    limit = f"--per_path_timeout={PER_PATH}"
    chosen = options or ("--report_all", _BUDGET)
    return ("check", *chosen, limit, "--analysis_kind=PEP316", name)


def _commands(
    harness: ParsedHarness,
) -> tuple[tuple[str, ...], dict[str, tuple[str, ...]]]:
    """Build the commands of a harness's search.

    Returns
    -------
    tuple[tuple[str, ...], dict[str, tuple[str, ...]]]
        The arguments that list its targets, and those that check each
        function, by ``module.function``.
    """
    module = harness.path.stem
    listing = claim_arguments(module, "--list_targets", "--json")
    names = (f"{module}.{target.function}" for target in harness.targets)
    checks = {name: claim_arguments(name) for name in names}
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


def _search(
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
    for name, arguments in checks.items():
        function = name.removeprefix(f"{harness.path.stem}.")
        try:
            reports |= read_report(harness, function, run_one(arguments))
        except UnverifiedError as fault:
            faults.append(f"not verified: {name}: {fault}")
    return reports, faults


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
        reports, faults = _search(parsed, source, deadline, launch)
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
    versions = " ".join(
        f"{name} {metadata.version(name)}" for name in ("crosshair-tool", "z3-solver")
    )
    return (
        f"Python {sys.version.split()[0]} {versions}\n"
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
    print(_header(limits))
    outcome = verify(chosen, limits, source.resolve())
    print(*outcome.lines, sep="\n")
    print(_last_line(outcome.status, chosen))
    return outcome.status


if __name__ == "__main__":
    app()
