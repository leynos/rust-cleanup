"""Bounded custodian records shared by process and persistence adapters."""

import syslog

_ROUTINE = frozenset({
    "offer-accepted",
    "armed",
    "scope-empty",
    "fences-removed",
    "preparation-cleanup-complete",
})


def record(category: str) -> None:
    """Report an operation category without paths or descriptor identities."""
    priority = syslog.LOG_INFO if category in _ROUTINE else syslog.LOG_WARNING
    syslog.syslog(priority, f"lease custody operation=custody outcome={category}")
