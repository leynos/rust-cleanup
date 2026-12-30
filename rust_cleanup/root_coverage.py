"""Classify selection evidence before any walk or reporting takes place.

Count only the bounded categories returned by root selection. An invalid
explicit argument withholds the entire request. Discovery owns later walk
failures, so this partition alone never establishes complete coverage.
"""

import dataclasses
import enum
import typing as typ

if typ.TYPE_CHECKING:
    from rust_cleanup.roots import RootSelection, ScanRootError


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


def refused(requested: int, error: ScanRootError) -> RootCoverage:
    """Account for a stop at the first invalid argument.

    Returns
    -------
    RootCoverage
        For example, one missing argument among three withholds two roots.
    """
    absent, invalid, redundant = _partition((error.reason,))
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
