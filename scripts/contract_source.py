"""Read source lines for the claims in the verification manifest.

Only ``read_harness`` reads a file. It supplies both preconditions and
postconditions to the verification runner before the first target listing.
"""

import ast
import dataclasses
import enum
import json
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


class Expect(enum.Enum):
    """What a postcondition must come to for the run to succeed."""

    CONFIRMED = "required"
    OPTIONAL = "not required"
    REFUTED = "control: must be refuted"
    UNMET = "control: precondition must be unmet"


@dataclasses.dataclass(frozen=True, slots=True)
class Target:
    """One harness function and its postconditions, in source order."""

    function: str
    expect: tuple[Expect, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Harness:
    """A harness module and the targets it must offer."""

    path: Path
    targets: tuple[Target, ...]


class UnverifiedError(Exception):
    """A module whose report cannot be taken as verification."""


@dataclasses.dataclass(frozen=True, slots=True)
class ParsedHarness(Harness):
    """A manifest entry with both sets of line numbers from one source read."""

    pre: dict[str, list[int]]
    post: dict[str, list[int]]


def read_harness(harness: Harness) -> ParsedHarness:
    """Read the contract lines once, before asking CrossHair about the module.

    Returns
    -------
    ParsedHarness
        For example, a single ``post:`` on line 5 of ``held`` gives
        ``post == {"held": [5]}``.

    Raises
    ------
    UnverifiedError
        If the source cannot be read, decoded as UTF-8 or parsed as Python.
    """
    try:
        source = harness.path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(harness.path))
    except (OSError, SyntaxError, ValueError) as error:
        message = f"cannot read harness {harness.path}: {error}"
        raise UnverifiedError(message) from error

    lines = source.split("\n")
    pre = _conditions(tree, lines, "pre:")
    post = _conditions(tree, lines, "post:")
    return ParsedHarness(harness.path, harness.targets, pre, post)


def _conditions(
    tree: ast.Module, lines: list[str], keyword: str
) -> dict[str, list[int]]:
    """Index one kind of clause, such as ``pre:``, by function name.

    Returns
    -------
    dict[str, list[int]]
        Source lines for each function with matching clauses.
    """
    found = {
        node.name: [
            number
            for number in range(node.lineno, (node.end_lineno or node.lineno) + 1)
            if lines[number - 1].strip().startswith(keyword)
        ]
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }
    return {name: numbers for name, numbers in found.items() if numbers}


def _listing_entry(value: object) -> tuple[str, bool]:
    """Read one target, including those marked unchecked.

    Returns
    -------
    tuple[str, bool]
        For example, ``("demo.held", False)`` for a skipped target.

    Raises
    ------
    UnverifiedError
        If either field is missing or malformed.
    """
    match value:
        case {"name": str() as name, "checked": bool() as checked} if name.strip():
            return name, checked
    message = "unreadable target list: invalid name or checked flag"
    raise UnverifiedError(message)


def _checked_names(listing: str) -> set[str]:
    """Read the checked functions, dropping prefixes such as ``demo.``.

    Returns
    -------
    set[str]
        The checked names.

    Raises
    ------
    UnverifiedError
        If the listing cannot be read.
    """
    try:
        targets = json.loads(listing)["targets"]
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        message = "unreadable target list: invalid JSON or missing targets"
        raise UnverifiedError(message) from error
    if not isinstance(targets, list):
        message = "unreadable target list: expected an array"
        raise UnverifiedError(message)
    entries = map(_listing_entry, targets)
    return {name.rsplit(".", 1)[-1] for name, checked in entries if checked}


def check_targets(harness: ParsedHarness, listing: str) -> None:
    """Require CrossHair to analyse exactly the declared targets.

    Raises
    ------
    UnverifiedError
        If the harness's claims differ from the manifest, a declared target is
        skipped, or an undeclared one is offered.
    """
    counted = {name: len(lines) for name, lines in harness.post.items()}
    stated = {target.function: len(target.expect) for target in harness.targets}
    if counted != stated:
        message = f"manifest declares {stated}, the harness states {counted}"
        raise UnverifiedError(message)
    checked = _checked_names(listing)
    declared = {target.function for target in harness.targets}
    if checked != declared:
        message = (
            f"skipped {sorted(declared - checked)}, "
            f"undeclared {sorted(checked - declared)}"
        )
        raise UnverifiedError(message)
