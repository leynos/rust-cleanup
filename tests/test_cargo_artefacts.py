"""Contracts for content-validated Cargo artefact families.

The fallback must not trust a name. These contracts pin what each family is
proved by: fingerprint records by their JSON keys, rustc output by the
metadata magic or a dep-info target list naming Rust sources, and incremental
caches by the session layout plus rustc's cache magic. Names that merely look
like Cargo output supply nothing, and an unreadable member contributes no
evidence rather than an exception.

The magic constants are duplicated here rather than imported, so a change to
the production constant cannot make both sides agree by construction.
"""

import json
import os
import typing as typ

import pytest
from cargo_fixture_support import (
    FINGERPRINT_DOCUMENT,
    INCREMENTAL_MAGIC,
    RUSTC_METADATA_MAGIC,
    write_dep_info,
    write_fingerprint_record,
    write_incremental_session,
    write_rmeta,
)

from rust_cleanup import cargo_artefacts
from rust_cleanup.bounded_reads import read_prefix, unheeded
from rust_cleanup.cargo_artefacts import (
    FAMILY_FINGERPRINT,
    FAMILY_INCREMENTAL,
    FAMILY_RUSTC_OUTPUT,
    MINIMUM_FAMILIES,
    profile_families,
)

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_fingerprint_record_is_recognized_by_its_keys(tmp_path: Path) -> None:
    """A fingerprint record is accepted only when every Cargo key is present."""
    profile = tmp_path / "debug"
    write_fingerprint_record(profile)

    assert cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        "a valid fingerprint record was not recognized"
    )
    assert profile_families(profile, unheeded) == {FAMILY_FINGERPRINT}, (
        "the fingerprint family was not the only family found"
    )


@pytest.mark.parametrize("missing", sorted(FINGERPRINT_DOCUMENT))
def test_a_fingerprint_record_missing_a_key_is_not_evidence(
    tmp_path: Path, missing: str
) -> None:
    """A JSON object missing any Cargo key is not a fingerprint record.

    Parameters
    ----------
    tmp_path : Path
        Root the profile is created under.
    missing : str
        The single required key omitted from the record.
    """
    profile = tmp_path / "debug"
    record_dir = profile / ".fingerprint" / "demo-0123456789abcdef"
    record_dir.mkdir(parents=True)
    document = {
        key: value for key, value in FINGERPRINT_DOCUMENT.items() if key != missing
    }
    (record_dir / "lib-demo.json").write_text(json.dumps(document))

    assert not cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        f"a record without {missing!r} was accepted"
    )


def test_a_truncated_fingerprint_record_is_not_evidence(tmp_path: Path) -> None:
    """Torn JSON supplies nothing rather than raising."""
    profile = tmp_path / "debug"
    record = write_fingerprint_record(profile)

    record.write_text(record.read_text()[:20], encoding="utf-8")

    assert not cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        "a truncated fingerprint record was accepted"
    )


def test_a_rustc_metadata_file_is_recognized_by_its_magic(tmp_path: Path) -> None:
    """An ``.rmeta`` file is evidence only when rustc's magic opens it."""
    profile = tmp_path / "debug"
    write_rmeta(profile)

    assert cargo_artefacts.has_rustc_output(profile, unheeded), (
        "a real rustc metadata file was not recognized"
    )
    assert profile_families(profile, unheeded) == {FAMILY_RUSTC_OUTPUT}, (
        "the metadata family was not the only family found"
    )


def test_a_rmeta_name_without_the_magic_is_not_evidence(tmp_path: Path) -> None:
    """A file merely named like rustc output supplies no evidence."""
    profile = tmp_path / "debug"
    deps = profile / "deps"
    deps.mkdir(parents=True)
    (deps / "libdemo-0123.rmeta").write_bytes(b"not rustc output")

    assert not cargo_artefacts.has_rustc_output(profile, unheeded), (
        "a name-only rmeta file was accepted"
    )


def test_a_dep_info_file_is_recognized_by_its_target_line(tmp_path: Path) -> None:
    """A dep-info file naming Rust sources is rustc output."""
    profile = tmp_path / "debug"
    write_dep_info(profile)

    assert cargo_artefacts.has_rustc_output(profile, unheeded), (
        "a dep-info file naming Rust sources was not recognized"
    )


@pytest.mark.parametrize(
    "body",
    [
        "debug/libdemo.rlib:\n",
        "debug/libdemo.rlib: /work/src/libc.c\n",
        "not a dep info line\n",
        "",
    ],
)
def test_a_malformed_dep_info_is_not_evidence(tmp_path: Path, body: str) -> None:
    """A ``.d`` file is not evidence unless its target line names ``.rs``.

    rustc writes ``<outputs>: <inputs>``, so a line with outputs but no Rust
    input proves nothing, and a line without the separator proves nothing at
    all.

    Parameters
    ----------
    tmp_path : Path
        Root the profile is created under.
    body : str
        Dep-info content that must be declined.
    """
    profile = tmp_path / "debug"
    deps = profile / "deps"
    deps.mkdir(parents=True)
    (deps / "demo-0123.d").write_text(body, encoding="utf-8")

    assert not cargo_artefacts.has_rustc_output(profile, unheeded), (
        f"malformed dep-info was accepted: {body!r}"
    )


def test_an_incremental_session_is_recognized_by_the_cache_magic(
    tmp_path: Path,
) -> None:
    """A session under the Cargo layout is evidence only with rustc's magic."""
    profile = tmp_path / "debug"
    write_incremental_session(profile)

    assert cargo_artefacts.has_incremental_session(profile, unheeded), (
        "a real incremental session was not recognized"
    )
    assert profile_families(profile, unheeded) == {FAMILY_INCREMENTAL}, (
        "the incremental family was not the only family found"
    )


def test_a_query_cache_also_proves_an_incremental_session(tmp_path: Path) -> None:
    """``query-cache.bin`` carries the same magic as ``dep-graph.bin``."""
    profile = tmp_path / "debug"
    write_incremental_session(profile, cache_file="query-cache.bin")

    assert cargo_artefacts.has_incremental_session(profile, unheeded), (
        "a query-cache session was not recognized"
    )


def test_an_incremental_directory_without_a_session_is_not_evidence(
    tmp_path: Path,
) -> None:
    """The name ``incremental`` is not enough; a session must hold the magic."""
    profile = tmp_path / "debug"
    (profile / "incremental" / "demo-0123").mkdir(parents=True)
    (profile / "incremental" / "demo-0123" / "s-1-2").mkdir()
    (profile / "incremental" / "demo-0123" / "s-1-2" / "dep-graph.bin").write_bytes(
        b"not a rustc cache"
    )

    assert not cargo_artefacts.has_incremental_session(profile, unheeded), (
        "an incremental-shaped directory without the magic was accepted"
    )


def test_a_generic_lookalike_profile_has_no_families(tmp_path: Path) -> None:
    """Ordinary names under a profile-shaped directory prove nothing."""
    profile = tmp_path / "debug"
    for name in ("build", "examples", "deps", ".fingerprint", "incremental"):
        (profile / name).mkdir(parents=True)
    (profile / "deps" / "notes.txt").write_text("source, not output", encoding="utf-8")

    assert profile_families(profile, unheeded) == frozenset(), (
        "a generic lookalike supplied Cargo evidence"
    )


def test_absent_subdirectories_contribute_no_families(tmp_path: Path) -> None:
    """A profile with no Cargo subdirectories is simply empty."""
    profile = tmp_path / "debug"
    profile.mkdir()

    assert profile_families(profile, unheeded) == frozenset(), (
        "an empty profile supplied evidence"
    )


def test_two_families_in_one_profile_are_both_reported(tmp_path: Path) -> None:
    """The profile reports every family it validates, not just the first."""
    profile = tmp_path / "debug"
    write_fingerprint_record(profile)
    write_rmeta(profile)

    assert profile_families(profile, unheeded) == {
        FAMILY_FINGERPRINT,
        FAMILY_RUSTC_OUTPUT,
    }, "both families in one profile were not reported"


def test_a_symlinked_record_file_is_not_followed(tmp_path: Path) -> None:
    """A link cannot smuggle evidence in from outside the candidate."""
    profile = tmp_path / "debug"
    outside = tmp_path / "outside.json"
    outside.write_bytes(json.dumps(FINGERPRINT_DOCUMENT).encode("utf-8"))
    record_dir = profile / ".fingerprint" / "demo-0123456789abcdef"
    record_dir.mkdir(parents=True)
    (record_dir / "lib-demo.json").symlink_to(outside)

    assert not cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        "a symlinked fingerprint record supplied evidence"
    )


@pytest.mark.skipif(os.geteuid() == 0, reason="root bypasses file permission bits")
def test_an_unreadable_record_supplies_no_evidence_but_an_unlistable_one_raises(
    tmp_path: Path,
) -> None:
    """An unreadable file is no evidence; an unlistable directory is a failure.

    The two cases are deliberately different. A file that cannot be read simply
    fails to prove the family, which declines the candidate. A directory that
    cannot be listed means the scan did not see the whole tree, so the caller
    must treat the scan as incomplete.
    """
    profile = tmp_path / "debug"
    record = write_fingerprint_record(profile)
    record.chmod(0o000)
    try:
        assert not cargo_artefacts.has_fingerprint_record(profile, unheeded), (
            "an unreadable record supplied evidence"
        )
    finally:
        record.chmod(0o600)

    record_dir = record.parent
    record_dir.chmod(0o000)
    try:
        with pytest.raises(PermissionError):
            cargo_artefacts.has_fingerprint_record(profile, unheeded)
    finally:
        record_dir.chmod(0o700)


def test_the_minimum_is_two_families() -> None:
    """The documented minimum is two independent families."""
    assert MINIMUM_FAMILIES == 2, "the minimum family count changed"


def test_the_magic_constants_match_rustc() -> None:
    """The recognized magics are the ones rustc actually writes."""
    assert RUSTC_METADATA_MAGIC == b"rust\0\0\0\x0a", "the rustc metadata magic changed"
    assert INCREMENTAL_MAGIC == b"RSIC", "the incremental cache magic changed"


def test_read_prefix_refuses_a_fifo(tmp_path: Path) -> None:
    """A FIFO cannot block a scan of an untrusted tree."""
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)

    assert read_prefix(fifo, 16, unheeded) is None, (
        "a FIFO supplied a prefix instead of being refused"
    )


def test_a_deeply_nested_fingerprint_document_is_rejected(tmp_path: Path) -> None:
    """A document that trips the decoder's nesting guard is not evidence.

    The bytes stay under the cap, but Python's JSON decoder refuses a deeply
    nested array. That refusal must decline the record rather than escape as an
    exception.
    """
    profile = tmp_path / "debug"
    record_dir = profile / ".fingerprint" / "demo-0123456789abcdef"
    record_dir.mkdir(parents=True)
    nested = "[" * 100_000 + "]" * 100_000
    (record_dir / "lib-demo.json").write_text(nested, encoding="utf-8")

    assert not cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        "a deeply nested document was accepted"
    )


def test_an_empty_fingerprint_document_is_not_evidence() -> None:
    """An empty byte string proves nothing."""
    assert not cargo_artefacts.is_fingerprint_record(b""), (
        "an empty document was accepted as a fingerprint record"
    )


def test_a_non_utf8_fingerprint_document_is_not_evidence() -> None:
    """Bytes that do not decode are not a record."""
    assert not cargo_artefacts.is_fingerprint_record(b"\xff\xfe{}"), (
        "a non-UTF-8 document was accepted"
    )


def test_a_non_utf8_dep_info_is_not_evidence() -> None:
    """Bytes that do not decode are not a dep-info file."""
    assert not cargo_artefacts.is_dep_info(b"\xff\xfe/lib.rs: /work/lib.rs"), (
        "a non-UTF-8 dep-info file was accepted"
    )


def test_a_record_exactly_at_the_cap_is_accepted(tmp_path: Path) -> None:
    """A record padded to exactly the cap is still a complete record."""
    profile = tmp_path / "debug"
    record_dir = profile / ".fingerprint" / "demo-0123456789abcdef"
    record_dir.mkdir(parents=True)
    base = json.dumps(FINGERPRINT_DOCUMENT)
    padding = " " * (cargo_artefacts.MAX_FINGERPRINT_BYTES - len(base))
    (record_dir / "lib-demo.json").write_text(base + padding, encoding="utf-8")

    assert cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        "a record exactly at the cap was rejected"
    )


def test_a_record_over_the_cap_is_rejected(tmp_path: Path) -> None:
    """A valid object padded past the cap is not a complete record."""
    profile = tmp_path / "debug"
    record_dir = profile / ".fingerprint" / "demo-0123456789abcdef"
    record_dir.mkdir(parents=True)
    base = json.dumps(FINGERPRINT_DOCUMENT)
    padding = " " * (cargo_artefacts.MAX_FINGERPRINT_BYTES - len(base) + 1)
    (record_dir / "lib-demo.json").write_text(base + padding, encoding="utf-8")

    assert not cargo_artefacts.has_fingerprint_record(profile, unheeded), (
        "an over-cap record was accepted"
    )
