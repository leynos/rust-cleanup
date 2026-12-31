"""Diagnostic failures cannot interrupt or replace a custody outcome."""

import dataclasses
from unittest import mock

import pytest
from test_custody_diagnostics import _run_watch

from rust_cleanup import lease_custody
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_process import PROCESS


def quiet_custody(monkeypatch: pytest.MonkeyPatch) -> None:
    """Supply four quiet phase ports; each case overrides its own fault only."""
    operations = {
        "receive_scope_or_close_rights": lambda *_: 42,
        "_fence": lambda *_: [],
        "_wait_for_empty": lambda *_: None,
        "_remove_fences": lambda *_: None,
    }
    for name, operation in operations.items():
        monkeypatch.setattr(lease_custody, name, operation)


@pytest.mark.parametrize("category", ["armed", "scope-empty", "fences-removed"])
def test_reporter_failure_cannot_prevent_verified_fence_cleanup(
    monkeypatch: pytest.MonkeyPatch, category: str
) -> None:
    """Transport loss after arming must not abandon an established empty scope."""
    quiet_custody(monkeypatch)
    removed = mock.Mock()

    def report(found: str) -> None:
        """Refuse one lifecycle diagnostic while leaving all other operations intact.

        Raises
        ------
        OSError
            The owned diagnostic transport failed.
        """
        if found == category:
            message = "owned reporter failure"
            raise OSError(message)

    monkeypatch.setattr(lease_custody, "_remove_fences", removed)
    _run_watch(dataclasses.replace(PROCESS, report=report))
    removed.assert_called_once_with([], KERNEL)


@pytest.mark.parametrize("phase", ["fence", "remove"])
def test_failed_diagnostic_preserves_the_original_fence_exception(
    monkeypatch: pytest.MonkeyPatch, phase: str
) -> None:
    """The primary persistence failure remains the caller's exception object."""
    quiet_custody(monkeypatch)
    error = OSError("owned fence failure")

    def report(category: str) -> None:
        """Fail only the failure diagnostic.

        Raises
        ------
        OSError
            The report failed after the original operation failed.
        """
        if category.endswith("failed"):
            message = "owned reporter failure"
            raise OSError(message)

    operation = "_fence" if phase == "fence" else "_remove_fences"
    monkeypatch.setattr(lease_custody, operation, mock.Mock(side_effect=error))
    with pytest.raises(OSError, match="owned") as caught:
        _run_watch(dataclasses.replace(PROCESS, report=report), armed=phase == "remove")
    assert caught.value is error, (
        "the failure diagnostic replaced the primary exception"
    )
