"""Preflight decisions leave refusal channels untouched until reporting.

These read-only decisions precede lease acquisition and custody startup.
The wider launcher suite verifies how their refusals reach the caller.
"""

import typing as typ

import pytest

from rust_cleanup.custody_protocol import offer_kind
from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE
from rust_cleanup.lease_preflight import PreflightFailure, inspect_preflight

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("collision", [False, True])
def test_preflight_returns_a_decision_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], *, collision: bool
) -> None:
    """The marker alias must be inspected before any reporting can modify it."""
    marker = tmp_path / "marker"
    marker.write_bytes(b"unchanged")
    with marker.open("r+b") as stream:
        environment = {LEASE_FDS_VARIABLE: str(stream.fileno()) if collision else ""}
        result = inspect_preflight(
            offer_kind(environment),
            marker_collision=collision,
            strict=True,
            fallback=False,
        )
    expected = (
        PreflightFailure.MARKER_COLLISION
        if collision
        else PreflightFailure.INCOMPATIBLE
    )
    assert result is expected, "return the first applicable refusal decision"
    assert marker.read_bytes() == b"unchanged", (
        "queries cannot write into refusal markers"
    )
    assert not capsys.readouterr().err, "queries cannot emit refusal diagnostics"
