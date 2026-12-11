"""Shared short-write adapter for atomic-write contract tests.

A nearly full disk may accept fewer bytes than requested. Both the receipt
writer and the shared atomic publisher inject that behaviour, so the adapter
lives here rather than in each suite.
"""

import os


def write_one_byte(descriptor: int, data: bytes) -> int:
    """Write at most one byte, as a nearly full disk may.

    Returns
    -------
    int
        The number of bytes written.
    """
    return os.write(descriptor, data[:1])
