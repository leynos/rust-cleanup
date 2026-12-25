"""Resolution of the absolute paths that build processes name.

Builds name the same paths over and over, so one pass over the process table
resolves each of them once.
"""

import functools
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
    """Return a resolver that remembers the paths it resolved in full.

    :meth:`pathlib.Path.resolve` passes over a failed lookup or a missing part
    and returns the path as far as it got. That answer is given but not
    remembered: the next process naming the path has it looked up again, when
    the lookup may succeed or the missing part may be there.

    Returns
    -------
    collections.abc.Callable[[str], pathlib.Path]
        A resolver for one pass over the processes, and no longer.
    """

    @functools.cache
    def in_full(argument: str) -> Path | None:
        """Resolve a path whose every part is there.

        Returns
        -------
        pathlib.Path | None
            Its canonical path, or ``None`` for a failure or a missing part.
        """
        try:
            return Path(argument).resolve(strict=True)
        except OSError:
            return None

    def resolve(argument: str) -> Path:
        """Resolve a path, from memory only if every part was there.

        Returns
        -------
        pathlib.Path
            Its canonical path.
        """
        return in_full(argument) or resolve_argument(argument)

    return resolve
