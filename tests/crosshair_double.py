"""What the runner's tests need for a ``crosshair`` double to answer."""

import pytest

from scripts import verify_contracts


@pytest.fixture
def let_the_stub_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pass the double's own variables through the runner's allowlist."""
    needs = ("CMOX_IPC_SOCKET", "CMOX_IPC_TIMEOUT")
    monkeypatch.setattr(verify_contracts, "PASSED", verify_contracts.PASSED + needs)
