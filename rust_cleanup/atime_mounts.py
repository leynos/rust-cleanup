"""Class the access times of the mount that holds a directory (design §11.7).

The age of a group comes partly from access times, which a ``noatime`` or a
read-only mount does not record. The mount's ``mountinfo`` entry and
``statvfs`` flags must agree before those times are believed. Overlay is not
classed: a read renews no time of a file held only in a lower layer. No file is
opened in the directory, so classing a mount renews no access time.

The class is a safety check on the evidence, not a list of approved filesystems.
"""

import os
import re
import typing as typ
from pathlib import Path

from rust_cleanup.artefact_vocabulary import AtimeClass, PreservationReason
from rust_cleanup.mount_table import parse_mount_entries

MOUNTINFO = Path("/proc/self/mountinfo")
FDINFO = Path("/proc/self/fdinfo")
_WORKING = frozenset({AtimeClass.STRICT, AtimeClass.COALESCED})
_MOUNT_ID = re.compile(r"mnt_id:[ \t]+([0-9]{1,20})")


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
    gives ``OSError``; one without exactly one well-formed ``mnt_id:`` line,
    ``ValueError``.

    Parameters
    ----------
    descriptor : int
        An open file descriptor.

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
    info = (FDINFO / str(descriptor)).read_text("utf-8")
    lines = [line for line in info.split("\n") if line.startswith("mnt_id:")]
    found = _MOUNT_ID.fullmatch(lines[0]) if len(lines) == 1 else None
    if found is None:
        msg = "fdinfo does not name one mount"
        raise ValueError(msg)
    return int(found[1])


def _from_options(*, unrecorded: bool, relatime: bool) -> AtimeClass:
    """Class what one source says.

    Returns
    -------
    AtimeClass
        No times recorded (``noatime`` or ``ro``) wins over ``relatime``;
        neither is ``strict``.
    """
    if unrecorded:
        return AtimeClass.DISABLED
    return AtimeClass.COALESCED if relatime else AtimeClass.STRICT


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
    matched = [entry for entry in entries if entry.mount_id == wanted]
    if len(matched) != 1:
        return _unavailable(PreservationReason.ATIME_MOUNT_UNMATCHED)
    entry = matched[0]
    if entry.filesystem_type == b"overlay":
        return _unavailable(PreservationReason.ATIME_OVERLAY)
    options = entry.options.split(b",")
    # The superblock can be read-only under a mount that says ``rw``.
    read_only = b"ro" in options or b"ro" in entry.super_options.split(b",")
    listed = _from_options(
        unrecorded=read_only or b"noatime" in options,
        relatime=b"relatime" in options,
    )
    reported = _from_options(
        unrecorded=bool(flags & (os.ST_NOATIME | os.ST_RDONLY)),
        relatime=bool(flags & os.ST_RELATIME),
    )
    if listed != reported:
        return _unavailable(PreservationReason.ATIME_SOURCES_DISAGREE)
    if listed is AtimeClass.DISABLED:
        return MountClass(listed, PreservationReason.ATIME_DISABLED)
    return MountClass(listed)


def _point(wanted: int, mountinfo: bytes) -> Path | None:
    """Find where one mount is mounted.

    Returns
    -------
    Path | None
        Its mount point, if one entry of a readable table names it.
    """
    entries = parse_mount_entries(mountinfo) or ()
    points = [entry.point for entry in entries if entry.mount_id == wanted]
    return Path(os.fsdecode(points[0])) if len(points) == 1 else None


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

    def __init__(self) -> None:
        """Start with no mount looked up."""
        self._known: dict[
            tuple[int, int, int], tuple[MountClass, Path | None]
        ] = {}

    def classify(self, directory: Path) -> MountClass:
        """Class the mount that holds a directory, as :meth:`locate` does.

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
        return self.locate(directory)[0]

    def locate(self, directory: Path) -> tuple[MountClass, Path | None]:
        """Class the mount that holds a directory, and say where it is mounted.

        Parameters
        ----------
        directory : pathlib.Path
            As :meth:`classify` takes it.

        Returns
        -------
        tuple[MountClass, pathlib.Path | None]
            The class, and the mount point when one entry names the mount.
        """
        try:
            descriptor = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                return self._classify_descriptor(descriptor)
            finally:
                os.close(descriptor)
        except OSError, ValueError:
            return _UNREADABLE, None

    def _classify_descriptor(self, descriptor: int) -> tuple[MountClass, Path | None]:
        """Look up the mount of an open directory, unless it is unchanged.

        Returns
        -------
        tuple[MountClass, pathlib.Path | None]
            What the two sources give, and the mount point.
        """
        wanted = mount_id(descriptor)
        flags = os.fstatvfs(descriptor).f_flag
        key = wanted, os.fstat(descriptor).st_dev, flags
        if key not in self._known:
            # One read, unlike mount_probe's several: a table that changed
            # under it can leave this mount unseen or seen twice, which gives
            # "unmatched" and keeps. There, a mount unseen would be deleted into.
            table = MOUNTINFO.read_bytes()
            found = classify_sources(wanted, table, flags)
            self._known[key] = found, _point(wanted, table)
        return self._known[key]
