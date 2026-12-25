"""Stable lease identities for managed reclamation units.

A managed build and the cleaner must agree on exactly which directories each
of them may touch. This module owns the path side of that agreement: it
canonicalizes paths, recognizes the ancestors shaped like reclaimable output,
and maps a discovered cleanup candidate to its managed unit.

Cargo's own directory resolution - configuration, environment, command line,
and workspace discovery - lives in :mod:`rust_cleanup.cargo_dirs` so this
module stays a small, directly testable path contract.

The cleaner's unit is the outermost ancestor that is named ``target`` or
carries Cargo's own output markers. A managed build leases its resolved output
directories *and every ancestor* of them. It therefore holds the cleaner's
unit and any ancestor that later gains a marker, which an exact-path hash alone
cannot express.
"""

import errno
import os
import stat
import typing as typ

from rust_cleanup.errors import CleanupError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

TARGET_DIR_NAME = "target"
CARGO_INFO = ".rustc_info.json"
CACHE_MARKER = "CACHEDIR.TAG"

_RESOLUTION_FAILURES = (OSError, RuntimeError)
# Resolution failures that describe the paths themselves, not this process.
_PATH_ERRNOS = frozenset({
    errno.ENOENT,
    errno.ENOTDIR,
    errno.EISDIR,
    errno.ELOOP,
    errno.EACCES,
    errno.EPERM,
    errno.ENAMETOOLONG,
})


class LeaseIdentityError(CleanupError):
    """Raised when a managed invocation's lease identity cannot be resolved."""


def describes_the_path(error: OSError) -> bool:
    """Return whether ``error`` is about the path, not about the host.

    A path that is missing, looped, forbidden or too long to exist says
    something about the path. Any other failure, such as descriptor exhaustion
    or an input/output error, says nothing about it, so what it names may exist
    and be in use.

    Parameters
    ----------
    error : OSError
        A failure to examine or resolve a path.

    Returns
    -------
    bool
        ``True`` when trying again would fail in the same way.
    """
    return error.errno in _PATH_ERRNOS


def host_failure(error: CleanupError) -> OSError | None:
    """Return the operating-system failure behind ``error``, if there is one.

    Parameters
    ----------
    error : CleanupError
        A failure to resolve or read a path.

    Returns
    -------
    OSError | None
        The cause, or ``None`` when the failure describes the path itself.
    """
    cause = error.__cause__
    if isinstance(cause, OSError) and not describes_the_path(cause):
        return cause
    return None


def canonical_path(path: Path) -> Path:
    """Return the canonical form of ``path``, allowing a missing tail.

    The nearest existing ancestor is resolved with ``strict=True`` so a
    symbolic link loop or an unreadable prefix is reported rather than silently
    hashed as an unresolved string. The missing components are then reattached.

    Parameters
    ----------
    path : pathlib.Path
        Path to canonicalize. It need not exist, because a managed build leases
        its output before Cargo creates it.

    Returns
    -------
    pathlib.Path
        The canonical path with every existing symbolic link resolved.

    Raises
    ------
    LeaseIdentityError
        If the path cannot be resolved, for example through a symbolic link
        loop or an unreadable parent.
    """
    try:
        return _resolve_once(path)
    except _RESOLUTION_FAILURES as error:
        msg = f"cannot resolve a build lease identity: {error}"
        raise LeaseIdentityError(msg) from error


def _resolve_once(path: Path) -> Path:
    """Resolve one path component by component, allowing a missing tail.

    Components are visited in order so a symbolic link before a ``..`` is
    resolved before that parent step, which lexical normalization cannot do.

    Returns
    -------
    pathlib.Path
        The canonical path.

    Raises
    ------
    OSError
        If an existing component cannot be resolved.
    RuntimeError
        If resolution fails with a loop on platforms that report it there.
    """  # ruff: ignore[extraneous-docstring-exception] - Path.resolve raises it.
    existing, missing = _split_existing_prefix(path)
    current = existing.resolve(strict=True)
    for name in reversed(missing):
        if name == "..":
            current = current.parent
            continue
        candidate = current / name
        if os.path.lexists(candidate):
            current = candidate.resolve(strict=True)
        else:
            current = candidate
    return current


def _split_existing_prefix(path: Path) -> tuple[Path, list[str]]:
    """Return the nearest existing ancestor and the missing names below it.

    Returns
    -------
    tuple[pathlib.Path, list[str]]
        The existing prefix and the missing components from the path downward.

    Raises
    ------
    OSError
        If a component cannot be inspected for a reason other than absence.
    """  # ruff: ignore[extraneous-docstring-exception] - os.lstat raises it.
    missing: list[str] = []
    current = path
    while True:
        try:
            os.lstat(current)
        except FileNotFoundError, NotADirectoryError:
            if current.parent == current:
                return current, missing
            missing.append(current.name)
            current = current.parent
            continue
        return current, missing


def is_regular_file(path: Path) -> bool:
    """Report whether ``path`` is a regular file without following links.

    Returns
    -------
    bool
        Whether the entry exists as a regular file.

    Raises
    ------
    LeaseIdentityError
        If the entry exists but cannot be inspected. A transient inspection
        failure must not be mistaken for absence.
    """
    try:
        mode = path.stat(follow_symlinks=False).st_mode
    except FileNotFoundError, NotADirectoryError:
        return False
    except OSError as error:
        msg = f"cannot inspect {path}: {error}"
        raise LeaseIdentityError(msg) from error
    return stat.S_ISREG(mode)


def is_regular_file_following(path: Path) -> bool:
    """Report whether ``path`` is a regular file, following symbolic links.

    Cargo reads a symlinked ``Cargo.toml`` or ``.cargo/config`` through the
    link, so discovery must inspect the same file. A broken or looping link is
    an inspection failure, not an absent entry.

    Returns
    -------
    bool
        Whether the entry resolves to a regular file.

    Raises
    ------
    LeaseIdentityError
        If the entry exists but its target cannot be inspected.
    """
    try:
        link_status = os.lstat(path)
    except FileNotFoundError, NotADirectoryError:
        return False
    except OSError as error:
        msg = f"cannot inspect {path}: {error}"
        raise LeaseIdentityError(msg) from error
    if not stat.S_ISLNK(link_status.st_mode):
        return stat.S_ISREG(link_status.st_mode)
    try:
        target_status = path.stat()
    except OSError as error:
        msg = f"cannot inspect {path}: {error}"
        raise LeaseIdentityError(msg) from error
    return stat.S_ISREG(target_status.st_mode)


def is_reclaim_root(path: Path) -> bool:
    """Report whether a directory is shaped like a reclaimable output root.

    The test is deliberately wider than discovery's acceptance rule: a path
    named ``target`` qualifies even before Cargo writes its evidence, so a
    build that starts in a fresh workspace leases the same unit the cleaner
    will later derive. The markers are read without following links.

    Parameters
    ----------
    path : pathlib.Path
        Directory considered as a reclamation boundary.

    Returns
    -------
    bool
        Whether the directory is named ``target`` or holds a Cargo output or
        cache marker.

    Raises
    ------
    LeaseIdentityError
        If a marker exists but cannot be inspected.
    """  # ruff: ignore[extraneous-docstring-exception] - _is_regular_marker raises it.
    return (
        path.name == TARGET_DIR_NAME
        or is_regular_file(path / CARGO_INFO)
        or is_regular_file(path / CACHE_MARKER)
    )


def reclaim_unit(path: Path) -> Path:
    """Map a cleanup candidate to its managed reclamation unit.

    The unit is the outermost ancestor, including ``path`` itself, that looks
    like a reclaimable output root. A build leases every ancestor of its
    output, so the unit it must match is always among its leases.

    Parameters
    ----------
    path : pathlib.Path
        Cargo target directory, Cargo build directory, or discovered cleanup
        candidate.

    Returns
    -------
    pathlib.Path
        The canonical managed reclamation unit.

    Raises
    ------
    LeaseIdentityError
        If ``path`` or a marker cannot be resolved.
    """  # ruff: ignore[extraneous-docstring-exception] - its helpers raise it.
    current = canonical_path(path)
    unit = current
    for ancestor in current.parents:
        if is_reclaim_root(ancestor):
            unit = ancestor
    return unit


def lease_units(paths: cabc.Iterable[Path]) -> tuple[Path, ...]:
    """Return every unit a build must lease for ``paths``, in stable order.

    Each path contributes itself and every ancestor up to the filesystem root.
    Leasing ancestors means a marker that appears after the build acquired its
    leases cannot move the cleaner's unit outside the held set. The set is
    de-duplicated and sorted by bytewise filesystem encoding so every
    participant acquires in the same order.

    Parameters
    ----------
    paths : collections.abc.Iterable[pathlib.Path]
        Directories a build may write.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Canonical units, sorted bytewise.

    Raises
    ------
    LeaseIdentityError
        If a path or a marker cannot be resolved.
    """  # ruff: ignore[extraneous-docstring-exception] - canonical_path raises it.
    units: set[Path] = set()
    for path in paths:
        current = canonical_path(path)
        units.add(current)
        units.update(current.parents)
    return tuple(sorted(units, key=lambda unit: os.fsencode(str(unit))))
