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

from rust_cleanup import bounded_reads, cargo_artefacts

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
    "failure",
    [(errno.EACCES, True), (errno.EIO, True), (errno.EPERM, False)],
    ids=["EACCES", "EIO", "refused-flag"],
)
@pytest.mark.parametrize(
    "read",
    [
        ("metadata", ".json"),
        ("metadata", ".rmeta"),
        ("dep-info", ".d"),
        ("incremental", ".bin"),
    ],
    ids=["record", "metadata", "dep-info", "incremental"],
)
def test_a_sweep_counts_the_files_it_could_not_read(
    read: tuple[str, str],
    failure: tuple[int, bool],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once for each target, however often it was asked about; never for EPERM."""
    (family, suffix), (code, warned) = read, failure
    repository = init_repository(tmp_path / "repo")
    candidate = old_partial_target(repository, "target", family)
    asked: list[Path] = []
    monkeypatch.setattr(os, "open", _open_refusing(code, asked, suffix))

    found = _warnings(repository, tmp_path)

    refused = {path for path in asked if path.exists()}
    assert refused, "nothing was refused"
    warning = (
        f"Warning: could not read {len(refused)} file(s) of Cargo output "
        f"under {candidate.resolve()}; they are no evidence"
    )
    assert found == ([warning] if warned else []), found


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


def test_a_cache_file_that_fails_and_then_goes_is_still_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A build that removes it after the failure does not hide the failure."""
    session = tmp_path / "incremental" / "crate" / "s-session"
    session.mkdir(parents=True)
    cache = session / "dep-graph.bin"
    cache.write_bytes(b"RSIC")
    unread: list[Path] = []
    notices = bounded_reads.ReadNotices(lambda: None, unread.append)

    def removed(*_: object) -> bytes:
        """Fail a read, and take the file away as a build would.

        Raises
        ------
        OSError
            Always.
        """
        cache.unlink()
        msg = "cannot read"
        raise OSError(msg)

    monkeypatch.setattr(os, "read", removed)

    found = cargo_artefacts.has_incremental_session(tmp_path, notices=notices)

    assert not found, "a cache that cannot be read was taken as evidence"
    assert unread == [cache], unread


@pytest.mark.skipif(os.geteuid() == 0, reason="root searches any directory")
def test_a_session_that_cannot_be_searched_is_unread(tmp_path: Path) -> None:
    """Whether a cache file is there cannot be told, so it is not passed over."""
    session = tmp_path / "incremental" / "crate" / "s-session"
    session.mkdir(parents=True)
    unread: list[Path] = []
    notices = bounded_reads.ReadNotices(lambda: None, unread.append)
    session.chmod(0o600)

    try:
        found = cargo_artefacts.has_incremental_session(tmp_path, notices=notices)
    finally:
        session.chmod(0o700)

    assert not found, "a cache that cannot be read was taken as evidence"
    names = [path.name for path in unread]
    assert names == ["dep-graph.bin", "query-cache.bin"], names
