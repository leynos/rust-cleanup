"""Contracts for atomic private-file publication.

The marker, sidecar, and receipt writers share one byte loop and one exclusive
link. These cases pin the failure and directory-relative branches directly so a
refactor cannot quietly lose one.
"""

import os
import types
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import pytest
from io_support import write_one_byte

from rust_cleanup.atomic_publish import (
    link_into_place,
    open_temporary,
    write_all,
)


def test_open_temporary_refuses_an_existing_entry(tmp_path: Path) -> None:
    """An existing name is never truncated."""
    path = tmp_path / "entry"
    path.write_text("exists", encoding="utf-8")

    assert open_temporary(None, path) is None, "an existing entry was reopened"
    assert path.read_text(encoding="utf-8") == "exists", "an entry was truncated"


def test_open_temporary_creates_a_private_file(tmp_path: Path) -> None:
    """A new temporary file is owner-only."""
    path = tmp_path / "entry"
    descriptor = open_temporary(None, path)
    assert descriptor is not None, "a new temporary file was refused"
    try:
        assert path.stat().st_mode & 0o777 == 0o600, "the temporary file was public"
    finally:
        os.close(descriptor)


def test_write_all_resumes_a_short_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partial write is resumed rather than accepted."""
    path = tmp_path / "out"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)
    monkeypatch.setattr(
        "rust_cleanup.atomic_publish.os",
        types.SimpleNamespace(**{**vars(os), "write": write_one_byte}),
    )
    try:
        assert write_all(descriptor, b"abcdef"), "a short write was not resumed"
    finally:
        os.close(descriptor)
    assert path.read_text(encoding="utf-8") == "abcdef", "the write was corrupted"


def test_write_all_reports_a_closed_descriptor() -> None:
    """A write to a closed descriptor reports failure."""
    assert not write_all(-1, b"x"), "a closed descriptor accepted a write"


def test_write_all_reports_a_zero_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stalled write reports failure instead of spinning."""
    descriptor = os.open(tmp_path / "out", os.O_WRONLY | os.O_CREAT, 0o600)
    monkeypatch.setattr(
        "rust_cleanup.atomic_publish.os",
        types.SimpleNamespace(**{**vars(os), "write": lambda *_arguments: 0}),
    )
    try:
        assert not write_all(descriptor, b"x"), "a stalled write made progress"
    finally:
        os.close(descriptor)


def test_link_into_place_accepts_an_existing_final(tmp_path: Path) -> None:
    """A concurrent publisher that won the link is accepted."""
    temporary = tmp_path / "temporary"
    temporary.write_text("data", encoding="utf-8")
    final = tmp_path / "final"
    final.write_text("winner", encoding="utf-8")

    assert link_into_place(temporary, final, None), (
        "an existing final entry was treated as a failure"
    )


def test_link_into_place_reports_a_missing_temporary(tmp_path: Path) -> None:
    """A missing temporary file cannot be linked."""
    assert not link_into_place(tmp_path / "missing", tmp_path / "final", None), (
        "a missing temporary file was linked"
    )


def test_link_into_place_supports_a_directory_descriptor(tmp_path: Path) -> None:
    """Names are linked relative to an open directory descriptor."""
    directory_fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    temporary = tmp_path / "temporary"
    temporary.write_text("data", encoding="utf-8")
    try:
        assert link_into_place(Path("temporary"), Path("final"), directory_fd), (
            "a directory-relative link failed"
        )
    finally:
        os.close(directory_fd)
    assert (tmp_path / "final").read_text(encoding="utf-8") == "data", (
        "the directory-relative link lost the content"
    )


def test_directory_relative_errors_are_reported(tmp_path: Path) -> None:
    """A bad directory descriptor reports failure instead of raising."""
    assert not link_into_place(Path("missing"), Path("final"), -1), (
        "a bad directory descriptor was accepted"
    )


def test_open_temporary_requires_a_usable_name(tmp_path: Path) -> None:
    """A name below a missing directory is refused."""
    assert open_temporary(None, tmp_path / "missing" / "entry") is None, (
        "a temporary file was created below a missing directory"
    )
