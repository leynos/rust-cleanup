"""Read what the kernel says of the mount that holds a directory (design §11.7).

The age of a group comes partly from access times, which a ``noatime`` or a
read-only mount does not record. The mount's ``mountinfo`` entry and
``statvfs`` flags must agree before those times are believed. This module reads
both and translates them; :mod:`rust_cleanup.atime_policy` decides. Overlay is
not classed: a read renews no time of a file held only in a lower layer. No
file is opened in the directory, so classing a mount renews no access time.
"""

import dataclasses
import os
import re
import typing as typ
from pathlib import Path

from rust_cleanup.artefact_vocabulary import PreservationReason
from rust_cleanup.atime_policy import (
    AtimeOptions,
    ListedMount,
    MountClass,
    classify_mount,
    preserves,
    unavailable,
)
from rust_cleanup.mount_table import MountEntry, parse_mount_entries

if typ.TYPE_CHECKING:
    import collections.abc as cabc

__all__ = [
    "MountClass",
    "MountClassifier",
    "MountSources",
    "classify_sources",
    "mount_id",
    "preserves",
]

MOUNTINFO = Path("/proc/self/mountinfo")
FDINFO = Path("/proc/self/fdinfo")
_MOUNT_ID = re.compile(r"mnt_id:[ \t]+([0-9]{1,20})")
_UNREADABLE = unavailable(PreservationReason.ATIME_UNREADABLE)


def mount_id(descriptor: int, fdinfo: Path = FDINFO) -> int:
    """Read the ID of the mount an open descriptor is on.

    A device number does not identify the mount: a btrfs subvolume reports one
    of its own, which no ``mountinfo`` entry lists. An unreadable ``fdinfo``
    gives ``OSError``; one without exactly one well-formed ``mnt_id:`` line,
    ``ValueError``.

    Parameters
    ----------
    descriptor : int
        An open file descriptor.
    fdinfo : pathlib.Path, default=FDINFO
        Directory holding one information file for each descriptor.

    Returns
    -------
    int
        The first field of that mount's ``mountinfo`` entry.

    Raises
    ------
    ValueError
        If ``fdinfo`` does not name one mount.

    Examples
    --------
    >>> descriptor = os.open("/", os.O_DIRECTORY)
    >>> mount_id(descriptor) > 0
    True
    >>> os.close(descriptor)
    """
    info = (fdinfo / str(descriptor)).read_text("utf-8")
    lines = [line for line in info.split("\n") if line.startswith("mnt_id:")]
    found = _MOUNT_ID.fullmatch(lines[0]) if len(lines) == 1 else None
    if found is None:
        msg = "fdinfo does not name one mount"
        raise ValueError(msg)
    return int(found[1])


def _listed(entry: MountEntry) -> ListedMount:
    r"""Translate a table entry into what it says about access times.

    Returns
    -------
    ListedMount
        ``noatime``, or a read-only mount or superblock, records no times.

    Examples
    --------
    >>> table = b"36 1 8:1 / /srv rw,noatime - ext4 /dev/sda1 rw\n"
    >>> (entry,) = parse_mount_entries(table)
    >>> _listed(entry).options
    AtimeOptions(unrecorded=True, relatime=False)
    """
    options = entry.options.split(b",")
    # The superblock can be read-only under a mount that says ``rw``.
    # Only the leading mode counts. A btrfs subvolume can be named /a,ro,b.
    read_only = b"ro" in options or entry.super_options.partition(b",")[0] == b"ro"
    said = AtimeOptions(
        unrecorded=read_only or b"noatime" in options,
        relatime=b"relatime" in options,
    )
    return ListedMount(entry.filesystem_type == b"overlay", said)


def _reported(flags: int) -> AtimeOptions:
    """Translate ``statvfs`` flags into what they say about access times.

    Returns
    -------
    AtimeOptions
        ``ST_NOATIME`` or ``ST_RDONLY`` records no times.

    Examples
    --------
    >>> _reported(os.ST_RELATIME)
    AtimeOptions(unrecorded=False, relatime=True)
    """
    return AtimeOptions(
        unrecorded=bool(flags & (os.ST_NOATIME | os.ST_RDONLY)),
        relatime=bool(flags & os.ST_RELATIME),
    )


def classify_sources(wanted: int, mountinfo: bytes, flags: int) -> MountClass:
    r"""Class a mount from its ``mountinfo`` entry and ``statvfs`` flags.

    Parameters
    ----------
    wanted : int
        The mount ID of the directory.
    mountinfo : bytes
        The whole of ``/proc/self/mountinfo``.
    flags : int
        ``f_flag`` of the directory's ``statvfs``.

    Returns
    -------
    MountClass
        The class both sources give, or ``unavailable`` with its reason.

    Examples
    --------
    >>> table = b"36 1 8:1 / /srv rw,noatime - ext4 /dev/sda1 rw\n"
    >>> classify_sources(36, table, os.ST_NOATIME).atime_class.value
    'disabled'
    >>> classify_sources(36, table, os.ST_RELATIME).reason.value
    'atime-sources-disagree'
    """
    entries = parse_mount_entries(mountinfo)
    if entries is None:
        return _UNREADABLE
    matched = tuple(_listed(entry) for entry in entries if entry.mount_id == wanted)
    return classify_mount(matched, _reported(flags))


def _flags(descriptor: int) -> int:
    """Read the ``statvfs`` flags of an open descriptor.

    Returns
    -------
    int
        ``f_flag``.

    Examples
    --------
    >>> descriptor = os.open("/", os.O_DIRECTORY)
    >>> _flags(descriptor) == os.statvfs("/").f_flag
    True
    >>> os.close(descriptor)
    """
    return os.fstatvfs(descriptor).f_flag


def _device(descriptor: int) -> int:
    """Read the device number of an open descriptor.

    Returns
    -------
    int
        ``st_dev``.

    Examples
    --------
    >>> descriptor = os.open("/", os.O_DIRECTORY)
    >>> _device(descriptor) == os.stat("/").st_dev
    True
    >>> os.close(descriptor)
    """
    return os.fstat(descriptor).st_dev


@dataclasses.dataclass(frozen=True, slots=True)
class MountSources:
    """Where a classifier reads; each defaults to the live kernel.

    Attributes
    ----------
    table : collections.abc.Callable[[], bytes]
        The whole of ``mountinfo``.
    mount_id : collections.abc.Callable[[int], int]
        The mount ID of an open descriptor.
    flags : collections.abc.Callable[[int], int]
        The ``statvfs`` flags of an open descriptor.
    device : collections.abc.Callable[[int], int]
        The device number of an open descriptor.
    """

    table: cabc.Callable[[], bytes] = MOUNTINFO.read_bytes
    mount_id: cabc.Callable[[int], int] = mount_id
    flags: cabc.Callable[[int], int] = _flags
    device: cabc.Callable[[int], int] = _device


class MountClassifier:
    """Class directories, looking a mount up once while it stays the same.

    A mount is taken to be the same while its ID, the directory's device, and
    fresh ``statvfs`` flags all are. A lookup is an observation and reserves
    nothing: a mount can change between it and the use of its class, and a new
    one can be given the same ID, device, and flags. Make one classifier for
    each invocation.

    Examples
    --------
    >>> classifier = MountClassifier()
    >>> classifier.classify(Path("/nonexistent")).reason.value
    'atime-unreadable'
    """

    def __init__(self, sources: MountSources | None = None) -> None:
        """Start with no mount looked up, reading ``sources`` or the kernel."""
        self._sources = sources or MountSources()
        self._known: dict[tuple[int, int, int], MountClass] = {}

    def classify(self, directory: Path) -> MountClass:
        """Class the mount that holds a directory.

        Parameters
        ----------
        directory : pathlib.Path
            A fingerprint directory. A link is not followed.

        Returns
        -------
        MountClass
            ``unavailable`` with ``atime-unreadable`` for any failure to open,
            read, or parse; nothing is raised for one.

        Examples
        --------
        >>> no_table = MountSources(table=bytes)
        >>> MountClassifier(no_table).classify(Path("/")).reason.value
        'atime-unreadable'
        """
        try:
            descriptor = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                return self._classify_descriptor(descriptor)
            finally:
                os.close(descriptor)
        except OSError, ValueError:
            return _UNREADABLE

    def _classify_descriptor(self, descriptor: int) -> MountClass:
        """Look up the mount of an open directory, unless it is unchanged.

        Returns
        -------
        MountClass
            What the two sources give.

        Examples
        --------
        >>> descriptor = os.open("/", os.O_DIRECTORY)
        >>> classifier = MountClassifier(MountSources(table=bytes))
        >>> classifier._classify_descriptor(descriptor).reason.value
        'atime-unreadable'
        >>> os.close(descriptor)
        """
        wanted = self._sources.mount_id(descriptor)
        flags = self._sources.flags(descriptor)
        key = wanted, self._sources.device(descriptor), flags
        if key not in self._known:
            # One read, unlike mount_probe's several: a table that changed
            # under it can leave this mount unseen or seen twice, which gives
            # "unmatched" and keeps. There, a mount unseen would be deleted into.
            table = self._sources.table()
            self._known[key] = classify_sources(wanted, table, flags)
        return self._known[key]
