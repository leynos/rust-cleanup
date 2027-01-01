"""Content-validated Cargo artefacts for partially cleaned build output.

The base classifier in :mod:`rust_cleanup.cargo_layout` recognizes a profile by
the *names* Cargo writes into it. A partial cleanup can remove those names, and
a directory named ``target`` or ``debug`` is no evidence on its own. This module
therefore proves Cargo wrote the files by reading their content, so the
fallback rule in :mod:`rust_cleanup.fallback` can require independent artefact
families instead of trusting a layout.

Three families are recognized, each validated by content:

``fingerprint``
    Cargo's freshness database: a record directory holding JSON documents with
    the keys Cargo itself writes.
``rustc-output``
    Output rustc emitted for a crate: a ``.rmeta`` file beginning with rustc's
    metadata magic, or a dep-info ``.d`` file whose target list names a Rust
    source.
``incremental``
    rustc's incremental cache: a ``dep-graph.bin`` or ``query-cache.bin``
    beginning with rustc's cache magic.

Names alone never qualify, because ``debug``, ``build``, and ``incremental``
are ordinary words. A file that cannot be read supplies no evidence, which
declines the candidate; a directory that cannot be listed raises, so a scan
reports itself as incomplete rather than quietly shrinking the evidence.
"""

import json
import re
import typing as typ

from rust_cleanup.bounded_reads import (
    Unreadable,
    child_directories,
    read_prefix,
    read_record,
    regular_files,
)

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.read_notices import TargetNotices

# rustc's metadata magic. The header is b"rust\0\0\0" followed by a
# METADATA_VERSION byte that rustc bumps when the format changes (9, 10, and 11
# are all current in different releases), so only the stable prefix is matched.
RUSTC_METADATA_MAGIC = b"rust\0\0\0"

# rustc's incremental cache magic, shared by dep-graph and query-cache files.
INCREMENTAL_MAGIC = b"RSIC"

# A Cargo fingerprint record always carries these keys. Requiring all of them
# rejects an unrelated JSON document that happens to live in a record folder.
FINGERPRINT_KEYS = frozenset({
    "deps",
    "local",
    "path",
    "profile",
    "rustc",
    "target",
})

INCREMENTAL_CACHE_FILES = ("dep-graph.bin", "query-cache.bin")

# Fingerprint records are small; the cap bounds what a hostile tree can make a
# scan read before the record is declined.
MAX_FINGERPRINT_BYTES = 1 << 20

# A dep-info file is one target line plus one dependency list per line. Only
# the opening line is inspected, and only up to this many bytes.
MAX_DEP_INFO_BYTES = 8 << 10

# A real profile's .fingerprint container holds one directory per compiled
# crate; this bound stops a pathological or hostile tree from making the
# classifier enumerate an unbounded number before finding a valid record. A
# genuine match within this window is honoured; a tree with none in it is
# declined, which is the conservative direction.
MAX_FINGERPRINT_RECORDS = 2000

FAMILY_FINGERPRINT = "fingerprint"
FAMILY_RUSTC_OUTPUT = "rustc-output"
FAMILY_INCREMENTAL = "incremental"

# Families that must agree before a partially cleaned profile is offered. Two
# distinct families are required, so one stale or torn file cannot authorize a
# deletion.
MINIMUM_FAMILIES = 2

_DEP_INFO_TARGET = re.compile(r"\.rs(?:\s|\Z)")


def is_fingerprint_record(data: bytes | None) -> bool:
    """Report whether ``data`` decodes as a Cargo fingerprint record.

    Parameters
    ----------
    data : bytes | None
        Candidate record content.

    Returns
    -------
    bool
        Whether the bytes are a JSON object carrying every required key.

    Examples
    --------
    >>> is_fingerprint_record(b'{"deps": [], "local": [], "path": 1, '
    ...                       b'"profile": 2, "rustc": 3, "target": 4}')
    True
    """
    if not data:
        return False
    try:
        document = json.loads(data.decode("utf-8"))
    except UnicodeError, ValueError, RecursionError:
        # ValueError covers JSONDecodeError and the integer-conversion limit.
        # RecursionError covers a deeply nested document that stays under the
        # byte cap but trips the decoder's own nesting guard.
        return False
    return isinstance(document, dict) and set(document) >= FINGERPRINT_KEYS


def is_dep_info(data: bytes | None) -> bool:
    r"""Report whether ``data`` opens with a dep-info target naming Rust source.

    Parameters
    ----------
    data : bytes | None
        Candidate dep-info content.

    Returns
    -------
    bool
        Whether the first line names at least one ``.rs`` dependency.

    Examples
    --------
    >>> is_dep_info(b"libdemo.rlib: /work/src/lib.rs\n")
    True
    >>> is_dep_info(b"libdemo.rlib: /work/src/libc.c\n")
    False
    """
    if not data:
        return False
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return False
    # Require the complete first line. A prefix read can end mid-token, so a
    # line without its terminator cannot prove the last dependency is a ``.rs``
    # file: ``x.rmeta: aaa.rs.txt`` would otherwise match on the truncated
    # ``...aaa.rs``.
    first_line, separator, _rest = text.partition("\n")
    if not separator:
        return False
    # Split the target list from its dependencies once, then scan the
    # dependency list for a ``.rs`` token. Splitting first avoids the quadratic
    # backtracking a single ``[^:]+:\s+[^\n]*\.rs`` pattern invites on a long
    # run of spaces.
    _targets, colon, dependencies = first_line.partition(":")
    if not colon:
        return False
    return _DEP_INFO_TARGET.search(dependencies) is not None


def holds_fingerprint_record(record: Path, *, notices: TargetNotices) -> bool:
    """Report whether one record directory holds a valid fingerprint document.

    The read asks for one byte past the cap, so a file larger than
    ``MAX_FINGERPRINT_BYTES`` is rejected rather than having its prefix parsed:
    a valid object followed by over-cap padding is not a valid record.

    Returns
    -------
    bool
        Whether any ``.json`` file in ``record`` is a complete record within
        the cap.
    """
    return any(
        _is_complete_record(_record_bytes(path, notices))
        for path in regular_files(record, ".json")
    )


def _record_bytes(path: Path, notices: TargetNotices) -> bytes | None:
    """Read a fingerprint file without renewing it, and say what went wrong.

    Returns
    -------
    bytes | None
        The prefix, or ``None`` when there is none to parse.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.read_notices import DISCARD
    >>> _record_bytes(Path("/nonexistent/lib.json"), DISCARD) is None
    True
    """
    found = read_record(path, MAX_FINGERPRINT_BYTES + 1)
    if found is None:
        return None
    if found.refused:
        notices.atime_refused()
    if isinstance(found, Unreadable):
        notices.open_failed(found.code)
        return None
    return found.data


def _is_complete_record(data: bytes | None) -> bool:
    """Report whether ``data`` is a complete, within-cap fingerprint record.

    Returns
    -------
    bool
        Whether the bytes are present, no longer than the cap, and parse as a
        Cargo fingerprint record. A record followed by over-cap padding is
        rejected because the complete file is then not a valid record.
    """
    if data is None or len(data) > MAX_FINGERPRINT_BYTES:
        return False
    return is_fingerprint_record(data)


def has_fingerprint_record(profile: Path, *, notices: TargetNotices) -> bool:
    """Report whether ``profile`` holds one structurally valid record.

    Cargo writes ``<profile>/.fingerprint/<crate>-<hash>/lib-<crate>.json``, so
    the record is one level below the container. A record's access time dates
    its group (design §11.7), so it is read without renewing that time.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory whose freshness database is inspected.
    notices : TargetNotices
        Told when the kernel refuses that, and of a record that stays unread.

    Returns
    -------
    bool
        Whether any record parses as a Cargo fingerprint document.

    Raises
    ------
    OSError
        If a directory that could supply the evidence cannot be listed.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.read_notices import DISCARD
    >>> has_fingerprint_record(Path("/nonexistent/debug"), notices=DISCARD)
    False
    """  # ruff: ignore[extraneous-docstring-exception] - child_directories raises.
    records = child_directories(profile / ".fingerprint", limit=MAX_FINGERPRINT_RECORDS)
    return any(holds_fingerprint_record(record, notices=notices) for record in records)


def has_rustc_output(profile: Path) -> bool:
    """Report whether ``profile`` holds output rustc emitted for a crate.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory whose dependency outputs are inspected.

    Returns
    -------
    bool
        Whether a ``.rmeta`` file opens with rustc's metadata magic, or a
        dep-info file names Rust sources.

    Raises
    ------
    OSError
        If the dependency directory cannot be listed.
    """  # ruff: ignore[extraneous-docstring-exception] - regular_files raises it.
    return holds_rustc_output(profile / "deps")


def holds_rustc_output(directory: Path) -> bool:
    """Report whether ``directory`` holds metadata or dep-info rustc wrote.

    Parameters
    ----------
    directory : pathlib.Path
        A profile's ``deps``, or a unit's ``out``.

    Returns
    -------
    bool
        Whether a ``.rmeta`` file opens with rustc's metadata magic, or a
        dep-info file names Rust sources.

    Raises
    ------
    OSError
        If the directory cannot be listed.
    """  # ruff: ignore[extraneous-docstring-exception] - regular_files raises it.
    if any(
        read_prefix(path, len(RUSTC_METADATA_MAGIC)) == RUSTC_METADATA_MAGIC
        for path in regular_files(directory, ".rmeta")
    ):
        return True
    return any(
        is_dep_info(read_prefix(path, MAX_DEP_INFO_BYTES))
        for path in regular_files(directory, ".d")
    )


def has_incremental_session(profile: Path) -> bool:
    """Report whether ``profile`` holds a rustc incremental session.

    Cargo nests each session as ``incremental/<crate>-<hash>/s-<stamp>-<hash>/``
    and rustc writes its cache files inside it. Only the documented cache file
    names are inspected, so an unrelated ``RSIC``-prefixed file cannot supply
    the evidence.

    Parameters
    ----------
    profile : pathlib.Path
        Profile directory whose incremental cache is inspected.

    Returns
    -------
    bool
        Whether any session holds a cache file with rustc's magic.

    Raises
    ------
    OSError
        If a directory that could supply the evidence cannot be listed.
    """  # ruff: ignore[extraneous-docstring-exception] - child_directories raises.
    incremental = profile / "incremental"
    return any(
        _holds_session(session)
        for crate in child_directories(incremental)
        for session in child_directories(crate)
    )


def _holds_session(session: Path) -> bool:
    """Report whether one incremental session holds rustc's cache magic.

    Returns
    -------
    bool
        Whether a documented cache file opens with the magic.
    """
    return any(
        read_prefix(session / name, len(INCREMENTAL_MAGIC)) == INCREMENTAL_MAGIC
        for name in INCREMENTAL_CACHE_FILES
    )


def profile_families(profile: Path, *, notices: TargetNotices) -> frozenset[str]:
    """Return the validated Cargo artefact families inside one profile.

    Parameters
    ----------
    profile : pathlib.Path
        Directory in the position a profile occupies, such as ``debug`` or
        ``target/x86_64-unknown-linux-gnu/debug``.
    notices : TargetNotices
        As for :func:`has_fingerprint_record`.

    Returns
    -------
    frozenset[str]
        Every family whose content could be validated. An absent subdirectory
        contributes nothing; a directory that exists but cannot be listed
        raises.

    Raises
    ------
    OSError
        If a directory that could supply evidence cannot be listed.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.read_notices import DISCARD
    >>> sorted(profile_families(Path("/nonexistent/debug"), notices=DISCARD))
    []
    """  # ruff: ignore[extraneous-docstring-exception] - helpers raise it.
    found: set[str] = set()
    if has_fingerprint_record(profile, notices=notices):
        found.add(FAMILY_FINGERPRINT)
    if has_rustc_output(profile):
        found.add(FAMILY_RUSTC_OUTPUT)
    if has_incremental_session(profile):
        found.add(FAMILY_INCREMENTAL)
    return frozenset(found)
