"""Shared builders for the provenance suites.

Enrolling a record and isolating the store appear in several suites. They live
here so a later split cannot quietly fork the arrangement and let two suites
assert against different stores. The inert sweep itself is
:func:`sweep_support.inert_sweep`, shared with the fallback suites.
"""

import typing as typ

import pytest

from rust_cleanup.provenance_store import ProvenanceStore

if typ.TYPE_CHECKING:
    from pathlib import Path


def store_in(tmp_path: Path) -> ProvenanceStore:
    """Return a provenance store rooted inside ``tmp_path``.

    Parameters
    ----------
    tmp_path : Path
        Test directory the store is created under.

    Returns
    -------
    ProvenanceStore
        A store isolated to the test.
    """
    return ProvenanceStore(tmp_path / "state" / "provenance")


def enroled_store(tmp_path: Path, candidate: Path) -> ProvenanceStore:
    """Return a store in which ``candidate`` is recorded.

    Parameters
    ----------
    tmp_path : Path
        Test directory the store is created under.
    candidate : Path
        Directory that must be recorded.

    Returns
    -------
    ProvenanceStore
        The store holding the candidate's record. The case fails through
        ``pytest.fail`` when the candidate cannot be recorded, which means the
        platform cannot supply the identity the case depends on.
    """
    store = store_in(tmp_path)
    if store.enrol(candidate) is None:
        pytest.fail("the candidate could not be recorded")
    return store


def write_record_file(store: ProvenanceStore, candidate: Path, body: str) -> Path:
    """Write ``body`` as the raw record file the store would read.

    The tests that exercise malformed, foreign-version, and stale documents
    must bypass :meth:`ProvenanceStore.enrol`, because they assert what the
    store does with a document it did not write. This builder supplies the
    digest-named path for exactly that case.

    Parameters
    ----------
    store : ProvenanceStore
        Store whose directory receives the file.
    candidate : Path
        Candidate the record claims to describe.
    body : str
        Raw file content.

    Returns
    -------
    Path
        The written record file.
    """
    import hashlib
    import os

    from rust_cleanup.private_directory import prepare_private_directory

    # The reader now trusts a record only inside a private, owned directory, so
    # the raw writer mirrors the enrolment path and prepares it.
    prepare_private_directory(store.directory)
    name = hashlib.sha256(os.fsencode(str(candidate.resolve()))).hexdigest()
    path = store.directory / f"{name}.json"
    path.write_text(body, encoding="utf-8")
    return path
