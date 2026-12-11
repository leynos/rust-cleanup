"""Contracts for private, owner-controlled directories.

The lease registry and the local receipt directory share this rule: the
directory must be private, owned, and beneath ancestors another account cannot
rename. These cases pin preparation, tightening, and the fail-closed checks.
"""

import errno
import os
import typing as typ
from pathlib import Path

from fault_support import fail_with_os_error
from lease_support import make_unit

from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.private_directory import (
    _ancestors_are_trusted,
    _is_private_status,
    is_private_directory,
    open_private_directory,
)
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import pytest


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


def _open_after_mode_change(directory: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the next directory open observe a permissive mode.

    This deterministically models another worker opening the directory
    between ``mkdir`` and ``chmod``, after this worker's preparation returned.
    """
    real_open = os.open

    def permissive_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Open after forcing the permissive mode being tested.

        Parameters
        ----------
        path : str | bytes | os.PathLike[str] | os.PathLike[bytes]
            Directory path being opened.
        flags : int
            Open flags.
        mode : int, default=0o777
            Creation mode.
        dir_fd : int | None, default=None
            Directory descriptor for relative opens.

        Returns
        -------
        int
            The opened directory descriptor.
        """
        directory.chmod(0o755)
        return real_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr("rust_cleanup.private_directory.os.open", permissive_open)


def test_open_private_directory_tightens_an_opened_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A permissive mode observed after preparation is tightened in place."""
    directory = tmp_path / "private"
    directory.mkdir()
    directory.chmod(0o755)
    _open_after_mode_change(directory, monkeypatch)

    descriptor = open_private_directory(directory)
    assert descriptor is not None, "a permissive directory was refused"
    mode = directory.stat().st_mode
    os.close(descriptor)
    assert mode & 0o777 == 0o700, "the opened directory was not tightened"


def _untightenable_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> Path:
    """Create a directory whose opened descriptor cannot be tightened.

    Returns
    -------
    pathlib.Path
        The permissive directory.
    """
    directory = tmp_path / name
    directory.mkdir()
    directory.chmod(0o755)
    _open_after_mode_change(directory, monkeypatch)
    monkeypatch.setattr(
        "rust_cleanup.private_directory.os.fchmod",
        fail_with_os_error("cannot tighten", errno.EACCES),
    )
    return directory


def test_open_private_directory_refuses_a_failed_tightening(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory that cannot be tightened is refused."""
    directory = _untightenable_directory(tmp_path, monkeypatch, "private")

    assert open_private_directory(directory) is None, (
        "an untightenable directory was accepted"
    )


def test_a_registry_that_cannot_tighten_is_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registry that cannot tighten its opened directory is unknown."""
    directory = _untightenable_directory(tmp_path, monkeypatch, "leases")
    registry = LeaseRegistry(directory)

    status, lease = registry.acquire_shared(make_unit(tmp_path))

    assert status is LeaseStatus.UNKNOWN, "an untightenable registry was accepted"
    assert lease is None, "a refused registry returned a lease"


def test_open_private_directory_refuses_a_regular_file(tmp_path: Path) -> None:
    """A regular file cannot stand in for the private directory."""
    path = tmp_path / "file"
    path.write_text("not a directory", encoding="utf-8")

    assert open_private_directory(path) is None, "a regular file was accepted"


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
