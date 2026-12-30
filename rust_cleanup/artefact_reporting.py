"""Project frozen inventory and terminal attempts without revisiting the tree."""

import contextlib
import dataclasses
import types
import typing as typ

from rust_cleanup.artefact_contracts import GroupCounts
from rust_cleanup.errors import preserve_primary

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.artefact_contracts import GroupDisposition
    from rust_cleanup.artefact_preview import ArtefactPreview
    from rust_cleanup.artefact_vocabulary import PreservationReason
    from rust_cleanup.sweep_telemetry import SweepTrace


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
        For count mismatches, duplicate identities or misplaced states.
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


@contextlib.contextmanager
def group_stage(
    trace: SweepTrace, operation: str, *, mode: str | None = None
) -> cabc.Generator[dict[str, object]]:
    """Bracket a real inventory or filesystem stage outside both guards.

    Yields
    ------
    dict[str, object]
        Finish fields. For example, update groups_completed only after
        the outer batch returns or unwinds.

    Notes
    -----
    Propagate the original interruption even if the finish sink fails.
    """
    common: dict[str, object] = {"correlation": trace.correlation, "dry_run": False}
    if mode is not None:
        common["mode"] = mode
    span = trace.span()
    trace.events.emit(operation, "start", **common)
    fields: dict[str, object] = {"outcome": "completed"}
    try:
        yield fields
    except BaseException as primary:
        fields["outcome"] = "failed"
        with preserve_primary(primary, "Group finish"):
            trace.events.emit(
                operation, "finish", duration_ms=span.close(), **common, **fields
            )
        raise
    trace.events.emit(operation, "finish", duration_ms=span.close(), **common, **fields)


def deletion_fields(counts: GroupCounts, *, lost_usage: bool) -> dict[str, object]:
    """Summarize only the records delivered by one filesystem.

    Returns
    -------
    dict[str, object]
        Separate counters even for a stage with only refusals.
    """
    outcome = "incomplete" if lost_usage else "completed"
    return {
        "outcome": "failed" if counts.failed else outcome,
        "groups_completed": counts.completed,
        "groups_failed": counts.failed,
        "groups_preserved": counts.preserved,
        "completed_member_paths": counts.completed_member_paths,
        "affected_retained_targets": counts.affected_retained_targets,
    }
