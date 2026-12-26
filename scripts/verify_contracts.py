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
"""

import dataclasses
import os
import sys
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
    UNVERIFIED,
    VERIFIED,
    Expect,
    Harness,
    Target,
    UnverifiedError,
    Verdict,
    check_targets,
    claim_lines,
    describe,
    read_report,
)
from tests.checked_run import run_within

ROOT = Path(__file__).resolve().parents[1]
HARNESSES = ROOT / "tests" / "contracts"
# CPU seconds, so a slower machine explores as much as a faster one in the end.
PER_CONDITION = 60
_BUDGET = f"--per_condition_timeout={PER_CONDITION}"
CROSSHAIR = Program("crosshair")
CATALOGUE = ProgramCatalogue(
    projects=(
        ProjectSettings(
            name="verify-contracts",
            programs=(CROSSHAIR,),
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
        HARNESSES / "pressure_contracts.py",
        (
            Target("initial_is_critical_at_watermark", _ONE),
            Target("initial_is_not_critical_below", _ONE),
            Target("initial_is_normal_below", _ONE),
            Target("initial_is_not_normal_at_watermark", _ONE),
            Target("entry_from_normal", _ONE),
            Target("entry_from_pressure", _ONE),
            Target("critical_is_held", _ONE),
            Target("below_entry_from_normal", _ONE),
            Target("below_entry_from_pressure", _ONE),
            Target("critical_is_dropped", _ONE),
            Target("normal_again_from_pressure", _ONE),
            Target("normal_again_from_critical", _ONE),
            Target("cutoff_follows_mode", _ONE),
            Target("watermark_follows_mode", _ONE),
        ),
    ),
    Harness(
        HARNESSES / "retention_contracts.py",
        (
            Target("eligibility_of_special_ages", _THREE),
            Target("recovery_needs_a_reading", _ONE),
        ),
    ),
)


def _crosshair(
    arguments: tuple[str, ...], context: ExecutionContext, deadline: float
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
    with scoped(allowlist=CATALOGUE.allowlist):
        command = sh.make(CROSSHAIR, catalogue=CATALOGUE)(*arguments)
        try:
            result = run_within(command, timeout=remaining, context=context)
        except TimeoutError as error:
            raise UnverifiedError(message) from error
        except OSError as error:
            message = f"could not start CrossHair: {error}"
            raise UnverifiedError(message) from error
    return result.exit_code, result.stdout or "", result.stderr or ""


def _search(
    harness: Harness, source: Path, deadline: float
) -> dict[int, tuple[Verdict, str]]:
    """List a harness's targets and then check each one's contracts.

    Each target has a CrossHair process to itself: in a shared one, the search
    of one claim changes how the next ones go, and claims that are confirmed
    alone are not.

    Returns
    -------
    dict[int, tuple[Verdict, str]]
        The verdict and report line for each postcondition's source line.

    Raises
    ------
    UnverifiedError
        If the harness's claims differ from the manifest, or CrossHair's
        answer cannot be taken as verification.
    """
    counted = {name: len(lines) for name, lines in claim_lines(harness.path).items()}
    declared = {target.function: len(target.expect) for target in harness.targets}
    if counted != declared:
        message = f"manifest declares {declared}, the harness states {counted}"
        raise UnverifiedError(message)
    search_path = os.pathsep.join((str(source), str(harness.path.parent)))
    context = ExecutionContext(env={"PYTHONPATH": search_path}, cwd=source)

    def check(name: str, *options: str) -> tuple[int, str, str]:
        """Run ``crosshair check`` over this harness or one of its functions.

        Returns
        -------
        tuple[int, str, str]
            Exit status, standard output, and standard error.
        """
        arguments = ("check", *options, "--analysis_kind=PEP316", name)
        return _crosshair(arguments, context, deadline)

    status, stdout, stderr = check(harness.path.stem, "--list_targets", "--json")
    if status != 0:
        message = f"could not list targets:\n{stderr[-2000:]}"
        raise UnverifiedError(message)
    check_targets(harness, stdout)
    reports: dict[int, tuple[Verdict, str]] = {}
    for target in harness.targets:
        name = f"{harness.path.stem}.{target.function}"
        reports |= read_report(harness, *check(name, "--report_all", _BUDGET))
    return reports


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
        The worst status of any module, and one line per claim or fault.
    """
    run_ends = time.monotonic() + limits.run
    lines: list[str] = []
    statuses = [VERIFIED]
    for harness in harnesses:
        deadline = min(run_ends, time.monotonic() + limits.module)
        try:
            described, status = describe(harness, _search(harness, source, deadline))
        except UnverifiedError as fault:
            described = [f"not verified: {harness.path.stem}: {fault}"]
            status = UNVERIFIED
        lines += described
        statuses.append(status)
    worst = UNVERIFIED if UNVERIFIED in statuses else max(statuses)
    return Outcome(worst, tuple(lines))


app = cyclopts.App(config=cyclopts.config.Env("INPUT_", command=False))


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
        f"per condition {PER_CONDITION} CPU s; "
        f"wall clock: module {module_limit} s, run {run_limit} s"
    )
    outcome = verify(chosen, Limits(module_limit, run_limit), source.resolve())
    print(*outcome.lines, sep="\n")
    print("verified" if outcome.status == VERIFIED else "NOT VERIFIED")
    return outcome.status


if __name__ == "__main__":
    app()
