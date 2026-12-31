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
"""Qualify contracts by searching each at many sizes of environment.

A claim confirmed once may not be confirmed again with another number of
variables, so ``make spread-contracts`` runs this before a claim is relied on:
see "When a claim counts" in the developers' guide. It exits as
``scripts/verify_contracts.py`` does, takes its claims from
:mod:`scripts.contract_manifest`, searches them with
:mod:`scripts.contract_search` and judges them with
:mod:`scripts.contract_report`.
"""

import concurrent.futures
import dataclasses
import sys
from pathlib import Path

import cyclopts

# Run as a file, Python puts scripts/ on the path, not the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import contract_search, crosshair_process
from scripts.contract_manifest import MANIFEST, ROOT
from scripts.contract_report import (
    REFUTED,
    UNVERIFIED,
    VERIFIED,
    judge,
    read_report,
    render,
    versions,
)
from scripts.contract_search import Limits, Outcome
from scripts.contract_source import (
    Expect,
    Harness,
    ParsedHarness,
    Target,
    UnverifiedError,
    read_harness,
)

# Numbers of variables; four odd ones, lest parity or alignment hide an effect.
SIZES = (*range(6, 83, 4), 67, 79, 83, 87)
WORKERS = 4
_LAST = {VERIFIED: "qualified", REFUTED: "REFUTED", UNVERIFIED: "NOT QUALIFIED"}


def _source(harness: Harness) -> ParsedHarness | str:
    """Read the shared line map before starting the parallel searches.

    Returns
    -------
    ParsedHarness | str
        The parsed module or the source error to report for each selected claim.
    """
    try:
        return read_harness(harness)
    except UnverifiedError as fault:
        return str(fault)


def _at_size(
    harness: ParsedHarness,
    target: Target,
    size: int,
    launch: crosshair_process.Launch,
) -> tuple[int, str]:
    """Search one target with ``size`` variables.

    Returns
    -------
    tuple[int, str]
        The status, and what was said against it; empty when confirmed.
    """
    name = f"{harness.path.stem}.{target.function}"
    path = contract_search.search_path(harness, ROOT)
    variables = contract_search.environment(path, launch)
    variables |= {f"ZZ_{n}": "1" for n in range(size - len(variables))}
    deadline = launch.now() + Limits().module
    setting = crosshair_process.Setting(ROOT, variables, deadline)
    try:
        answer = crosshair_process.run_crosshair(
            contract_search.claim_arguments(name), setting, launch=launch
        )
        reports = read_report(harness, target.function, answer)
    except UnverifiedError as fault:
        return UNVERIFIED, str(fault)
    claims, status = judge(dataclasses.replace(harness, targets=(target,)), reports)
    return status, "" if status == VERIFIED else "; ".join(render(claims))


def _first_failure(
    harness: ParsedHarness | str, target: Target, launch: crosshair_process.Launch
) -> tuple[int, str]:
    """Search one target at each size until one does not confirm it.

    Returns
    -------
    tuple[int, str]
        The status, and a line saying what happened.
    """
    if isinstance(harness, str):
        return UNVERIFIED, f"failed: {target.function}: {harness}"
    name = f"{harness.path.stem}.{target.function}"
    if len(harness.post.get(target.function, ())) != len(target.expect):
        return UNVERIFIED, f"failed: {name}: claim count differs from manifest"
    slowest = 0.0
    for size in SIZES:
        started = launch.now()
        status, said = _at_size(harness, target, size, launch)
        if status != VERIFIED:
            return status, f"failed: {name} at size {size}: {said}"
        slowest = max(slowest, launch.now() - started)
    return VERIFIED, f"qualified: {name} slowest {slowest:.1f} s"


def required_claims(
    harnesses: tuple[Harness, ...],
) -> dict[str, tuple[Harness, Target]]:
    """Name the targets whose every claim must be confirmed.

    Returns
    -------
    dict[str, tuple[Harness, Target]]
        Each by its ``module.function`` name.
    """
    return {
        f"{harness.path.stem}.{target.function}": (harness, target)
        for harness in harnesses
        for target in harness.targets
        if set(target.expect) == {Expect.CONFIRMED}
    }


def _search_all(
    selected: list[tuple[Harness, Target]], launch: crosshair_process.Launch
) -> list[tuple[int, str]]:
    """Search the selected targets, a few at a time, saying each as it ends.

    Returns
    -------
    list[tuple[int, str]]
        Each target's status and line, in the order they ended.
    """
    sources = {h: _source(h) for h in {h for h, _ in selected}}
    results: list[tuple[int, str]] = []
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        searches = [
            pool.submit(_first_failure, sources[harness], target, launch)
            for harness, target in selected
        ]
        for search in concurrent.futures.as_completed(searches):
            results.append(search.result())
            print(results[-1][1], flush=True)
    return results


def spread(
    harnesses: tuple[Harness, ...],
    claims: list[str] | None,
    launch: crosshair_process.Launch | None = None,
) -> Outcome:
    """Spread the required targets of ``harnesses``, or those named in ``claims``.

    Returns
    -------
    Outcome
        The worst status, and a line for each claim.
    """
    launch = launch or crosshair_process.Launch()
    required = required_claims(harnesses)
    chosen = list(required) if claims is None else claims
    if unknown := sorted(set(chosen) - set(required)):
        print(f"not a required claim: {unknown}", file=sys.stderr)
        return Outcome(UNVERIFIED, ())
    if not chosen:
        print("no claim chosen", file=sys.stderr)
        return Outcome(UNVERIFIED, ())
    results = _search_all([required[name] for name in chosen], launch)
    statuses = [VERIFIED, *(status for status, _ in results)]
    lines = [line for _, line in results]
    worst = REFUTED if REFUTED in statuses else max(statuses)
    return Outcome(worst, tuple(lines))


def _last_line(status: int, claim: list[str] | None) -> str:
    """Word the verdict, saying so if only some required claims were searched.

    Returns
    -------
    str
        The last line a run prints.

    Examples
    --------
    >>> _last_line(VERIFIED, None)
    'qualified'
    """
    required = set(required_claims(MANIFEST))
    searched = required if claim is None else required & set(claim)
    part = f" (partial run: {len(searched)} of {len(required)} claims)"
    return _LAST[status] + (part if searched < required else "")


# No configuration from the environment, for the runner's reason.
app = cyclopts.App()


@app.default
def run(*, claim: list[str] | None = None) -> int:
    """Qualify the claims named ``module.function``, by default all required ones.

    Returns
    -------
    int
        0 if all qualify, 1 for a counterexample, 2 for anything else.
    """
    try:
        print(versions())
    except UnverifiedError as fault:
        print(fault, file=sys.stderr)
        print(_last_line(UNVERIFIED, claim))
        return UNVERIFIED
    print(f"sizes: {' '.join(map(str, SIZES))}")
    status = spread(MANIFEST, claim).status
    print(_last_line(status, claim))
    return status


if __name__ == "__main__":
    app()
