"""Bounded custodian records shared by process and persistence adapters."""

import syslog


def record(category: str) -> None:
    """Report an operation category without paths or descriptor identities."""
    syslog.syslog(
        syslog.LOG_WARNING, f"lease custody operation=custody outcome={category}"
    )
