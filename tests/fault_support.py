"""Shared fault-injection callables for operating-system boundary tests.

Several suites replace one system call with a callable that raises a fixed
``OSError``. Keeping that factory here avoids repeating the same closure while
leaving each suite to name the call and error it needs.
"""

import errno
import os
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def missing_account(uid: int) -> typ.NoReturn:
    """Stand in for a uid the user database does not describe.

    Raises
    ------
    KeyError
        Whenever the account lookup is attempted.
    """
    raise KeyError(uid)


def refuse_set_inheritable(*_arguments: object, **_keywords: object) -> None:
    """Fail the way a closed descriptor hand-off does.

    Raises
    ------
    OSError
        Always.
    """
    raise OSError(errno.EBADF, "not inheritable")


def fail_with_os_error(
    message: str, error_number: int = errno.EIO
) -> cabc.Callable[..., typ.NoReturn]:
    """Return a callable that raises ``OSError`` with a fixed message.

    Parameters
    ----------
    message : str
        Error text the injected failure carries.
    error_number : int, default=errno.EIO
        Errno the injected failure reports.

    Returns
    -------
    collections.abc.Callable[..., typing.NoReturn]
        A replacement for one operating-system call.
    """

    def fail(*_arguments: object, **_keywords: object) -> typ.NoReturn:
        """Raise the configured error.

        Raises
        ------
        OSError
            With the configured errno and message.
        """
        raise OSError(error_number, message)

    return fail


def open_descriptors() -> set[str]:
    """Return the names of this process's open descriptors.

    Returns
    -------
    set[str]
        One name per descriptor.
    """
    return {entry.name for entry in Path("/proc/self/fd").iterdir()}


# The plain I/O failure the fail-closed suites inject.
fail_io = fail_with_os_error("input/output error")


def replace_owned_marker(marker: Path, kind: str, elsewhere: Path) -> None:
    """Replace only a marker created by the caller's owned fault fixture.

    For example, kind="fifo" replaces that marker with a writer-free FIFO;
    kind="gone" leaves it absent. This is never a product cleanup helper.
    """
    marker.unlink()
    match kind:
        case "link":
            marker.symlink_to(elsewhere)
        case "fifo":
            os.mkfifo(marker)  # No writer: a plain open of it would wait.
        case "directory":
            marker.mkdir()
        case "another-file":
            marker.write_bytes(b"not the marker")
