"""Retain finite UTF-8 output independently of any qualification lane.

Installed command capture and qualification logs share this sink. For example,
its overflow flag remains set while excess output continues to drain.
"""

import io
import typing as typ

from installed_contract import LOG_LIMIT, require


class BoundedLog(io.TextIOBase):
    """Keep a finite UTF-8 prefix and report any lost output.

    For example, writing five bytes to a four-byte sink sets overflow even
    though the caller continues draining the command's pipes.
    """

    def __init__(self, stream: typ.TextIO, limit: int = LOG_LIMIT) -> None:
        """Bind an already owned file; its caller retains ownership."""
        super().__init__()
        self.stream = stream
        require(limit > 0, "positive output budget required")
        self.limit = limit
        self.written = 0
        self.overflow = False

    def write(self, text: str) -> int:
        """Drain one chunk while retaining at most the byte budget.

        Returns
        -------
        int
            Consumed characters; overflow is a separate mandatory verdict.
        """
        if self.overflow:
            return len(text)
        data = text.encode("utf-8")
        remaining = self.limit - self.written
        self.overflow |= len(data) > remaining
        prefix = data[:remaining].decode("utf-8", errors="ignore")
        self.stream.write(prefix)
        self.written += len(prefix.encode("utf-8"))
        return len(text)

    def flush(self) -> None:
        """Flush the owned evidence while its enclosing file remains open."""
        if not self.stream.closed:
            self.stream.flush()
