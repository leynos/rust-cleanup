"""Preserve the guard's mount policy through an explicit fresh byte source."""

import errno
import typing as typ
from unittest import mock

import profile_guard_support as guarded
import pytest
from fault_support import open_descriptors

from rust_cleanup import anchored, atime_mounts
from rust_cleanup.artefact_vocabulary import GuardResult
from rust_cleanup.profile_guard import profile_guard

if typ.TYPE_CHECKING:
    from pathlib import Path


def _table(*types: str, mount: int = 37) -> bytes:
    """Return complete mount lines, including deliberately duplicated IDs.

    For example, two accepted entries preserve the existing guard decision.

    Returns
    -------
    bytes
        The complete table, with one line for each requested type.
    """
    return b"".join(
        f"{mount} 1 8:1 / /mnt rw - {kind} /dev/sda1 rw\n".encode() for kind in types
    )


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        (_table("ext4"), GuardResult.ACQUIRED),
        (_table("ext4", "xfs"), GuardResult.ACQUIRED),
        (_table("ext4", "nfs"), GuardResult.UNSUPPORTED),
        (_table("ext4", mount=38), GuardResult.UNKNOWN),
        (b"", GuardResult.UNKNOWN),
        (b"cut short", GuardResult.UNKNOWN),
        (OSError(errno.EIO, "unreadable mount table"), GuardResult.UNKNOWN),
    ],
)
def test_mount_source_preserves_existing_policy_and_releases_descriptors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    table: bytes | OSError,
    expected: GuardResult,
) -> None:
    """Only the injected bytes are policy evidence; lock I/O remains real."""
    guarded.make_profile(tmp_path / "target")
    monkeypatch.setattr(atime_mounts, "mount_id", lambda _fd: 37)
    reader = (
        mock.Mock(side_effect=table)
        if isinstance(table, OSError)
        else mock.Mock(return_value=table)
    )
    before = open_descriptors()
    with profile_guard(
        tmp_path / "target", guarded.DEBUG, mount_source=reader
    ) as outcome:
        assert outcome.result is expected, "the extraction changed mount acceptance"
    reader.assert_called_once_with()
    assert open_descriptors() == before, "mount refusal leaked a held descriptor"


def test_each_acquisition_reads_fresh_mount_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An earlier accepted filesystem cannot mask a later unsupported one."""
    guarded.make_profile(tmp_path / "target")
    monkeypatch.setattr(atime_mounts, "mount_id", lambda _fd: 37)
    reader = mock.Mock(side_effect=[_table("ext4"), _table("nfs")])
    seen = []
    for _ in range(2):
        with profile_guard(
            tmp_path / "target", guarded.DEBUG, mount_source=reader
        ) as outcome:
            seen.append(outcome.result)
    assert seen == [GuardResult.ACQUIRED, GuardResult.UNSUPPORTED], (
        "mount evidence was reused"
    )
    assert reader.call_count == 2, "an acquisition skipped its fresh mount read"


@pytest.mark.parametrize(
    "error", [FileNotFoundError, NotADirectoryError, PermissionError, OSError]
)
def test_current_lock_stat_disappearance_differs_from_unavailable_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: type[OSError],
) -> None:
    """The adapter maps only gone path components to false after name listing."""
    guarded.make_profile(tmp_path / "target")
    with profile_guard(tmp_path / "target", guarded.DEBUG) as outcome:
        assert outcome.held is not None, outcome.reason
        monkeypatch.setattr(
            anchored, "stat_at", mock.Mock(side_effect=error(errno.EIO, "lock stat"))
        )
        if error in {PermissionError, OSError}:
            with pytest.raises(error, match="lock stat"):
                outcome.held.current()
        else:
            assert not outcome.held.current(), "a disappeared lock remained current"
