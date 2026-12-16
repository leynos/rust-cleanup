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
import dataclasses
import enum
import fcntl
import os
import sys

from rust_cleanup.atomic_publish import write_all

# Standard error and the caller's marker both attribute a refusal to the tool
# that produced it, so each line carries this name.
_LAUNCHER_NAME = "rust-cleanup-lease"

# The standard streams already carry the workload's own output and cannot
# carry a bounded diagnostic line without corrupting it.
_FIRST_NON_STANDARD_DESCRIPTOR = 3

# The longest class name is ``registry-unavailable``(20), so every marker line
# is 29 bytes: an eight-byte prefix, the name, and a newline.
_LINE_PREFIX = "refusal="
_LINE_TERMINATOR = "\n"

# fcntl reports the access mode as one of these values in O_ACCMODE.
_WRITABLE_MODES = frozenset((os.O_WRONLY, os.O_RDWR))


class RefusalClass(enum.Enum):
    """The bounded classes a launcher refusal belongs to.

    Attributes
    ----------
    UNRESOLVED
        Cargo's output directories could not be resolved, so no lease was
        taken. A ``--config`` option, a Cargo alias, an unsupported wrapper, an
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
    return descriptor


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

        Parameters
        ----------
        refusal : RefusalClass
            Class the launcher refuses in.

        Returns
        -------
        bool
            Whether the caller's marker is present after the call. A caller
            that did not opt in has nothing to write and is not a failure.
        """
        if self.descriptor is None:
            return True
        return write_all(self.descriptor, marker_line(refusal))

    def report(self, refusal: RefusalClass, message: str, status: int) -> int:
        """Report one refusal on standard error and on the caller's marker.

        The marker is a diagnostic channel, not a precondition: a caller that
        supplied an unwritable descriptor still receives the refusal status and
        the explanation, and is told its marker is missing so it cannot mistake
        a workload status for a refusal.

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
        print(f"{_LAUNCHER_NAME}: {message}", file=sys.stderr)
        if not self.announce(refusal):
            print(
                f"{_LAUNCHER_NAME}: cannot write the refusal marker to the "
                "requested descriptor",
                file=sys.stderr,
            )
        return status
