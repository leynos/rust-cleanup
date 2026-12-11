"""Fault contracts for descriptor hand-off and registry-directory trust.

These cases pin the hardening that keeps a stale descriptor or a writable
ancestor from moving the lease away from the tree a build actually writes.
"""

import errno
import os
import shutil
import typing as typ
from pathlib import Path

import pytest
from fault_support import refuse_set_inheritable
from lease_support import launcher_workspace, make_unit

from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.lease_handoff import (
    LEASE_FDS_VARIABLE,
    inherit_descriptors,
    inherited_lease_descriptors,
)
from rust_cleanup.lease_launcher import EXIT_REFUSED, main
from rust_cleanup.lease_lock import close_all
from rust_cleanup.lease_registry import Lease, LeaseRegistry
from rust_cleanup.lease_revalidation import environment_changed, outputs_changed
from rust_cleanup.private_directory import (
    _ancestors_are_trusted,
    _is_private_status,
    is_private_directory,
    open_private_directory,
)
from rust_cleanup.reclaim import LeaseStatus


def test_open_private_directory_returns_a_validated_descriptor(
    tmp_path: Path,
) -> None:
    """A private directory opens as a validated directory descriptor."""
    descriptor = open_private_directory(tmp_path / "private")
    assert descriptor is not None, "a new private directory was refused"
    try:
        assert os.fstat(descriptor).st_mode, "the descriptor was not open"
    finally:
        os.close(descriptor)


def test_open_private_directory_refuses_a_regular_file(tmp_path: Path) -> None:
    """A regular file cannot stand in for the private directory."""
    path = tmp_path / "file"
    path.write_text("not a directory", encoding="utf-8")

    assert open_private_directory(path) is None, "a regular file was accepted"


@pytest.mark.parametrize("relative", [False, True])
def test_a_path_qualified_cargo_behind_a_wrapper_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, relative: bool
) -> None:
    """An unknown wrapper cannot hide a path-shaped Cargo executable."""
    workspace, cargo, marker = launcher_workspace(tmp_path, monkeypatch)
    wrapper = cargo.parent / "strace"
    cargo_argument = os.path.relpath(cargo, workspace) if relative else str(cargo)

    status = main([
        "--",
        str(wrapper),
        cargo_argument,
        "build",
        "--target-dir",
        "/cache/ci/target",
    ])

    assert status == EXIT_REFUSED, "a path-qualified Cargo wrapper was not refused"
    assert not marker.exists(), "the workload started despite the refusal"


def test_a_git_alias_cannot_hide_a_path_cargo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new Git alias is not a path-argument exception."""
    git = shutil.which("git")
    if git is None:
        pytest.skip("git is not installed")
    workspace, cargo, marker = launcher_workspace(tmp_path, monkeypatch)

    status = main([
        "--",
        git,
        "-c",
        'alias.leasecheck=!f() { exec "$@"; }; f',
        "leasecheck",
        os.path.relpath(cargo, workspace),
        "build",
        "--target-dir",
        "/cache/ci/target",
    ])

    assert status == EXIT_REFUSED, "a Git alias hid a path-qualified Cargo"
    assert not marker.exists(), "the workload started despite the refusal"


def test_a_git_external_diff_cannot_hide_path_cargo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A configured external diff command cannot run Cargo unleased."""
    _workspace, cargo, marker = launcher_workspace(tmp_path, monkeypatch)
    fake_git = cargo.parent / "git"
    fake_git.write_text("#!/bin/sh\nexec ../bin/cargo build\n", encoding="utf-8")
    fake_git.chmod(0o700)

    status = main([
        "--",
        "git",
        "-c",
        "diff.external=../bin/cargo run --target-dir /cache/ci/target --",
        "diff",
        "--cached",
        "--ext-diff",
        "--",
        "docs/cargo",
    ])

    assert status == EXIT_REFUSED, "an external diff hid a path-qualified Cargo"
    assert not marker.exists(), "the workload started despite the refusal"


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


class _Unresolvable:
    """A path-like value whose resolution fails."""

    def resolve(self, *_arguments: object, **_keywords: object) -> Path:
        """Fail resolution.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError


def test_an_unresolvable_directory_is_refused(tmp_path: Path) -> None:
    """A directory whose real path cannot be read is not trusted."""
    assert not _ancestors_are_trusted(typ.cast("Path", _Unresolvable())), (
        "an unresolvable directory was trusted"
    )


def test_an_unreadable_ancestor_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ancestor whose metadata cannot be read is not trusted."""

    def refuse(*_arguments: object, **_keywords: object) -> os.stat_result:
        """Fail the way an unreadable ancestor does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError

    monkeypatch.setattr(Path, "stat", refuse)

    assert not _ancestors_are_trusted(tmp_path), "an unreadable ancestor was trusted"


def test_private_helpers_reject_missing_or_regular_entries(
    tmp_path: Path,
) -> None:
    """A missing path or a regular file is not a private directory."""
    assert not is_private_directory(tmp_path / "missing"), (
        "a missing directory was treated as private"
    )
    path = tmp_path / "file"
    path.write_text("not a directory", encoding="utf-8")
    assert not _is_private_status(path.stat()), (
        "a regular file was treated as a private directory"
    )


def test_an_untrusted_owner_ancestor_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ancestor owned by another account cannot anchor the registry."""
    monkeypatch.setattr("rust_cleanup.private_directory.os.geteuid", lambda: 987654321)

    assert not _ancestors_are_trusted(tmp_path), (
        "an ancestor owned by another account was trusted"
    )


def test_close_all_ignores_a_bad_descriptor(tmp_path: Path) -> None:
    """A partial acquisition closes every usable descriptor."""
    descriptor = os.open(tmp_path / "lock", os.O_CREAT | os.O_RDWR, 0o600)

    close_all([descriptor, -1])

    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(descriptor)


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


def test_open_private_directory_reports_an_open_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory that cannot be opened is refused."""

    def refuse(*_arguments: object, **_keywords: object) -> int:
        """Fail the way an unreadable directory does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EACCES, "cannot open")

    monkeypatch.setattr("rust_cleanup.private_directory.os.open", refuse)

    assert open_private_directory(tmp_path / "private") is None, (
        "an unopenable directory was accepted"
    )


def test_open_private_directory_rechecks_the_opened_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The opened descriptor must still name a private directory."""
    real_open = os.open
    file = tmp_path / "file"
    file.write_text("not a directory", encoding="utf-8")
    file_status = file.stat()
    monkeypatch.setattr(
        "rust_cleanup.private_directory.os.open",
        lambda *_arguments, **_keywords: real_open(
            tmp_path, os.O_RDONLY | os.O_DIRECTORY
        ),
    )
    monkeypatch.setattr(
        "rust_cleanup.private_directory.os.fstat",
        lambda _descriptor: file_status,
    )

    assert open_private_directory(tmp_path / "private") is None, (
        "an opened non-private entry was accepted"
    )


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
