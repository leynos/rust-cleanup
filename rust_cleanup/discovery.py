"""Discovery of Cargo build-output directories and their activity.

Activity inspection lives in :mod:`rust_cleanup.activity` and is re-exported
here, because discovery is the module callers already import for it.

Discovery is deliberately conservative: a directory is reported only when it is
marked as a disposable cache or when it carries the layout Cargo itself writes,
and activity that cannot be established safely is reported as unknown rather
than as stale. Every directory that looks like a candidate but is declined is
recorded with a fixed reason, so an empty result can be told apart from a scan
that refused what it found. Traversal and marker inspections that fail are
counted rather than swallowed, so a caller can refuse to act on a scan it knows
to be incomplete. A path below the root that was removed while the scan ran is
counted apart: see :mod:`rust_cleanup.scan_errors`.

:func:`scan_target_dirs` is the only public query over the tree, and it always
returns a :class:`DiscoveryScan`. There is deliberately no helper that hands
back a bare target list: a list looks complete even when the scan that produced
it was not, so the failure count would be lost exactly for the callers least
likely to look for it. A caller that wants only the paths reads
``scan.targets``; a caller that deletes reads ``scan.complete`` first. Optional
fallback evidence that cannot be inspected declines that candidate with a
``fallback-unreadable`` omission rather than adding to ``failures``, so a
complete scan can still carry such an omission. The destructive sweep calls
:func:`scan_target_dirs` directly through
:func:`rust_cleanup.sweep_discovery.scan_roots`, reports the failure count on
its discovery telemetry event, and abandons the run when the scan is
incomplete.
"""

import dataclasses
import typing as typ

from rust_cleanup import cargo_layout
from rust_cleanup.activity import ActivityInspection, inspect_activity, newest_mtime
from rust_cleanup.candidates import apply_fallback, is_candidate, judge
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.fallback import FallbackChecker, fallback_check
from rust_cleanup.holding import walk_outside_holdings
from rust_cleanup.mount_probe import mount_reason
from rust_cleanup.omissions import TARGET_DIR, Omission, linked_candidates
from rust_cleanup.scan_errors import ScanErrors

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.reclaim import MountCheck

SKIP_DIRS = frozenset({
    ".git",
    "node_modules",
    ".svn",
    ".hg",
    "__pycache__",
    ".pytest_cache",
    # Toolchain state lives here. It contains package caches that must never be
    # deleted, and walking it is both slow and pointless.
    ".cargo",
    ".rustup",
})
__all__ = [
    "CACHEDIR_TAG",
    "SKIP_DIRS",
    "TARGET_DIR",
    "ActivityInspection",
    "DiscoveryScan",
    "FallbackChecker",
    "Omission",
    "decline_reason",
    "fallback_check",
    "inspect_activity",
    "is_cache_dir",
    "newest_mtime",
    "scan_target_dirs",
    "should_skip_dir",
]


@dataclasses.dataclass(frozen=True, slots=True)
class DiscoveryScan:
    """Targets found below a root, what was declined, and the failures seen.

    Attributes
    ----------
    targets : tuple[pathlib.Path, ...]
        Build-output directories discovered below the root.
    failures : int
        Number of the scan's own directories or subtrees that could not be
        inspected. Any non-zero count means the scan is incomplete, so the
        scan cannot drive deletion.
    omissions : tuple[Omission, ...]
        Candidate directories that were deliberately not reported, with fixed
        reason tokens. A deliberate decision never makes a scan incomplete.
    base_accepted : frozenset[pathlib.Path]
        The targets the base rule accepted on its own evidence. Every other
        target was admitted by the fallback and stays subject to its vetoes.
    leftovers : tuple[pathlib.Path, ...]
        Holding directories of stopped removals, which the walk does not enter.
    vanished : int
        Paths below the root that were removed while the scan ran. They hold
        nothing to delete or protect, so they do not make the scan incomplete.
    causes : tuple[str, ...]
        One class for each failure, such as ``denied``, without the path.
    """

    targets: tuple[Path, ...]
    failures: int = 0
    omissions: tuple[Omission, ...] = ()
    base_accepted: frozenset[Path] = frozenset()
    leftovers: tuple[Path, ...] = ()
    vanished: int = 0
    causes: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        """Whether the scan completed without a counted inspection failure.

        Deliberately skipped directories and directories below an accepted
        target are not walked, and optional fallback evidence that cannot be
        inspected is recorded as a ``fallback-unreadable`` omission; neither
        makes the scan incomplete.
        """
        return self.failures == 0


def should_skip_dir(dirname: str) -> bool:
    """Return true when a directory should be skipped during traversal.

    Parameters
    ----------
    dirname : str
        Directory name considered for exclusion from traversal.

    Returns
    -------
    bool
        Whether ``dirname`` is one of the known dependency or metadata
        directories excluded from traversal.
    """
    return dirname in SKIP_DIRS


def is_cache_dir(directory: Path) -> bool:
    """Return whether a directory is explicitly marked as a disposable cache.

    Parameters
    ----------
    directory : Path
        Directory checked for the cache marker directly inside it.

    Returns
    -------
    bool
        Whether the directory directly contains the cache marker.
    """
    return (directory / CACHEDIR_TAG).is_file()


def decline_reason(
    directory: Path, fallback_check: FallbackChecker | None = None
) -> str | None:
    """Re-apply the acceptance rule to one already-discovered target.

    With a ``fallback_check`` this is the strict form, for a directory the
    fallback admitted: the recursive vetoes apply even if the base rule now
    accepts it. Pass ``None`` for a target in
    :attr:`DiscoveryScan.base_accepted`.

    Discovery decides what may be deleted, and the tree can change between that
    decision and the deletion. Asking the same rule again immediately before
    removal is what turns "the evidence was there when we planned" into "the
    evidence is there now"; a directory whose marker or Cargo layout has gone,
    or which has become a symbolic link or a source tree, is preserved rather
    than removed.

    Parameters
    ----------
    directory : pathlib.Path
        Candidate directory about to be deleted.
    fallback_check : FallbackChecker | None, default=None
        Independent-evidence fallback re-applied immediately before deletion,
        or ``None`` to apply only the base rule.

    Returns
    -------
    str | None
        ``None`` when the directory is still accepted as build output,
        otherwise the fixed omission token that now declines it.

    Raises
    ------
    OSError
        If the directory cannot be read, so the caller treats an uninspectable
        candidate as protected rather than as absent evidence.
    """  # ruff: ignore[extraneous-docstring-exception] - classify raises it.
    base = cargo_layout.classify(directory, marked=is_cache_dir(directory))
    return apply_fallback(directory, base, fallback_check)


def scan_target_dirs(
    root_path: Path,
    fallback_check: FallbackChecker | None = None,
    *,
    mount_check: MountCheck = mount_reason,
) -> DiscoveryScan:
    """Discover Cargo build-output directories and any inspection failures.

    A directory is reported when it is marked as a disposable cache, or when it
    carries the layout Cargo writes. Every other candidate is recorded as an
    omission with a fixed reason, so a small result can be distinguished from a
    scan that declined what it found. Traversal errors are counted instead of
    ignored, so a caller that deletes can first establish that the walk
    encountered no counted inspection failure. The walk skips deliberately
    excluded directories and stops below accepted targets, as
    :attr:`DiscoveryScan.complete` records.

    A directory holding ``.rustc_info.json`` but no Cargo profile is still
    descended into: the evidence may belong to a parent that wraps a real
    build, and refusing to look would hide it.

    A directory either rule accepts is still omitted when something is mounted
    at or below it, or when that cannot be established. It is not descended
    into, so nothing inside it is offered on its own.

    Parameters
    ----------
    root_path : Path
        Root directory searched for build-output directories.
    fallback_check : FallbackChecker | None, default=None
        Independent-evidence fallback for candidates the base rule declined, or
        ``None`` to apply the base rule alone.
    mount_check : MountCheck, default=mount_reason
        Answers whether anything is mounted at or below an accepted directory.

    Returns
    -------
    DiscoveryScan
        The discovered targets, the declined candidates, the number of paths
        that vanished, and the number of failed inspections. ``failures`` counts
        the scan's own traversal and candidate inspections that failed; optional
        fallback evidence that cannot be inspected declines the candidate with a
        ``fallback-unreadable`` omission instead, so ``complete`` can be true
        while such an omission is present and callers can inspect
        ``scan.omissions`` for that reason.
        Only a complete scan's target list may drive deletion.
    """
    targets: list[Path] = []
    omissions: list[Omission] = []
    base_accepted: set[Path] = set()
    leftovers: list[Path] = []
    errors = ScanErrors(root_path)

    for here, dirs, files in walk_outside_holdings(
        root_path, errors.record, leftovers.append
    ):
        if here != root_path and is_candidate(here.name, files):
            try:
                reason, by_base, is_output = judge(
                    here, (dirs, files), (fallback_check, mount_check)
                )
            except OSError as error:
                errors.record(error)
            else:
                # A judgement about a directory that has since gone is void.
                if errors.gone(here):
                    dirs.clear()
                    continue
                if reason is None:
                    targets.append(here)
                    base_accepted.update((here,) if by_base else ())
                else:
                    omissions.append(Omission(here, reason))
                if is_output:
                    dirs.clear()
        linked, linked_failures = linked_candidates(here, dirs)
        omissions.extend(linked)
        errors.unclassed(linked_failures)
        dirs[:] = [dirname for dirname in dirs if not should_skip_dir(dirname)]
    errors.close()
    return DiscoveryScan(
        tuple(targets),
        len(errors.causes),
        tuple(omissions),
        frozenset(base_accepted),
        tuple(leftovers),
        errors.vanished,
        tuple(errors.causes),
    )
