"""Stable lease identities for managed reclamation units.

A managed build and the cleaner must agree on exactly which directory each of
them may touch. This module owns the path side of that agreement: it
canonicalizes paths, recognizes the ancestors shaped like reclaimable output,
and maps both a build's output directories and a discovered cleanup candidate
through the same function.

Cargo's own directory resolution - configuration, environment, command line,
and workspace discovery - lives in :mod:`rust_cleanup.cargo_dirs` so this
module stays a small, directly testable path contract.

The unit is the outermost ancestor that is named ``target`` or carries Cargo's
own output markers. Mapping both sides through it makes a lease for a nested
tree cover every ancestor candidate that contains it, which an exact-path hash
cannot do.
"""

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


class LeaseIdentityError(CleanupError):
    """Raised when a managed invocation's lease identity cannot be resolved."""


def canonical_path(path: Path) -> Path:
    """Return the canonical form of ``path``, allowing a missing tail.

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
        return path.resolve(strict=False)
    except _RESOLUTION_FAILURES as error:
        msg = f"cannot resolve a build lease identity: {error}"
        raise LeaseIdentityError(msg) from error


def _is_regular_marker(path: Path) -> bool:
    """Report whether ``path`` is a regular file without following links.

    Returns
    -------
    bool
        Whether the entry exists as a regular file. An uninspectable entry is
        not evidence of output.
    """
    try:
        mode = path.stat(follow_symlinks=False).st_mode
    except OSError:
        return False
    return stat.S_ISREG(mode)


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
    """
    return (
        path.name == TARGET_DIR_NAME
        or _is_regular_marker(path / CARGO_INFO)
        or _is_regular_marker(path / CACHE_MARKER)
    )


def reclaim_unit(path: Path) -> Path:
    """Map a target or build directory to its managed reclamation unit.

    The unit is the outermost ancestor, including ``path`` itself, that looks
    like a reclaimable output root. Mapping both sides of the protocol through
    this function makes a lease for a nested tree cover every ancestor
    candidate that contains it, which an exact-path hash cannot do.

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
        If ``path`` cannot be resolved.
    """  # ruff: ignore[docstring-extraneous-exception] - canonical_path raises it.
    current = canonical_path(path)
    unit = current
    for ancestor in current.parents:
        if is_reclaim_root(ancestor):
            unit = ancestor
    return unit


def lease_units(paths: cabc.Iterable[Path]) -> tuple[Path, ...]:
    """Return the distinct units for ``paths`` in deterministic order.

    Acquisitions must happen in one order for every participant, so the units
    are de-duplicated and sorted by their bytewise filesystem encoding rather
    than by a locale-dependent string comparison.

    Parameters
    ----------
    paths : collections.abc.Iterable[pathlib.Path]
        Directories a build may write, or cleanup candidates to protect.

    Returns
    -------
    tuple[pathlib.Path, ...]
        Canonical managed units, sorted bytewise.

    Raises
    ------
    LeaseIdentityError
        If a path cannot be resolved.
    """  # ruff: ignore[docstring-extraneous-exception] - reclaim_unit raises it.
    units = {reclaim_unit(path) for path in paths}
    return tuple(sorted(units, key=lambda unit: os.fsencode(str(unit))))
