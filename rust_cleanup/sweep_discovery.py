"""Discovery and identification for a multi-root sweep.

A sweep may scan several roots, and the same build output can be reachable
through more than one of them. These helpers keep that aggregation and its
de-duplication out of :mod:`rust_cleanup.sweep`, which stays responsible for
sequencing decisions and reclamation rather than for walking directories or
identifying mounts.
"""

import collections
import dataclasses
import typing as typ

from rust_cleanup import discovery, provenance
from rust_cleanup.filesystem import (
    UNRESOLVED_INSPECTION,
    ResolvedTarget,
    resolve_target,
)
from rust_cleanup.mount_probe import mount_reason
from rust_cleanup.reclaim import ScopeStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.filesystem import IdentityGetter
    from rust_cleanup.reclaim import MountCheck

    type StableRoot = cabc.Callable[[Path], bool]

# A discovered path whose canonical form leaves every effective root. Reported
# rather than silently dropped, so a root replaced or redirected mid-scan is
# visible in the same list as any other declined candidate.
OMIT_OUTSIDE_ROOT = "outside-root"

# Resolving a path can fail on a symlink loop (``RuntimeError``) or on an
# unreadable filesystem (``OSError``). Both leave the question unanswered, which
# protects the candidate rather than letting the failure escape the sweep.
_RESOLUTION_FAILURES = (OSError, RuntimeError)


def _stable_root(root: Path) -> bool:
    """Check the original name, for example before accepting a second walk.

    Returns
    -------
    bool
        False for a missing directory or a parent redirected by a link.
    """
    return provenance.resolve_strict(root) == root and root.is_dir()


def _checked_scan(
    root: Path,
    fallback: discovery.FallbackChecker | None,
    mount: MountCheck,
    stable: StableRoot,
) -> discovery.DiscoveryScan:
    """Keep a selected name authoritative on both sides of its walk.

    Returns
    -------
    discovery.DiscoveryScan
        A failed scan without candidates if, for example, a parent became a link.
    """
    if not stable(root):
        return discovery.DiscoveryScan((), failures=1)
    scan = discovery.scan_target_dirs(root, fallback, mount_check=mount)
    return _check_name(root, scan, stable)


def _check_name(
    root: Path, scan: discovery.DiscoveryScan, stable: StableRoot
) -> discovery.DiscoveryScan:
    """Discard observations reached through a redirected directory.

    Returns
    -------
    discovery.DiscoveryScan
        Preserve existing inspection failures if the root disappears as well.
    """
    if stable(root):
        return scan
    return discovery.DiscoveryScan((), failures=scan.failures + 1)


def scan_roots(
    roots: cabc.Sequence[Path],
    fallback_check: discovery.FallbackChecker | None = None,
    *,
    mount_check: MountCheck = mount_reason,
    stable: StableRoot = _stable_root,
) -> discovery.DiscoveryScan:
    """Scan every effective root, aggregating targets, omissions, and failures.

    Absent defaults are excluded during selection. Losing an effective root
    before or during discovery makes the combined scan incomplete.

    Parameters
    ----------
    roots : collections.abc.Sequence[pathlib.Path]
        Effective scan roots to walk.
    fallback_check : discovery.FallbackChecker | None, default=None
        Independent-evidence fallback applied to each declined candidate, or
        ``None`` to apply the base rule alone.
    mount_check : MountCheck, default=mount_reason
        Answers whether anything is mounted at or below an accepted directory.
    stable : StableRoot, default=_stable_root
        Check the selected name before and after each walk and at aggregation.

    Returns
    -------
    discovery.DiscoveryScan
        The combined targets, declined candidates, and failed inspections.

    Examples
    --------
    >>> scan_roots(()).targets
    ()
    """
    targets: list[Path] = []
    omissions: list[discovery.Omission] = []
    base_accepted: set[Path] = set()
    leftovers: list[Path] = []
    failures = vanished = failed_roots = scanned_roots = 0
    causes: collections.Counter[str] = collections.Counter()
    # A later walk can invalidate an earlier root. Check again as a set
    # before crediting any complete walk, without another traversal.
    scans = [_checked_scan(root, fallback_check, mount_check, stable) for root in roots]
    for root, observed in zip(roots, scans, strict=True):
        scan = _check_name(root, observed, stable) if observed.complete else observed
        targets.extend(scan.targets)
        omissions.extend(scan.omissions)
        failures += scan.failures
        vanished += scan.vanished
        causes.update(scan.causes)
        # A holding root is reported without entering it or failing inspection.
        if not scan.complete:
            failed_roots += 1
        elif root not in scan.leftovers:
            scanned_roots += 1
        base_accepted |= scan.base_accepted
        leftovers.extend(scan.leftovers)
    return discovery.DiscoveryScan(
        tuple(targets),
        failures,
        tuple(omissions),
        frozenset(base_accepted),
        tuple(leftovers),
        vanished,
        causes,
        failed_roots=failed_roots,
        scanned_roots=scanned_roots,
    )


def veto_exempt_targets(scan: discovery.DiscoveryScan) -> frozenset[Path]:
    """Return the canonical paths the fallback's vetoes do not apply to.

    Only a target the base rule accepted is exempt. A canonical path that a
    fallback admission also reaches is left out, so a doubtful directory keeps
    its vetoes, as does any path not named here.

    Parameters
    ----------
    scan : discovery.DiscoveryScan
        Scan whose targets are about to be identified.

    Returns
    -------
    frozenset[pathlib.Path]
        Canonical paths of the exempt targets.

    Examples
    --------
    >>> veto_exempt_targets(discovery.DiscoveryScan((), 0))
    frozenset()
    """
    # Never transfer a base admission to the destination of a new link.
    admitted = {
        provenance.resolve_strict(path)
        for path in scan.targets
        if path not in scan.base_accepted
    }
    return scan.base_accepted.difference(admitted)


def within_roots(path: Path, roots: cabc.Sequence[Path]) -> bool:
    """Return whether a canonical path still lies inside a canonical root.

    Discovery never follows a symbolic link, but a directory can be replaced
    between the walk and the deletion, including a scan root or its parent.
    Re-checking containment against the canonical roots keeps the outermost
    selection authoritative.

    Parameters
    ----------
    path : pathlib.Path
        Canonical candidate path.
    roots : collections.abc.Sequence[pathlib.Path]
        Canonical effective roots.

    Returns
    -------
    bool
        Whether ``path`` is one of the roots or lies below one.

    Examples
    --------
    >>> within_roots(Path("/a/b"), (Path("/a"),))
    True
    >>> within_roots(Path("/c"), (Path("/a"),))
    False
    """
    return any(path == root or path.is_relative_to(root) for root in roots)


@dataclasses.dataclass(frozen=True, slots=True)
class FilesystemScopeResolver:
    """Classify a candidate's live scope through filesystem reads.

    The reclaimer makes the protection decision; this adapter answers the two
    live questions it cannot answer itself: whether the planned directory has
    been replaced by a symbolic link or can no longer be resolved, and whether
    its canonical path still lies inside an effective root.

    Attributes
    ----------
    contains : collections.abc.Callable
        Containment predicate applied to the canonical path; defaults to
        :func:`within_roots`.
    """

    contains: cabc.Callable[[Path, cabc.Sequence[Path]], bool] = within_roots

    def __call__(self, path: Path, roots: cabc.Sequence[Path]) -> ScopeStatus:
        """Return whether ``path`` is still the planned directory in scope.

        Parameters
        ----------
        path : pathlib.Path
            Candidate path recorded by discovery.
        roots : collections.abc.Sequence[pathlib.Path]
            Canonical effective roots.

        Returns
        -------
        ScopeStatus
            ``IN_SCOPE`` only when the path resolves to itself inside a root;
            a link, an unresolvable path, and an escaped path are distinguished
            so the policy can record which fact protected the candidate.
        """
        try:
            if path.is_symlink():
                return ScopeStatus.LINK
            resolved = path.resolve(strict=True)
        except _RESOLUTION_FAILURES:
            return ScopeStatus.UNRESOLVABLE
        if resolved != path or not self.contains(resolved, roots):
            return ScopeStatus.OUTSIDE_ROOTS
        return ScopeStatus.IN_SCOPE


def confine_targets(
    targets: cabc.Iterable[Path], roots: cabc.Sequence[Path]
) -> tuple[list[Path], list[discovery.Omission]]:
    """Split discovered paths into canonical in-root targets and omissions.

    Discovery never follows a symbolic link, but a directory can be replaced
    between the walk and the deletion, including a scan root or its parent.
    Re-checking containment against the canonical roots keeps the outermost
    selection authoritative. A path that escapes is reported with a fixed
    reason rather than dropped, because a silently narrowed sweep looks
    exactly like one that found nothing.

    Parameters
    ----------
    targets : collections.abc.Iterable[pathlib.Path]
        Discovered target paths, in scan order.
    roots : collections.abc.Sequence[pathlib.Path]
        Canonical effective roots fixed at selection.

    Returns
    -------
    tuple[list[pathlib.Path], list[discovery.Omission]]
        The canonical in-root targets, and one omission per escaped path.

    Examples
    --------
    >>> targets, omissions = confine_targets((Path("/a/b"), Path("/c")), (Path("/a"),))
    >>> [str(path) for path in targets], [str(item.path) for item in omissions]
    (['/a/b'], ['/c'])
    """
    kept: list[Path] = []
    escaped: list[discovery.Omission] = []
    for target in targets:
        try:
            # Missing candidates get their specific diagnostic at identification.
            canonical = target.resolve(strict=False)
        except _RESOLUTION_FAILURES:
            escaped.append(discovery.Omission(target, UNRESOLVED_INSPECTION))
            continue
        if canonical == target and within_roots(target, roots):
            kept.append(target)
        else:
            escaped.append(discovery.Omission(target, OMIT_OUTSIDE_ROOT))
    return kept, escaped


class UnresolvedTarget(typ.NamedTuple):
    """One discovered target that could not be identified.

    Attributes
    ----------
    path : pathlib.Path
        Discovered path that was preserved.
    reason : str
        Fixed reason: ``missing`` or ``inspection-failed``.
    """

    path: Path
    reason: str


def resolve_targets(
    targets: cabc.Iterable[Path],
    identity_getter: IdentityGetter,
) -> tuple[list[ResolvedTarget], tuple[UnresolvedTarget, ...]]:
    """Identify each discovered target, preserving the ones that fail.

    Canonicalization and mount identification belong to the injected identity
    adapter, so a target the sweep cannot identify is preserved rather than
    reaching the planner, and the fixed reason it was preserved travels back
    to the caller. Overlapping roots can report the same build output more
    than once, so a target already resolved under an earlier root is dropped
    here; de-duplication happens after canonicalization, which is what makes
    two names for one directory collapse to one candidate.

    Parameters
    ----------
    targets : collections.abc.Iterable[pathlib.Path]
        Discovered target directories, in scan order.
    identity_getter : rust_cleanup.filesystem.IdentityGetter
        Adapter that identifies the mounted filesystem backing a path.

    Returns
    -------
    tuple[list[ResolvedTarget], tuple[UnresolvedTarget, ...]]
        The identified targets, and one preserved path with its reason per
        target that could not be identified.

    Examples
    --------
    >>> targets, unresolved = resolve_targets((), lambda path: None)
    >>> targets, unresolved
    ([], ())
    """
    resolved: list[ResolvedTarget] = []
    seen: set[Path] = set()
    unresolved: list[UnresolvedTarget] = []
    for target_path in targets:
        resolution = resolve_target(target_path, identity_getter)
        if resolution.target is None or resolution.target.path != target_path:
            unresolved.append(
                UnresolvedTarget(
                    target_path, resolution.reason or UNRESOLVED_INSPECTION
                )
            )
            continue
        found = resolution.target
        if found.path in seen:
            continue
        seen.add(found.path)
        resolved.append(found)
    return resolved, tuple(unresolved)


def identify_in_roots(
    targets: cabc.Iterable[Path],
    roots: cabc.Sequence[Path],
    identity_getter: IdentityGetter,
    *,
    warn: cabc.Callable[[str], None],
) -> tuple[list[ResolvedTarget], list[UnresolvedTarget], list[discovery.Omission]]:
    """Identify each in-root target, preserving the ones that fail.

    This step writes nothing: the sweep enrols verified output after it. A
    target that resolves outside every effective root is returned as an
    omission instead of an error: the roots, not the walk, define what may be
    deleted, and an operator needs to see that something was excluded.

    Parameters
    ----------
    targets : collections.abc.Iterable[pathlib.Path]
        Discovered targets.
    roots : collections.abc.Sequence[pathlib.Path]
        Effective scan roots.
    identity_getter : IdentityGetter
        Names the filesystem of a target.
    warn : collections.abc.Callable[[str], None]
        Told once when any target cannot be identified.

    Returns
    -------
    tuple[list[ResolvedTarget], list[UnresolvedTarget], list[Omission]]
        The identified targets, the preserved targets with their reasons, and
        any target that escaped the effective roots.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.filesystem import filesystem_identity
    >>> found, unknown, escaped = identify_in_roots(
    ...     [Path("/elsewhere")], [Path("/srv")], filesystem_identity, warn=print
    ... )
    >>> found, unknown, [omission.reason for omission in escaped]
    ([], [], ['outside-root'])
    """
    kept, escaped = confine_targets(targets, roots)
    resolved, unresolved = resolve_targets(kept, identity_getter)
    if unresolved:
        warn("Warning: preserving a target; cannot identify its filesystem")
    return resolved, list(unresolved), escaped
