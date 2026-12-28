"""Project frozen inventory and terminal attempts without revisiting the tree."""

import dataclasses
import types
import typing as typ

from rust_cleanup.artefact_contracts import GroupCounts

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_preview import ArtefactPreview
    from rust_cleanup.artefact_vocabulary import PreservationReason


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ArtefactReport:
    """Disjoint group populations for a finished sweep.

    For example, a profile refused during planning contributes to
    planning_preserved. A later refusal while taking its guard instead
    contributes to counts.preserved. Neither is a completed group.
    """

    initially_planned: int
    outside_mode: int
    counts: GroupCounts
    planning_preserved: cabc.Mapping[PreservationReason, int]
    unexamined: cabc.Mapping[PreservationReason, int]
    skipped_entries: int
    disabled_mounts: tuple[tuple[Path, PreservationReason], ...]

    @property
    def preserved(self) -> int:
        """Count old groups refused at planning or execution, excluding entries."""
        return sum(self.planning_preserved.values()) + self.counts.preserved


def _verified_counts(
    preview: ArtefactPreview,
    records: tuple[GroupDisposition, ...] | None,
    expected: int,
) -> GroupCounts:
    """Verify the kind and number of dispositions before aggregation.

    Returns
    -------
    GroupCounts
        Dry totals for a preview, terminal totals otherwise.

    Raises
    ------
    ValueError
        If a stream includes a misplaced state or misses a position.
    """
    if records is None:
        counts = GroupCounts.from_dispositions(preview.planned)
        if counts.planned != expected:
            msg = "preview state must be planned"
            raise ValueError(msg)
        return counts
    if len(records) != expected:
        msg = "terminal count differs from the executable plan"
        raise ValueError(msg)
    counts = GroupCounts.from_dispositions(records)
    if counts.planned:
        msg = "planned state in terminal records"
        raise ValueError(msg)
    return counts


def project(
    preview: ArtefactPreview,
    records: tuple[GroupDisposition, ...] | None = None,
    *,
    outside_mode: int = 0,
) -> ArtefactReport:
    """Reduce one finished selection with or without terminal records.

    For example, project(preview) reports a dry run. Passing an empty
    tuple instead requires zero executable positions.

    Returns
    -------
    ArtefactReport
        Immutable counters without duplicate group or member arrays.

    Raises
    ------
    ValueError
        If positions were lost, duplicated or reported in the wrong state.
    """
    size = len(preview.planned)
    limit = 0 if records is None else size
    if not 0 <= outside_mode <= limit:
        msg = "invalid number of positions outside mode"
        raise ValueError(msg)
    expected = size - outside_mode
    counts = _verified_counts(preview, records, expected)
    return ArtefactReport(
        initially_planned=expected,
        outside_mode=outside_mode,
        counts=counts,
        planning_preserved=types.MappingProxyType(dict(preview.preserved)),
        unexamined=types.MappingProxyType(dict(preview.unexamined)),
        skipped_entries=preview.skipped_entries,
        disabled_mounts=preview.disabled_mounts,
    )
