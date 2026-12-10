"""Fault-injection contracts for the registry version marker.

A marker that cannot be read or published must be treated as an unavailable
registry, never as a compatible one, and cleanup failures must not mask the
bounded result.
"""

import errno
import os
from pathlib import Path

import pytest
from fault_support import fail_with_os_error

from rust_cleanup import lease_marker
from rust_cleanup.lease_marker import MARKER_NAME, create_marker, read_marker


def test_a_symlinked_marker_is_unreadable(tmp_path: Path) -> None:
    """A marker link is not followed."""
    marker = tmp_path / MARKER_NAME
    marker.symlink_to(tmp_path / "elsewhere")

    assert read_marker(marker) is None, "a symlinked marker was read"


def test_an_invalid_utf8_marker_is_unusable(tmp_path: Path) -> None:
    """Marker bytes that are not UTF-8 do not supply a version."""
    marker = tmp_path / MARKER_NAME
    marker.write_bytes(b"\xff\xfe")

    assert read_marker(marker) is None, "invalid UTF-8 marker was read"


def test_a_marker_read_error_is_unusable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An I/O failure while reading the marker is unknown, not absent."""
    marker = tmp_path / MARKER_NAME
    marker.write_text("content", encoding="utf-8")

    monkeypatch.setattr(os, "read", fail_with_os_error("read failed", errno.EIO))

    assert read_marker(marker) is None, "a marker read error was treated as content"


@pytest.mark.parametrize("failure", ["temporary-file", "write", "link"])
def test_a_marker_publication_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """A failure at any publication step leaves no marker behind."""
    target = {
        "temporary-file": (lease_marker.tempfile, "mkstemp"),
        "write": (lease_marker.os, "fsync"),
        "link": (lease_marker.os, "link"),
    }[failure]

    def fail(*_arguments: object, **_keywords: object) -> None:
        """Fail the selected publication step.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(errno.EIO, failure)

    monkeypatch.setattr(target[0], target[1], fail)

    assert not create_marker(tmp_path / MARKER_NAME), (
        f"a marker with a failed {failure} was accepted"
    )


def test_marker_cleanup_failure_does_not_mask_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cleanup failure after a link failure cannot escape the publication."""
    monkeypatch.setattr(
        lease_marker.os,
        "link",
        lambda *_arguments: (_ for _ in ()).throw(OSError(errno.EIO, "link")),
    )
    monkeypatch.setattr(
        Path,
        "unlink",
        lambda *_arguments, **_keywords: (_ for _ in ()).throw(
            OSError(errno.EROFS, "read-only")
        ),
    )

    assert not create_marker(tmp_path / MARKER_NAME), (
        "a marker whose cleanup failed was accepted or raised"
    )
