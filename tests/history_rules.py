"""The second judge: a whole sweep's outcome predicted from the design.

The rules follow sections 5, 6, 8 and 12 of ``docs/design-doc.md`` and the
reason table of the users' guide. They read the world's facts as the sweep
started, its readings and its interruptions, and import no production function
and no production reason constant.
"""

import collections
import dataclasses
import typing as typ

import history_facts as model
import pressure_strategies as drawn
from history_labels import FLOOR as FLOOR
from history_labels import _late_class as _late_class
from history_labels import classes as classes

from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import BuildStatus, LeaseStatus, ScopeStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.config import CleanupConfig
    from rust_cleanup.diagnostics import FilesystemDiagnostics


@dataclasses.dataclass(slots=True)
class Outcome:
    """What a sweep decided for one filesystem."""

    mode: Mode
    saved: Mode | None
    kept: dict[Path, str] = dataclasses.field(default_factory=dict)
    offered: list[Path] = dataclasses.field(default_factory=list)
    attempts: list[tuple[Path, bool]] = dataclasses.field(default_factory=list)
    unprocessed: list[tuple[Path, str]] = dataclasses.field(default_factory=list)
    planned: list[Path] = dataclasses.field(default_factory=list)
    recovered: bool = True
    unmeasured: bool = False
    uncertain: int = 0


def _lease_reason(facts: model.Facts) -> str | None:
    """Name a lease that keeps its target.

    Returns
    -------
    str | None
        A reason, or ``None`` for a free lease.
    """
    return {LeaseStatus.BUSY: "lease-held", LeaseStatus.UNKNOWN: "lease-unknown"}.get(
        facts.lease
    )


def _at_planning(facts: model.Facts, age: float | None, cutoff: int) -> str | None:
    """Name why planning keeps a target.

    Returns
    -------
    str | None
        The first reason that applies, or ``None`` to plan its deletion.
    """
    if age is None:
        return "unknown-activity"
    if facts.build is not BuildStatus.FREE:
        return "active-build"
    if facts.lock is not False:
        return "cargo-lock"
    return _lease_reason(facts) or (None if age > cutoff else "recent-activity")


def _before_removal(facts: model.Facts, seen: model.Facts) -> str | None:
    """Name the first check before removal that fails, in the documented order.

    Returns
    -------
    str | None
        A reason, or ``None`` to remove the target.
    """
    checks = (
        (facts.inode != seen.inode, "path-replaced"),
        (facts.build is not BuildStatus.FREE, "active-build"),
        (facts.lock is not False, "cargo-lock"),
        (facts.mtime is None, "unknown-activity"),
        (facts.mtime != seen.mtime, "revalidation-changed"),
        (facts.evidence is not None, "evidence-lost"),
        (facts.scope is not ScopeStatus.IN_SCOPE, "evidence-lost"),
        (facts.mount is not None, facts.mount),
    )
    return _lease_reason(facts) or next(
        (reason for failed, reason in checks if failed), None
    )


def _interrupted_facts(
    record: model.Record, number: int, place: int, facts: model.Facts
) -> model.Facts:
    """Apply the scripted changes at this plan position in their given order.

    Returns
    -------
    model.Facts
        The original facts if no interruption names this position.
    """
    for item in record.script.interruptions:
        if (item.filesystem, item.position) == (number, place):
            facts = model.changed(facts, item.change, record.now)
    return facts


def _attempt(outcome: Outcome, record: model.Record, number: int, place: int) -> bool:
    """Decide one planned target, after the changes that land at its place.

    Returns
    -------
    bool
        Whether its removal was attempted.
    """
    path = outcome.planned[place]
    seen = facts = record.before[path]
    facts = _interrupted_facts(record, number, place, facts)
    outcome.offered.append(path)
    reason = _before_removal(facts, seen)
    if reason is None:
        outcome.attempts.append((path, not facts.fails))
        return True
    outcome.kept[path] = reason
    outcome.uncertain += (
        reason == "active-build" and facts.build is BuildStatus.UNCERTAIN
    )
    return False


def _stop_reason(usage: float | None, watermark: int | None) -> str | None:
    """Name unavailable usage or strict recovery; equality keeps reclaiming.

    Returns
    -------
    str | None
        For example, usage equal to the watermark produces no stop reason.
    """
    if usage is None:
        return "usage-unavailable"
    if watermark is not None and usage < watermark:
        return "recovery-watermark"
    return None


def _carry_out(
    outcome: Outcome, record: model.Record, number: int, watermark: int | None
) -> None:
    """Walk the plan, removing until recovery or a reading fails."""
    readings = record.script.readings[number]
    usage, taken = readings[0], 1
    for place in range(len(outcome.planned)):
        stop = _stop_reason(usage, watermark)
        if stop is not None:
            outcome.unprocessed = [(item, stop) for item in outcome.planned[place:]]
            break
        if _attempt(outcome, record, number, place) and watermark is not None:
            usage = readings[min(taken, len(readings) - 1)]
            taken += 1
    outcome.planned = []
    outcome.unmeasured = usage is None
    outcome.recovered = watermark is None or (usage is not None and usage < watermark)


def _plan(
    outcome: Outcome, record: model.Record, paths: list[Path], cutoff: int
) -> None:
    """Sort each target into kept, with its reason, or planned oldest first."""
    for path in paths:
        facts = record.before[path]
        age = None if facts.mtime is None else record.now - facts.mtime
        reason = _at_planning(facts, age, cutoff)
        if reason is None:
            outcome.planned.append(path)
        else:
            outcome.kept[path] = reason
    outcome.planned.sort(key=lambda path: (record.before[path].mtime, str(path)))


def predict(config: CleanupConfig, record: model.Record, number: int) -> Outcome:
    """Predict one filesystem's outcome.

    Returns
    -------
    Outcome
        What the design says this sweep does there.
    """
    history = record.histories[number]
    saved = drawn.latched_mode(history, config) if history else None
    first = record.script.readings[number][0]
    paths = _owned_paths(record.before, number)
    if first is None:
        return Outcome(
            saved or Mode.NORMAL,
            saved,
            dict.fromkeys(paths, "usage-unavailable"),
            unmeasured=True,
        )
    mode = drawn.latched_mode([*history, first], config)
    outcome = Outcome(mode, saved)
    _plan(outcome, record, paths, drawn.stale_after(mode, config))
    if record.script.dry_run:
        return outcome
    watermarks = {
        Mode.PRESSURE: config.pressure.exit_percent,
        Mode.CRITICAL: config.critical.exit_percent,
    }
    _carry_out(outcome, record, number, watermarks.get(mode))
    if not outcome.unmeasured:
        outcome.saved = mode
    return outcome


def _owned_paths(paths: cabc.Iterable[Path], number: int) -> list[Path]:
    """Select observed names belonging to one model filesystem.

    Returns
    -------
    list[Path]
        Names in their original order; for example, no other mount is included.
    """
    return [path for path in paths if model.owner(path) == number]


def _owned_calls(record: model.Record, number: int) -> list[tuple[Path, bool]]:
    """Select one filesystem's observed attempt sequence.

    Returns
    -------
    list[tuple[Path, bool]]
        Attempts in order, including unsuccessful attempts.
    """
    return [call for call in record.calls if model.owner(call[0]) == number]


def _observed(record: model.Record, number: int) -> Outcome:
    """Read one filesystem's outcome from what the sweep reported.

    Returns
    -------
    Outcome
        The sweep's own account.
    """
    found = record.diagnostics[number]
    return Outcome(
        found.selected_mode,
        record.saved[number],
        {item.path: item.reason for item in found.protected_details},
        _owned_paths(record.offered, number),
        _owned_calls(record, number),
        [(item.path, item.decision) for item in found.unprocessed],
        list(found.planned_deletions),
        found.exit_reached,
        # A failed reread leaves no flag on the record but a stopped recovery.
        found.recovery_unavailable or None in record.served[number],
        found.uncertain_inspections,
    )


def _endings(
    found: FilesystemDiagnostics, removed: list[Path], failed: list[Path]
) -> collections.Counter[Path]:
    """Partition observed target endings, retaining multiplicity.

    Returns
    -------
    collections.Counter[Path]
        For example, a duplicated ending has count two rather than disappearing.
    """
    return collections.Counter([
        *(item.path for item in found.protected_details),
        *(item.path for item in found.unprocessed),
        *found.planned_deletions,
        *removed,
        *failed,
    ])


def _account(record: model.Record, number: int) -> list[str]:
    """Check that every target ends in exactly one place, by the ports' record.

    Returns
    -------
    list[str]
        What disagrees; empty when the account balances.
    """
    found = record.diagnostics[number]
    mine = _owned_calls(record, number)
    removed = [path for path, done in mine if done]
    failed = [path for path, done in mine if not done]
    ends = _endings(found, removed, failed)
    present = _owned_paths(record.before, number)
    counts = (found.protected, found.failed, found.deleted)
    true_counts = (
        len(found.protected_details),
        len(failed),
        len(removed) + len(found.planned_deletions),
    )
    wrong = (
        (found.deleted_paths != removed, "reported removals are not those made"),
        (
            [item.path for item in found.deletion_failures] != failed,
            "reported failures are not those met",
        ),
        (
            ends != collections.Counter(present),
            f"a target has no single outcome: {ends}",
        ),
        (counts != true_counts, f"counters disagree with the targets: {counts}"),
    )
    return [f"filesystem {number}: {reason}" for broken, reason in wrong if broken]


def _differences(expected: Outcome, found: Outcome, number: int) -> list[str]:
    """Compare every outcome field while retaining the public diagnostic order.

    Returns
    -------
    list[str]
        Empty for equal outcomes; otherwise the original field diagnostics.
    """
    return [
        f"filesystem {number} {name}: expected {getattr(expected, name)}, "
        f"found {getattr(found, name)}"
        for name in (item.name for item in dataclasses.fields(Outcome))
        if getattr(expected, name) != getattr(found, name)
    ]


def judge(config: CleanupConfig, record: model.Record) -> list[str]:
    """Hold one sweep to the second judge and to the account of its targets.

    Returns
    -------
    list[str]
        What differs from the design or does not add up; empty when nothing.
    """
    owners = {model.owner(path) for path in record.before}
    if set(record.diagnostics) != owners:
        return [f"filesystems processed: {sorted(record.diagnostics)}"]
    differences: list[str] = []
    for number in sorted(owners):
        differences += _account(record, number)
        expected, found = predict(config, record, number), _observed(record, number)
        differences += _differences(expected, found, number)
    return differences
