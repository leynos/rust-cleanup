"""Make room on a full disk so that a target can still be held.

Holding needs new directory entries. This deletes what Cargo rebuilds, and
nothing else that it can see; the removal calls it, then tries once more.
"""

import shutil
import typing as typ

from rust_cleanup.durability import discard, sync_directory
from rust_cleanup.holding import HOLDING_PREFIX, is_holding

if typ.TYPE_CHECKING:
    from pathlib import Path

# Unit fingerprints, below a profile or a ``<triple>/<profile>``: the legacy
# layout's ``.fingerprint`` and the per-unit layout's ``fingerprint``.
_FINGERPRINTS = tuple(
    triple + pattern
    for triple in ("", "*/")
    for pattern in ("*/.fingerprint", "*/build/*/*/fingerprint")
)

# What Cargo rebuilds once its fingerprint is gone and that holds no build
# script output: incremental state, and the legacy layout's ``deps``.
_BULK = tuple(
    triple + pattern for triple in ("", "*/") for pattern in ("*/incremental", "*/deps")
)


def free_rebuildable_space(target: Path) -> None:
    """Finish earlier holdings, then delete fingerprints and rebuildable bulk.

    Deleting what an earlier removal held is safe and frees the most. Nothing
    below a name with the holding prefix is otherwise looked at. A build script
    whose fingerprint is gone is run again on both layouts, and ``OUT_DIR`` is
    never touched, so a stop anywhere here leaves a target that builds. The
    fingerprints' removal is synced before anything relies on it.

    Parameters
    ----------
    target : pathlib.Path
        Target with no room to hold its entries.

    Raises
    ------
    CleanupError
        If a sync fails.
    OSError
        If something cannot be read, listed or removed.
    shutil.Error
        If a tree cannot be removed.
    """  # ruff: ignore[extraneous-docstring-exception] - the calls below raise them.
    canonical = target.resolve(strict=True)
    for holding in [entry for entry in canonical.iterdir() if is_holding(entry)]:
        discard(holding)
    for parent in _remove_matching(canonical, _FINGERPRINTS):
        sync_directory(parent)
    _remove_matching(canonical, _BULK)


def _is_own_directory(path: Path) -> bool:
    """Return whether ``path`` is a directory reached without any link.

    Returns
    -------
    bool
        Whether it is one.
    """
    return path.is_dir() and path.resolve() == path


def _remove_matching(root: Path, patterns: tuple[str, ...]) -> set[Path]:
    """Remove the directories that match, without following links.

    Returns
    -------
    set[pathlib.Path]
        The directories they were in.
    """
    parents: set[Path] = set()
    for pattern in patterns:
        for found in list(root.glob(pattern)):
            below = found.relative_to(root).parts
            if any(part.startswith(HOLDING_PREFIX) for part in below):
                continue
            # ``build/<name>`` is a package's own directory, whatever its name.
            is_package = found.parent.name == "build"
            # A wildcard follows links; a resolved path that differs used one.
            if not is_package and _is_own_directory(found):
                shutil.rmtree(found)
                parents.add(found.parent)
    return parents
