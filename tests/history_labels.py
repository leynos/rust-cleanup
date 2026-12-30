"""Derive coverage labels from recorded sweeps without predicting outcomes.

``FLOOR`` names the observation classes that the generated suites must reach.
``classes`` and ``_late_class`` classify the existing record without running
another sweep. ``history_rules`` re-exports these names for its consumers;
``test_sweep_histories`` uses the floor to reject vacuous history coverage.
Keep this observation boundary separate from independent expected decisions.
"""

import typing as typ

import history_facts as model

from rust_cleanup.pressure import Mode

if typ.TYPE_CHECKING:
    from pathlib import Path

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


def _filesystem_classes(record: model.Record, number: int) -> set[str]:
    """Classify attempts and recovery from one filesystem observation.

    Returns
    -------
    set[str]
        For example, an unavailable reread emits its existing coverage label.
    """
    found = record.diagnostics[number]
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
    return {label for label, true in happened.items() if true}


def _protection_classes(record: model.Record) -> set[str]:
    """Classify planning protections and later changes from the same record.

    Returns
    -------
    set[str]
        Observed protection labels, without predicting decisions.
    """
    reasons = {
        item.path: item.reason
        for found in record.diagnostics.values()
        for item in found.protected_details
    }
    seen = {
        f"kept at planning: {reason}"
        for path, reason in reasons.items()
        if path not in record.offered and reason in _EARLY
    }
    for number in record.diagnostics:
        at = [path for path in record.offered if model.owner(path) == number]
        for place, path in enumerate(at):
            seen |= _late_class(record, (number, place), path, reasons.get(path))
    return seen


def classes(record: model.Record) -> set[str]:
    """Name what a sweep's own record shows to have happened.

    Returns
    -------
    set[str]
        Labels drawn from ``FLOOR``.
    """
    seen: set[str] = set()
    seen.update(_protection_classes(record))
    for number in record.diagnostics:
        seen.update(_filesystem_classes(record, number))
    ends = {
        (found.selected_mode, bool(found.deleted_paths), found.exit_reached)
        for found in record.diagnostics.values()
    }
    if len(ends) > 1:
        seen.add("two filesystems ending differently")
    return seen
