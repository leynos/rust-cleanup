"""Advisory locking that serializes overlapping rust-cleanup invocations.

:func:`advisory_lock` holds a non-blocking per-user lock for the duration of a
sweep, so two invocations cannot plan deletions from the same state. The lock
file lives in ``XDG_RUNTIME_DIR`` when it is set, and otherwise falls back to
the private per-user state directory. The CLI and every sweep acquire it
through the same entry point.
"""

import contextlib
import fcntl
import os
import typing as typ
from pathlib import Path

from rust_cleanup.errors import CleanupError
from rust_cleanup.state import default_state_path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LOCK_NAME = "rust-cleanup.lock"


def lock_path(environment: cabc.Mapping[str, str] | None = None) -> Path:
    """Return the private lock path, preferring the XDG runtime directory.

    ``XDG_RUNTIME_DIR`` provides a per-user, session-scoped location. When it is
    absent, as in cron, CI, or a minimal service manager, the lock falls back to
    the private per-user state directory so overlapping runs still serialize.

    Parameters
    ----------
    environment : collections.abc.Mapping[str, str] | None, default=None
        Environment to read. ``None`` reads the process environment; tests and
        callers with a managed environment can supply their own mapping.

    Returns
    -------
    pathlib.Path
        The per-user advisory lock file path.
    """
    values = os.environ if environment is None else environment
    runtime_directory = values.get("XDG_RUNTIME_DIR")
    if runtime_directory:
        return Path(runtime_directory) / LOCK_NAME
    return default_state_path().parent / LOCK_NAME


def _open_lock(path: Path) -> int:
    """Open a private lock descriptor, refusing to follow symbolic links.

    Returns
    -------
    int
        A descriptor for the private lock file.

    Raises
    ------
    OSError
        If the lock file cannot be created, opened, or secured.
    """
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
    except OSError:
        os.close(descriptor)
        raise
    return descriptor


@contextlib.contextmanager
def advisory_lock(path: Path) -> cabc.Generator[bool]:
    """Acquire a non-blocking private advisory lock, yielding false if busy.

    The caller supplies the lock path, so environment lookup and path selection
    happen at the composition root rather than inside the lock primitive.

    Parameters
    ----------
    path : pathlib.Path
        Private lock file to create or open.

    Yields
    ------
    bool
        Whether this invocation acquired the lock.

    Raises
    ------
    CleanupError
        If the lock file cannot be created or opened safely.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor = _open_lock(path)
    except OSError as error:
        msg = f"failed to open cleanup lock {path}: {error}"
        raise CleanupError(msg) from error
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)
