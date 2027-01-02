"""Classify selection evidence before any walk or reporting takes place.

Count only the bounded categories returned by root selection. An invalid
explicit argument withholds the entire request. Discovery owns later walk
failures, so this partition alone never establishes complete coverage.
"""

import collections
import dataclasses
import enum
import typing as typ

from rust_cleanup.errors import UninspectedSelectionError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.roots import RootSelection


class Origin(enum.StrEnum):
    """Source that determined the effective scan scope."""

    BUILTIN = "builtin"
    CONFIG = "config"
    CLI = "cli"


class SkipReason(enum.StrEnum):
    """Bounded causes shared by skipped roots and rejected arguments."""

    MISSING = "missing"
    NOT_DIRECTORY = "not-directory"
    DUPLICATE = "duplicate"
    NESTED = "nested"
    UNREADABLE = "unreadable"
    UNSAFE_DEFAULT = "unsafe-default"


class RootFault(enum.StrEnum):
    """Why a selected root was not completely walked."""

    REDIRECTED = "redirected"
    PARENT_LINKED = "parent-linked"
    MISSING = "missing"
    UNINSPECTABLE = "uninspectable"
    WALK_FAILED = "walk-failed"


FAULT_COUNTERS = {fault: f"root_{fault.value.replace('-', '_')}" for fault in RootFault}


def fault_counts(faults: cabc.Iterable[tuple[object, RootFault]]) -> dict[str, int]:
    """Count failed roots by reason, without their paths.

    Parameters
    ----------
    faults : collections.abc.Iterable[tuple[object, RootFault]]
        Failed roots with their reasons.

    Returns
    -------
    dict[str, int]
        Each reason that occurred, under its counter's name.

    Examples
    --------
    >>> fault_counts((("/a", RootFault.PARENT_LINKED),))
    {'root_parent_linked': 1}
    """
    counts = collections.Counter(fault for _, fault in faults)
    return {FAULT_COUNTERS[fault]: count for fault, count in counts.items()}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RootCoverage:
    """Partition a request, leaving discovery counts to the subsequent walk.

    An explicit rejection withholds all other arguments, including valid ones.
    For example, rejecting the only argument yields zero withheld entries.
    """

    origin: Origin
    requested: int
    effective: int
    absent: int
    invalid: int
    deduplicated: int
    failed: bool
    withheld: int | None


def _partition(reasons: tuple[SkipReason, ...]) -> tuple[int, int, int]:
    """Classify each exclusion once, including a rejected explicit argument.

    Returns
    -------
    tuple[int, int, int]
        Absent, invalid and redundant counts. A nested root is redundant.
    """
    absent = reasons.count(SkipReason.MISSING)
    redundant = reasons.count(SkipReason.DUPLICATE) + reasons.count(SkipReason.NESTED)
    return absent, len(reasons) - absent - redundant, redundant


def require_inspected(selection: RootSelection) -> tuple[Path, ...]:
    """Give the roots of a selection that may be swept.

    Parameters
    ----------
    selection : RootSelection
        What :func:`rust_cleanup.roots.select_scan_roots` answered.

    Returns
    -------
    tuple[pathlib.Path, ...]
        The selected roots.

    Raises
    ------
    UninspectedSelectionError
        If any root could not be inspected.
    """
    if selection.inspection_failed:
        msg = "refusing to clean up; a scan root could not be inspected"
        raise UninspectedSelectionError(msg)
    return selection.roots


def selected(selection: RootSelection) -> RootCoverage:
    """Summarize a selection irrespective of whether a walk can begin.

    Returns
    -------
    RootCoverage
        For example, an empty configuration requests zero roots.
    """
    reasons = tuple(item.reason for item in selection.skipped)
    absent, invalid, redundant = _partition(reasons)
    return RootCoverage(
        origin=selection.origin,
        requested=len(selection.roots) + len(reasons),
        effective=len(selection.roots),
        absent=absent,
        invalid=invalid,
        deduplicated=redundant,
        failed=selection.inspection_failed,
        withheld=None,
    )


def refused(requested: int, reason: SkipReason) -> RootCoverage:
    """Account for a stop at the first invalid argument.

    Returns
    -------
    RootCoverage
        For example, one missing argument among three withholds two roots.
    """
    absent, invalid, redundant = _partition((reason,))
    return RootCoverage(
        origin=Origin.CLI,
        requested=requested,
        effective=0,
        absent=absent,
        invalid=invalid,
        deduplicated=redundant,
        failed=True,
        withheld=requested - 1,
    )


def split_unsafe_defaults(
    canonical_home: Path, roots: cabc.Sequence[Path]
) -> tuple[list[Path], list[Path]]:
    """Separate the default roots that would swallow the home directory.

    An alias to the home or to one of its ancestors would cover every narrower
    root and much besides. The rule compares names only, so both arguments
    must already be canonical.

    Parameters
    ----------
    canonical_home : pathlib.Path
        The resolved home directory.
    roots : collections.abc.Sequence[pathlib.Path]
        Resolved default roots.

    Returns
    -------
    tuple[list[pathlib.Path], list[pathlib.Path]]
        The roots that may be swept, and those that may not.

    Examples
    --------
    >>> from pathlib import Path
    >>> split_unsafe_defaults(Path("/home/dev"), (Path("/home"), Path("/srv")))
    ([PosixPath('/srv')], [PosixPath('/home')])
    """
    swallowing = [root for root in roots if canonical_home.is_relative_to(root)]
    return [root for root in roots if root not in swallowing], swallowing
