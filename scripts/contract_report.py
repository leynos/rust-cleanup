"""Read CrossHair's reports and judge what each postcondition came to.

Nothing here runs a process. :mod:`scripts.contract_search` does that, hands
each report here, and takes anything this module cannot recognize as not
verified. :func:`judge` decides what each claim came to and :func:`render`
words it. No function here reads a file's contents; the one filesystem access
is in ``_read_line``, which resolves the path CrossHair names and the
harness's own, so that a link to the harness counts as the harness. The
listing, reports and verdict use the same line numbers from
``scripts.contract_source.read_harness``. :mod:`scripts.spread_contracts`
reads its reports here too, and it and the runner print the line from
``versions``.
"""

import dataclasses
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
        If the line has no known meaning, is about another file, or names a
        path or line number that cannot exist.
    """
    message = f"unrecognized output: {line}"
    match = _REPORT.match(line)
    if match is None:
        raise UnverifiedError(message)
    try:
        # A line number is only evidence about the file it was read from.
        is_about_harness = Path(match["path"]).resolve() == path.resolve()
        number = int(match["line"])
    except (OSError, ValueError) as fault:
        # A NUL in the path or thousands of digits cannot name a real line.
        raise UnverifiedError(message) from fault
    verdict = _SAID.get((match["kind"], match["said"]))
    if match["kind"] == "error" and match["said"].startswith("false when calling"):
        verdict = Verdict.REFUTED
    if verdict is None or not is_about_harness:
        raise UnverifiedError(message)
    return number, verdict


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


@dataclasses.dataclass(frozen=True, slots=True)
class Claim:
    """What one declared postcondition came to.

    Attributes
    ----------
    name : str
        The harness module and function, as ``module.function``.
    line : int
        The source line of the postcondition.
    expect : Expect
        What the manifest says it must come to.
    verdict : Verdict
        What CrossHair said of it.
    said : str
        CrossHair's report line; empty when there was none.
    """

    name: str
    line: int
    expect: Expect
    verdict: Verdict
    said: str


def judge(
    harness: ParsedHarness, reports: dict[int, tuple[Verdict, str]]
) -> tuple[tuple[Claim, ...], int]:
    """Set each declared claim against what CrossHair reported.

    Returns
    -------
    tuple[tuple[Claim, ...], int]
        Each claim of the module, and the status of the module.

    Examples
    --------
    >>> claims, status = judge(parsed, {})  # doctest: +SKIP
    """
    claims = tuple(
        Claim(
            f"{harness.path.stem}.{target.function}",
            number,
            expect,
            *reports.get(number, (Verdict.MISSING, "")),
        )
        for target in harness.targets
        for number, expect in zip(
            harness.post[target.function], target.expect, strict=True
        )
    )
    return claims, status_of([(claim.expect, claim.verdict) for claim in claims])


def render(claims: tuple[Claim, ...]) -> list[str]:
    """Word each claim for a reader.

    Returns
    -------
    list[str]
        One line per claim, with CrossHair's own line under a counterexample.

    Examples
    --------
    >>> claim = Claim("demo.held", 7, Expect.CONFIRMED, Verdict.CONFIRMED, "")
    >>> render((claim,))
    ['confirmed: demo.held line 7 [confirmed]']
    """
    lines: list[str] = []
    for claim in claims:
        shown = claim.verdict.value
        optional = claim.expect is Expect.OPTIONAL
        if optional and claim.verdict is not Verdict.CONFIRMED:
            shown = f"not verified ({shown})"
        lines.append(f"{shown}: {claim.name} line {claim.line} [{claim.expect.value}]")
        if claim.verdict is Verdict.REFUTED:
            lines.append(f"    {claim.said}")
    return lines


def versions() -> str:
    """Name what a verdict depends on: the interpreter and the two tools.

    Returns
    -------
    str
        One line of versions.

    Raises
    ------
    UnverifiedError
        If one of the tools is not installed, so nothing can be verified.
    """
    try:
        tools = " ".join(
            f"{name} {metadata.version(name)}"
            for name in ("crosshair-tool", "z3-solver")
        )
    except metadata.PackageNotFoundError as fault:
        message = f"{fault.name} is not installed"
        raise UnverifiedError(message) from fault
    return f"Python {sys.version.split()[0]} {tools}"
