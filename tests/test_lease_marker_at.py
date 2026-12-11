"""Contracts for reading and creating the version marker by descriptor.

The registry anchors its marker to one validated directory descriptor. These
cases pin the absent, incompatible, symlinked, and repeated-creation paths of
that directory-relative form.
"""

import os
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest

from rust_cleanup.lease_marker import (
    MARKER_CONTENT,
    MARKER_NAME,
    create_marker_at,
    read_marker_at,
)


def _directory_fd(directory: Path) -> int:
    """Open ``directory`` for descriptor-relative marker access.

    Returns
    -------
    int
        An ``O_DIRECTORY`` descriptor.
    """
    return os.open(directory, os.O_RDONLY | os.O_DIRECTORY)


def _read_marker(directory: Path) -> str | None:
    """Read the marker through one short-lived directory descriptor.

    Returns
    -------
    str | None
        The marker content, or ``None`` when it is absent or unusable.
    """
    descriptor = _directory_fd(directory)
    try:
        return read_marker_at(descriptor)
    finally:
        os.close(descriptor)


def test_read_marker_at_reports_absent_then_present(tmp_path: Path) -> None:
    """An absent marker reads as ``None``; a published one reads its content."""
    assert _read_marker(tmp_path) is None, "an absent marker was read"
    (tmp_path / MARKER_NAME).write_text(MARKER_CONTENT, encoding="utf-8")
    assert _read_marker(tmp_path) == MARKER_CONTENT, "the published marker was not read"


def test_a_symlinked_marker_at_is_unusable(tmp_path: Path) -> None:
    """A symlink at the marker name is not followed."""
    target = tmp_path / "target"
    target.write_text(MARKER_CONTENT, encoding="utf-8")
    (tmp_path / MARKER_NAME).symlink_to(target)
    assert _read_marker(tmp_path) is None, "a symlinked marker was read"


def test_create_marker_at_is_idempotent(tmp_path: Path) -> None:
    """A repeated creation accepts the existing compatible marker."""
    descriptor = _directory_fd(tmp_path)
    try:
        assert create_marker_at(descriptor), "the marker was not created"
        assert create_marker_at(descriptor), "the existing marker was refused"
        assert (tmp_path / MARKER_NAME).read_text(encoding="utf-8") == MARKER_CONTENT, (
            "the marker content changed"
        )
    finally:
        os.close(descriptor)


def test_a_marker_read_failure_is_unusable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unreadable marker descriptor reports no content."""
    (tmp_path / MARKER_NAME).write_text(MARKER_CONTENT, encoding="utf-8")

    def refuse(*_arguments: object) -> int:
        """Fail the way an unreadable descriptor does.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError

    monkeypatch.setattr("rust_cleanup.lease_marker.os.read", refuse)
    descriptor = _directory_fd(tmp_path)
    try:
        assert read_marker_at(descriptor) is None, "a failed read produced content"
    finally:
        os.close(descriptor)


def test_marker_functions_report_an_unusable_descriptor() -> None:
    """An invalid directory descriptor degrades to an absent marker."""
    assert read_marker_at(-1) is None, "an invalid descriptor produced content"
    assert not create_marker_at(-1), "an invalid descriptor created a marker"


def test_a_marker_directory_and_invalid_utf8_are_unusable(tmp_path: Path) -> None:
    """A non-regular or undecodable marker is never read as content."""
    (tmp_path / MARKER_NAME).mkdir()
    assert _read_marker(tmp_path) is None, "a marker directory was read"
    (tmp_path / MARKER_NAME).rmdir()
    (tmp_path / MARKER_NAME).write_bytes(b"\xff")
    assert _read_marker(tmp_path) is None, "invalid UTF-8 was read"


def test_a_failed_marker_write_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed byte write or sync refuses the marker."""
    descriptor = _directory_fd(tmp_path)
    try:
        monkeypatch.setattr(
            "rust_cleanup.lease_marker.write_all", lambda *_arguments: False
        )
        assert not create_marker_at(descriptor), "a failed write published a marker"
        monkeypatch.undo()

        def fail_sync(_descriptor: int) -> None:
            """Fail the way a full disk does.

            Raises
            ------
            OSError
                Always.
            """
            raise OSError

        monkeypatch.setattr("rust_cleanup.lease_marker.os.fsync", fail_sync)
        assert not create_marker_at(descriptor), "a failed sync published a marker"
        monkeypatch.undo()

        monkeypatch.setattr(
            "rust_cleanup.lease_marker.link_into_place",
            lambda *_arguments: False,
        )
        assert not create_marker_at(descriptor), "a failed link published a marker"
    finally:
        os.close(descriptor)
