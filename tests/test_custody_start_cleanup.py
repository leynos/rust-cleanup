"""Check descriptor ownership on custody refusal and completed fence removal.

The launcher must close both sockets when custody fails to start. After
scope completion the custodian attempts every pending link, even when
an earlier unlink failed.
"""

import dataclasses as dc
import socket
import typing as typ
from unittest import mock

import pytest
from fault_support import fail_with_os_error, refuse_set_inheritable

from rust_cleanup import custody_fences, lease_custody
from rust_cleanup.custody_environment import KERNEL
from rust_cleanup.custody_policy import OfferKind
from rust_cleanup.custody_process import CustodyProcess

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_missing_fence_does_not_interrupt_removal(tmp_path: Path) -> None:
    """An operator may already have removed an earlier marker."""
    last = tmp_path / "last.pending"
    last.touch()
    custody_fences._remove_fences([tmp_path / "gone.pending", last], KERNEL)
    assert not last.exists(), "all remaining links must be removed"


def test_first_removal_error_survives_later_cleanup(tmp_path: Path) -> None:
    """A later failure must neither hide the first nor strand other links."""
    first, second, last = (tmp_path / name for name in ("first", "second", "last"))
    first.mkdir()
    second.mkdir()
    last.touch()
    pending = [tmp_path / "gone.pending", first, second, last]
    unlink = mock.Mock(wraps=KERNEL.unlink)
    with pytest.raises(IsADirectoryError) as caught:
        custody_fences._remove_fences(pending, dc.replace(KERNEL, unlink=unlink))
    assert unlink.call_args_list == [mock.call(path) for path in pending], (
        "every link deserves one attempt, including the missing link"
    )
    assert caught.value.filename == str(first), "preserve the first failure"
    assert not last.exists(), "attempt unlink even after two failures"


def test_invalid_offer_allocates_nothing(tmp_path: Path) -> None:
    """Duplicate descriptors must be rejected before acquiring a channel."""
    pair = mock.Mock(side_effect=AssertionError("unexpected socketpair"))
    fork = mock.Mock(side_effect=AssertionError("unexpected fork"))
    process = CustodyProcess(socketpair=pair, fork=fork)
    result = lease_custody.start_custodian(
        OfferKind.ABSENT, tmp_path, (5, 5), process=process
    )
    assert result == (None, "invalid-offer"), "invalid input must be distinguished"
    pair.assert_not_called()
    fork.assert_not_called()


def test_socketpair_failure_is_bounded(tmp_path: Path) -> None:
    """A socket creation error cannot disclose its private details."""
    reports: list[str] = []
    process = CustodyProcess(
        socketpair=fail_with_os_error("private"),
        fork=mock.Mock(side_effect=AssertionError("unexpected fork")),
        report=reports.append,
    )
    result = lease_custody.start_custodian(
        OfferKind.ABSENT, tmp_path, (5,), process=process
    )
    assert result == (None, "socketpair-failed"), "return the bounded failure"
    assert not reports, "the launcher reports only after releasing its leases"


@pytest.mark.parametrize(
    "failure", ["descriptor-collision", "descriptor-setup-failed", "fork-failed"]
)
def test_start_refusal_closes_both_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Keep live references so garbage collection cannot hide a leaked peer."""
    guard, peer = socket.socketpair()
    with guard, peer:
        if failure == "descriptor-collision":
            monkeypatch.setattr(lease_custody, "_FIRST_FD", guard.fileno() + 1)
        if failure == "descriptor-setup-failed":
            monkeypatch.setattr(
                socket.socket, "set_inheritable", refuse_set_inheritable
            )
        fork = mock.Mock(side_effect=fail_with_os_error("private"))
        reports: list[str] = []
        process = CustodyProcess(
            socketpair=lambda: (guard, peer), fork=fork, report=reports.append
        )
        result = lease_custody.start_custodian(
            OfferKind.ABSENT, tmp_path, (peer.fileno() + 2,), process=process
        )
        assert guard.fileno() == peer.fileno() == -1, "close both before returning"
        assert fork.call_count == int(failure == "fork-failed"), "fork only after setup"
        assert result == (None, failure), "propagate the refusal category"
        assert not reports, "the launcher reports only after releasing its leases"
