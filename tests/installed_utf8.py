"""Decode Cuprum echo bytes incrementally without accumulating complete lines.

Cuprum 0.1 uses a sink's buffer when available. Separate wrappers retain at
most one incomplete UTF-8 codepoint per stream, even when their bounded text
sink is shared. Neither this module nor its caller installs line observers.
"""

import codecs
import io


class Echo(io.TextIOBase):
    """Expose incremental bytes while delegating bounded text writes.

    For example, a split three-byte codepoint is decoded only when complete.
    """

    def __init__(self, sink: io.TextIOBase) -> None:
        """Bind one stream; the caller retains ownership of its text sink."""
        super().__init__()
        self.sink = sink
        self.buffer = Bytes(sink)

    def flush(self) -> None:
        """Flush without falsely treating an incomplete chunk as end of stream."""
        if not self.sink.closed:
            self.sink.flush()


class Bytes:
    """One strict incremental decoder, never a line or complete-output buffer."""

    def __init__(self, sink: io.TextIOBase) -> None:
        """Keep at most the decoder's incomplete codepoint between writes."""
        self.sink = sink
        self.decoder = codecs.getincrementaldecoder("utf-8")("strict")
        self.flush = sink.flush

    def write(self, data: bytes) -> int:
        """Decode a bounded Cuprum chunk, retaining its exact stream boundary.

        Returns
        -------
        int
            Bytes consumed; malformed UTF-8 raises before qualification.
        """
        self.sink.write(self.decoder.decode(data))
        return len(data)

    def finish(self) -> None:
        """Finish once the producer and its pipe reader have completed."""
        self.sink.write(self.decoder.decode(b"", final=True))
