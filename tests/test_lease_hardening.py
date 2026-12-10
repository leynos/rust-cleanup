"""Fault contracts for descriptor hand-off and registry-directory trust.

These cases pin the hardening that keeps a stale descriptor or a writable
ancestor from moving the lease away from the tree a build actually writes.
"""

import errno
import os
import typing as typ

import pytest
from lease_support import make_unit

from rust_cleanup.lease_handoff import (
    LEASE_FDS_VARIABLE,
    inherited_lease_descriptors,
)
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_writable_ancestor_makes_the_registry_unknown(tmp_path: Path) -> None:
    """Another account could rename a registry below a writable ancestor."""
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    registry = LeaseRegistry(shared / "leases")

    status, lease = registry.acquire_shared(make_unit(tmp_path))

    assert status is LeaseStatus.UNKNOWN, (
        "a registry below a writable ancestor was accepted"
    )
    assert lease is None, "a refused registry returned a lease"


def test_inherited_descriptors_must_name_registry_locks(tmp_path: Path) -> None:
    """Standard streams, pipes, unrelated files, and overflow are not leases."""
    lock_directory = tmp_path / "leases"
    lock_directory.mkdir()
    descriptor = os.open(lock_directory / "entry.lock", os.O_CREAT | os.O_RDWR, 0o600)
    unrelated = os.open(tmp_path / "unrelated", os.O_CREAT | os.O_RDWR, 0o600)
    read_end, write_end = os.pipe()
    environment = {
        LEASE_FDS_VARIABLE: (
            f"0,{read_end},{unrelated},{descriptor},99999999999999999999"
        )
    }

    try:
        assert inherited_lease_descriptors(environment, lock_directory) == (
            descriptor,
        ), "an invalid inherited descriptor was passed to the workload"
    finally:
        os.close(descriptor)
        os.close(unrelated)
        os.close(read_end)
        os.close(write_end)


def test_a_close_failure_still_releases_every_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One failing close cannot strand another descriptor or the callback."""
    first = os.open(tmp_path / "first", os.O_CREAT | os.O_RDWR, 0o600)
    second = os.open(tmp_path / "second", os.O_CREAT | os.O_RDWR, 0o600)
    callbacks: list[str] = []
    lease = Lease(
        first,
        tmp_path,
        lambda: callbacks.append("released"),
        extra_descriptors=(second,),
    )
    real_close = os.close

    def close_then_fail(descriptor: int) -> None:
        """Close the descriptor, then report a close failure on the first.

        Raises
        ------
        OSError
            When ``descriptor`` is the first lease descriptor.
        """
        real_close(descriptor)
        if descriptor == first:
            raise OSError(errno.EIO, "close failed")

    monkeypatch.setattr("rust_cleanup.lease_handle.os.close", close_then_fail)
    lease.release()

    assert callbacks == ["released"], "the release callback did not run"
    for descriptor in (first, second):
        with pytest.raises(OSError, match="Bad file descriptor"):
            os.fstat(descriptor)
