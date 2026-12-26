"""What the runner's tests need for a ``crosshair`` double to answer."""

import pytest

from scripts import verify_contracts


@pytest.fixture
def let_the_stub_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the runner find the double, and pass it the double's variables."""
    needs = ("CMOX_IPC_SOCKET", "CMOX_IPC_TIMEOUT")
    monkeypatch.setattr(verify_contracts, "PASSED", verify_contracts.PASSED + needs)
    monkeypatch.setattr(verify_contracts, "SCRIPTS", None)
