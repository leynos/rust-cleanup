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


def _cause(error: OSError) -> str:
    """Return the class of a failed inspection.

    Returns
    -------
    str
        One of the keys of ``CAUSE_COUNTERS``.
    """
    return _CAUSES.get(error.errno or 0, OTHER_CAUSE)


def _look(path: Path) -> str | None:
    """Ask for a fresh ``lstat`` of ``path``.

    Returns
    -------
    str | None
        ``None`` when it exists, otherwise the class of the failure, which is
        ``"missing"`` when it does not exist.
    """
    try:
        path.lstat()
    except OSError as error:
        return _cause(error)
    return None


def _identity(root: Path) -> tuple[int, int]:
    """Return the device and inode of ``root``.

    Returns
    -------
    tuple[int, int]
        The pair that a removed or replaced root no longer answers with.

    Raises
    ------
    OSError
        If the root cannot be asked.
    """  # ruff: ignore[extraneous-docstring-exception] - stat raises it.
    status = root.stat()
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
    _listed: tuple[int, int] | None = dataclasses.field(init=False, default=None)
    _unlisted: str | None = dataclasses.field(init=False, default=None)
    _root_counted: str | None = dataclasses.field(init=False, default=None)

    def __post_init__(self) -> None:
        """Remember which directory the root is before it is listed."""
        try:
            self._listed = _identity(self.root)
        except OSError as error:
            self._unlisted = _cause(error)

    def _root_loss(self) -> str | None:
        """Return why the root is no longer the directory that was listed.

        Returns
        -------
        str | None
            ``None`` while it is. A removed or replaced root is ``"missing"``;
            one that cannot be asked, now or at the start, has the class of
            that error.
        """
        if self._unlisted is not None:
            return self._unlisted
        try:
            current = _identity(self.root)
        except NotADirectoryError:
            return _CAUSES[errno.ENOENT]
        except OSError as error:
            return _cause(error)
        return None if current == self._listed else _CAUSES[errno.ENOENT]

    def _vanish(self, path: Path) -> str | None:
        """Count ``path`` as vanished, if that can be confirmed.

        Called once ``path`` has been reported as not existing. It must lie
        below the root, a fresh ``lstat`` must agree, and the root must still
        be the directory that was listed.

        A root renamed away and put back is caught unless it is away for this
        look at the path and back for the look at the root that follows it.
        A replacement root given the old inode number is not caught, and nor is
        a loss of the root during which the walk raised no error at all.

        Returns
        -------
        str | None
            ``None`` when it was counted, otherwise the class of the failure
            that the caller must record.
        """
        missing = _CAUSES[errno.ENOENT]
        if self.root not in path.parents:
            return missing
        looked = _look(path)
        if looked != missing:
            return looked or missing
        lost = self._root_loss()
        if lost is None:
            self.vanished += 1
        return lost

    def confirm_present(self, path: Path) -> bool:
        """Return whether ``path``, just judged, may still be offered.

        Parameters
        ----------
        path : pathlib.Path
            Candidate below the root.

        Returns
        -------
        bool
            ``True`` only when a fresh ``lstat`` finds it. Otherwise it has
            been counted, as vanished or as a failure, and must be dropped.
        """
        cause = _look(path)
        if cause is None:
            return True
        if cause == _CAUSES[errno.ENOENT]:
            cause = self._vanish(path)
        if cause is not None:
            self.causes[cause] += 1
        return False

    def judge_again(self, error: OSError, here: Path, *, last: bool) -> bool:
        """Record an error from judging ``here``, and say whether to retry.

        A path lost inside a candidate says nothing about the candidate. While
        the candidate is still there it is judged once more; if that loses a
        path too, it is a failure, since what the candidate holds is unknown.

        Parameters
        ----------
        error : OSError
            What the judgement raised.
        here : pathlib.Path
            Candidate being judged.
        last : bool
            Whether this was the second judgement.

        Returns
        -------
        bool
            Whether the caller should judge the candidate again.
        """
        lost_inside = (
            isinstance(error, FileNotFoundError)
            and bool(error.filename)
            and here in Path(str(error.filename)).parents
        )
        if not lost_inside:
            self.record(error)
        elif self.confirm_present(here):
            if not last:
                self.record(error)
                return True
            self.causes[_CAUSES[errno.ENOENT]] += 1
        return False

    def record(self, error: OSError) -> None:
        """Count one failed inspection as vanished or as a classed failure.

        Only a ``FileNotFoundError`` naming a path that is confirmed gone is
        vanished, as :meth:`_vanish` describes. Permission, input or output and
        stale handle errors, and any error on the root itself, are failures.

        Parameters
        ----------
        error : OSError
            What the inspection raised.
        """
        if isinstance(error, FileNotFoundError) and error.filename:
            cause = self._vanish(Path(str(error.filename)))
        else:
            cause = _cause(error)
        if cause is not None:
            self.causes[cause] += 1
            if error.filename and Path(str(error.filename)) == self.root:
                self._root_counted = cause

    def close(self) -> None:
        """Fail the walk unless its root is still the directory listed."""
        lost = self._root_loss()
        # The walk may already have counted this very failure on the root.
        if lost is not None and lost != self._root_counted:
            self.causes[lost] += 1
