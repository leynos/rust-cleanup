"""Name a launcher refusal on a caller-supplied descriptor.

A caller that wraps ``rust-cleanup-lease`` cannot tell a refusal from a
workload's own status when the two share a number: a workload that exits 2 is
indistinguishable from a refusal before it started. This module owns the
opt-in marker that removes the guesswork. A caller passes ``--refusal-fd``
naming a writable descriptor, and the launcher writes exactly one bounded line
naming the refusal class there, if and only if it refuses. The workload never
receives the descriptor, so a workload status - including 2 - writes nothing.

The module is launcher-only: it is the write end of a diagnostic channel, not
a port the resolver, the registry, or the cleaner depends on.
"""

import argparse
import contextlib
import dataclasses
import enum
import fcntl
import os
import select
import sys
import threading
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc


# Standard error and the caller's marker both attribute a refusal to the tool
# that produced it, so each line carries this name.
_LAUNCHER_NAME = "rust-cleanup-lease"

# The standard streams already carry the workload's own output and cannot
# carry a bounded diagnostic line without corrupting it.
_STANDARD_STREAMS = 3
_FIRST_NON_STANDARD_DESCRIPTOR = _STANDARD_STREAMS

# The longest class name is ``registry-unavailable``(20), so every marker line
# is 29 bytes: an eight-byte prefix, the name, and a newline.
_LINE_PREFIX = "refusal="
_LINE_TERMINATOR = "\n"

# fcntl reports the access mode as one of these values in O_ACCMODE.
_WRITABLE_MODES = frozenset((os.O_WRONLY, os.O_RDWR))

# A marker line is shorter than the smallest POSIX ``PIPE_BUF``, so one write
# is atomic: once poll reports the descriptor writable, the write cannot block
# mid-line. Polling first bounds the wait for a caller that never reads.
_MARKER_WRITE_TIMEOUT_MS = 1000


class RefusalClass(enum.Enum):
    """The bounded classes a launcher refusal belongs to.

    Attributes
    ----------
    UNRESOLVED
        Cargo's output directories could not be resolved, so no lease was
        taken. An undecidable ``--config``, a Cargo alias, an unsupported wrapper, an
        unresolvable workspace, and an empty workload all report this class.
    REGISTRY_UNAVAILABLE
        The lease registry is unavailable, unsupported, or written by an
        incompatible version.
    BUSY
        Another holder owns a managed tree and the launcher was told not to
        wait.
    ENVIRONMENT_CHANGED
        Re-checking the working directory or Cargo's output directories after
        acquisition no longer matched the leased set.
    DESCRIPTOR_HANDOFF
        The held lease could not be made inheritable for the workload.
    """

    UNRESOLVED = "unresolved"
    REGISTRY_UNAVAILABLE = "registry-unavailable"
    BUSY = "busy"
    ENVIRONMENT_CHANGED = "environment-changed"
    DESCRIPTOR_HANDOFF = "descriptor-handoff"


def marker_line(refusal: RefusalClass) -> bytes:
    """Return the one bounded marker line naming ``refusal``.

    Parameters
    ----------
    refusal : RefusalClass
        Class the launcher refuses in.

    Returns
    -------
    bytes
        ``refusal=<class>`` and a newline, never longer than 32 bytes.
    """
    return f"{_LINE_PREFIX}{refusal.value}{_LINE_TERMINATOR}".encode("ascii")


def names_a_lease(
    descriptor: int | None, lease_descriptors: cabc.Iterable[int]
) -> bool:
    """Report whether a marker descriptor refers to the same file as a lease.

    Comparing numbers alone misses ``os.dup``, which gives a new number for
    the same open file; the device and inode decide.

    Parameters
    ----------
    descriptor : int | None
        Descriptor a refusal would be named on, or ``None`` when unset.
    lease_descriptors : collections.abc.Iterable[int]
        Descriptors naming build-tree leases the workload receives.

    Returns
    -------
    bool
        Whether ``descriptor`` shares a file identity with a lease descriptor.
    """
    if descriptor is None:
        return False
    identity = _file_identity(descriptor)
    if identity is None:
        return False
    return any(_file_identity(lease) == identity for lease in lease_descriptors)


def _file_identity(descriptor: int) -> tuple[int, int] | None:
    """Return ``descriptor``'s device and inode, or ``None`` if unreadable.

    Returns
    -------
    tuple[int, int] | None
        The file identity, or ``None`` when the descriptor cannot be examined.
    """
    try:
        status = os.fstat(descriptor)
    except OverflowError:
        # A number too large for a C ``int`` cannot name an open lease.
        return None
    except OSError:
        return None
    return status.st_dev, status.st_ino


def refuse_lease_collision(
    descriptor: int | None, lease_descriptors: cabc.Iterable[int], status: int
) -> int | None:
    """Refuse a marker descriptor that names a lease, before writing anywhere.

    Every refusal report writes the marker when one is bound, so a colliding
    descriptor must be rejected before the first report rather than at each
    call site. Standard error is the only channel left, so the caller sees a
    refusal it cannot attribute rather than a corrupted registry lock file.

    Parameters
    ----------
    descriptor : int | None
        Marker descriptor supplied with ``--refusal-fd``.
    lease_descriptors : collections.abc.Iterable[int]
        Descriptors naming build-tree leases this invocation holds or inherits.
    status : int
        The refusal status to return when the descriptor collides.

    Returns
    -------
    int | None
        ``status`` for a collision, or ``None`` when the marker is safe.
    """
    if not names_a_lease(descriptor, lease_descriptors):
        return None
    return report_lease_collision(status)


def report_lease_collision(status: int) -> int:
    """Report a collision already detected while the leases were open.

    Returns
    -------
    int
        Always ``status``.
    """
    _say(
        f"{_LAUNCHER_NAME}: refusing to start: the refusal descriptor names a "
        "build-tree lease"
    )
    return status


def descriptor_argument(value: str) -> int:
    """Return ``value`` as a writable descriptor a refusal may be named on.

    The parser cannot know which descriptors its caller opened, so this checks
    what a marker needs: a number above the standard streams that is open for
    writing. A pipe's write end qualifies; its read end does not, because a
    refusal reported there could never be read.

    Parameters
    ----------
    value : str
        Descriptor number as written on the command line.

    Returns
    -------
    int
        The validated descriptor.

    Raises
    ------
    argparse.ArgumentTypeError
        If ``value`` is not an integer, names a standard stream, is closed, or
        is not open for writing.
    """
    try:
        descriptor = int(value)
    except ValueError as error:
        msg = f"not a descriptor number: {value!r}"
        raise argparse.ArgumentTypeError(msg) from error
    if descriptor < _FIRST_NON_STANDARD_DESCRIPTOR:
        msg = f"descriptor {descriptor} is a standard stream"
        raise argparse.ArgumentTypeError(msg)
    try:
        status = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    except OverflowError as error:
        # A number that fits a Python int may not fit the C ``int`` fcntl
        # takes; that is still a bad argument, not a crash.
        msg = f"descriptor {descriptor} is out of range"
        raise argparse.ArgumentTypeError(msg) from error
    except OSError as error:
        msg = f"descriptor {descriptor} is not open"
        raise argparse.ArgumentTypeError(msg) from error
    if (status & os.O_ACCMODE) not in _WRITABLE_MODES:
        msg = f"descriptor {descriptor} is not open for writing"
        raise argparse.ArgumentTypeError(msg)
    if _duplicates_standard_stream(descriptor):
        msg = f"descriptor {descriptor} shares a standard stream"
        raise argparse.ArgumentTypeError(msg)
    return descriptor


def _duplicates_standard_stream(descriptor: int) -> bool:
    """Report whether ``descriptor`` names the same file as a standard stream.

    A caller can pass ``9>&1``; the workload then still has stdout open, so
    the marker would share the workload's own output channel.

    Returns
    -------
    bool
        Whether ``descriptor`` shares a file identity with stdin, stdout, or
        stderr.
    """
    identity = _file_identity(descriptor)
    if identity is None:
        return False
    return any(
        _file_identity(standard) == identity for standard in range(_STANDARD_STREAMS)
    )


@dataclasses.dataclass(frozen=True, slots=True)
class RefusalChannel:
    """The descriptor a caller asked a refusal to be named on.

    Attributes
    ----------
    descriptor : int | None
        Writable descriptor supplied with ``--refusal-fd``, or ``None`` when
        the caller did not opt in.
    """

    descriptor: int | None = None

    def announce(self, refusal: RefusalClass) -> bool:
        """Write the marker line for ``refusal`` when a descriptor is bound.

        Returns
        -------
        bool
            Whether the caller's marker is present after the call. A caller
            that did not opt in has nothing to write and is not a failure.
        """
        if self.descriptor is None:
            return True
        return _write_marker(self.descriptor, marker_line(refusal))

    def report(self, refusal: RefusalClass, message: str, status: int) -> int:
        """Report one refusal on standard error and on the caller's marker.

        The marker is written first, because it is the caller's own channel and
        may be the only one still open; it is a diagnostic, not a precondition.

        Parameters
        ----------
        refusal : RefusalClass
            Class the launcher refuses in.
        message : str
            Human-readable reason, without the launcher's name prefix.
        status : int
            The refusal status to return.

        Returns
        -------
        int
            Always ``status``.
        """
        announced = self.announce(refusal)
        _say(f"{_LAUNCHER_NAME}: {message}")
        if not announced:
            _say(
                f"{_LAUNCHER_NAME}: cannot write the refusal marker to the "
                "requested descriptor"
            )
        return status


def _write_marker(descriptor: int, line: bytes) -> bool:
    """Write ``line`` to ``descriptor`` within the deadline, never hanging.

    ``poll`` reports readiness without changing the caller-shared open file
    description, so no ``O_NONBLOCK`` flag is set on a descriptor another
    process may also hold. Readiness does not reserve capacity, so the write
    itself runs on a daemon thread the caller waits for only until the
    deadline; a pipe that stalls past it is abandoned, and the whole line is
    still written if capacity is available.

    Parameters
    ----------
    descriptor : int
        Writable descriptor the marker belongs on.
    line : bytes
        The bounded marker line.

    Returns
    -------
    bool
        Whether the whole line was written before the deadline.
    """
    if not _is_writable_within(descriptor):
        return False
    written = _write_on_thread(descriptor, line)
    return written is True


def _is_writable_within(descriptor: int) -> bool:
    """Report whether ``descriptor`` accepts a bounded write within the timeout.

    Returns
    -------
    bool
        Whether the descriptor is reported writable before the timeout.
    """
    try:
        poller = select.poll()
        poller.register(descriptor, select.POLLOUT)
        return bool(poller.poll(_MARKER_WRITE_TIMEOUT_MS))
    except OSError:
        return False


def _write_on_thread(descriptor: int, line: bytes) -> bool | None:
    """Write ``line`` on a daemon thread and wait for it up to the deadline.

    Returns
    -------
    bool | None
        Whether the write completed, or ``None`` when it outlived the deadline
        and was abandoned.
    """
    outcome: list[bool] = []

    def _attempt() -> None:
        """Write the whole line and record whether it completed."""
        offset = 0
        while offset < len(line):
            try:
                chunk = os.write(descriptor, line[offset:])
            except OSError:
                outcome.append(False)
                return
            if chunk <= 0:
                outcome.append(False)
                return
            offset += chunk
        outcome.append(True)

    thread = threading.Thread(target=_attempt, daemon=True)
    thread.start()
    thread.join(_MARKER_WRITE_TIMEOUT_MS / 1000)
    return outcome[0] if outcome else None


def _say(message: str) -> None:
    """Write one diagnostic line, ignoring a standard error that is gone.

    A closed standard error raises ``ValueError`` rather than ``OSError``, and
    an embedding caller may close it; the refusal status must survive either.
    """
    with contextlib.suppress(OSError, ValueError):
        print(message, file=sys.stderr)
