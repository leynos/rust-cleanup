"""Tell a caller why the launcher refused, without touching its exit status.

The launcher exits 2 for every refusal, and a workload may legitimately exit 2
too, so a wrapper cannot tell them apart from the status alone. A caller that
needs to know opts in by passing the write end of its own pipe::

    rust-cleanup-lease --refusal-fd 3 -- make lint

When, and only when, the launcher refuses to start the workload, it writes one
line naming the class of refusal to that pipe. The workload never inherits the
pipe, so an empty pipe means only that no refusal was reported: it does not
prove the workload ran, because a usage error or a crash before the launch
also leaves the pipe empty.

This module is launcher-only. Resolution, registry access, revalidation, and
descriptor hand-off stay in their own modules; this one owns the vocabulary of
refusal classes and the pipe protocol.
"""

import argparse
import dataclasses
import enum
import fcntl
import os
import stat
import sys

# Standard streams are never a reporting pipe: the workload owns them.
_FIRST_REPORT_DESCRIPTOR = 3


class RefusalClass(enum.StrEnum):
    """The fixed set of reasons a launcher refuses to start a workload.

    The values are the wire tokens written to the reporting pipe, so renaming
    one is a breaking change for every wrapper that matches it.
    """

    UNRESOLVED = "unresolved"
    REGISTRY_UNAVAILABLE = "registry-unavailable"
    BUSY = "busy"
    ENVIRONMENT_CHANGED = "environment-changed"
    DESCRIPTOR_HANDOFF = "descriptor-handoff"


def refusal_descriptor(value: str) -> int:
    """Validate the argument of ``--refusal-fd`` as an open write-only pipe.

    Parameters
    ----------
    value : str
        The option's text, expected to be a decimal descriptor number.

    Returns
    -------
    int
        The descriptor number, which the launcher borrows but never closes.

    Raises
    ------
    argparse.ArgumentTypeError
        If the value is not a decimal number of 3 or more, is not open, is not
        a pipe, or is not open for writing only.

    Examples
    --------
    >>> import os
    >>> reader, writer = os.pipe()
    >>> refusal_descriptor(str(writer)) == writer
    True
    """
    if not (value.isascii() and value.isdecimal()):
        msg = f"{value!r} is not a descriptor number"
        raise argparse.ArgumentTypeError(msg)
    descriptor = int(value)
    if descriptor < _FIRST_REPORT_DESCRIPTOR:
        msg = "descriptor must be 3 or higher; the standard streams are not usable"
        raise argparse.ArgumentTypeError(msg)
    try:
        status = os.fstat(descriptor)
        flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    except OSError, OverflowError:
        msg = f"descriptor {value} is not open"
        raise argparse.ArgumentTypeError(msg) from None
    if not stat.S_ISFIFO(status.st_mode):
        msg = f"descriptor {value} is not a pipe"
        raise argparse.ArgumentTypeError(msg)
    if flags & os.O_ACCMODE != os.O_WRONLY:
        msg = f"descriptor {value} is not the write end of the pipe"
        raise argparse.ArgumentTypeError(msg)
    return descriptor


@dataclasses.dataclass(frozen=True, slots=True)
class RefusalChannel:
    """The caller's reporting pipe, borrowed for the launcher's lifetime.

    Attributes
    ----------
    descriptor : int
        Open write end of a pipe the caller owns and keeps the read end of.
    """

    descriptor: int

    def report(self, refusal: RefusalClass) -> bool:
        r"""Write ``refusal`` as one line, reporting a delivery failure itself.

        The line is at most 21 bytes, so a single write to a pipe is atomic.
        A failed or short write is not retried: the caller would have to
        guess which of two lines to believe.

        Parameters
        ----------
        refusal : RefusalClass
            The class of refusal to report.

        Returns
        -------
        bool
            Whether the whole line was delivered. On ``False`` the reason has
            been printed to standard error.

        Examples
        --------
        >>> import os
        >>> reader, writer = os.pipe()
        >>> RefusalChannel(writer).report(RefusalClass.BUSY)
        True
        >>> os.read(reader, 32)
        b'busy\n'
        """
        line = f"{refusal}\n".encode("ascii")
        try:
            written = os.write(self.descriptor, line)
        except OSError as error:
            self._complain(str(error))
            return False
        if written != len(line):
            self._complain("the line was only partly written")
            return False
        return True

    def _complain(self, reason: str) -> None:
        """Print why the refusal could not be delivered."""
        print(
            f"rust-cleanup-lease: cannot report the refusal on descriptor "
            f"{self.descriptor}: {reason}",
            file=sys.stderr,
        )
