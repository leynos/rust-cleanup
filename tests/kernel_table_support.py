"""Fake ``/proc`` tables that change while they are being read.

``/proc/locks`` and, before Linux 5.8, ``/proc/self/mountinfo`` resume each
``read`` by position rather than from a snapshot. An entry removed between two
reads moves a later one behind the reader. These fakes reproduce that without
depending on timing.
"""

import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# The kernel fills at most one page per ``read`` of a sequential file.
PAGE = 4096


class Table:
    """A fake raw kernel table that returns one chunk per ``read``."""

    def __init__(self, chunks: cabc.Sequence[bytes]) -> None:
        """Hold the chunks that successive reads will return."""
        self._chunks = list(chunks)

    def __enter__(self) -> Table:
        """Enter the context, as a file object does.

        Returns
        -------
        Table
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


class ShrinkingTable(Table):
    """A fake table that obeys the requested size and loses an entry mid-pass.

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
