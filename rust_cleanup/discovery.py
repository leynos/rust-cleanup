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

:func:`decline_reason` and :func:`is_cache_dir` stay here, beside the scan whose
rule they re-apply: callers, the sweep's re-check before deletion among them,
and the package's exports take them from this module.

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

import collections
import dataclasses
import typing as typ

from rust_cleanup import cargo_layout
from rust_cleanup.activity import ActivityInspection, inspect_activity, newest_mtime
from rust_cleanup.candidates import (
    apply_fallback,
    is_candidate,
    judge,
    record_and_judge_again,
)
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.fallback import FallbackChecker, fallback_check
from rust_cleanup.holding import listed_outside_holdings, walk_outside_holdings
from rust_cleanup.mount_probe import mount_reason
from rust_cleanup.omissions import TARGET_DIR, Omission, linked_candidates
from rust_cleanup.scan_errors import REAL_PROBES, list_root
from rust_cleanup.scan_tally import ScanTally

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.reclaim import MountCheck
    from rust_cleanup.scan_errors import Probes
    from rust_cleanup.root_coverage import RootFault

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
    causes : collections.Counter[str]
        The failures counted by class, such as ``denied``, without paths.
    scanned_roots : int
        Completed root walks, excluding holding directories left unentered.
    failed_roots : int
        In a combined scan, how many individual walks failed.
    root_faults : tuple[tuple[pathlib.Path, RootFault], ...]
        The selected roots not completely walked, each with its reason.
    """

    targets: tuple[Path, ...]
    failures: int = 0
    omissions: tuple[Omission, ...] = ()
    base_accepted: frozenset[Path] = frozenset()
    leftovers: tuple[Path, ...] = ()
    vanished: int = 0
    causes: collections.Counter[str] = dataclasses.field(
        default_factory=collections.Counter
    )
    failed_roots: int = 0
    scanned_roots: int = 0
    root_faults: tuple[tuple[Path, RootFault], ...] = ()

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


@dataclasses.dataclass(slots=True)
class _Found:
    """What the walk of one root has gathered so far."""

    targets: list[Path] = dataclasses.field(default_factory=list)
    omissions: list[Omission] = dataclasses.field(default_factory=list)
    base_accepted: set[Path] = dataclasses.field(default_factory=set)
    leftovers: list[Path] = dataclasses.field(default_factory=list)

    def add(self, here: Path, verdict: tuple[str | None, bool, bool]) -> bool:
        """File one judged candidate as a target or as an omission.

        Returns
        -------
        bool
            Whether it is build output, which the walk does not descend into.
        """
        reason, by_base, is_output = verdict
        if reason is None:
            self.targets.append(here)
            self.base_accepted.update((here,) if by_base else ())
        else:
            self.omissions.append(Omission(here, reason))
        return is_output

    def relist(self, here: Path, errors: ScanTally) -> tuple[list[str], list[str]]:
        """List ``here`` again, keeping any holding directory met.

        Returns
        -------
        tuple[list[str], list[str]]
            Its directory and file names as they are now.

        Raises
        ------
        OSError
            If ``here`` cannot be listed.
        """  # ruff: ignore[extraneous-docstring-exception] - the listing raises it.

        def leftover(path: Path) -> None:
            """Keep a holding directory the walk had not reported."""
            if path not in self.leftovers:
                self.leftovers.append(path)

        return listed_outside_holdings(here, errors.probe_and_record, leftover)


def _judge_present(
    here: Path,
    listed: tuple[list[str], list[str]],
    checks: tuple[FallbackChecker | None, MountCheck],
    walk: tuple[_Found, ScanTally],
) -> tuple[tuple[str | None, bool, bool] | None, tuple[list[str], list[str]]]:
    """Judge a candidate, dropping it if it has gone or cannot be judged.

    A candidate that is still there after losing a path inside it is listed and
    judged once more, so that what it holds now is not passed over.

    The walk's lists are not changed here: the listing judged is returned for
    the walk to act on.

    Returns
    -------
    tuple[tuple[str | None, bool, bool] | None, tuple[list[str], list[str]]]
        What :func:`rust_cleanup.candidates.judge` answered, or ``None`` when
        the failure or the loss has been recorded instead; and the directory
        and file names last listed.
    """
    found, errors = walk
    for last in (False, True):
        try:
            if last:
                listed = found.relist(here, errors)
            verdict = judge(here, listed, checks)
        except OSError as error:
            if record_and_judge_again(error, here, errors, last=last):
                continue
        else:
            # A judgement about a directory that may have gone is void.
            if not errors.probe_and_count_if_gone(here):
                return verdict, listed
        break
    return None, listed


def scan_target_dirs(
    root_path: Path,
    fallback_check: FallbackChecker | None = None,
    *,
    mount_check: MountCheck = mount_reason,
    probes: Probes = REAL_PROBES,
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
    probes : Probes, default=REAL_PROBES
        Asks which directory the root is, and whether a path is still there.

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
    found = _Found()
    errors = ScanTally(list_root(root_path, probes.identify), probes)

    for here, dirs, files in walk_outside_holdings(
        root_path, errors.probe_and_record, found.leftovers.append
    ):
        if here != root_path and is_candidate(here.name, files):
            checks = (fallback_check, mount_check)
            verdict, listed = _judge_present(
                here, (dirs, files), checks, (found, errors)
            )
            dirs[:], files[:] = listed
            # A dropped candidate is not descended into: nothing inside
            # something that could not be judged is offered on its own.
            if verdict is None or found.add(here, verdict):
                dirs.clear()
        linked = linked_candidates(here, dirs)
        for error in linked.errors:
            errors.probe_and_record(error)
        found.omissions.extend(linked.omissions)
        dirs[:] = [
            dirname
            for dirname in dirs
            if dirname not in linked.unasked and not should_skip_dir(dirname)
        ]
    errors.close()
    return DiscoveryScan(
        tuple(found.targets),
        errors.causes.total(),
        tuple(found.omissions),
        frozenset(found.base_accepted),
        tuple(found.leftovers),
        errors.vanished,
        errors.causes,
    )
