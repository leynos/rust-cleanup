"""Contracts for the provenance store's fail-closed branches.

A store that cannot prepare its directory, open a temporary file, write the
record, or read a candidate must report the failure as no record rather than
raising into the sweep. These contracts script each failure, so the conservative
behaviour is pinned without a broken filesystem.

The fixtures and helpers are shared with :mod:`test_provenance`, which owns the
lifecycle contracts.
"""

import json
import typing as typ

import pytest
from ext4_support import ext4_or_skip
from fault_doubles import raises_oserror
from provenance_support import store_in as _store
from provenance_support import write_record_file

from rust_cleanup import provenance_store

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_record_larger_than_the_cap_is_ignored(tmp_path: Path) -> None:
    """A valid record padded past the cap is rejected, not partially decoded."""
    store = _store(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    base = json.dumps({
        "version": 1,
        "path": str(candidate.resolve()),
        "device": 1,
        "inode": 2,
        "generation": 3,
    })
    padding = " " * ((8 << 10) - len(base) + 1)
    write_record_file(store, candidate, base + padding)

    assert store.read(candidate) is None, "an over-cap record was returned"


def test_a_record_read_error_is_reported_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read that fails is reported as absent, not raised."""
    store = _store(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    # A valid record, so the read error is the only reason it cannot be decoded.
    write_record_file(
        store,
        candidate,
        json.dumps({
            "version": 1,
            "path": str(candidate.resolve()),
            "device": 1,
            "inode": 2,
            "generation": 3,
        }),
    )
    monkeypatch.setattr(
        "rust_cleanup.provenance_store.os.read", raises_oserror("cannot read")
    )

    assert store.read(candidate) is None, "a read error was not reported as absent"


def test_an_unresolvable_candidate_reads_as_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A path that cannot be resolved has no record."""
    store = _store(tmp_path)

    monkeypatch.setattr(
        type(tmp_path), "resolve", raises_oserror("cannot resolve"), raising=False
    )

    assert store.read(tmp_path / "target") is None, (
        "an unresolvable candidate reported a record"
    )


def test_an_unpreparable_directory_fails_enrolment(tmp_path: Path) -> None:
    """A store directory that cannot be prepared leaves no record."""
    candidate = tmp_path / "target"
    candidate.mkdir()
    # A regular file where the directory should be makes preparation fail.
    blocked = tmp_path / "blocked"
    blocked.write_text("x", encoding="utf-8")
    store = provenance_store.ProvenanceStore(blocked / "provenance")

    assert store.enrol(candidate) is None, "enrolment succeeded without a directory"


class PublicationFailure(typ.NamedTuple):
    """One failing publication step and the outcome it must report.

    Attributes
    ----------
    attribute : str
        The publication helper to replace.
    replacement : object
        The value the replaced helper returns.
    message : str
        The assertion message describing the failure.
    """

    attribute: str
    replacement: object
    message: str


_PUBLICATION_FAILURES = {
    "no-temporary": PublicationFailure(
        attribute="open_temporary",
        replacement=None,
        message="enrolment reported success with no file",
    ),
    "short-write": PublicationFailure(
        "write_all", replacement=False, message="a failed write reported a record"
    ),
}


@pytest.mark.parametrize(
    "case", _PUBLICATION_FAILURES.values(), ids=_PUBLICATION_FAILURES.keys()
)
def test_a_failed_publication_reports_no_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: PublicationFailure
) -> None:
    """A publication step that fails yields no usable record.

    Both the temporary-file open and the byte write can fail on a full or
    read-only filesystem. Each must report a failed enrolment rather than a
    partial or stale record.

    Parameters
    ----------
    tmp_path : Path
        Test directory the candidate is created under.
    monkeypatch : pytest.MonkeyPatch
        Fixture used to replace the failing step.
    case : PublicationFailure
        The failing step and the outcome it must report.
    """
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store = _store(tmp_path)
    monkeypatch.setattr(
        f"rust_cleanup.provenance_store.{case.attribute}",
        lambda *_a, **_k: case.replacement,
    )

    assert store.enrol(candidate) is None, case.message


def test_a_record_in_a_non_private_directory_is_not_trusted(tmp_path: Path) -> None:
    """A record below a group-writable directory is not evidence.

    A valid record is written into a private directory and read back, so the
    privacy guard is the only thing under test; widening the directory then
    makes the same record unusable.
    """
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store = _store(tmp_path)
    assert store.enrol(candidate) is not None, "the fixture was not recorded"
    assert store.read(candidate) is not None, "a private record was not read"
    store.directory.chmod(0o777)

    assert store.read(candidate) is None, (
        "a record in a non-private directory was trusted"
    )
