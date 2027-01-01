"""The fixed words a telemetry record may hold.

:mod:`rust_cleanup.observability` validates every record against these sets and
drops what falls outside them; the StatsD names are derived from them.
"""

import typing as typ

from rust_cleanup.root_coverage import FAULT_COUNTERS
from rust_cleanup.scan_errors import CAUSES

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# The counter each class of failed inspection is reported under.
CAUSE_COUNTERS = {cause: f"failed_{cause}" for cause in CAUSES}
SCAN_COUNTERS = frozenset({
    "vanished",
    *CAUSE_COUNTERS.values(),
    *FAULT_COUNTERS.values(),
})

OPERATIONS = frozenset({
    "invocation",
    "root_selection",
    "sweep",
    "discovery",
    "lock",
    "state_load",
    "state_save",
    "active_build_inspection",
    "filesystem_decision",
    "deletion",
    "recovery_watermark",
    "unresolved_pressure",
    "sidecar_publication",
    "evidence_read",
    "git_query",
})
LIFECYCLES = frozenset({"start", "finish"})
MODES = frozenset({"normal", "pressure", "critical"})
OUTCOMES = frozenset({
    "completed",
    "failed",
    "acquired",
    "contended",
    "loaded",
    "absent",
    "malformed",
    "saved",
    "clean",
    "uncertain",
    "complete",
    "incomplete",
    "reached",
    "not_reached",
    "skipped",
    "unresolved",
    "refused",
})
# Why candidates were kept, and what discovery could not inspect.
_REASON_COUNTERS = SCAN_COUNTERS | frozenset({
    "protected_active_build",
    "protected_changed",
    "protected_lease_held",
    "protected_lease_custody_pending",
    "protected_lease_unknown",
    "protected_path_replaced",
})
COUNTER_FIELDS = _REASON_COUNTERS | frozenset({
    "duration_ms",
    "scanned",
    "protected",
    "eligible",
    "deleted",
    "failed",
    "holdings",
    "filesystems",
    "unknown_activity",
    "unidentified",
    "omitted",
    "roots",
    "requested_roots",
    "withheld_roots",
    "absent_roots",
    "invalid_roots",
    "deduplicated_roots",
    "scanned_roots",
    "failed_roots",
    "uncertain_inspections",
    "retried_processes",
    "retry_rounds",
    "unsettled_processes",
    "count",
})
TOKEN_FIELDS = frozenset({
    "operation",
    "lifecycle",
    "outcome",
    "correlation",
    "mode",
    "error",
    "origin",
})
BOOLEAN_FIELDS = frozenset({"dry_run"})


def cause_counts(causes: cabc.Mapping[str, int]) -> dict[str, int]:
    """Return the telemetry counters for the classes of a scan's failures.

    Parameters
    ----------
    causes : collections.abc.Mapping[str, int]
        Failures counted by class.

    Returns
    -------
    dict[str, int]
        The same counts under each counter's name.

    Examples
    --------
    >>> cause_counts({"denied": 2})
    {'failed_denied': 2}
    """
    return {CAUSE_COUNTERS[cause]: count for cause, count in causes.items()}
