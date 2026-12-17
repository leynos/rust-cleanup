"""Ext4 generation-bearing identity for one directory.

A provenance record must never authorize deleting a *replacement* directory, and
an inode number alone cannot tell a replacement from the original: ext4 reuses
inode numbers. The ``ino32`` and ``i_generation`` pair that
``name_to_handle_at`` returns is the kernel's own answer for "is this the same
file object", because the generation changes when an inode is reused.

This adapter is deliberately narrow, and it fails closed:

- Only ``EXT4_SUPER_MAGIC`` filesystems are accepted. Ext2 and ext3 report the
  same value and share the generation-bearing handle, so the check accepts that
  family and refuses every other filesystem, whose handle bytes are then not
  interpreted at all.
- Only handle type 1 (the ext4 generation-bearing type) is accepted. The
  generic fallback handle type carries a UUID and no generation, so it cannot
  detect inode reuse and is refused rather than downgraded.
- ``open_by_handle_at`` is never called: it needs ``CAP_DAC_READ_SEARCH`` and
  could be used to open a file the process could not otherwise reach. Only
  ``name_to_handle_at`` is used, which is unprivileged.
- An absent ``ctypes``, a missing symbol, an unsupported filesystem, or an
  unreadable path reports ``None``, so the caller leaves no record and requires
  two live families instead.

The binding is imported lazily and cached, so importing this module costs
nothing on a platform without Linux's ``name_to_handle_at``.
"""

import ctypes
import ctypes.util
import dataclasses
import os
import stat
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

# ``EXT4_SUPER_MAGIC``; ext2 and ext3 report the same value.
EXT4_SUPER_MAGIC = 0xEF53

# The ext4 handle this adapter understands: a little-endian ``ino32`` followed
# by an ``i_generation``.
EXT4_HANDLE_TYPE = 1
EXT4_HANDLE_BYTES = 8

# The kernel's limit on the opaque handle buffer; anything larger is a kernel
# change this adapter does not claim to understand.
_MAX_HANDLE_BYTES = 128

_AT_FDCWD = -100


class _FileHandle(ctypes.Structure):
    """The kernel's ``struct file_handle`` with a full-size opaque buffer."""

    # ctypes reads ``_fields_`` from the class body, so an unused-variable
    # checker cannot see that it is the structure's definition. The exception is
    # recorded in ``pyproject.toml`` under ``tool.skylos.whitelist.documented``.
    _fields_ = [
        ("handle_bytes", ctypes.c_uint),
        ("handle_type", ctypes.c_int),
        ("f_handle", ctypes.c_ubyte * _MAX_HANDLE_BYTES),
    ]


@dataclasses.dataclass(frozen=True, slots=True)
class DirectoryIdentity:
    """One directory's ext4 generation-bearing identity.

    Attributes
    ----------
    device : int
        Device the directory resides on.
    inode : int
        Inode number, as the low 32 bits of the handle.
    generation : int
        Appended little-endian bytes as an unsigned integer. It changes when
        ext4 reuses the inode number, which is what distinguishes a
        replacement directory from the original.
    handle_type : int
        The kernel's handle type, which must be :data:`EXT4_HANDLE_TYPE`.
    """

    device: int
    inode: int
    generation: int
    handle_type: int


@dataclasses.dataclass(frozen=True, slots=True)
class _Handles:
    """The resolved libc bindings, cached for the process lifetime."""

    name_to_handle_at: typ.Any
    statfs: typ.Any


def _load() -> _Handles | None:
    """Resolve the libc symbols this adapter needs, or report that it cannot.

    Returns
    -------
    _Handles | None
        The bound functions, or ``None`` when the platform does not provide
        them. The result is cached, so a failing platform is probed once.
    """
    library = ctypes.util.find_library("c")
    if library is None:
        return None
    try:
        libc = ctypes.CDLL(library, use_errno=True)
        name_to_handle = libc.name_to_handle_at
        statfs = libc.statfs
    except OSError, AttributeError:
        return None
    name_to_handle.restype = ctypes.c_int
    name_to_handle.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.POINTER(_FileHandle),
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_int,
    ]
    statfs.restype = ctypes.c_int
    statfs.argtypes = [ctypes.c_char_p, ctypes.c_void_p]
    return _Handles(name_to_handle, statfs)


_CACHE: list[_Handles | None] = []


def _handles() -> _Handles | None:
    """Return the resolved libc bindings, loading them on first use.

    ``ctypes.util.find_library`` runs external programs on Linux, so the
    bindings are loaded only when a caller actually asks for an identity and
    the result is cached for the process lifetime. A process that imports this
    module but never reads an identity pays nothing.

    Returns
    -------
    _Handles | None
        The bound functions, or ``None`` when the platform lacks them. The
        result is cached after the first call.
    """
    if not _CACHE:
        _CACHE.append(_load())
    return _CACHE[0]


def _filesystem_type(path: Path) -> int | None:
    """Return the ``statfs`` filesystem type for ``path``.

    Returns
    -------
    int | None
        The filesystem magic, or ``None`` when it cannot be read.
    """
    handles = _handles()
    if handles is None:
        return None
    buffer = ctypes.create_string_buffer(256)
    try:
        result = handles.statfs(os.fsencode(path), ctypes.byref(buffer))
    except OSError, ctypes.ArgumentError:
        return None
    if result != 0:
        return None
    # ``f_type`` is the first member of ``struct statfs`` on Linux.
    return ctypes.c_long.from_buffer(buffer, 0).value & 0xFFFFFFFF


def _handle_bytes(path: Path) -> tuple[int, int, bytes] | None:
    """Ask the kernel for one path's file handle.

    Returns
    -------
    tuple[int, int, bytes] | None
        The handle type, the mount id, and the opaque handle bytes, or ``None``
        when the kernel refused or the answer is outside what this adapter
        understands.
    """
    handles = _handles()
    if handles is None:
        return None
    handle = _FileHandle()
    handle.handle_bytes = _MAX_HANDLE_BYTES
    mount_id = ctypes.c_int()
    try:
        result = handles.name_to_handle_at(
            _AT_FDCWD,
            os.fsencode(path),
            ctypes.byref(handle),
            ctypes.byref(mount_id),
            0,
        )
    except OSError, ctypes.ArgumentError:
        return None
    if result != 0:
        return None
    if handle.handle_type != EXT4_HANDLE_TYPE:
        return None
    if handle.handle_bytes != EXT4_HANDLE_BYTES:
        return None
    return (
        handle.handle_type,
        mount_id.value,
        bytes(handle.f_handle[:EXT4_HANDLE_BYTES]),
    )


def directory_identity(path: Path) -> DirectoryIdentity | None:
    """Return the ext4 generation-bearing identity of one directory.

    Parameters
    ----------
    path : pathlib.Path
        Directory whose identity is read without following a symbolic link.

    Returns
    -------
    DirectoryIdentity | None
        The identity, or ``None`` when the directory is a link, is not on an
        ext4 filesystem, or the kernel cannot answer. A caller treats ``None``
        as "cannot be recorded", never as "matches anything".

    Examples
    --------
    >>> directory_identity(Path("/nonexistent/candidate")) is None
    True
    """
    if _filesystem_type(path) != EXT4_SUPER_MAGIC:
        return None
    try:
        status = path.stat(follow_symlinks=False)
    except OSError:
        return None
    if not stat.S_ISDIR(status.st_mode):
        return None
    handle = _handle_bytes(path)
    if handle is None:
        return None
    handle_type, _mount_id, raw = handle
    inode = int.from_bytes(raw[:4], "little")
    generation = int.from_bytes(raw[4:], "little")
    return DirectoryIdentity(status.st_dev, inode, generation, handle_type)
