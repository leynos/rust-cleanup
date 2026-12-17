"""Property contracts for reading the kernel lock table in several passes.

The fixed cases in :mod:`test_lease_inspection_torn` pin named scenarios. These
properties generate the tables, the splits of their bytes into reads, the
shrinking of a table between reads, and the failing pass, and check only what
:func:`rust_cleanup.lease_inspection.lock_table_identities` promises:

* splitting the bytes into reads anywhere does not change what is parsed;
* the answer is exactly the union of what the passes delivered, so an inode
  seen by at least one pass is returned and nothing else is invented;
* the answer is ``None`` when, and only when, some pass cannot be read.

It does not promise that a lock held throughout is returned: a pass that
resumed past a shrunken table can skip it, which is why the passes are merged.
"""

import dataclasses
import itertools
import pathlib
import typing as typ
from unittest import mock

import hypothesis
import hypothesis.strategies as st

from rust_cleanup import lease_inspection as inspection

if typ.TYPE_CHECKING:
    import collections.abc as cabc

PASSES = len(inspection._READ_SIZES)

_entries = st.lists(
    st.tuples(st.sampled_from(["FLOCK", "POSIX", "OFDLCK"]), st.integers(1, 10**9)),
    max_size=40,
)


def _render(entries: cabc.Sequence[tuple[str, int]]) -> list[bytes]:
    """Render table lines, numbering them as the kernel does.

    Returns
    -------
    list[bytes]
        One encoded line per entry.
    """
    return [
        f"{number}: {kind} ADVISORY READ 4242 00:00:{inode} 0 EOF\n".encode("ascii")
        for number, (kind, inode) in enumerate(entries, start=1)
    ]


def _flock_inodes(entries: cabc.Sequence[tuple[str, int]]) -> frozenset[str]:
    """Return the inodes of the ``FLOCK`` entries, independently of the parser.

    Returns
    -------
    frozenset[str]
        The inode numbers as text.
    """
    return frozenset(str(inode) for kind, inode in entries if kind == "FLOCK")


@dataclasses.dataclass(frozen=True, slots=True)
class _Pass:
    """One generated read of the table.

    Attributes
    ----------
    entries : tuple[tuple[str, int], ...]
        The entries this pass delivered, in order.
    cuts : tuple[int, ...]
        Byte offsets at which the delivered bytes are split into reads.
    failure : int | None
        ``None`` for a pass that reads cleanly, ``-1`` when opening fails, or
        the number of reads served before one raises ``OSError``.
    """

    entries: tuple[tuple[str, int], ...]
    cuts: tuple[int, ...]
    failure: int | None

    def chunks(self) -> list[bytes]:
        """Split the delivered bytes at the generated offsets.

        Returns
        -------
        list[bytes]
            Non-empty reads, as a raw file would return them.
        """
        data = b"".join(_render(self.entries))
        points = sorted({0, len(data), *(c % (len(data) + 1) for c in self.cuts)})
        return [data[a:b] for a, b in itertools.pairwise(points) if a < b]

    def fails(self) -> bool:
        """Report whether reading this pass raises ``OSError``.

        A pass of ``n`` reads is read ``n + 1`` times, the last returning end of
        file, so a failure scheduled past that point never fires.

        Returns
        -------
        bool
            Whether the open or any read of this pass fails.
        """
        if self.failure is None:
            return False
        return self.failure == -1 or self.failure <= len(self.chunks())


class _Raw:
    """A fake raw file serving one pass, failing where the pass says."""

    def __init__(self, chunks: list[bytes], failure: int | None) -> None:
        """Hold the reads to serve and where to fail."""
        self._chunks = list(chunks)
        self._failure = failure
        self._served = 0

    def __enter__(self) -> _Raw:
        """Enter the context, as a file does.

        Returns
        -------
        _Raw
            This fake file.
        """
        return self

    def __exit__(self, *_exc: object) -> None:
        """Leave the context without suppressing anything."""

    def read(self, _size: int) -> bytes:
        """Serve the next read, raising ``OSError`` at the failing one.

        Returns
        -------
        bytes
            The next chunk, or an empty bytes object once exhausted.

        Raises
        ------
        OSError
            When this pass is generated to fail after ``failure`` reads.
        """
        if self._failure is not None and self._served >= self._failure:
            raise OSError
        self._served += 1
        return self._chunks.pop(0) if self._chunks else b""


def _open_for(passes: cabc.Sequence[_Pass]) -> mock._patch[mock.MagicMock]:
    """Patch ``Path.open`` so successive opens serve the given passes.

    Returns
    -------
    unittest.mock._patch
        The patcher to enter.
    """

    def opener(*_args: object, **_kwargs: object) -> _Raw:
        """Serve the next pass, or fail to open it.

        Returns
        -------
        _Raw
            The fake file for this open.

        Raises
        ------
        OSError
            When this pass is generated to fail to open.
        """
        current = next(served)
        if current.failure == -1:
            raise OSError
        return _Raw(current.chunks(), current.failure)

    served = iter(passes)
    return mock.patch.object(pathlib.Path, "open", side_effect=opener, autospec=False)


def _answer_and_expected(
    passes: list[_Pass],
) -> tuple[frozenset[str] | None, frozenset[str]]:
    """Read the passes through the unit under test and model the union.

    Returns
    -------
    tuple[frozenset[str] | None, frozenset[str]]
        The reader's answer and the inodes the passes delivered between them.
    """
    expected = frozenset().union(*(_flock_inodes(p.entries) for p in passes))
    with _open_for(passes):
        return inspection.lock_table_identities(), expected


def _passes(*, failures: bool) -> st.SearchStrategy[list[_Pass]]:
    """Generate one pass per read size, optionally some of them failing.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[list[_Pass]]
        Lists of exactly one pass per read size.
    """
    failure = st.one_of(st.none(), st.integers(-1, 3)) if failures else st.just(None)
    one = st.builds(
        _Pass,
        entries=_entries.map(tuple),
        cuts=st.lists(st.integers(0, 10**4), max_size=8).map(tuple),
        failure=failure,
    )
    return st.lists(one, min_size=PASSES, max_size=PASSES)


@hypothesis.given(entries=_entries, cuts=st.lists(st.integers(0, 10**4), max_size=12))
def test_where_the_bytes_are_split_never_changes_what_is_parsed(
    entries: list[tuple[str, int]], cuts: list[int]
) -> None:
    """Any split of the table into reads parses as the whole table does."""
    one_pass = _Pass(tuple(entries), tuple(cuts), None)

    with mock.patch.object(
        pathlib.Path,
        "open",
        side_effect=lambda *_a, **_k: _Raw(one_pass.chunks(), None),
    ):
        read = inspection._read_table(4096)

    assert read == _flock_inodes(entries), "a split changed the parsed inodes"


@hypothesis.given(passes=_passes(failures=False))
def test_the_answer_is_exactly_what_the_passes_delivered(
    passes: list[_Pass],
) -> None:
    """Every inode seen by any pass is returned, and none is invented."""
    answer, expected = _answer_and_expected(passes)

    assert answer == expected, "the merge dropped or invented an inode"


@hypothesis.given(passes=_passes(failures=True))
def test_the_answer_is_none_exactly_when_a_pass_fails(passes: list[_Pass]) -> None:
    """Any unreadable pass gives ``None``; fully readable passes never do."""
    with _open_for(passes):
        answer = inspection.lock_table_identities()

    if any(p.fails() for p in passes):
        assert answer is None, "an unreadable pass was reported as complete"
    else:
        assert answer is not None, "readable passes gave no answer"


@hypothesis.settings(max_examples=100)
@hypothesis.given(
    before=_entries,
    keep=st.lists(st.booleans(), max_size=40),
    cut=st.integers(0, 40),
    later=st.lists(_entries, min_size=PASSES - 1, max_size=PASSES - 1),
)
def test_a_table_that_shrinks_after_its_first_read_still_yields_what_was_seen(
    before: list[tuple[str, int]],
    keep: list[bool],
    cut: int,
    later: list[list[tuple[str, int]]],
) -> None:
    """Locks seen on either side of a shrink are all returned.

    The first pass reads its first ``cut`` lines from the larger table and the
    rest from a copy with some entries dropped, as a resumed read would. Only
    what a pass actually delivered is promised, not that a lock held
    throughout survives the shrink.
    """
    after = [
        e for e, k in zip(before, [*keep, *([True] * len(before))], strict=False) if k
    ]
    first = tuple(before[:cut] + after[cut:])
    passes = [_Pass(first, (), None), *(_Pass(tuple(e), (), None) for e in later)]
    answer, expected = _answer_and_expected(passes)

    assert answer == expected, "a shrinking table lost or invented an inode"
