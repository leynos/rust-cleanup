"""Shared exception handling for :mod:`rust_cleanup`.

Keeping the cleanup error in its own module lets the discovery, reclamation,
locking, sweep, and command-line modules raise and catch one type without
importing each other.
"""

import contextlib
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc


class CleanupError(Exception):
    """Raised when a cleanup operation cannot proceed safely."""


@contextlib.contextmanager
def preserve_primary(
    primary: BaseException | None, operation: str
) -> cabc.Generator[None]:
    """Keep the initiating exception visible across secondary cleanup.

    For example, a release failure alone propagates. During cancellation
    only its type and operation are added to the original exception.

    Yields
    ------
    None
        One cleanup or reporting action.
    """
    try:
        yield
    except BaseException as secondary:
        if primary is None:
            raise
        primary.add_note(f"{operation} also failed ({type(secondary).__name__})")
