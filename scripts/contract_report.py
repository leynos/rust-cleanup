"""Read CrossHair's reports and judge what each postcondition came to.

Nothing here runs a process. :mod:`scripts.verify_contracts` does that, hands
each report here, and takes anything this module cannot recognize as not
verified. The spread runner shares the report reader and version line.
No function here reads a file. The listing, reports and verdict use the
same line numbers from ``scripts.contract_source.read_harness``.
"""

import enum
import re
import sys
from importlib import metadata
from pathlib import Path

from scripts.contract_source import Expect, ParsedHarness, UnverifiedError

VERIFIED, REFUTED, UNVERIFIED = 0, 1, 2
_REPORT = re.compile(
    r"^(?P<path>.+?):(?P<line>\d+): (?P<kind>info|error): (?P<said>.*)"
)


class Verdict(enum.Enum):
    """What CrossHair said of a postcondition."""

    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not confirmed"
    UNMET = "precondition unmet"
    REFUTED = "refuted"
    MISSING = "not reported"


_SAID = {
    ("info", "Confirmed over all paths."): Verdict.CONFIRMED,
    ("info", "Not confirmed."): Verdict.NOT_CONFIRMED,
    ("info", "Unable to meet precondition."): Verdict.UNMET,
}


def status_of(claims: list[tuple[Expect, Verdict]]) -> int:
    """Judge the claims of a run.

    Returns
    -------
    int
        ``REFUTED`` when a claim about production code has a counterexample,
        else ``UNVERIFIED`` when any claim missed what it must come to, else
        ``VERIFIED``.
    """
    real = {Expect.CONFIRMED, Expect.OPTIONAL}
    if any(expect in real and got is Verdict.REFUTED for expect, got in claims):
        return REFUTED
    needed = {
        Expect.CONFIRMED: Verdict.CONFIRMED,
        Expect.REFUTED: Verdict.REFUTED,
        Expect.UNMET: Verdict.UNMET,
    }
    missed = any(needed.get(expect, got) is not got for expect, got in claims)
    return UNVERIFIED if missed else VERIFIED


def _read_line(path: Path, line: str) -> tuple[int, Verdict]:
    """Read one line of a report.

    Returns
    -------
    tuple[int, Verdict]
        The line of ``path`` CrossHair names and what it said of it.

    Raises
    ------
    UnverifiedError
        If the line has no known meaning, or is about another file.
    """
    match = _REPORT.match(line)
    # A line number is only evidence about the file it was read from.
    if match is not None and Path(match["path"]).resolve() == path.resolve():
        verdict = _SAID.get((match["kind"], match["said"]))
        if match["kind"] == "error" and match["said"].startswith("false when calling"):
            verdict = Verdict.REFUTED
        if verdict is not None:
            return int(match["line"]), verdict
    message = f"unrecognized output: {line}"
    raise UnverifiedError(message)


def _reported_claims(
    harness: ParsedHarness, function: str, output: str
) -> dict[int, tuple[Verdict, str]]:
    """Map each report line to the claims it settles.

    Returns
    -------
    dict[int, tuple[Verdict, str]]
        Claim lines and their evidence, including unreached postconditions.

    Raises
    ------
    UnverifiedError
        If a report is unknown, repeated or about another target.
    """
    # An unmet precondition is reported at its own line and leaves every claim
    # of the function unreached.
    preconditions = dict.fromkeys(
        harness.pre.get(function, []),
        harness.post[function],
    )
    claims = {number: [number] for number in harness.post[function]}
    reports: dict[int, tuple[Verdict, str]] = {}
    for line in filter(None, output.splitlines()):
        number, verdict = _read_line(harness.path, line)
        reached = preconditions if verdict is Verdict.UNMET else claims
        numbers = reached.get(number, claims.get(number, []))
        if not numbers or reports.keys() & set(numbers):
            message = f"unrecognized report: {line}"
            raise UnverifiedError(message)
        reports |= dict.fromkeys(numbers, (verdict, line))
    return reports


def read_report(
    harness: ParsedHarness, function: str, answer: tuple[int, str, str]
) -> dict[int, tuple[Verdict, str]]:
    """Read the report on one target, refusing whatever it does not recognize.

    A healthy CrossHair writes nothing to standard error, and exits 1 when it
    reports a counterexample and 0 otherwise, so anything else is a failure.

    Returns
    -------
    dict[int, tuple[Verdict, str]]
        The verdict and report line for each postcondition's source line.

    Raises
    ------
    UnverifiedError
        If CrossHair failed, or reported a line twice or one with no claim of
        ``function``.
    """
    failed = f"CrossHair failed with status {answer[0]}:\n{answer[2][-2000:]}"
    if answer[0] not in {0, 1} or answer[2]:
        raise UnverifiedError(failed)
    reports = _reported_claims(harness, function, answer[1])
    if answer[0] != any(said is Verdict.REFUTED for said, _ in reports.values()):
        raise UnverifiedError(failed)
    return reports


def describe(
    harness: ParsedHarness, reports: dict[int, tuple[Verdict, str]]
) -> tuple[list[str], int]:
    """Set each declared claim against what CrossHair reported.

    Returns
    -------
    tuple[list[str], int]
        One line per claim, and the status of the module.
    """
    claims: list[tuple[Expect, Verdict]] = []
    lines: list[str] = []
    found = harness.post
    for target in harness.targets:
        for number, expect in zip(found[target.function], target.expect, strict=True):
            verdict, said = reports.get(number, (Verdict.MISSING, ""))
            claims.append((expect, verdict))
            shown = verdict.value
            if expect is Expect.OPTIONAL and verdict is not Verdict.CONFIRMED:
                shown = f"not verified ({shown})"
            lines.append(
                f"{shown}: {harness.path.stem}.{target.function} line {number} "
                f"[{expect.value}]"
            )
            if verdict is Verdict.REFUTED:
                lines.append(f"    {said}")
    return lines, status_of(claims)


def versions() -> str:
    """Name what a verdict depends on: the interpreter and the two tools.

    Returns
    -------
    str
        One line of versions.
    """
    tools = " ".join(
        f"{name} {metadata.version(name)}" for name in ("crosshair-tool", "z3-solver")
    )
    return f"Python {sys.version.split()[0]} {tools}"
