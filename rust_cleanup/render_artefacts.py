"""Show planned or actual group outcomes and escape every displayed name.

This module renders the artefact part of a dry run's report, after the lines of
:mod:`rust_cleanup.render`. :func:`render_preview` writes to standard output
the summary of an :class:`~rust_cleanup.artefact_preview.ArtefactPreview`: how
many old groups eligible for guarded removal, their size, and what would be
kept or was not examined. With ``verbose`` it first names each target with
planned groups, and each group. :data:`PHRASES` holds the text for every reason
a group or target is kept.

For a real sweep, render_groups separates planning refusals from terminal
records and warns once for removal errors. Every path passes
through :func:`rust_cleanup.render.shown`.
"""

import collections
import sys
import typing as typ

from rust_cleanup.artefact_vocabulary import GroupState
from rust_cleanup.artefact_vocabulary import PreservationReason as Reason
from rust_cleanup.render import shown

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import pathlib

    from rust_cleanup import artefact_contracts as contracts
    from rust_cleanup.artefact_preview import ArtefactPreview
    from rust_cleanup.artefact_reporting import ArtefactReport

_DAY: typ.Final = 86400

PHRASES: typ.Final[dict[Reason, str]] = {
    Reason.ACTIVE_BUILD: "a build may be using this build tree",
    Reason.LEASE_HELD: "another process holds this build tree's lease",
    Reason.LEASE_CUSTODY_PENDING: "a pending custody link protects this build tree",
    Reason.LEASE_UNKNOWN: "this build tree's lease could not be checked",
    Reason.WHOLE_TARGET_IN_UNIT: "a whole target in this build tree is to be removed",
    Reason.BATCH_GROUP_CAP: "over the limit of one run for one build tree",
    Reason.BATCH_HOLD_TIME: "the time limit for one build tree ran out",
    Reason.CANCELLED: "the run was cancelled",
    Reason.GUARD_BUSY: "a build lock is held",
    Reason.GUARD_LOCK_MISSING: "a build lock file is missing",
    Reason.GUARD_LOCK_UNLISTED: "there is a build lock that is not recognized",
    Reason.GUARD_UNKNOWN: "the build locks could not be checked",
    Reason.REMOVAL_FAILED: "a file could not be removed",
    Reason.GUARD_FILESYSTEM_UNSUPPORTED: "the file system cannot be locked reliably",
    Reason.ATIME_DISABLED: "access times are not recorded",
    Reason.ATIME_OVERLAY: "it is on an overlay file system",
    Reason.ATIME_MOUNT_UNMATCHED: "the file system's mount could not be found",
    Reason.ATIME_SOURCES_DISAGREE: "it is unclear whether access times are recorded",
    Reason.ATIME_UNREADABLE: "the mount settings could not be read",
    Reason.ATIME_EVIDENCE_READ_REFUSED: (
        "its access times could not be read without changing them"
    ),
    Reason.FINGERPRINT_UNKNOWN: "its fingerprint is not recognized",
    Reason.REVALIDATION_CHANGED: "it changed during the run",
    Reason.RECOVERY_WATERMARK: "filesystem usage fell below the recovery watermark",
    Reason.USAGE_UNAVAILABLE: "filesystem usage could not be measured",
    Reason.INVENTORY_UNAVAILABLE: (
        "part of this build tree, or its disk usage, could not be read"
    ),
    Reason.ORPHAN_ENTRY: "no fingerprint accounts for it",
    Reason.UNRECOGNIZED_NAME: "its name is not recognized",
    Reason.AMBIGUOUS_BUILD_ENTRY: "a build directory entry could mean two things",
    Reason.UNRECOGNIZED_UNIT_ENTRY: "a unit directory holds something unexpected",
    Reason.UNSUPPORTED_LAYOUT: "the directory layout is not supported",
    Reason.NESTED_TARGET_ROOT: "it holds another build tree",
    Reason.MEMBER_LINK: "one of its files is a link",
    Reason.MEMBER_OTHER_DEVICE: "one of its files is on another file system",
    Reason.UNWITNESSED_KIND: "a build might not restore this kind of file",
    Reason.NO_OUTPUT: "it has no output to remove",
    Reason.SHARED_FINGERPRINT: "another item shares its fingerprint",
    Reason.RUN_GROUP_CAP: "over the limit of one run",
}


# The step from one binary unit to the next.
_STEP: typ.Final = 1024


def _size(total: int) -> str:
    """Say a number of bytes to one decimal place in a binary unit.

    Returns
    -------
    str
        Such as ``16 B`` or ``3.2 GiB``.

    Examples
    --------
    >>> _size(1023), _size(1024), _size(3 * 1024**3 + 200 * 1024**2)
    ('1023 B', '1.0 KiB', '3.2 GiB')
    """
    if total < _STEP:
        return f"{total} B"
    value, units = total / _STEP, ["KiB", "MiB", "GiB", "TiB"]
    while round(value, 1) >= _STEP and len(units) > 1:
        value /= _STEP
        del units[0]
    return f"{value:.1f} {units[0]}"


def _ranked(counts: cabc.Mapping[Reason, int]) -> list[tuple[str, int]]:
    """Put each reason's phrase with its count, the largest count first.

    Returns
    -------
    list[tuple[str, int]]
        Equal counts in the order of their phrases.
    """
    pairs = ((PHRASES[reason], count) for reason, count in counts.items())
    return sorted(pairs, key=lambda pair: (-pair[1], pair[0]))


def _group_path(group: contracts.ArtefactGroup) -> pathlib.Path:
    """Name a group by its fingerprint directory, or per-unit by its unit.

    Returns
    -------
    pathlib.Path
        A per-unit group is one directory, its only top-level member.
    """
    named = (root for root in group.roots if "/.fingerprint/" in f"/{root}")
    return group.target / next(named, group.roots[0])


def _group_lines(
    planned: cabc.Sequence[contracts.GroupDisposition], now: float
) -> cabc.Iterator[str]:
    """Name each target with planned groups, then its groups in their order.

    Yields
    ------
    str
        One line.
    """
    targets: dict[pathlib.Path, list[contracts.GroupDisposition]] = {}
    for record in planned:
        targets.setdefault(record.group.target, []).append(record)
    for target, records in targets.items():
        size = _size(sum(record.estimated_bytes for record in records))
        yield f"  Target {target}: {len(records)} old group(s), about {size}"
        for record in records:
            days = int((now - record.group.last_used) // _DAY)
            path = _group_path(record.group)
            unit = "day" if days == 1 else "days"
            yield f"  Planned group, not removed: {path} (not used for {days} {unit})"


def _kept_lines(preview: ArtefactPreview) -> cabc.Iterator[str]:
    """Say how many old groups would be kept, by reason, naming mounts.

    Yields
    ------
    str
        One line.
    """
    mounts: dict[str, list[str]] = {}
    for point, reason in preview.disabled_mounts:
        mounts.setdefault(PHRASES[reason], []).append(str(point))
    yield f"  Old groups it would keep, by reason: {sum(preview.preserved.values())}"
    for phrase, count in _ranked(preview.preserved):
        where = f" (on {', '.join(mounts[phrase])})" if phrase in mounts else ""
        yield f"    {count}: {phrase}{where}"


def _unexamined_line(unexamined: cabc.Mapping[Reason, int]) -> str:
    """Say how many targets the figures leave out, and why.

    Returns
    -------
    str
        The line; one reason needs no count of its own.
    """
    ranked = _ranked(unexamined)
    why = (
        ranked[0][0]
        if len(ranked) == 1
        else "; ".join(f"{count}: {phrase}" for phrase, count in ranked)
    )
    total = sum(unexamined.values())
    return (
        f"  Targets not examined: {total} ({why}); their groups are not counted above"
    )


def _lines(preview: ArtefactPreview, *, verbose: bool) -> cabc.Iterator[str]:
    """Give the preview's lines in their order.

    Yields
    ------
    str
        One line, with the names in it as they are.
    """
    yield "Artefact preview: dry run only. No groups were removed."
    if verbose:
        yield from _group_lines(preview.planned, preview.judged_at)
    planned = len(preview.planned)
    targets = len({record.group.target for record in preview.planned})
    size = _size(preview.estimated_bytes)
    yield (
        f"  Old groups eligible for guarded removal: {planned}, "
        f"in {targets} kept target(s)"
    )
    yield f"  Estimated size of those files: {size} (not a measure of space freed)"
    yield from _kept_lines(preview)
    if preview.unexamined:
        yield _unexamined_line(preview.unexamined)
    yield f"  Entries not recognized as groups, and kept: {preview.skipped_entries}"


def render_preview(preview: ArtefactPreview, *, verbose: bool) -> None:
    """Print the preview on standard output.

    Parameters
    ----------
    preview : ArtefactPreview
        What the dry run found.
    verbose : bool
        Whether to name each target with planned groups, and each group.
    """
    for line in _lines(preview, verbose=verbose):
        print(shown(line, sys.stdout))


def _execution_lines(
    tally: ArtefactReport, records: tuple[contracts.GroupDisposition, ...]
) -> cabc.Iterator[str]:
    """Separate groups refused before selection from later stops.

    Yields
    ------
    str
        One summary line or reason, with names escaped by the caller.
    """
    counts = tally.counts
    yield (
        f"Artefact groups: {tally.initially_planned} planned, "
        f"{counts.completed} completed, {counts.failed} failed, "
        f"{tally.preserved} preserved."
    )
    yield (
        f"  Member paths removed: {counts.completed_member_paths} "
        f"in {counts.affected_retained_targets} retained target(s)"
    )
    yield f"  Eligible groups outside the active modes: {tally.outside_mode}"
    yield f"  Entries not recognized as groups, and kept: {tally.skipped_entries}"
    if tally.unexamined:
        yield _unexamined_line(tally.unexamined)
    for phrase, count in _ranked(tally.planning_preserved):
        yield f"  Preserved during planning ({count}): {phrase}"
    for point, reason in tally.disabled_mounts:
        yield f"  Check access-time recording on {point}: {PHRASES[reason]}"
    reasons = collections.Counter(
        r.reason for r in records if r.state is GroupState.PRESERVED and r.reason
    )
    for phrase, count in _ranked(reasons):
        yield f"  Preserved during execution ({count}): {phrase}"


def render_groups(
    tally: ArtefactReport,
    records: tuple[contracts.GroupDisposition, ...],
    *,
    verbose: bool,
) -> None:
    """Report a finished real selection after all guards have unwound.

    For example, a partially removed group contributes member paths and
    a warning, without contributing a completed group.
    """
    for line in _execution_lines(tally, records):
        print(shown(line, sys.stdout))
    if tally.counts.failed or any(r.reason is Reason.REMOVAL_FAILED for r in records):
        print("Warning: some artefact members could not be removed.", file=sys.stderr)
    if verbose:
        for record in records:
            path = _group_path(record.group)
            why = f" ({PHRASES[record.reason]})" if record.reason else ""
            print(shown(f"  Group {record.state.value}: {path}{why}", sys.stdout))
            for member in record.completed_members:
                name = record.group.target / member
                print(shown(f"    Removed member: {name}", sys.stdout))
