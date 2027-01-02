"""The telemetry vocabulary as the tests state it.

Written out here, so that no generated value, filter or expected result takes
its vocabulary from the code under test.
``test_the_vocabulary_is_the_documented_one`` pins production to these sets.
"""

# ruff: ignore[split-static-string] - a word list reads better here.
OPERATIONS = frozenset(
    "invocation root_selection sweep discovery lock state_load state_save deletion "
    "active_build_inspection filesystem_decision recovery_watermark "
    "unresolved_pressure sidecar_publication evidence_read git_query".split()
)
LIFECYCLES = frozenset({"start", "finish"})
MODES = frozenset({"normal", "pressure", "critical"})
# ruff: ignore[split-static-string] - a word list reads better here.
OUTCOMES = frozenset(
    "completed failed acquired contended loaded absent malformed saved clean "
    "uncertain complete incomplete reached not_reached skipped unresolved "
    "refused".split()
)
# ruff: ignore[split-static-string] - a word list reads better here.
COUNTER_FIELDS = frozenset(
    "requested_roots absent_roots invalid_roots deduplicated_roots "
    "scanned_roots failed_roots withheld_roots "
    "root_redirected root_parent_linked root_missing root_uninspectable "
    "root_walk_failed "
    "duration_ms scanned protected eligible deleted failed holdings "
    "filesystems unknown_activity unidentified omitted roots retry_rounds "
    "uncertain_inspections retried_processes unsettled_processes "
    "vanished failed_denied failed_missing failed_stale failed_io failed_other "
    "protected_active_build protected_changed protected_lease_held "
    "protected_lease_unknown protected_lease_custody_pending "
    "protected_path_replaced count".split()
)
# ruff: ignore[split-static-string] - a word list reads better here.
TOKEN_FIELDS = frozenset(
    "operation lifecycle outcome correlation mode error origin".split()
)
BOOLEAN_FIELDS = frozenset({"dry_run"})
FIELDS = COUNTER_FIELDS | TOKEN_FIELDS | BOOLEAN_FIELDS
