"""Tell a directory that has gone from one that could not be inspected.

A walk over a busy tree lists directories that are removed before it reaches
them. A directory that no longer exists holds nothing to delete or to protect,
so it must not make the scan incomplete. Everything else must, because it may
hide output that the sweep would have to judge.

This module classifies and decides; it counts nothing. The two questions it
has to ask of the filesystem come in as :class:`Probes`.
"""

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
MISSING = _CAUSES[errno.ENOENT]
OTHER_CAUSE = "other"
# Every class a failed inspection can have.
CAUSES = (*dict.fromkeys(_CAUSES.values()), OTHER_CAUSE)


def _stat_identity(root: Path) -> tuple[int, int]:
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


@dataclasses.dataclass(frozen=True, slots=True)
class Probes:
    """The questions a walk asks about a path it was told has gone.

    Attributes
    ----------
    identify : collections.abc.Callable[[pathlib.Path], tuple[int, int]]
        Names which directory a root is, raising ``OSError`` if it cannot.
    look : collections.abc.Callable[[pathlib.Path], object]
        Raises ``OSError`` unless the path itself is there now.
    """

    identify: cabc.Callable[[Path], tuple[int, int]] = _stat_identity
    look: cabc.Callable[[Path], object] = Path.lstat


REAL_PROBES = Probes()


@dataclasses.dataclass(frozen=True, slots=True)
class ListedRoot:
    """A scan root as it was when the walk began.

    Attributes
    ----------
    path : pathlib.Path
        Root being walked. It is never counted as vanished.
    identity : tuple[int, int] | None
        Which directory it was, or ``None`` if it could not be asked.
    unlisted : str | None
        The class of that failure.
    """

    path: Path
    identity: tuple[int, int] | None
    unlisted: str | None = None


def cause_of(error: OSError) -> str:
    """Return the class of a failed inspection.

    Returns
    -------
    str
        One of ``CAUSES``.

    Examples
    --------
    >>> cause_of(PermissionError(13, "denied"))
    'denied'
    """
    return _CAUSES.get(error.errno or 0, OTHER_CAUSE)


def list_root(
    path: Path, identify: cabc.Callable[[Path], tuple[int, int]]
) -> ListedRoot:
    """Remember which directory a root is, before it is listed.

    Parameters
    ----------
    path : pathlib.Path
        The root.
    identify : collections.abc.Callable[[pathlib.Path], tuple[int, int]]
        As :attr:`Probes.identify`.

    Returns
    -------
    ListedRoot
        The root with its identity, or with why it has none.

    Examples
    --------
    >>> list_root(Path("/srv"), lambda _: (1, 2)).identity
    (1, 2)
    """
    try:
        return ListedRoot(path, identify(path))
    except OSError as error:
        return ListedRoot(path, None, cause_of(error))


def root_loss(
    listed: ListedRoot, identify: cabc.Callable[[Path], tuple[int, int]]
) -> str | None:
    """Return why a root is no longer the directory that was listed.

    Parameters
    ----------
    listed : ListedRoot
        The root as the walk found it.
    identify : collections.abc.Callable[[pathlib.Path], tuple[int, int]]
        As :attr:`Probes.identify`.

    Returns
    -------
    str | None
        ``None`` while it is. A removed or replaced root is ``"missing"``; one
        that cannot be asked, now or at the start, has the class of that error.

    Examples
    --------
    >>> listed = ListedRoot(Path("/srv"), (1, 2))
    >>> root_loss(listed, lambda _: (1, 3))
    'missing'
    """
    if listed.unlisted is not None:
        return listed.unlisted
    try:
        current = identify(listed.path)
    except NotADirectoryError:
        return MISSING
    except OSError as error:
        return cause_of(error)
    return None if current == listed.identity else MISSING


def look_failure(path: Path, look: cabc.Callable[[Path], object]) -> str | None:
    """Look at ``path`` now.

    Parameters
    ----------
    path : pathlib.Path
        Path to look at.
    look : collections.abc.Callable[[pathlib.Path], object]
        As :attr:`Probes.look`.

    Returns
    -------
    str | None
        ``None`` when it is there, otherwise the class of the failure, which is
        ``"missing"`` when it does not exist.

    Examples
    --------
    >>> look_failure(Path("/srv"), lambda _: None) is None
    True
    """
    try:
        look(path)
    except OSError as error:
        return cause_of(error)
    return None


def vanish_failure(path: Path, listed: ListedRoot, probes: Probes) -> str | None:
    """Return why ``path``, reported as not existing, is not taken as vanished.

    It must lie below the root, a fresh look must agree, and the root must
    still be the directory that was listed.

    A root renamed away and put back is caught unless it is away for this look
    at the path and back for the look at the root that follows it. A
    replacement root given the old inode number is not caught, and nor is a
    loss of the root during which the walk raised no error at all.

    Parameters
    ----------
    path : pathlib.Path
        The path reported.
    listed : ListedRoot
        The root as the walk found it.
    probes : Probes
        The filesystem questions.

    Returns
    -------
    str | None
        ``None`` when it has vanished, otherwise the class of the failure.

    Examples
    --------
    >>> listed = ListedRoot(Path("/srv"), (1, 2))
    >>> vanish_failure(Path("/srv"), listed, REAL_PROBES)
    'missing'
    """
    if listed.path not in path.parents:
        return MISSING
    looked = look_failure(path, probes.look)
    if looked != MISSING:
        return looked or MISSING
    return root_loss(listed, probes.identify)


def failure_of(error: OSError, listed: ListedRoot, probes: Probes) -> str | None:
    """Return the class of one error the walk met, if it is a failure.

    Only a ``FileNotFoundError`` naming a path that is confirmed gone is not
    one, as :func:`vanish_failure` describes. Permission, input or output and
    stale handle errors, and any error on the root itself, are failures.

    Parameters
    ----------
    error : OSError
        What the inspection raised.
    listed : ListedRoot
        The root as the walk found it.
    probes : Probes
        The filesystem questions.

    Returns
    -------
    str | None
        ``None`` for a path that has vanished.

    Examples
    --------
    >>> listed = ListedRoot(Path("/srv"), (1, 2))
    >>> failure_of(PermissionError(13, "denied"), listed, REAL_PROBES)
    'denied'
    """
    if isinstance(error, FileNotFoundError) and error.filename:
        return vanish_failure(Path(str(error.filename)), listed, probes)
    return cause_of(error)
