"""The inputs that refuted a contract when a boundary was deliberately weakened.

Each is kept as an example, so that the same weakening fails the ordinary tests
without a symbolic search. The claim that found it is under `tests/contracts/`.
"""

from pathlib import Path

import pytest

from rust_cleanup.config import DEFAULT_CONFIG
from rust_cleanup.pressure import FilesystemIdentity, Mode, transition_mode
from rust_cleanup.reclaim import TargetCandidate, is_eligible


@pytest.mark.parametrize(
    ("previous", "usage", "expected"),
    [
        pytest.param(Mode.NORMAL, 80.0, Mode.PRESSURE, id="pressure-entry"),
        pytest.param(Mode.NORMAL, 95.0, Mode.CRITICAL, id="critical-entry"),
        pytest.param(Mode.PRESSURE, 75.0, Mode.PRESSURE, id="pressure-exit"),
        pytest.param(Mode.CRITICAL, 90.0, Mode.CRITICAL, id="critical-exit"),
        pytest.param(Mode.PRESSURE, 74.0, Mode.NORMAL, id="below-default-exit"),
    ],
)
def test_the_default_table_at_a_watermark(
    previous: Mode, usage: float, expected: Mode
) -> None:
    """The shipped thresholds decide each watermark as the table states."""
    decided = transition_mode(previous, usage, DEFAULT_CONFIG)

    assert decided is expected, f"{previous} at {usage} gave {decided}"


@pytest.mark.parametrize(
    ("last_activity", "cutoff", "eligible"),
    [
        pytest.param(0.0, 0.0, False, id="active-at-the-cutoff"),
        pytest.param(0.0, 1.0, True, id="older-than-the-cutoff"),
        pytest.param(float("nan"), 0.0, False, id="unordered-activity"),
    ],
)
def test_the_age_comparison_at_its_edges(
    last_activity: float, cutoff: float, *, eligible: bool
) -> None:
    """Only activity strictly before the cutoff makes a target eligible."""
    root = Path("/t")
    target = TargetCandidate(root, FilesystemIdentity(root, 1), last_activity)

    decided = is_eligible(target, cutoff)

    assert decided is eligible, f"{last_activity} against {cutoff} gave {decided}"
