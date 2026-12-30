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
``scripts/verify_contracts.py`` does, takes its claims from that runner's
``MANIFEST`` and environment, and judges them with
:mod:`scripts.contract_report`.
"""

import concurrent.futures
import dataclasses
import sys
import time
from pathlib import Path

import cyclopts

# Run as a file, Python puts scripts/ on the path, not the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import crosshair_process
from scripts import verify_contracts as runner
from scripts.contract_report import (
    REFUTED,
    UNVERIFIED,
    VERIFIED,
    describe,
    read_report,
    versions,
)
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


def _first_failure(harness: ParsedHarness | str, target: Target) -> tuple[int, str]:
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
    search_path = runner.search_path(harness, runner.ROOT)
    slowest = 0.0
    for size in SIZES:
        variables = runner.environment(search_path)
        variables |= {f"ZZ_{n}": "1" for n in range(size - len(variables))}
        started = time.monotonic()
        try:
            answer = crosshair_process.run_crosshair(
                runner.claim_arguments(name),
                runner.ROOT,
                variables,
                started + runner.Limits().module,
            )
            reports = read_report(harness, target.function, answer)
        except UnverifiedError as fault:
            return UNVERIFIED, f"failed: {name} at size {size}: {fault}"
        slowest = max(slowest, time.monotonic() - started)
        lines, status = describe(
            dataclasses.replace(harness, targets=(target,)), reports
        )
        if status != VERIFIED:
            return status, f"failed: {name} at size {size}: {'; '.join(lines)}"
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


def spread(harnesses: tuple[Harness, ...], claims: list[str] | None) -> runner.Outcome:
    """Spread the required targets of ``harnesses``, or those named in ``claims``.

    Returns
    -------
    runner.Outcome
        The worst status, and a line for each claim.
    """
    required = required_claims(harnesses)
    chosen = list(required) if claims is None else claims
    if unknown := sorted(set(chosen) - set(required)):
        print(f"not a required claim: {unknown}", file=sys.stderr)
        return runner.Outcome(UNVERIFIED, ())
    if not chosen:
        print("no claim chosen", file=sys.stderr)
        return runner.Outcome(UNVERIFIED, ())
    selected = [required[name] for name in chosen]
    sources = {h: _source(h) for h in {h for h, _ in selected}}
    statuses, lines = [VERIFIED], []
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        searches = [
            pool.submit(_first_failure, sources[harness], target)
            for harness, target in selected
        ]
        for search in concurrent.futures.as_completed(searches):
            status, line = search.result()
            print(line, flush=True)
            statuses.append(status)
            lines.append(line)
    worst = REFUTED if REFUTED in statuses else max(statuses)
    return runner.Outcome(worst, tuple(lines))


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
    print(versions())
    print(f"sizes: {' '.join(map(str, SIZES))}")
    status = spread(runner.MANIFEST, claim).status
    required = set(required_claims(runner.MANIFEST))
    searched = required if claim is None else required & set(claim)
    part = f" (partial run: {len(searched)} of {len(required)} claims)"
    last = {VERIFIED: "qualified", REFUTED: "REFUTED", UNVERIFIED: "NOT QUALIFIED"}
    print(last[status] + (part if searched < required else ""))
    return status


if __name__ == "__main__":
    app()
