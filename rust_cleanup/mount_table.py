"""Parsing of the Linux mount table, ``/proc/self/mountinfo``.

Everything here is a function of bytes: :mod:`rust_cleanup.mount_probe` and
:mod:`rust_cleanup.atime_mounts` do the reading. Paths stay bytes because a
mount path need not be valid UTF-8.

The parser is strict on purpose. A table it cannot wholly understand, one that
holds a NUL, or one whose last line was cut off, yields ``None``, and the caller
then keeps what it was asking about: a line skipped in silence could be the one
naming a mount that deleting the target would descend into.

A line reads, with any number of optional fields before the single ``-``::

    36 35 98:0 /root /mount/point rw,noatime master:1 - ext3 /dev/root rw

One kind of damage cannot be told apart. A mount point holding an unescaped
space splits into extra fields, and the line is refused only when what follows
the space does not look like mount options and optional tags. A line cut about
so that the remainder does look like them reads as a mount higher up. The
kernel escapes spaces, so an intact table never holds such a line.
"""

import re
import typing as typ

# The mount ID, parent ID, device, root, mount point and mount options.
_FIXED_FIELDS = 6
# The file system type, source and super options. Some file systems write
# spaces into their super options, so more fields than this are accepted.
_TRAILING_FIELDS = 3
_SEPARATOR = b"-"
# Mount IDs are C ints. The bound also keeps ``int`` from refusing one.
_NUMBER = re.compile(rb"[0-9]{1,20}")
_DEVICE = re.compile(rb"[0-9]+:[0-9]+")
# A type is never empty. The kernel escapes blank, tab, newline and backslash in
# it, and "#" from about Linux 6.1, and nothing else. Other control bytes stay:
# whoever mounts a FUSE file system chooses its subtype.
_TYPE = re.compile(rb"(?:[^ \t\\]|\\(?:040|011|012|043|134))+")
# A path, or a name such as ``net:[4026531840]`` for a namespace file.
_ROOT = re.compile(rb"/.*|[A-Za-z0-9_]+:\[[0-9]+\]")
# The options and optional fields follow the mount point, so checking them
# catches one holding an unescaped space, whose tail would be read as them. The
# kernel writes ``ro`` or ``rw`` and then plain words; its optional fields are
# ``tag`` or ``tag:value``. Words and tags it may add later are accepted.
_OPTIONS = re.compile(rb"r[ow](,[a-z0-9_]+)*")
# A bare ``ro`` or ``rw`` is not a tag: it is the real options, pushed along.
_OPTIONAL = re.compile(rb"(?!r[ow]\Z)[a-z][a-z0-9_-]*(:[^/]*)?")
# The kernel writes ``ro`` or ``rw`` first here too. What follows belongs to the
# file system, so nothing more is assumed about it.
_SUPER_OPTIONS = re.compile(rb"r[ow](,.*)?")
_ESCAPE = re.compile(rb"\\([0-3][0-7]{2})")
_STRAY_BACKSLASH = re.compile(rb"\\(?![0-3][0-7]{2})")
# The kernel marks a removed directory with this suffix. No real path holds two
# slashes in a row, so it cannot be mistaken for part of a name.
_DELETED = b"//deleted"


class MountEntry(typ.NamedTuple):
    """One mount, as its line of the table gives it.

    Attributes
    ----------
    mount_id : int
        Field 1, the kernel's ID of the mount.
    point : bytes
        Where it is mounted, with the kernel's escapes undone.
    options : bytes
        The per-mount options, comma-separated.
    filesystem_type : bytes
        The type named after the separator.
    super_options : bytes
        The superblock's options, comma-separated.
    """

    mount_id: int
    point: bytes
    options: bytes
    filesystem_type: bytes
    super_options: bytes


def parse_mount_entries(table: bytes) -> tuple[MountEntry, ...] | None:
    r"""Return every entry of the table, in the table's order.

    Parameters
    ----------
    table : bytes
        The whole contents of ``mountinfo``.

    Returns
    -------
    tuple[MountEntry, ...] | None
        The entries, or ``None`` when the table is empty, cut short, or holds
        a line this parser does not understand.

    Examples
    --------
    >>> line = b"36 35 8:1 / /mnt rw,relatime - ext4 /dev/sda1 rw\n"
    >>> parse_mount_entries(line)[0].options
    b'rw,relatime'
    >>> parse_mount_entries(line[:-1]) is None
    True
    """
    # The kernel writes every field from a NUL-terminated string.
    if not table.endswith(b"\n") or b"\0" in table:
        return None
    entries: list[MountEntry] = []
    for line in table[:-1].split(b"\n"):
        entry = _entry(line)
        if entry is None:
            return None
        entries.append(entry)
    return tuple(entries)


def parse_mount_points(table: bytes) -> frozenset[bytes] | None:
    r"""Return every mount point the table lists.

    Parameters
    ----------
    table : bytes
        The whole contents of ``mountinfo``.

    Returns
    -------
    frozenset[bytes] | None
        The decoded mount points, or ``None`` when the table is empty, cut
        short, or holds a line this parser does not understand.

    Examples
    --------
    >>> line = b"36 35 8:1 / /mnt/a\\040b rw - ext4 /dev/sda1 rw\n"
    >>> parse_mount_points(line)
    frozenset({b'/mnt/a b'})
    >>> parse_mount_points(line[:-1]) is None
    True
    """
    entries = parse_mount_entries(table)
    if entries is None:
        return None
    return frozenset(entry.point for entry in entries)


def has_mount_at_or_below(points: frozenset[bytes], directory: bytes) -> bool:
    """Report whether any mount point is ``directory`` or lies inside it.

    Parameters
    ----------
    points : frozenset[bytes]
        Mount points from :func:`parse_mount_points`.
    directory : bytes
        Canonical absolute path of the directory, without a trailing slash.

    Returns
    -------
    bool
        Whether deleting ``directory`` would reach a mount.

    Examples
    --------
    >>> has_mount_at_or_below(frozenset({b"/a/target/x"}), b"/a/target")
    True
    >>> has_mount_at_or_below(frozenset({b"/a/target-old"}), b"/a/target")
    False
    """
    inside = directory.rstrip(b"/") + b"/"
    return any(point == directory or point.startswith(inside) for point in points)


def _entry(line: bytes) -> MountEntry | None:
    """Parse one line.

    Returns
    -------
    MountEntry | None
        The entry, or ``None`` when the line is not a whole one.

    Examples
    --------
    >>> _entry(b"36 1 8:1 / /srv rw - ext4 /dev/sda1 rw").point
    b'/srv'
    """
    point = _mount_point(line)
    if point is None:
        return None
    fields = line.split(b" ")
    separator = fields.index(_SEPARATOR, _FIXED_FIELDS)
    return MountEntry(
        int(fields[0]),
        point,
        fields[_FIXED_FIELDS - 1],
        fields[separator + 1],
        b" ".join(fields[separator + _TRAILING_FIELDS :]),
    )


def _mount_point(line: bytes) -> bytes | None:
    r"""Return the decoded mount point of one line.

    Returns
    -------
    bytes | None
        The mount point, or ``None`` when the line is not a whole entry.

    Examples
    --------
    >>> _mount_point(b"36 1 8:1 / /a\\040b rw - ext4 /dev/sda1 rw")
    b'/a b'
    """
    # Split on the single space the kernel writes, so an empty source field
    # still counts as a field.
    fields = line.split(b" ")
    try:
        separator = fields.index(_SEPARATOR, _FIXED_FIELDS)
    except ValueError:
        return None
    trailing = fields[separator + 1 :]
    if len(trailing) < _TRAILING_FIELDS:
        return None
    mount_id, parent_id, device, root, point, options = fields[:_FIXED_FIELDS]
    expected = (
        (_NUMBER, mount_id),
        (_NUMBER, parent_id),
        (_DEVICE, device),
        (_ROOT, root),
        (_OPTIONS, options),
        (_TYPE, trailing[0]),
        (_SUPER_OPTIONS, trailing[_TRAILING_FIELDS - 1]),
    )
    if not all(pattern.fullmatch(field) for pattern, field in expected):
        return None
    if not all(map(_OPTIONAL.fullmatch, fields[_FIXED_FIELDS:separator])):
        return None
    return _decode(point)


def _decode(field: bytes) -> bytes | None:
    """Undo the kernel's octal escapes in one path field.

    Returns
    -------
    bytes | None
        The path, or ``None`` when it is not absolute or holds a backslash
        that does not start an escape.
    """
    if not field.startswith(b"/") or _STRAY_BACKSLASH.search(field):
        return None
    path = _ESCAPE.sub(lambda match: bytes((int(match[1], 8),)), field)
    return path.removesuffix(_DELETED) or b"/"
