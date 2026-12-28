"""Receive the custodian's arm message and manage its transferred rights.

Only an intact packet naming one live scope transfers ownership to the
custodian. This adapter keeps receipt and cleanup outside scope validation.
"""

import os
import socket

from rust_cleanup.custody_environment import KERNEL, CustodyEnvironment
from rust_cleanup.custody_scope import _scope


def _receive_arm(control: socket.socket) -> tuple[bytes, list[int], int]:
    """Consume one message and transfer all received rights to the caller.

    Returns
    -------
    tuple[bytes, list[int], int]
        Raw packet, open descriptors and message flags, including truncation.

    Socket receive failures propagate as ``OSError``.

    Examples
    --------
    A packet with no attached rights yields an empty descriptor list.
    """
    packet, rights, flags, _ = socket.recv_fds(control, 4, 1)
    return packet, rights, flags


def _accept_arm(
    packet: bytes, rights: list[int], flags: int, kernel: CustodyEnvironment
) -> int | None:
    """Validate borrowed rights without closing or acquiring descriptors.

    Returns
    -------
    int or None
        The sole live events handle, or None for a rejected packet.

    Raises
    ------
    OSError
        If scope identity, flags or population cannot be read.

    Examples
    --------
    A truncated packet is rejected before the first scope query.
    """
    if packet != b"arm" or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        return None
    if len(rights) != 1:
        return None
    try:
        valid = _scope(rights[0], kernel)
    except OSError as error:
        error.add_note("Scope validation failed during custody arm")
        raise
    return rights[0] if valid else None


def receive_scope_or_close_rights(
    control: socket.socket, kernel: CustodyEnvironment = KERNEL
) -> int | None:
    """Consume one arm message and close all rights on rejection or error.

    Returns
    -------
    int or None
        An open events descriptor owned by the caller, or None on rejection.

    Receipt, scope query and cleanup failures propagate as ``OSError``.

    Examples
    --------
    If a packet contains two descriptors, attempt both closes even if one fails.
    """
    packet, rights, flags = _receive_arm(control)
    try:
        accepted = _accept_arm(packet, rights, flags, kernel)
    except BaseException as error:
        if _close_rights(rights) is not None:
            error.add_note("Received custody rights cleanup also failed")
        raise
    if accepted is None and (failure := _close_rights(rights)) is not None:
        raise failure
    return accepted


def _close_rights(rights: list[int]) -> OSError | None:
    """Attempt every owned close, retaining the first cleanup failure.

    This receiver-local helper distinguishes a cleanup-only failure from one
    accompanying a primary validation failure. It never claims a refused
    close succeeded.

    Returns
    -------
    OSError | None
        For example, a failed first close still permits a second close attempt.
    """
    failure = None
    for descriptor in rights:
        try:
            os.close(descriptor)
        except OSError as error:
            if failure is None:
                failure = error
    return failure
