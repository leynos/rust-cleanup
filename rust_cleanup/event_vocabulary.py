"""The fixed words a telemetry record may hold.

:mod:`rust_cleanup.observability` validates every record against these sets and
drops what falls outside them; the StatsD names are derived from them.
"""

from rust_cleanup.scan_errors import SCAN_COUNTERS

OPERATIONS = frozenset({
    "invocation",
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
})
BOOLEAN_FIELDS = frozenset({"dry_run"})
