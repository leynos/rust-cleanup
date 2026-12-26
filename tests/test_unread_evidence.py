"""A sweep says when it could not read a file that might have been evidence.

A record or output that cannot be opened or read gives no evidence, which can
only keep its target. The warning lets an operator tell that from a target that
never had any.
"""

import errno
import os
import typing as typ

import pytest
from cargo_fixture_support import write_incremental_session
from ext4_support import requires_git
from fallback_support import old_partial_target, partial_target
from fault_doubles import raises_oserror
from git_repo_support import init_repository
from sweep_support import inert_sweep
from test_fallback_noatime import _open_refusing

from rust_cleanup import bounded_reads

if typ.TYPE_CHECKING:
    from pathlib import Path


def _warnings(repository: Path, tmp_path: Path) -> list[str]:
    """Run a dry run and give what it said it could not read.

    Returns
    -------
    list[str]
        The warnings about unread files.
    """
    given: list[str] = []
    inert_sweep(repository, tmp_path, dry_run=True, warn=given.append)
    return [text for text in given if "could not read" in text]


@requires_git
@pytest.mark.parametrize(
    ("code", "warned"),
    [(errno.EACCES, True), (errno.EIO, True), (errno.EPERM, False)],
    ids=["EACCES", "EIO", "refused-flag"],
)
@pytest.mark.parametrize(
    ("family", "suffix"),
    [
        ("metadata", ".json"),
        ("metadata", ".rmeta"),
        ("dep-info", ".d"),
        ("incremental", ".bin"),
    ],
    ids=["record", "metadata", "dep-info", "incremental"],
)
def test_a_sweep_counts_the_files_it_could_not_read(
    family: str,
    suffix: str,
    code: int,
    warned: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - pytest
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once for each target, however often it was asked about; never for EPERM."""
    repository = init_repository(tmp_path / "repo")
    candidate = old_partial_target(repository, "target", family)
    asked: list[Path] = []
    monkeypatch.setattr(os, "open", _open_refusing(code, asked, suffix))

    found = _warnings(repository, tmp_path)

    count = len({path for path in asked if path.exists()})
    assert count, "nothing was refused"
    said = f"could not read {count} file(s) of Cargo output"
    expected = [f"Warning: {said} under {candidate.resolve()}; they are no evidence"]
    assert found == (expected if warned else []), found


@requires_git
def test_a_cache_file_a_session_never_wrote_is_not_unread(tmp_path: Path) -> None:
    """A session may hold only one of the two cache files."""
    repository = init_repository(tmp_path / "repo")
    candidate = partial_target(repository, "target")
    write_incremental_session(candidate / "debug", cache_file="query-cache.bin")

    assert not _warnings(repository, tmp_path), "an absent file was counted"


def test_a_read_that_fails_is_reported_as_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file that opens and then cannot be read is missing evidence too."""
    record = tmp_path / "record"
    record.write_bytes(b"{}")
    unread: list[Path] = []
    notices = bounded_reads.ReadNotices(lambda: None, unread.append)
    monkeypatch.setattr(os, "read", raises_oserror("cannot read"))

    assert bounded_reads.read_prefix(record, 16, notices) is None, "read"
    assert unread == [record], unread
