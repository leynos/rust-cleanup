"""What the walk of one root could not inspect, and what had gone.

:mod:`rust_cleanup.scan_errors` decides which of the two each error is; this
module puts the questions about one walk's lost paths through its probes and
keeps the running totals.
"""

import collections
import dataclasses
import typing as typ
from pathlib import Path

from rust_cleanup import scan_errors

if typ.TYPE_CHECKING:
    from rust_cleanup.scan_errors import ListedRoot, Probes


@dataclasses.dataclass(slots=True)
class ScanTally:
    """Gather the totals of one walk, asking ``probes`` about lost paths.

    Build one from :func:`~rust_cleanup.scan_errors.list_root` before the walk
    starts and call :meth:`close` when it ends: losing the root leaves nothing
    below it to report the loss.

    Attributes
    ----------
    listed : ListedRoot
        The root as the walk found it.
    probes : Probes
        The filesystem questions asked about lost paths.
    vanished : int
        Paths below the root that were gone when inspected.
    causes : collections.Counter[str]
        Inspection failures counted by class, without their paths.

    Examples
    --------
    >>> listed = scan_errors.ListedRoot(Path("/srv"), (1, 2))
    >>> tally = ScanTally(listed, scan_errors.REAL_PROBES)
    >>> tally.probe_and_record(PermissionError(13, "denied"))
    >>> dict(tally.causes)
    {'denied': 1}
    """

    listed: ListedRoot
    probes: Probes
    vanished: int = 0
    causes: collections.Counter[str] = dataclasses.field(
        default_factory=collections.Counter
    )
    _root_counted: str | None = dataclasses.field(init=False, default=None)

    def _count(self, cause: str | None) -> None:
        """Count a failure of class ``cause``, or a vanished path for ``None``."""
        if cause is None:
            self.vanished += 1
        else:
            self.causes[cause] += 1

    def probe_and_record(self, error: OSError) -> None:
        """Count one failed inspection as vanished or as a classed failure."""
        cause = scan_errors.failure_of(error, self.listed, self.probes)
        self._count(cause)
        on_root = bool(error.filename) and Path(str(error.filename)) == self.listed.path
        if cause and on_root:
            self._root_counted = cause

    def probe_and_count_if_gone(self, path: Path) -> bool:
        """Count ``path``, just judged, unless a fresh look finds it.

        Parameters
        ----------
        path : pathlib.Path
            Candidate below the root.

        Returns
        -------
        bool
            ``True`` when it was counted, as vanished or as a failure, and so
            must be dropped.
        """
        cause = scan_errors.look_failure(path, self.probes.look)
        if cause is None:
            return False
        if cause == scan_errors.MISSING:
            cause = scan_errors.vanish_failure(path, self.listed, self.probes)
        self._count(cause)
        return True

    def count_missing(self) -> None:
        """Count a failure for something missing that is not a vanished path."""
        self.causes[scan_errors.MISSING] += 1

    def close(self) -> None:
        """Fail the walk unless its root is still the directory listed."""
        lost = scan_errors.root_loss(self.listed, self.probes.identify)
        # The walk may already have counted this very failure on the root.
        if lost is not None and lost != self._root_counted:
            self.causes[lost] += 1
