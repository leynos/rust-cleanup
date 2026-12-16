"""Contracts for the provenance record store and its lifecycle.

A record is a claim that a directory *was* Cargo output when it was verified.
The contracts here pin the two directions that matter: a valid record is usable,
and a stale one never authorizes anything.

Every contract is written against a real directory on a real filesystem, because
the recorded fact that defeats path reuse is the kernel's inode generation. Where
the platform cannot supply that fact, the store must decline to record, which is
the safe direction, and the corresponding acceptance test is skipped.
"""

import json
import shutil
import typing as typ

import pytest
from ext4_support import ext4_or_skip, requires_ext4
from provenance_support import store_in as _store
from provenance_support import write_record_file

from rust_cleanup.provenance import (
    RECORD_IDENTITY_CHANGED,
    RECORD_MISSING,
    RECORD_PATH_CHANGED,
    OutputRecord,
    record_for,
    revalidate,
)
from rust_cleanup.provenance_identity import directory_identity
from rust_cleanup.provenance_store import retire_stale

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@requires_ext4
def test_a_verified_directory_is_recorded_and_revalidated(tmp_path: Path) -> None:
    """A directory that was just verified can be looked up and matched."""
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    (candidate / "debug" / "deps").mkdir(parents=True)
    store = _store(tmp_path)

    record = store.enroll(candidate)

    assert record is not None, "a real ext4 directory was not recorded"
    assert store.read(candidate) == record, "the stored record differed"
    assert revalidate(record, candidate).matched, (
        "a freshly recorded directory did not revalidate"
    )


class RevalidationCase(typ.NamedTuple):
    """One live directory state and the reason it must produce.

    Attributes
    ----------
    mutate : collections.abc.Callable[[Path], None] | None
        Change applied to the recorded directory, or ``None`` for unchanged.
    reason : str | None
        The expected reason, or ``None`` when the record must still match.
    """

    mutate: cabc.Callable[[Path], None] | None
    reason: str | None


def _recreate(candidate: Path) -> None:
    """Remove and recreate the directory, so its identity changes."""
    shutil.rmtree(candidate)
    candidate.mkdir(parents=True)


_REVALIDATION_CASES = {
    "unchanged": RevalidationCase(None, None),
    "recreated": RevalidationCase(_recreate, RECORD_IDENTITY_CHANGED),
    "removed": RevalidationCase(shutil.rmtree, RECORD_MISSING),
}


@requires_ext4
@pytest.mark.parametrize(
    "case", _REVALIDATION_CASES.values(), ids=_REVALIDATION_CASES.keys()
)
def test_a_record_matches_only_the_directory_it_recorded(
    tmp_path: Path, case: RevalidationCase
) -> None:
    """Revalidation accepts an unchanged directory and names every change.

    Parameters
    ----------
    tmp_path : Path
        Test directory the candidate is created under.
    case : RevalidationCase
        The change applied after enrollment and the reason it must produce.
    """
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store = _store(tmp_path)
    record = store.enroll(candidate)
    assert record is not None, "the fixture was not recorded"
    if case.mutate is not None:
        case.mutate(candidate)

    check = revalidate(record, candidate)

    assert check.matched is (case.reason is None), (
        f"the match flag disagreed for {case!r}"
    )
    assert check.reason == case.reason, (
        f"the wrong reason was reported for {case!r}: {check.reason!r}"
    )


def test_a_record_does_not_authorize_a_different_path(tmp_path: Path) -> None:
    """A record for one path cannot vouch for another path."""
    ext4_or_skip(tmp_path)
    recorded = tmp_path / "target"
    recorded.mkdir()
    other = tmp_path / "elsewhere"
    other.mkdir()
    store = _store(tmp_path)
    record = store.enroll(recorded)
    assert record is not None, "the fixture was not recorded"

    check = revalidate(record, other)

    assert not check.matched, "a record authorized a different path"
    assert check.reason == RECORD_PATH_CHANGED, (
        f"the wrong reason was reported: {check.reason!r}"
    )


def test_a_missing_record_is_reported_absent(tmp_path: Path) -> None:
    """No record is no evidence, which is a distinct outcome from a mismatch."""
    check = revalidate(None, tmp_path / "target")

    assert not check.matched, "an absent record matched"
    assert check.reason == "absent", f"the wrong reason: {check.reason!r}"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("{not json", id="malformed"),
        pytest.param(json.dumps({"version": 99, "path": "/x"}), id="foreign-version"),
        pytest.param(json.dumps({"version": 1}), id="missing-fields"),
    ],
)
def test_an_unusable_record_is_ignored(tmp_path: Path, body: str) -> None:
    """A document the store did not write is treated as absent.

    Parameters
    ----------
    tmp_path : Path
        Test directory the record is written under.
    body : str
        Raw document content that must not be returned.
    """
    store = _store(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    write_record_file(store, candidate, body)

    assert store.read(candidate) is None, f"an unusable record was returned: {body!r}"


def test_retire_stale_drops_records_for_removed_directories(tmp_path: Path) -> None:
    """A record whose directory is gone is retired."""
    store = _store(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    record = OutputRecord(candidate.resolve(), 1, 2, 3)
    write_record_file(
        store,
        candidate,
        json.dumps({
            "version": 1,
            "path": str(record.path),
            "device": record.device,
            "inode": record.inode,
            "generation": record.generation,
        }),
    )
    candidate.rmdir()

    retired = retire_stale(store, [candidate])

    assert retired == 1, "a stale record was not retired"
    assert store.read(candidate) is None, "the retired record is still readable"


def test_record_for_declines_an_unidentifiable_directory(tmp_path: Path) -> None:
    """A directory the platform cannot identify is not recorded."""
    missing = tmp_path / "absent"

    assert record_for(missing) is None, "an absent directory was recorded"


@requires_ext4
def test_enrollment_is_idempotent(tmp_path: Path) -> None:
    """Enrolling a matching directory twice leaves one unchanged record."""
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store = _store(tmp_path)

    first = store.enroll(candidate)
    second = store.enroll(candidate)

    assert first is not None, "the fixture was not recorded"
    assert first == second, "re-enrollment changed the record"
    assert len(list(store.directory.glob("*.json"))) == 1, (
        "enrollment wrote more than one record"
    )


@requires_ext4
def test_a_failed_enrollment_leaves_no_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A write that fails must leave nothing usable behind."""
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store = _store(tmp_path)

    def refuse(*_args: object, **_kwargs: object) -> int:
        """Fail the atomic link, as a full or read-only filesystem would.

        Raises
        ------
        OSError
            Always, standing in for a filesystem that refuses the link.
        """
        raise OSError(5, "cannot link")

    monkeypatch.setattr("rust_cleanup.provenance_store.link_into_place", refuse)

    assert store.enroll(candidate) is None, "a failed enrollment reported success"
    assert store.read(candidate) is None, "a failed enrollment left a usable record"


@requires_ext4
def test_the_record_directory_is_private(tmp_path: Path) -> None:
    """The store creates an owner-only directory, like other private state."""
    ext4_or_skip(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store = _store(tmp_path)

    store.enroll(candidate)

    assert store.directory.stat().st_mode & 0o077 == 0, (
        "the provenance directory is not owner-only"
    )


def test_the_record_path_is_digested_not_named(tmp_path: Path) -> None:
    """The directory listing never carries a candidate path."""
    store = _store(tmp_path)
    candidate = tmp_path / "target"
    candidate.mkdir()
    store.directory.mkdir(parents=True)
    identity = directory_identity(candidate)
    if identity is None:
        pytest.skip("the platform cannot identify the directory")
    record = OutputRecord(
        candidate.resolve(), identity.device, identity.inode, identity.generation
    )

    store._write(record)

    names = [entry.name for entry in store.directory.iterdir()]
    assert names, "the record was not written"
    assert all(str(candidate) not in name for name in names), (
        f"a record file name carried the path: {names!r}"
    )
