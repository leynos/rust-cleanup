"""Bounded custodian records shared by process and persistence adapters.

The launcher and custodian send fixed operation categories to syslog. Routine
transitions use informational priority so warnings identify failures without
exposing descriptor numbers, filesystem paths or exception text.
"""

import syslog
import typing as typ

type CustodyCategory = typ.Literal[
    "invalid-offer",
    "unavailable",
    "socketpair-failed",
    "descriptor-collision",
    "descriptor-setup-failed",
    "fork-failed",
    "offer-accepted",
    "armed",
    "scope-empty",
    "fences-removed",
    "preparation-cleanup-complete",
    "preparation-cleanup-failed",
    "arm-rejected",
    "fence-failed",
    "fence-removal-failed",
    "custody-failed",
    "scope-unknown",
]


_ROUTINE: frozenset[CustodyCategory] = frozenset({
    "offer-accepted",
    "armed",
    "scope-empty",
    "fences-removed",
    "preparation-cleanup-complete",
})


def record(category: CustodyCategory) -> None:
    """Report an operation category without paths or descriptor identities."""
    priority = syslog.LOG_INFO if category in _ROUTINE else syslog.LOG_WARNING
    syslog.syslog(priority, f"lease custody operation=custody outcome={category}")
