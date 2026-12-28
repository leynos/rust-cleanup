"""What the runner's tests need for a ``crosshair`` double to answer.

The test modules of ``scripts/verify_contracts.py`` load this through
``pytest_plugins`` and stub ``crosshair`` with ``cmd_mox``. The runner gives
CrossHair only named variables and looks for it beside its interpreter, so the
``let_the_stub_answer`` fixture passes on the double's ``CMOX_IPC_SOCKET`` and
``CMOX_IPC_TIMEOUT`` and has the runner look on ``PATH`` instead.
"""

import pytest

from scripts import verify_contracts


@pytest.fixture
def let_the_stub_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the runner find the double, and pass it the double's variables."""
    needs = ("CMOX_IPC_SOCKET", "CMOX_IPC_TIMEOUT")
    monkeypatch.setattr(verify_contracts, "PASSED", verify_contracts.PASSED + needs)
    monkeypatch.setattr(verify_contracts.crosshair_process, "SCRIPTS", None)
