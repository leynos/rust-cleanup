"""Read the entries of one surveyed directory for their structural vetoes.

The walk in :mod:`rust_cleanup.fallback_survey` asks here which children of a
directory it may visit next. A symbolic link, an entry on another device, or
one that cannot be inspected ends the walk, and is recorded on the survey.
"""

import os
import typing as typ

from rust_cleanup.holding import is_holding

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.bounded_reads import Entry


class _Vetoes(typ.Protocol):
    """The facts of a survey that reading entries can set."""

    has_symlink: bool
    has_cross_device: bool
    unreadable: bool


def _entry_device(child: Path, device: int, survey: _Vetoes) -> bool:
    """Compare one entry's device with the candidate's, recording a failure.

    A bind mount can make even a regular file live on another device, so every
    entry is checked rather than only directories. An entry that cannot be
    inspected is an unreadable tree, not evidence of a foreign device.

    Returns
    -------
    bool
        Whether the entry is on a device different from ``device``.
    """
    try:
        return os.lstat(child).st_dev != device
    except OSError:
        survey.unreadable = True
        return False


def child_directories(
    directory: Path, entries: tuple[Entry, ...], device: int, survey: _Vetoes
) -> list[Path] | None:
    """Return the plain child directories to survey next.

    A symbolic link or a cross-device directory sets the matching veto and
    stops the walk, because the candidate is already declined.

    Returns
    -------
    list[pathlib.Path] | None
        The child directories to visit, or ``None`` when a veto ended the walk.
    """
    below: list[Path] = []
    for entry in entries:
        if entry.is_symlink:
            survey.has_symlink = True
            return None
        child = directory / entry.name
        if _entry_device(child, device, survey):
            survey.has_cross_device = True
            return None
        if survey.unreadable:
            return None
        try:
            if entry.is_dir and not is_holding(child):
                below.append(child)
        except OSError:
            survey.unreadable = True
            return None
    return below
