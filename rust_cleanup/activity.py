"""Newest-artefact activity inspection for one target directory.

Activity is the newest modification time anywhere in a target's tree, excluding
the cache marker Cargo writes when it creates the directory. It is an
observation, not a build-completion protocol, so anything that cannot be
established safely is reported as uncertain: a caller preserves such a
candidate rather than guessing that it is stale.

One walk serves planning, which takes an inventory of a target and may hand
each entry to a collector, and the deletion pass, which reads activity again.
They cannot drift apart. No path of the build output is opened. Only a holding
directory's marker is read, to recognize it. That may set the access time of an
output hard-linked to the marker to the moment of the read, never to an earlier
one.

Keeping this walk apart from :mod:`rust_cleanup.discovery` leaves discovery
responsible for deciding *what* is a candidate, and this module for measuring
*when* a candidate was last touched.
"""

import dataclasses
import os
import typing as typ
from pathlib import Path

from rust_cleanup.artefact_contracts import TargetInventory
from rust_cleanup.artefact_vocabulary import PreservationReason
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.holding import entered_directories

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.reclaim import ActivityGetter

type Collector = cabc.Callable[[Path, os.stat_result | None], None]
type InventoryGetter = cabc.Callable[[Path], TargetInventory]
# A path, its own status if that was read, and the time it gives activity:
# negative infinity for none, ``None`` when it leaves activity unknown.
type _Read = tuple[Path, os.stat_result | None, float | None]


@dataclasses.dataclass(frozen=True, slots=True)
class ActivityInspection:
    """Newest artefact mtime of a target, or why that value is unknown.

    Attributes
    ----------
    newest_mtime : float | None
        Newest non-marker mtime, negative infinity for an empty target, or
        ``None`` when inspection could not establish it.
    uncertain : bool
        Whether the mtime is unknown. Kept separate from the value so callers
        can distinguish "established as empty" from "not established".
    """

    newest_mtime: float | None
    uncertain: bool


def _status(path: Path) -> os.stat_result | None:
    """Read an entry's own status, not that of what it links to.

    Returns
    -------
    os.stat_result | None
        The status, or ``None`` when it cannot be read.
    """
    try:
        return path.lstat()
    except OSError:
        return None


def _read_file(path: Path, *, with_status: bool) -> _Read:
    """Read the time a file gives activity, and its own status if asked.

    Returns
    -------
    _Read
        A link counts with the time of the file it leads to.
    """
    status = _status(path) if with_status else None
    try:
        return path, status, path.stat().st_mtime
    except OSError:
        return path, status, None


def _read_level(
    here: Path, dirs: list[str], files: list[str], *, at_target: bool | None
) -> cabc.Iterator[_Read]:
    """Read one listed directory: its subdirectories, then its files.

    ``at_target`` is ``None`` without a collector, which reads no directory and
    no status. A cache marker gives no activity: the target's own is skipped,
    and one below it is only offered to a collector.

    Yields
    ------
    _Read
        Each file, after each subdirectory when collecting.
    """
    collecting = at_target is not None
    for name in dirs if collecting else ():
        yield here / name, _status(here / name), float("-inf")
    for name in files:
        if name != CACHEDIR_TAG:
            yield _read_file(here / name, with_status=collecting)
        elif at_target is False:
            yield here / name, _status(here / name), float("-inf")


def _walk(directory: Path, *, collecting: bool) -> cabc.Iterator[_Read]:
    """Read a target's entries, stopping at the first unreadable file.

    Entries' own statuses, and directories at all, are read only for a
    collector. A consumer's errors never reach the handlers here.

    Yields
    ------
    _Read
        Each file outside holding directories except cache markers, with a
        collector every other entry there too, and each failure.
    """
    errors: list[OSError] = []

    def failures() -> cabc.Iterator[_Read]:
        """Give up the listing failures noted so far.

        Yields
        ------
        _Read
            One for each.
        """
        while errors:
            yield Path(errors.pop().filename or directory), None, None

    try:
        if collecting:
            yield directory, _status(directory), float("-inf")
        for root, dirs, files in os.walk(directory, onerror=errors.append):
            here = Path(root)
            listed = list(dirs)
            # Held content is no longer in use, however new its marker is.
            dirs[:] = entered_directories(here, dirs, errors.append, lambda _: None)
            at_target = here == directory if collecting else None
            for read in _read_level(here, listed, files, at_target=at_target):
                yield read
                if read[2] is None:
                    return
        yield from failures()
    except OSError:
        yield directory, None, None


def _hand_over(collect: Collector, read: _Read) -> None:
    """Give a collector an entry, and say when something could not be read."""
    path, status, time = read
    if status is not None:
        collect(path, status)
    if status is None or time is None:
        collect(path, None)


def inventory_target(
    directory: Path, collect: Collector | None = None
) -> TargetInventory:
    """Walk a target once, giving its activity and each entry to ``collect``.

    Parameters
    ----------
    directory : Path
        Target directory to walk.
    collect : Collector | None, default=None
        Called with the path and ``lstat`` result of the target and of every
        entry in it, except the target's own cache marker and what is inside a
        holding directory, offering each status once. A call with ``None`` for the
        status reports that something at that path could not be read, and may
        be a second call for a path already offered, as for a dangling link.
        After any such call the entries are not the complete set; they are
        complete only if none is made. The walk may stop early. Its errors
        propagate.

    Returns
    -------
    TargetInventory
        The newest non-marker mtime (negative infinity for an empty target,
        ``None`` when unknown), with no groups.

    Examples
    --------
    >>> inventory_target(Path("no-such-directory")).newest_mtime is None
    True
    """
    newest, known = float("-inf"), True
    for read in _walk(directory, collecting=collect is not None):
        time = read[2]
        if time is None:
            known = False
        else:
            newest = max(newest, time)
        if collect is not None:
            _hand_over(collect, read)
    inspection = ActivityInspection(newest if known else None, uncertain=not known)
    return partial_inventory(directory, inspection)


def inventory_getter(activity_getter: ActivityGetter) -> InventoryGetter:
    """Choose how planning takes a target's inventory.

    Parameters
    ----------
    activity_getter : ActivityGetter
        The source of activity the sweep chose, for both its passes. Given
        :func:`newest_mtime` this is the walk itself; anything else is a
        caller's own, and nothing is walked behind it.

    Returns
    -------
    InventoryGetter
        The walk, or the caller's answers as inventories.

    Examples
    --------
    >>> inventory_getter(lambda _path: 1.0)(Path("target")).newest_mtime
    1.0
    """
    if activity_getter is newest_mtime:
        return inventory_target

    def answered(target: Path) -> TargetInventory:
        """Ask the adapter once.

        Returns
        -------
        TargetInventory
            Its answer, without groups.
        """
        newest = activity_getter(target)
        inspection = ActivityInspection(newest, uncertain=newest is None)
        return partial_inventory(target, inspection)

    return answered


def inspect_activity(directory: Path) -> ActivityInspection:
    """Inspect the newest non-marker mtime of a target directory.

    Empty targets use negative infinity, making them safely eligible for every
    positive cutoff. Any unreadable or disappearing path is reported as
    uncertain, so callers preserve it rather than guessing that it is stale.

    Parameters
    ----------
    directory : Path
        Target directory whose newest artefact mtime is measured.

    Returns
    -------
    ActivityInspection
        The newest artefact mtime, or an explicitly uncertain result.
    """
    newest = inventory_target(directory).newest_mtime
    return ActivityInspection(newest, uncertain=newest is None)


def partial_inventory(target: Path, inspection: ActivityInspection) -> TargetInventory:
    """Translate a whole-target inspection into an inventory without groups.

    An activity adapter walks no groups, so the inventory lists none, names no
    preserved entry, and reports its partial evidence as unavailable.

    Parameters
    ----------
    target : Path
        Target directory the inspection describes.
    inspection : ActivityInspection
        What the adapter reported. An uncertain mtime is not carried over.

    Returns
    -------
    TargetInventory
        An inventory with no groups and unavailable partial evidence.
    """
    return TargetInventory(
        target,
        None if inspection.uncertain else inspection.newest_mtime,
        unavailable=PreservationReason.INVENTORY_UNAVAILABLE,
    )


def newest_mtime(target_path: Path) -> float | None:
    """Return newest file mtime, or ``None`` when inspection is unsafe.

    Parameters
    ----------
    target_path : Path
        Target directory whose newest artefact mtime is returned.

    Returns
    -------
    float | None
        Newest file mtime, negative infinity for an empty target, or ``None``
        when inspection cannot safely establish activity.
    """
    return inspect_activity(target_path).newest_mtime
