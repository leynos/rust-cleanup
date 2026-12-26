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
``tests/checked_run.py`` runs it under a deadline. ``make verify-contracts``
and the "Verify contracts" workflow run this script.
"""

import dataclasses
import os
import shutil
import sys
import sysconfig
import tempfile
import time
from importlib import metadata
from pathlib import Path

import cyclopts
from cuprum import (
    ExecutionContext,
    Program,
    ProgramCatalogue,
    ProjectSettings,
    scoped,
    sh,
)

# Run as a file, Python puts scripts/ on the path, not the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.contract_report import (
    REFUTED,
    UNVERIFIED,
    VERIFIED,
    Expect,
    Harness,
    Target,
    UnverifiedError,
    Verdict,
    check_targets,
    describe,
    read_report,
)
from tests.checked_run import run_within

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
# All that CrossHair is given. How many variables a process has can decide
# whether a claim is confirmed, so none of the caller's others reach it.
PASSED = ("PATH", "HOME", "TMPDIR")
FIXED = {"LANG": "C.UTF-8", "PYTHONHASHSEED": "0"}
ENV = Program("env")
# CrossHair is taken from beside this interpreter, not from wherever ``PATH``
# finds one: the run states the versions installed here.
SCRIPTS: str | None = sysconfig.get_path("scripts")
CATALOGUE = ProgramCatalogue(
    projects=(
        ProjectSettings(
            name="verify-contracts",
            programs=(ENV,),
            documentation_locations=("docs/developers-guide.md",),
            noise_rules=(),
        ),
    )
)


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


def environment(search_path: str) -> dict[str, str]:
    """Give the variables of a search, the same number for every caller.

    Returns
    -------
    dict[str, str]
        The environment CrossHair is started with.
    """
    passed = {name: os.environ.get(name, tempfile.gettempdir()) for name in PASSED}
    return passed | FIXED | {"PYTHONPATH": search_path}


def run_crosshair(
    arguments: tuple[str, ...],
    source: Path,
    variables: dict[str, str],
    deadline: float,
) -> tuple[int, str, str]:
    """Run CrossHair, stopping it at the wall-clock deadline.

    Returns
    -------
    tuple[int, str, str]
        Exit status, standard output, and standard error.

    Raises
    ------
    UnverifiedError
        If it cannot be started, or the deadline has passed or passes while it
        runs.
    """
    message = "stopped at the wall-clock limit"
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise UnverifiedError(message)
    crosshair = shutil.which("crosshair", path=SCRIPTS)
    if crosshair is None:
        message = "could not start CrossHair: not installed with this interpreter"
        raise UnverifiedError(message)
    given = (f"{name}={value}" for name, value in variables.items())
    context = ExecutionContext(cwd=source)
    with scoped(allowlist=CATALOGUE.allowlist):
        command = sh.make(ENV, catalogue=CATALOGUE)("-i", *given, crosshair, *arguments)
        try:
            result = run_within(command, timeout=remaining, context=context)
        except TimeoutError as error:
            raise UnverifiedError(message) from error
        except OSError as error:
            message = f"could not start CrossHair: {error}"
            raise UnverifiedError(message) from error
    return result.exit_code, result.stdout or "", result.stderr or ""


def search_path(harness: Harness, source: Path) -> str:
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


def _search(
    harness: Harness, source: Path, deadline: float
) -> tuple[dict[int, tuple[Verdict, str]], list[str]]:
    """List a harness's targets and then check each one's contracts.

    Each target has a CrossHair process to itself: in a shared one, the search
    of one claim changes how the next ones go, and claims that are confirmed
    alone are not.

    Returns
    -------
    tuple[dict[int, tuple[Verdict, str]], list[str]]
        The verdict and report line for each postcondition's source line, and
        a line for each target whose search gave none.

    Raises
    ------
    UnverifiedError
        If the harness's claims differ from the manifest, or its targets
        cannot be listed.
    """
    variables = environment(search_path(harness, source))

    def check(name: str, *options: str) -> tuple[int, str, str]:
        """Run ``crosshair check`` over this harness or one of its functions.

        Returns
        -------
        tuple[int, str, str]
            Exit status, standard output, and standard error.
        """
        arguments = claim_arguments(name, *options)
        return run_crosshair(arguments, source, variables, deadline)

    status, stdout, stderr = check(harness.path.stem, "--list_targets", "--json")
    if status != 0 or stderr:
        message = f"could not list targets:\n{stderr[-2000:]}"
        raise UnverifiedError(message)
    check_targets(harness, stdout)
    reports: dict[int, tuple[Verdict, str]] = {}
    faults: list[str] = []
    for target in harness.targets:
        name = f"{harness.path.stem}.{target.function}"
        try:
            said = check(name)
            reports |= read_report(harness, target.function, said)
        except UnverifiedError as fault:
            faults.append(f"not verified: {name}: {fault}")
    return reports, faults


def verify(
    harnesses: tuple[Harness, ...], limits: Limits, source: Path = ROOT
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

    Returns
    -------
    Outcome
        ``REFUTED`` if any required claim has a counterexample, else
        ``UNVERIFIED`` if anything went unverified, else ``VERIFIED``; and one
        line per claim or fault.
    """
    run_ends = time.monotonic() + limits.run
    lines: list[str] = []
    statuses = [VERIFIED]
    # Without a package in ``source``, the installed one would be searched.
    if not (
        harnesses
        and all(harness.targets for harness in harnesses)
        and (source / "rust_cleanup" / "__init__.py").is_file()
        and os.pathsep not in str(source)
    ):
        return Outcome(UNVERIFIED, (f"not verified: nothing to search in {source}",))
    for harness in harnesses:
        deadline = min(run_ends, time.monotonic() + limits.module)
        try:
            reports, faults = _search(harness, source, deadline)
            described, status = describe(harness, reports)
        except UnverifiedError as fault:
            described, status = [], UNVERIFIED
            faults = [f"not verified: {harness.path.stem}: {fault}"]
        if faults and status == VERIFIED:
            status = UNVERIFIED
        lines += described + faults
        statuses.append(status)
    worst = REFUTED if REFUTED in statuses else max(statuses)
    return Outcome(worst, tuple(lines))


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
    versions = " ".join(
        f"{name} {metadata.version(name)}" for name in ("crosshair-tool", "z3-solver")
    )
    print(f"Python {sys.version.split()[0]} {versions}")
    print(
        f"per condition {PER_CONDITION} CPU s, per path {PER_PATH} CPU s; "
        f"wall clock: module {module_limit} s, run {run_limit} s"
    )
    outcome = verify(chosen, Limits(module_limit, run_limit), source.resolve())
    print(*outcome.lines, sep="\n")
    last = {VERIFIED: "verified", REFUTED: "REFUTED", UNVERIFIED: "NOT VERIFIED"}
    searched = ", ".join(harness.path.stem for harness in chosen)
    part = f" (partial run: searched only {searched})"
    print(last[outcome.status] + (part if len(chosen) < len(MANIFEST) else ""))
    return outcome.status


if __name__ == "__main__":
    app()
