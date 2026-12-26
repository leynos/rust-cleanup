"""Keep, from a planning walk, the entries that grouping can use.

The walk of :func:`rust_cleanup.activity.inventory_target` hands every entry to
a collector. Most of a target cannot belong to a group, and ``incremental``,
``examples``, and ``doc`` trees are large, so they are dropped as they arrive.
Positions are judged by name alone, keeping more than
:mod:`rust_cleanup.artefact_layout` will group.
"""

import re
import stat
import typing as typ

from rust_cleanup.artefact_contracts import Member
from rust_cleanup.artefact_vocabulary import FileType

if typ.TYPE_CHECKING:
    import os
    from pathlib import Path

# The containers of either layout inside a profile.
CONTAINERS = frozenset({".fingerprint", "build", "deps", "native"})
# Cargo's and rustdoc's trees that no group reaches into.
_SKIPPED = frozenset({"incremental", "examples", "doc"})
# The final dash-separated component before a name's first dot (design §11.2).
HASHED = re.compile(r"[^.]*-([0-9a-fA-F]{16})(\..*)?")
# A profile is the first or second part of a path below the target.
_PROFILE_DEPTHS = (1, 2)


def _is_relevant(parts: list[str]) -> bool:
    """Say whether an entry could matter to grouping, by its position.

    Returns
    -------
    bool
        ``True`` for the entries of the target and of every profile position,
        and for what lies in a container or under a hashed name of a profile.
    """
    for part in parts[: max(_PROFILE_DEPTHS) + 1]:
        if part in CONTAINERS or HASHED.fullmatch(part):
            break
        if part in _SKIPPED:
            return False
    if len(parts) <= max(_PROFILE_DEPTHS) + 1:
        return True
    return any(
        parts[depth] in CONTAINERS or HASHED.fullmatch(parts[depth])
        for depth in _PROFILE_DEPTHS
    )


def _file_type(mode: int) -> FileType:
    """Name what an ``lstat`` mode says an entry is.

    Returns
    -------
    FileType
        Its type; a link is a link, whatever it leads to.
    """
    if stat.S_ISREG(mode):
        return FileType.FILE
    if stat.S_ISDIR(mode):
        return FileType.DIRECTORY
    return FileType.LINK if stat.S_ISLNK(mode) else FileType.OTHER


class ArtefactCollector:
    """Collect one target's entries for grouping.

    Give an instance to ``inventory_target`` as its collector.

    Attributes
    ----------
    device : int | None
        The target's device, or ``None`` until the walk reaches it.
    members : list[Member]
        The relevant entries, relative to the target.
    partial : bool
        Whether anything could not be read, so that the entries are not the
        complete set and supply no group.
    renewed : bool
        Set by a caller that had to read a fingerprint record normally, which
        moved an access time, so that the times are no evidence.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.activity import inventory_target
    >>> collector = ArtefactCollector(Path("no-such-directory"))
    >>> inventory_target(Path("no-such-directory"), collector).newest_mtime is None
    True
    >>> collector.partial
    True
    """

    def __init__(self, target: Path) -> None:
        """Expect the entries of ``target``."""
        self.target = target
        self.device: int | None = None
        self.members: list[Member] = []
        self.partial = False
        self.renewed = False

    def __call__(self, path: Path, status: os.stat_result | None) -> None:
        """Take one entry of the walk, or note that one could not be read."""
        if status is None:
            self.partial = True
        elif path == self.target:
            self.device = status.st_dev
        else:
            relative = path.relative_to(self.target).as_posix()
            if _is_relevant(relative.split("/")):
                self.members.append(
                    Member(
                        relative,
                        _file_type(status.st_mode),
                        status.st_dev,
                        status.st_ino,
                        status.st_size,
                        status.st_mtime_ns,
                        status.st_ctime_ns,
                        status.st_atime_ns,
                        status.st_nlink,
                    )
                )
