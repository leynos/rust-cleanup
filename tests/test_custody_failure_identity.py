"""Diagnostic and cleanup failures cannot replace the primary custody outcome."""

import contextlib
import dataclasses
import os
import typing as typ
from unittest import mock

import pytest
from test_custody_diagnostics import _run_watch

from rust_cleanup import custody_arm, lease_custody
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_process import PROCESS

if typ.TYPE_CHECKING:
    from pathlib import Path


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


@pytest.mark.parametrize("failure", [RuntimeError, KeyboardInterrupt])
def test_a_notice_lets_other_reporter_failures_propagate(
    failure: type[BaseException],
) -> None:
    """Only transport errors are contained, not bugs or interruption."""
    process = dataclasses.replace(PROCESS, report=mock.Mock(side_effect=failure))
    with pytest.raises(failure):
        process.notice("armed")


def test_validation_failure_survives_failed_close_of_a_received_right(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every close is attempted while the validation failure stays primary."""
    rights = [os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY) for _ in range(2)]
    primary = OSError("owned validation failure")
    closer = os.close
    attempts: list[int] = []

    def close(descriptor: int) -> None:
        """Record and refuse one close, without claiming that it succeeded.

        Raises
        ------
        OSError
            The first owned descriptor deliberately remains open.
        """
        attempts.append(descriptor)
        if descriptor == rights[0]:
            message = "owned close failure"
            raise OSError(message)
        closer(descriptor)

    monkeypatch.setattr(custody_arm, "_receive_arm", lambda _: (b"arm", rights, 0))
    monkeypatch.setattr(custody_arm, "_accept_arm", mock.Mock(side_effect=primary))
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "close", close)
            with pytest.raises(OSError, match="owned") as caught:
                custody_arm.receive_scope_or_close_rights(typ.cast("typ.Any", None))
        assert caught.value is primary, "cleanup replaced the validation failure"
        assert primary.__notes__ == ["Received custody rights cleanup also failed"], (
            "the cleanup failure needs bounded diagnostic context"
        )
        assert set(attempts) == set(rights), "a failed close hid another owned right"
        assert len(attempts) == len(rights), "a received right was closed twice"
    finally:
        for descriptor in rights:
            with contextlib.suppress(OSError):
                closer(descriptor)
