"""Resolution of the absolute paths that build processes name.

Builds name the same paths over and over, so one snapshot of the process table
resolves each of them once.
"""

import functools
import os
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def resolve_argument(argument: str) -> Path:
    """Resolve one absolute command-line argument.

    Returns
    -------
    pathlib.Path
        Its canonical path.
    """
    return Path(argument).resolve()


def shared_resolver() -> cabc.Callable[[str], Path]:
    """Return a resolver that remembers what it resolved without a failure.

    :meth:`pathlib.Path.resolve` passes over a failed lookup and returns the
    path as far as it got. That answer is given but not remembered, so the next
    process naming the path has it looked up again.

    Returns
    -------
    collections.abc.Callable[[str], pathlib.Path]
        A resolver for one snapshot, and no longer.
    """

    @functools.cache
    def resolve_fully(argument: str) -> Path:
        """Resolve a path, raising for any failure but a missing part.

        Returns
        -------
        pathlib.Path
            Its canonical path.
        """
        return Path(os.path.realpath(argument, strict=os.path.ALLOW_MISSING))

    def resolve(argument: str) -> Path:
        """Resolve a path, remembering it unless a lookup failed.

        Returns
        -------
        pathlib.Path
            Its canonical path.
        """
        try:
            return resolve_fully(argument)
        except OSError:
            return resolve_argument(argument)

    return resolve
