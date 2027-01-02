"""Hold each selected root to its name while it is walked, and say what failed.

The checks here are moments, not a lock. A selected name is looked at before its
walk, after it, and once every root has been walked. A redirect that one of
those looks sees discards what the walk reported and fails the sweep; one that
is made and undone between two looks is not detected.
"""

import collections
import stat
import typing as typ

from rust_cleanup import discovery
from rust_cleanup.root_coverage import RootFault

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.reclaim import MountCheck

    type RootCheck = cabc.Callable[[Path], RootFault | None]


def _mode(path: Path) -> int | RootFault:
    """Look at one name itself, keeping absence apart from a failed look.

    Returns
    -------
    int | RootFault
        The name's mode, ``missing`` when nothing can be there, or
        ``uninspectable`` when the filesystem would not say.
    """
    try:
        return path.lstat().st_mode
    except FileNotFoundError, NotADirectoryError:
        return RootFault.MISSING
    except OSError, RuntimeError:
        return RootFault.UNINSPECTABLE


def _is_link(mode: int | RootFault) -> bool:
    """Whether a look found a symbolic link.

    Returns
    -------
    bool
        ``False`` also when the look found nothing or failed.
    """
    return not isinstance(mode, RootFault) and stat.S_ISLNK(mode)


def root_fault(root: Path) -> RootFault | None:
    """Say why a selected name no longer leads to itself, if it does not.

    Parameters
    ----------
    root : pathlib.Path
        Canonical name fixed at selection.

    Returns
    -------
    RootFault | None
        ``None`` when the name is a directory reached through no link at the
        moment of asking. Otherwise the root is a link, one of its parents is,
        the name or a parent could not be inspected, or the root is gone:
        removed, or replaced by something else. A link that was seen is named
        even when another look failed.

    Examples
    --------
    >>> str(root_fault(Path("/nonexistent")))
    'missing'
    """
    own = _mode(root)
    if _is_link(own):
        return RootFault.REDIRECTED
    above = [_mode(parent) for parent in root.parents]
    if any(_is_link(mode) for mode in above):
        return RootFault.PARENT_LINKED
    seen = {own, *above}
    if RootFault.UNINSPECTABLE in seen:
        return RootFault.UNINSPECTABLE
    if isinstance(own, RootFault) or RootFault.MISSING in above:
        return RootFault.MISSING
    return None if stat.S_ISDIR(own) else RootFault.MISSING


def _discarded(
    root: Path, scan: discovery.DiscoveryScan, fault: RootFault
) -> discovery.DiscoveryScan:
    """Replace a walk through a changed name with one failure.

    Returns
    -------
    discovery.DiscoveryScan
        No observation of the tree, the walk's own failures, and one more.
    """
    cause = "missing" if fault is RootFault.MISSING else "other"
    causes = scan.causes + collections.Counter((cause,))
    return discovery.DiscoveryScan(
        (), scan.failures + 1, causes=causes, root_faults=((root, fault),)
    )


def check_name(
    root: Path, scan: discovery.DiscoveryScan, check: RootCheck
) -> discovery.DiscoveryScan:
    """Discard observations if the name is seen not to lead to itself.

    Parameters
    ----------
    root : pathlib.Path
        Canonical name fixed at selection.
    scan : discovery.DiscoveryScan
        What walking the name observed.
    check : RootCheck
        Looks at the name as it is now.

    Returns
    -------
    discovery.DiscoveryScan
        ``scan`` while the check passes, which says nothing about the time
        between checks. Otherwise no candidates and one failure more.
    """
    fault = check(root)
    return scan if fault is None else _discarded(root, scan, fault)


def checked_scan(
    root: Path,
    fallback: discovery.FallbackChecker | None,
    mount: MountCheck,
    check: RootCheck,
) -> discovery.DiscoveryScan:
    """Check a selected name on both sides of its walk.

    Parameters
    ----------
    root : pathlib.Path
        Canonical name fixed at selection.
    fallback : discovery.FallbackChecker | None
        Fallback applied to declined candidates.
    mount : MountCheck
        Answers whether anything is mounted at or below a directory.
    check : RootCheck
        Looks at the name as it is now.

    Returns
    -------
    discovery.DiscoveryScan
        A failed scan without candidates if, for example, a parent became a
        link before or during the walk and was still one at the next check.
    """
    fault = check(root)
    if fault is not None:
        return _discarded(root, discovery.DiscoveryScan((), 0), fault)
    scan = discovery.scan_target_dirs(root, fallback, mount_check=mount)
    return check_name(root, scan, check)


def walk_faults(
    root: Path, scan: discovery.DiscoveryScan
) -> tuple[tuple[Path, RootFault], ...]:
    """Name the reason a root's walk did not complete.

    Parameters
    ----------
    root : pathlib.Path
        Root that was walked.
    scan : discovery.DiscoveryScan
        What its walk and name checks observed.

    Returns
    -------
    tuple[tuple[pathlib.Path, RootFault], ...]
        Nothing for a complete walk; otherwise the root with the fault its name
        showed, or ``walk-failed`` when only inspections inside it failed.

    Examples
    --------
    >>> walk_faults(Path("/a"), discovery.DiscoveryScan((), 0))
    ()
    """
    if scan.complete:
        return ()
    return scan.root_faults or ((root, RootFault.WALK_FAILED),)


def combined(
    observed: cabc.Sequence[tuple[Path, discovery.DiscoveryScan]],
) -> discovery.DiscoveryScan:
    """Add up the checked walks of every root.

    Parameters
    ----------
    observed : collections.abc.Sequence[tuple[pathlib.Path, DiscoveryScan]]
        Each root with what its walk and name checks observed.

    Returns
    -------
    discovery.DiscoveryScan
        One result for all the roots.
    """
    targets: list[Path] = []
    omissions: list[discovery.Omission] = []
    base_accepted: set[Path] = set()
    leftovers: list[Path] = []
    causes: collections.Counter[str] = collections.Counter()
    faults: list[tuple[Path, RootFault]] = []
    vanished = scanned_roots = 0
    for root, scan in observed:
        targets.extend(scan.targets)
        omissions.extend(scan.omissions)
        vanished += scan.vanished
        causes.update(scan.causes)
        faults.extend(walk_faults(root, scan))
        # A holding root is reported without entering it or failing inspection.
        if scan.complete and root not in scan.leftovers:
            scanned_roots += 1
        base_accepted |= scan.base_accepted
        leftovers.extend(scan.leftovers)
    return discovery.DiscoveryScan(
        tuple(targets),
        sum(scan.failures for _, scan in observed),
        tuple(omissions),
        frozenset(base_accepted),
        tuple(leftovers),
        vanished,
        causes,
        failed_roots=len(faults),
        scanned_roots=scanned_roots,
        root_faults=tuple(faults),
    )
