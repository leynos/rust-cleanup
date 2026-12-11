"""Fault contracts for descriptor hand-off and registry-directory trust.

These cases pin the hardening that keeps a stale descriptor or a writable
ancestor from moving the lease away from the tree a build actually writes.
"""

import errno
import os
import typing as typ

import pytest
from fault_support import refuse_set_inheritable

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_handoff import (
    LEASE_FDS_VARIABLE,
    inherit_descriptors,
    inherited_lease_descriptors,
)
from rust_cleanup.lease_lock import close_all
from rust_cleanup.lease_registry import Lease
from rust_cleanup.lease_revalidation import environment_changed, outputs_changed

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_revalidation_returns_typed_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A moved directory or changed output names a reason value."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "Cargo.toml").write_text("[workspace]\nmembers = []\n")
    monkeypatch.chdir(workspace)
    environment = {
        "HOME": str(tmp_path / "home"),
        "CARGO_HOME": str(tmp_path / "cargo-home"),
    }
    command = ("cargo", "build")
    units = build_lease_units(workspace, command, environment)
    assert outputs_changed(workspace, command, units, environment) is None, (
        "an unchanged output set was refused"
    )

    moved = environment_changed(workspace.parent, command, units, environment)
    assert moved is not None, "a moved working directory did not name its reason"
    assert "working directory" in moved.message, "the refusal named the wrong reason"

    config = workspace / ".cargo"
    config.mkdir()
    (config / "config.toml").write_text(
        '[build]\ntarget-dir = "changed"\n', encoding="utf-8"
    )
    changed = outputs_changed(workspace, command, units, environment)
    assert changed is not None, "a changed output set did not name its reason"
    assert "output directories" in changed.message, "the refusal named the wrong reason"


def test_close_all_ignores_a_bad_descriptor(tmp_path: Path) -> None:
    """A partial acquisition closes every usable descriptor."""
    descriptor = os.open(tmp_path / "lock", os.O_CREAT | os.O_RDWR, 0o600)

    close_all([descriptor, -1])

    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(descriptor)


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


@pytest.mark.parametrize("kind", ["unlistable", "dangling-entry"])
def test_lock_directory_failures_name_no_locks(tmp_path: Path, kind: str) -> None:
    """A lock directory that cannot be searched or stat'ed fails closed."""
    if kind == "unlistable":
        lock_directory = tmp_path / "not-a-directory"
        lock_directory.write_text("file", encoding="utf-8")
    else:
        lock_directory = tmp_path / "leases"
        lock_directory.mkdir()
        (lock_directory / "broken.lock").symlink_to(lock_directory / "missing")
    descriptor = os.open(tmp_path / "candidate", os.O_CREAT | os.O_RDWR, 0o600)
    environment = {LEASE_FDS_VARIABLE: str(descriptor)}

    try:
        assert not inherited_lease_descriptors(environment, lock_directory), (
            "an unusable lock directory accepted a descriptor"
        )
    finally:
        os.close(descriptor)


def test_inherit_descriptors_requires_every_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed hand-off is reported instead of silently ignored."""
    descriptor = os.open(tmp_path / "lease", os.O_CREAT | os.O_RDWR, 0o600)

    try:
        assert inherit_descriptors((descriptor,)), "a valid hand-off was refused"
        monkeypatch.setattr(os, "set_inheritable", refuse_set_inheritable)
        assert not inherit_descriptors((descriptor,)), (
            "a failed hand-off was not reported"
        )
    finally:
        os.close(descriptor)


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
