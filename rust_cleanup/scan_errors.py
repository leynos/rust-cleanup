"""Tell a directory that has gone from one that could not be inspected.

A walk over a busy tree lists directories that are removed before it reaches
them. A directory that no longer exists holds nothing to delete or to protect,
so it must not make the scan incomplete. Everything else must, because it may
hide output that the sweep would have to judge.
"""

import collections
import dataclasses
import errno
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_CAUSES = {
    errno.EACCES: "denied",
    errno.EPERM: "denied",
    errno.ENOENT: "missing",
    errno.ESTALE: "stale",
    errno.EIO: "io",
}
OTHER_CAUSE = "other"
CAUSE_COUNTERS = {
    cause: f"failed_{cause}" for cause in (*_CAUSES.values(), OTHER_CAUSE)
}
SCAN_COUNTERS = frozenset({"vanished", *CAUSE_COUNTERS.values()})


def cause_counts(causes: cabc.Mapping[str, int]) -> dict[str, int]:
    """Return the telemetry counters for the classes of a scan's failures.

    Parameters
    ----------
    causes : collections.abc.Mapping[str, int]
        Failures counted by class.

    Returns
    -------
    dict[str, int]
        The same counts under each counter's name.

    Examples
    --------
    >>> cause_counts({"denied": 2})
    {'failed_denied': 2}
    """
    return {CAUSE_COUNTERS[cause]: count for cause, count in causes.items()}


def _is_absent(path: Path) -> bool:
    """Return whether a fresh ``lstat`` reports that ``path`` does not exist.

    Returns
    -------
    bool
        ``False`` for anything that exists and when that cannot be asked.
    """
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def _identity(root: Path) -> tuple[int, int] | None:
    """Return the device and inode of ``root``, or ``None`` if it has none.

    Returns
    -------
    tuple[int, int] | None
        The pair that a removed or replaced root no longer answers with.
    """
    try:
        status = root.stat()
    except OSError:
        return None
    return status.st_dev, status.st_ino


@dataclasses.dataclass(slots=True)
class ScanErrors:
    """What the walk of one root could not inspect, and what had gone.

    Build one before the walk starts and call :meth:`close` when it ends: the
    root is remembered as it was, because losing it leaves nothing below it to
    report the loss.

    Attributes
    ----------
    root : pathlib.Path
        Root being walked. It is never counted as vanished.
    vanished : int
        Paths below the root that were gone when inspected.
    causes : collections.Counter[str]
        Inspection failures counted by class, without their paths.

    Examples
    --------
    >>> errors = ScanErrors(Path("/nonexistent"))
    >>> errors.record(PermissionError(13, "denied"))
    >>> dict(errors.causes)
    {'denied': 1}
    """

    root: Path
    vanished: int = 0
    causes: collections.Counter[str] = dataclasses.field(
        default_factory=collections.Counter
    )
    _listed: tuple[int, int] | None = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Remember which directory the root is before it is listed."""
        self._listed = _identity(self.root)

    def gone(self, path: Path) -> bool:
        """Count ``path`` as vanished if it lies below the root and is absent.

        Parameters
        ----------
        path : pathlib.Path
            Path just inspected.

        Returns
        -------
        bool
            Whether it was counted, so the caller must drop it.
        """
        if self.root not in path.parents or not _is_absent(path):
            return False
        self.vanished += 1
        return True

    def record(self, error: OSError) -> None:
        """Count one failed inspection as vanished or as a classed failure.

        Only a ``FileNotFoundError`` naming a path that is still absent is
        vanished. Permission, input or output and stale handle errors, and any
        error on the root itself, are failures.

        Parameters
        ----------
        error : OSError
            What the inspection raised.
        """
        missing = isinstance(error, FileNotFoundError) and error.filename
        if missing and self.gone(Path(str(missing))):
            return
        self.causes[_CAUSES.get(error.errno or 0, OTHER_CAUSE)] += 1

    def unclassed(self, count: int) -> None:
        """Count failures whose error was not kept."""
        if count:
            self.causes[OTHER_CAUSE] += count

    def close(self) -> None:
        """Fail the walk if its root was removed or replaced meanwhile."""
        lost = self._listed is not None and _identity(self.root) != self._listed
        if lost and not self.causes:
            self.causes[_CAUSES[errno.ENOENT]] += 1
