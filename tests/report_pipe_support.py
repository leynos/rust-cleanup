"""An in-process refusal pipe for tests that call the launcher directly.

The test owns both ends, so it can break the reader to simulate a caller that
has gone away, or close the writer and read to end of file.
"""

import contextlib
import os
import typing as typ

from refusal_support import drain

if typ.TYPE_CHECKING:
    import collections.abc as cabc


class ReportPipe:
    """A fresh refusal pipe whose two ends the test owns in-process.

    Attributes
    ----------
    reader : int
        Read end, kept by the test.
    writer : int
        Write end handed to the launcher as ``--refusal-fd``.
    """

    def __init__(self) -> None:
        """Create the pipe."""
        self.reader, self.writer = os.pipe()

    def close_reader(self) -> None:
        """Close the read end, so a later write fails with a broken pipe."""
        os.close(self.reader)

    def lines(self) -> bytes:
        """Close the write end and read everything the launcher wrote.

        Returns
        -------
        bytes
            The pipe's contents up to end of file.
        """
        os.close(self.writer)
        return drain(self.reader)


@contextlib.contextmanager
def report_pipe() -> cabc.Iterator[ReportPipe]:
    """Provide a pipe and close both ends however the test ends.

    Yields
    ------
    ReportPipe
        The pipe, with both ends open.
    """
    pipe = ReportPipe()
    try:
        yield pipe
    finally:
        for descriptor in (pipe.writer, pipe.reader):
            with contextlib.suppress(OSError):
                os.close(descriptor)
