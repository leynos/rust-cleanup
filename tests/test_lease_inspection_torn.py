"""A held lease is never reported free because the kernel table read was torn.

``/proc/locks`` returns at most a page per ``read`` and each later ``read``
resumes by position, not from a snapshot. Locks taken and dropped by other
processes between two reads can therefore shift an entry past the reader, and
a lock held throughout goes missing. These cases feed the reader tables that
change between reads, so they do not depend on timing. The table is always read
several times, with different read sizes, and the passes are merged, because
only absence from a pass is unreliable.
"""

import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from lease_support import make_unit

from rust_cleanup import lease_inspection as inspection
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.reclaim import LeaseStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

OTHER_INODE = 99999
# The kernel fills at most one page per ``read`` of a sequential file.
PAGE = 4096


class _Table:
    """A fake raw ``/proc/locks`` file that returns one chunk per ``read``."""

    def __init__(self, chunks: cabc.Sequence[bytes]) -> None:
        """Hold the chunks that successive reads will return."""
        self._chunks = list(chunks)

    def __enter__(self) -> _Table:
        """Enter the context, as a file object does.

        Returns
        -------
        _Table
            This fake file.
        """
        return self

    def __exit__(self, *_exc: object) -> None:
        """Leave the context without suppressing anything."""

    def read(self, _size: int, /) -> bytes:
        """Return the next chunk, or an empty bytes object at the end.

        Returns
        -------
        bytes
            One chunk, as one ``read`` of the real table would.
        """
        return self._chunks.pop(0) if self._chunks else b""


class _ShrinkingTable(_Table):
    """A fake table that obeys the requested size and loses a lock mid-pass.

    Like the kernel, it renders whole entries until the request or a page is
    full, keeps what did not fit for the next ``read``, and remembers its place
    by position. The first entry goes after the first ``read``, so the entry
    just past that read moves back one place and is never rendered.
    """

    def __init__(self, entries: cabc.Sequence[bytes]) -> None:
        """Start at the beginning of ``entries`` with nothing rendered."""
        super().__init__(entries)
        self._position = 0
        self._pending = b""
        self.sizes: list[int] = []

    def read(self, size: int, /) -> bytes:
        """Return up to ``size`` bytes, then drop the first entry once.

        Returns
        -------
        bytes
            The next piece of the table, or an empty bytes object at the end.
        """
        while len(self._pending) < size and self._position < len(self._chunks):
            entry = self._chunks[self._position]
            if len(self._pending) + len(entry) > PAGE:
                break
            self._pending += entry
            self._position += 1
        piece, self._pending = self._pending[:size], self._pending[size:]
        if not self.sizes:
            del self._chunks[0]
        self.sizes.append(size)
        return piece


def _entry(inode: int, number: int = 1) -> bytes:
    """Return one ``FLOCK`` line for ``inode``, as the kernel prints it.

    Returns
    -------
    bytes
        The encoded table line.
    """
    return f"{number}: FLOCK ADVISORY READ 4242 00:00:{inode} 0 EOF\n".encode("ascii")


def _reads(*tables: cabc.Sequence[bytes]) -> mock._patch[mock.MagicMock]:
    """Patch ``Path.open`` so successive opens return the given tables.

    Returns
    -------
    unittest.mock._patch
        The patcher; entering it records every open on the mock.
    """
    return mock.patch.object(
        Path, "open", side_effect=[_Table(chunks) for chunks in tables]
    )


def test_a_stable_short_table_returns_its_identities() -> None:
    """A table that fits in one ``read`` and does not change is read in full."""
    table = [_entry(7) + _entry(8, 2)]
    with _reads(table, table, table, table):
        identities = inspection.lock_table_identities()

    assert identities == frozenset({"7", "8"}), "the table was misparsed"


def test_a_table_that_shrinks_after_its_first_chunk_is_read_again() -> None:
    """One chunk before the end of the file does not prove a complete table.

    The held lock was on the second page. Earlier locks were dropped before the
    next ``read``, which moved it behind the reader's position, so that pass
    ended after a single chunk.
    """
    shrunk = [_entry(OTHER_INODE) + _entry(OTHER_INODE + 1, 2)]
    after = [_entry(7)]
    with _reads(shrunk, after, after, after):
        identities = inspection.lock_table_identities()

    assert identities is not None, "readable passes gave no answer"
    assert "7" in identities, "a single chunk was taken for the whole table"


def test_a_lock_skipped_by_one_pass_is_found_by_another() -> None:
    """A pass that shifted a held lock out of view does not decide the answer."""
    held = _entry(7, 3)
    torn = [_entry(OTHER_INODE), _entry(OTHER_INODE + 1, 2)]
    whole = [*torn, held]

    with _reads(torn, torn, whole, torn):
        identities = inspection.lock_table_identities()

    assert identities is not None, "readable passes gave no answer"
    assert "7" in identities, "a lock held throughout was missing from the answer"


@pytest.mark.parametrize("size", inspection._READ_SIZES)
def test_a_lock_one_read_size_skips_is_found_by_the_others(size: int) -> None:
    """The passes split the table in different places, so no lock is lost.

    Every pass here loses the entry just past its first ``read``. If the passes
    shared a size they would all lose the same one, and merging would not help.
    """
    entries = [_entry(1000 + n, n) for n in range(1, 301)]
    held = frozenset(str(1000 + n) for n in range(1, 301))
    with mock.patch.object(
        Path, "open", side_effect=lambda *_a, **_k: _ShrinkingTable(entries)
    ):
        one_pass = inspection._read_table(size)
        identities = inspection.lock_table_identities()

    assert one_pass is not None, "a readable pass gave no answer"
    assert len(held - one_pass) == 1, "the fake table did not hide one lock"
    assert identities == held, "every pass skipped the same lock"


def test_every_pass_reads_with_its_own_size() -> None:
    """Each pass asks for its own size throughout, and no two sizes match."""
    tables = [
        _ShrinkingTable([_entry(7), _entry(8, 2)]) for _ in inspection._READ_SIZES
    ]
    with mock.patch.object(Path, "open", side_effect=tables):
        inspection.lock_table_identities()

    requested = [set(table.sizes) for table in tables]
    assert requested == [{size} for size in inspection._READ_SIZES], (
        "a pass did not read with its own size"
    )
    assert len(set(inspection._READ_SIZES)) == len(inspection._READ_SIZES), (
        "two passes share a read size"
    )


def test_every_pass_of_a_multi_read_table_adds_to_the_answer() -> None:
    """The first pass alone is never the answer for a table longer than a read."""
    passes = [[_entry(n), _entry(n + 100, 2)] for n in (1, 2, 3, 4)]

    with _reads(*passes) as opened:
        identities = inspection.lock_table_identities()

    assert identities == frozenset({"1", "101", "2", "102", "3", "103", "4", "104"}), (
        "a pass was left out of the merged table"
    )
    assert opened.call_count == len(passes), "the table was not read in every pass"


@pytest.mark.parametrize("readable", [0, 1], ids=["first-pass", "later-pass"])
def test_a_pass_that_cannot_be_read_gives_no_answer(readable: int) -> None:
    """A failed pass means no answer, even after others were read in full."""
    passes = [_Table([_entry(7)]) for _ in range(readable)]
    with mock.patch.object(Path, "open", side_effect=[*passes, PermissionError()]):
        assert inspection.lock_table_identities() is None, (
            "a table missing a pass was reported as complete"
        )


def test_a_torn_read_does_not_hide_a_held_shared_lease(tmp_path: Path) -> None:
    """End to end: a shared holder stays ``BUSY`` across a torn first read."""
    registry = LeaseRegistry(tmp_path / "leases")
    unit = make_unit(tmp_path, "build-tree")
    status, lease = registry.acquire_shared(unit)
    assert status is LeaseStatus.ACQUIRED, "the shared lease was refused"
    assert lease is not None, "an acquired lease returned no holder"
    lock = next(registry.directory.glob("*.lock"))
    held = _entry(lock.stat().st_ino, 3)
    torn = [_entry(OTHER_INODE), _entry(OTHER_INODE + 1, 2)]
    whole = [*torn, held]
    try:
        with _reads(torn, whole, torn, torn):
            answer = registry.inspect(unit)
    finally:
        lease.release()

    assert answer is LeaseStatus.BUSY, "a torn table read made a held lease look free"


def test_an_unconfirmed_table_makes_a_present_lock_unknown(tmp_path: Path) -> None:
    """With no confirmed table, an existing lock file is ``UNKNOWN``."""
    lock = tmp_path / "entry.lock"
    lock.write_text("", encoding="utf-8")

    assert inspection.inspect_lock(lock, None) is LeaseStatus.UNKNOWN, (
        "a lock file was called free without a table"
    )
