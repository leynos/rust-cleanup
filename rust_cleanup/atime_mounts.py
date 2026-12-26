"""Class the access times of the mount that holds a directory (design §11.7).

The age of a group comes partly from access times, which a ``noatime`` mount
does not record. The mount's ``mountinfo`` entry and ``statvfs`` flags must
agree before those times are believed. No file is opened in the directory, so
classing a mount renews no access time.

The class is a safety check on the evidence, not a list of approved filesystems.
"""

import os
import typing as typ
from pathlib import Path

from rust_cleanup.artefact_vocabulary import AtimeClass, PreservationReason

MOUNTINFO = Path("/proc/self/mountinfo")
FDINFO = Path("/proc/self/fdinfo")
# The per-mount options are the sixth field of an entry.
_OPTIONS_FIELD = 5
_WORKING = frozenset({AtimeClass.STRICT, AtimeClass.COALESCED})


class MountClass(typ.NamedTuple):
    """The class of one mount, and why it preserves partial candidates."""

    atime_class: AtimeClass
    reason: PreservationReason | None = None


def _unavailable(reason: PreservationReason) -> MountClass:
    """Give the class that nothing could establish, for a reason.

    Returns
    -------
    MountClass
        ``unavailable`` with that reason.
    """
    return MountClass(AtimeClass.UNAVAILABLE, reason)


_UNREADABLE = _unavailable(PreservationReason.ATIME_UNREADABLE)


def preserves(mount_class: AtimeClass) -> bool:
    """Report whether partial candidates on a mount of this class are kept.

    ``disabled`` protects what is only read: neither age rule sees such a use.

    Parameters
    ----------
    mount_class : AtimeClass
        The class of the mount holding a fingerprint directory.

    Returns
    -------
    bool
        ``True`` for every class but ``strict`` and ``coalesced``.

    Examples
    --------
    >>> preserves(AtimeClass.DISABLED), preserves(AtimeClass.COALESCED)
    (True, False)
    """
    return mount_class not in _WORKING


def mount_id(descriptor: int) -> int:
    """Read the ID of the mount an open descriptor is on.

    A device number does not identify the mount: a btrfs subvolume reports one
    of its own, which no ``mountinfo`` entry lists. An unreadable ``fdinfo``
    gives ``OSError``; one that names no mount ID, ``ValueError`` or
    ``IndexError``.

    Parameters
    ----------
    descriptor : int
        An open file descriptor.

    Returns
    -------
    int
        The first field of that mount's ``mountinfo`` entry.

    Examples
    --------
    >>> descriptor = os.open("/", os.O_DIRECTORY)
    >>> mount_id(descriptor) > 0
    True
    >>> os.close(descriptor)
    """
    info = (FDINFO / str(descriptor)).read_text("utf-8")
    return int(info.split("mnt_id:")[1].split()[0])


def mount_entry(wanted: int, mountinfo: str) -> list[str] | None:
    """Pick the one ``mountinfo`` entry with a mount ID.

    Parameters
    ----------
    wanted : int
        The mount ID.
    mountinfo : str
        The text of ``/proc/self/mountinfo``.

    Returns
    -------
    list[str] | None
        Its fields, or ``None`` unless exactly one entry has the ID.

    Examples
    --------
    >>> mount_entry(36, "36 1 8:1 / /srv rw - ext4 /dev/sda1 rw")[4]
    '/srv'
    >>> mount_entry(37, "36 1 8:1 / /srv rw - ext4 /dev/sda1 rw") is None
    True
    """
    fields = [line.split() for line in mountinfo.splitlines()]
    matched = [found for found in fields if found and found[0] == str(wanted)]
    return matched[0] if len(matched) == 1 else None


def _from_options(*, noatime: bool, relatime: bool) -> AtimeClass:
    """Class what one source says.

    Returns
    -------
    AtimeClass
        ``noatime`` wins over ``relatime``; neither is ``strict``.
    """
    if noatime:
        return AtimeClass.DISABLED
    return AtimeClass.COALESCED if relatime else AtimeClass.STRICT


def classify_sources(wanted: int, mountinfo: str, flags: int) -> MountClass:
    """Class a mount from its ``mountinfo`` entry and ``statvfs`` flags.

    Parameters
    ----------
    wanted : int
        The mount ID of the directory.
    mountinfo : str
        The text of ``/proc/self/mountinfo``.
    flags : int
        ``f_flag`` of the directory's ``statvfs``.

    Returns
    -------
    MountClass
        The class both sources give, or ``unavailable`` with its reason.

    Examples
    --------
    >>> table = "36 1 8:1 / /srv rw,noatime - ext4 /dev/sda1 rw"
    >>> classify_sources(36, table, os.ST_NOATIME).atime_class.value
    'disabled'
    >>> classify_sources(36, table, os.ST_RELATIME).reason.value
    'atime-sources-disagree'
    """
    matched = mount_entry(wanted, mountinfo)
    if matched is None:
        return _unavailable(PreservationReason.ATIME_MOUNT_UNMATCHED)
    if len(matched) <= _OPTIONS_FIELD:
        return _UNREADABLE
    options = matched[_OPTIONS_FIELD].split(",")
    listed = _from_options(noatime="noatime" in options, relatime="relatime" in options)
    reported = _from_options(
        noatime=bool(flags & os.ST_NOATIME),
        relatime=bool(flags & os.ST_RELATIME),
    )
    if listed != reported:
        return _unavailable(PreservationReason.ATIME_SOURCES_DISAGREE)
    if listed is AtimeClass.DISABLED:
        return MountClass(listed, PreservationReason.ATIME_DISABLED)
    return MountClass(listed)


class MountClassifier:
    """Class directories, looking each mount up once.

    Make one for each invocation: a mount can be remounted between runs.

    Examples
    --------
    >>> classifier = MountClassifier()
    >>> classifier.classify(Path("/nonexistent")).reason.value
    'atime-unreadable'
    """

    def __init__(self) -> None:
        """Start with no mount looked up."""
        self._known: dict[int, MountClass] = {}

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
        """
        try:
            descriptor = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                return self._classify_descriptor(descriptor)
            finally:
                os.close(descriptor)
        except OSError, ValueError, IndexError:
            return _UNREADABLE

    def _classify_descriptor(self, descriptor: int) -> MountClass:
        """Look up the mount of an open directory, unless it is known.

        Returns
        -------
        MountClass
            What the two sources give.
        """
        wanted = mount_id(descriptor)
        if wanted not in self._known:
            flags = os.fstatvfs(descriptor).f_flag
            table = MOUNTINFO.read_text("utf-8")
            self._known[wanted] = classify_sources(wanted, table, flags)
        return self._known[wanted]
