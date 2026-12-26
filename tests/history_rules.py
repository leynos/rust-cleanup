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

from rust_cleanup.pressure import Mode
from rust_cleanup.reclaim import BuildStatus, LeaseStatus, ScopeStatus

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.config import CleanupConfig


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


def _attempt(outcome: Outcome, record: model.Record, number: int, place: int) -> bool:
    """Decide one planned target, after the changes that land at its place.

    Returns
    -------
    bool
        Whether its removal was attempted.
    """
    path = outcome.planned[place]
    seen = facts = record.before[path]
    for item in record.script.interruptions:
        if (item.filesystem, item.position) == (number, place):
            facts = model.changed(facts, item.change, record.now)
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


def _carry_out(
    outcome: Outcome, record: model.Record, number: int, watermark: int | None
) -> None:
    """Walk the plan, removing until recovery or a reading fails."""
    readings = record.script.readings[number]
    usage, taken = readings[0], 1
    for place in range(len(outcome.planned)):
        stop = None
        if usage is None:
            stop = "usage-unavailable"
        elif watermark is not None and usage < watermark:
            stop = "recovery-watermark"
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
    paths = [path for path in record.before if model.owner(path) == number]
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
        [path for path in record.offered if model.owner(path) == number],
        [call for call in record.calls if model.owner(call[0]) == number],
        [(item.path, item.decision) for item in found.unprocessed],
        list(found.planned_deletions),
        found.exit_reached,
        # A failed reread leaves no flag on the record but a stopped recovery.
        found.recovery_unavailable or None in record.served[number],
        found.uncertain_inspections,
    )


def _account(record: model.Record, number: int) -> list[str]:
    """Check that every target ends in exactly one place, by the ports' record.

    Returns
    -------
    list[str]
        What disagrees; empty when the account balances.
    """
    found = record.diagnostics[number]
    mine = [item for item in record.calls if model.owner(item[0]) == number]
    removed = [path for path, done in mine if done]
    failed = [path for path, done in mine if not done]
    ends = collections.Counter([
        *(item.path for item in found.protected_details),
        *(item.path for item in found.unprocessed),
        *found.planned_deletions,
        *removed,
        *failed,
    ])
    present = [path for path in record.before if model.owner(path) == number]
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
        differences += [
            f"filesystem {number} {name}: expected {getattr(expected, name)}, "
            f"found {getattr(found, name)}"
            for name in (item.name for item in dataclasses.fields(Outcome))
            if getattr(expected, name) != getattr(found, name)
        ]
    return differences


# For each kind of change after planning: the fact it sets, then its reasons.
_LATE = {
    "build": ("build", "active-build"),
    "lock": ("lock", "cargo-lock"),
    "lease": ("lease", "lease-held", "lease-unknown"),
    "activity": ("mtime", "revalidation-changed", "unknown-activity"),
    "replaced": ("inode", "path-replaced"),
    "evidence": ("evidence", "evidence-lost"),
    "scope": ("scope", "evidence-lost"),
    "mount": ("mount", "mount-point", "mount-unknown"),
}
_KIND = {
    "build-uncertain": "build",
    "lock-unknown": "lock",
    "lease-unknown": "lease",
    "written": "activity",
    "touched": "activity",
    "unreadable": "activity",
    "link": "scope",
    "outside": "scope",
    "mount-unknown": "mount",
}
_EARLY = (
    "active-build",
    "cargo-lock",
    "lease-held",
    "lease-unknown",
    "unknown-activity",
    "recent-activity",
)
# Every class one sweep can reach. A history adds those in ``test_sweep_histories``.
FLOOR = frozenset({
    "a removal",
    "a stop at recovery with candidates left",
    "a failed removal followed by another attempt",
    "recovery observed after a failed removal",
    "a failed reread",
    "a failed first reading",
    "a dry run that planned a removal",
    "two filesystems ending differently",
    *(f"kept at planning: {reason}" for reason in _EARLY),
    *(f"arose after planning: {kind}" for kind in _LATE),
})


def _late_class(
    record: model.Record, at: tuple[int, int], path: Path, reason: str | None
) -> set[str]:
    """Name the protection that arose after planning on one offered target.

    Returns
    -------
    set[str]
        Labels drawn from ``FLOOR``.
    """
    start = facts = record.before[path]
    kinds = set()
    for item in record.script.interruptions:
        if (item.filesystem, item.position) == at:
            facts = model.changed(facts, item.change, record.now)
            kinds.add(_KIND.get(item.change, item.change))
    # Lost evidence is reported before scope, with the same reason.
    if facts.evidence is not None:
        kinds.discard("scope")
    plain = model.Facts(start.mtime, inode=start.inode)
    return {
        f"arose after planning: {kind}"
        for kind, (name, *expected) in _LATE.items()
        if kind in kinds
        and reason in expected
        and getattr(start, name) == getattr(plain, name) != getattr(facts, name)
    }


def classes(record: model.Record) -> set[str]:
    """Name what a sweep's own record shows to have happened.

    Returns
    -------
    set[str]
        Labels drawn from ``FLOOR``.
    """
    seen: set[str] = set()
    reasons = {
        item.path: item.reason
        for found in record.diagnostics.values()
        for item in found.protected_details
    }
    seen.update(
        f"kept at planning: {reason}"
        for path, reason in reasons.items()
        if path not in record.offered and reason in _EARLY
    )
    for number in record.diagnostics:
        at = [path for path in record.offered if model.owner(path) == number]
        for place, path in enumerate(at):
            seen |= _late_class(record, (number, place), path, reasons.get(path))
    for number, found in record.diagnostics.items():
        mine = [done for path, done in record.calls if model.owner(path) == number]
        stops = {item.decision for item in found.unprocessed}
        happened = {
            "a removal": True in mine,
            "a stop at recovery with candidates left": "recovery-watermark" in stops,
            "a failed removal followed by another attempt": False in mine[:-1],
            "recovery observed after a failed removal": found.exit_reached
            and mine[-1:] == [False]
            and found.selected_mode is not Mode.NORMAL,
            "a failed reread": None in record.served[number][1:],
            "a failed first reading": found.recovery_unavailable,
            "a dry run that planned a removal": bool(found.planned_deletions),
        }
        seen.update(label for label, true in happened.items() if true)
    ends = {
        (found.selected_mode, bool(found.deleted_paths), found.exit_reached)
        for found in record.diagnostics.values()
    }
    if len(ends) > 1:
        seen.add("two filesystems ending differently")
    return seen
