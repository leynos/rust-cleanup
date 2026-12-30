"""The launcher's standard streams.

The launcher shares descriptors 0, 1, and 2 with its workload and its caller.
This module keeps them from being taken by a lease lock, and writes to them
without letting a missing or dead stream change what the launcher does.
"""

import contextlib
import os
import sys
import typing as typ

from rust_cleanup.render import shown

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_INHERITED = True


def fill_standard_descriptors() -> None:
    """Give each missing one of descriptors 0, 1, and 2 to the null device.

    The next open takes the lowest free number, so a lease lock could become a
    workload's standard error: its errors would be written into the lock file,
    and closing that stream would release the lease. Call this before anything
    is opened. The descriptors stay open for the workload.

    Examples
    --------
    >>> fill_standard_descriptors()
    """
    for number in range(3):
        try:
            os.fstat(number)
        except OSError:
            # Every lower number is taken by now, so the open returns this one.
            os.set_inheritable(os.open(os.devnull, os.O_RDWR), _INHERITED)


def keep_standard_descriptors_open() -> None:
    """Give the null device to any of 0, 1, and 2 that would close at exec.

    The original startup references distinguish supplied streams from missing
    ones. An import can occupy a missing number with an inheritable file, so
    that file is replaced even though it would survive exec. A supplied stream
    that is not inheritable is also replaced so it survives exec.

    Examples
    --------
    >>> keep_standard_descriptors_open()
    """
    startup_streams = (sys.__stdin__, sys.__stdout__, sys.__stderr__)
    for number, stream in enumerate(startup_streams):
        if stream is None or not os.get_inheritable(number):
            null = os.open(os.devnull, os.O_RDWR)
            if null == number:
                os.set_inheritable(null, _INHERITED)
            else:
                os.dup2(null, number)
                os.close(null)


def write_units(
    units: cabc.Iterable[str | os.PathLike[str]], stream: typ.IO[bytes]
) -> None:
    """Write each unit's own bytes on a line, for a script to read.

    Nothing is escaped, because the reader opens these as paths.

    Parameters
    ----------
    units : collections.abc.Iterable[str | os.PathLike[str]]
        Managed units, in the order to print them.
    stream : typing.IO[bytes]
        Binary stream to write to.

    Examples
    --------
    >>> import io
    >>> stream = io.BytesIO()
    >>> write_units(["/work/target"], stream)
    >>> stream.getvalue().splitlines()
    [b'/work/target']
    """
    for unit in units:
        stream.write(os.fsencode(unit) + b"\n")


def write_diagnostic(line: str, stream: typ.TextIO | None) -> None:
    """Write ``line`` to ``stream``, closing that stream if the write fails.

    The line may name a path, and stays one line. A closed stream raises
    ``ValueError`` and a dead one ``OSError``. After an ``OSError`` the text
    stays buffered, and the flush at exit would turn the exit status into 120,
    so the stream is closed; the descriptor stays open for a workload. A process
    started without descriptor 2 has ``None`` for standard error, and ``print``
    would then write to standard output, which a caller may be parsing, so the
    line is dropped.

    Parameters
    ----------
    line : str
        Whole line to report.
    stream : typing.TextIO | None
        The launcher's standard error, or ``None`` when it has none.

    Examples
    --------
    >>> import io
    >>> stream = io.StringIO()
    >>> write_diagnostic("rust-cleanup-lease: starting", stream)
    >>> stream.getvalue().splitlines()
    ['rust-cleanup-lease: starting']
    """
    if not stream:
        return
    try:
        print(shown(line, stream), file=stream)
    except ValueError:
        return
    except OSError:
        with contextlib.suppress(OSError, ValueError):
            stream.close()
