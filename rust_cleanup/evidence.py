"""Adapter for re-applying discovery's acceptance rule before deletion.

The reclaimer asks its evidence port whether a planned directory is still
build output. Discovery owns that rule; this module adapts it to the port
without making the reclaimer import the discovery walker.
"""

import dataclasses
import typing as typ

from rust_cleanup.discovery import decline_reason

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

# A directory that cannot be read is reported as declined rather than raised:
# the reclaimer protects any non-``None`` token, and an uninspectable directory
# is not evidence that its output is disposable.
UNREADABLE_EVIDENCE = "unreadable-evidence"


@dataclasses.dataclass(frozen=True, slots=True)
class DeclineReasonChecker:
    """Adapter exposing discovery's acceptance rule as the evidence port.

    The port is callable, so the reclaimer invokes it directly, as it does the
    activity port.

    Attributes
    ----------
    classify : collections.abc.Callable[[pathlib.Path], str | None]
        Acceptance rule applied to the candidate; defaults to
        :func:`rust_cleanup.discovery.decline_reason`.
    """

    classify: cabc.Callable[[Path], str | None] = decline_reason

    def __call__(self, path: Path, /) -> str | None:
        """Return why discovery would decline ``path``, or ``None``.

        An unreadable directory is reported as declined, so the caller treats
        it as lost evidence rather than as permission to delete. This port
        never raises ``OSError`` for an uninspectable candidate.

        Parameters
        ----------
        path : pathlib.Path
            Candidate directory about to be deleted.

        Returns
        -------
        str | None
            ``None`` when the directory is still accepted as build output,
            otherwise the fixed omission token that now declines it.
        """
        try:
            return self.classify(path)
        except OSError:
            return UNREADABLE_EVIDENCE
