"""Named boundary controls for the independent sweep oracle's extracted units."""

import collections
from pathlib import Path

import history_rules as rules
import pytest
from rendering_support import filesystem_diagnostics

from rust_cleanup.diagnostics import ProtectedTarget, UnprocessedTarget


@pytest.mark.parametrize(
    ("usage", "watermark", "reason"),
    [
        (None, None, "usage-unavailable"),
        (None, 75, "usage-unavailable"),
        (74.0, 75, "recovery-watermark"),
        (75.0, 75, None),
        (76.0, 75, None),
        (0.0, None, None),
    ],
)
def test_oracle_stops_only_at_unavailability_or_strict_recovery(
    usage: float | None, watermark: int | None, reason: str | None
) -> None:
    """Failed usage takes precedence; equality and normal mode cannot recover."""
    assert rules._stop_reason(usage, watermark) == reason, (
        "retain unavailable precedence and the strict recovery boundary"
    )


def test_oracle_keeps_duplicate_endings_visible() -> None:
    """A contradictory record cannot hide three endings behind one set entry."""
    shared, protected, waiting = map(Path, ("shared", "protected", "waiting"))
    found = filesystem_diagnostics(Path("fixture"), planned=[shared])
    found.protected_details = [ProtectedTarget(protected, "active-build")]
    found.unprocessed = [UnprocessedTarget(waiting, "recovery-watermark")]

    assert rules._endings(found, [shared], [shared]) == collections.Counter({
        shared: 3,
        protected: 1,
        waiting: 1,
    }), "account for every ending without discarding duplicate identities"
