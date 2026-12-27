"""One bounded walk that gathers the fallback's facts about a candidate.

The fallback decision in :mod:`rust_cleanup.fallback` needs four kinds of fact
about a partially cleaned directory: Git's view of it, whether a veto applies,
and which validated artefact families it holds. This module collects them in a
single traversal so the expensive part happens once.

A directory is treated as a Cargo *profile* when it directly holds one of the
containers Cargo writes there (``.fingerprint``, ``deps``, ``incremental``).
That shape is what makes content validation possible, so the walk finds
profiles by shape rather than by name and never needs to know Cargo's profile
names, default or custom.

The walk is bounded in two ways. It stops the moment a veto is found, because
the candidate is declined and further evidence is irrelevant. And it stops
after :data:`MAX_ENTRIES` entries, so a pathological tree cannot make one sweep
unbounded; reaching the budget records an unreadable result, which declines the
candidate.
"""

import dataclasses
import functools
import os
import stat
import typing as typ

from rust_cleanup import cargo_artefacts
from rust_cleanup.bounded_reads import DISCARD, Entry, ReadNotices, scan_entries
from rust_cleanup.fallback import (
    GIT_IGNORED,
    FallbackObservation,
    decline,
    veto_reason,
)
from rust_cleanup.fallback_git import git_view
from rust_cleanup.git_evidence import GitOwnership, git_ownership
from rust_cleanup.holding import is_holding
from rust_cleanup.provenance import revalidate

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.provenance_store import ProvenanceStore

# A partially cleaned target is still a build directory. A tree this large is
# declined rather than surveyed, which bounds the work one candidate can cost.
MAX_ENTRIES = 250_000

# Names that mark a source checkout. A partial cleanup never writes these.
SOURCE_MARKERS = frozenset({"Cargo.toml", "Cargo.lock"})

# Names that mark repository metadata for any supported version-control system.
REPOSITORY_MARKERS = frozenset({".git", ".hg", ".svn", ".bzr"})

# Containers Cargo writes directly inside a profile. Holding one of these is
# what makes a directory a profile position worth validating.
PROFILE_CONTAINERS = frozenset({".fingerprint", "deps", "incremental"})


@dataclasses.dataclass(slots=True)
class _Survey:
    """Mutable accumulator for one walk.

    Turned into an immutable :class:`~rust_cleanup.fallback.FallbackObservation`
    once the walk finishes.
    """

    has_source_marker: bool = False
    has_repository: bool = False
    has_symlink: bool = False
    has_cross_device: bool = False
    unreadable: bool = False
    families: set[str] = dataclasses.field(default_factory=set)
    entries: int = 0
    notices: ReadNotices = dataclasses.field(kw_only=True)

    @property
    def vetoed(self) -> bool:
        """Whether a veto already decides the candidate.

        Returns
        -------
        bool
            Whether any structural veto has been observed, or the entry budget
            was exhausted.
        """
        return (
            self.has_source_marker
            or self.has_repository
            or self.has_symlink
            or self.has_cross_device
            or self.unreadable
            or self.entries > MAX_ENTRIES
        )


def _record_names(names: set[str], accumulator: _Survey) -> None:
    """Record the vetoes implied by a directory's child names."""
    if not SOURCE_MARKERS.isdisjoint(names):
        accumulator.has_source_marker = True
    if not REPOSITORY_MARKERS.isdisjoint(names):
        accumulator.has_repository = True
    if accumulator.entries > MAX_ENTRIES:
        accumulator.unreadable = True


def _record_families(directory: Path, names: set[str], survey: _Survey) -> None:
    """Add the validated artefact families a profile position supplies.

    A container that exists but cannot be listed means part of the profile was
    never seen. The candidate is declined as unreadable rather than failing the
    whole scan, because the fallback is optional evidence: declining one
    directory must not refuse cleanup everywhere else on the host.
    """
    if PROFILE_CONTAINERS.isdisjoint(names):
        return
    try:
        survey.families.update(
            cargo_artefacts.profile_families(directory, notices=survey.notices)
        )
    except OSError:
        survey.unreadable = True


def _entry_device(child: Path, device: int, survey: _Survey) -> bool:
    """Compare one entry's device with the candidate's, recording a failure.

    A bind mount can make even a regular file live on another device, so every
    entry is checked rather than only directories. An entry that cannot be
    inspected is an unreadable tree, not evidence of a foreign device.

    Returns
    -------
    bool
        Whether the entry is on a device different from ``device``.
    """
    try:
        return os.lstat(child).st_dev != device
    except OSError:
        survey.unreadable = True
        return False


def _walk(root: Path, device: int, survey: _Survey) -> None:
    """Classify every directory below ``root`` with an explicit work stack.

    A work stack, rather than recursive descent, keeps many nested directories
    below the entry budget from raising ``RecursionError``.

    Parameters
    ----------
    root : pathlib.Path
        Candidate root being surveyed.
    device : int
        Device the candidate lives on, compared against every directory.
    survey : _Survey
        Accumulator receiving the facts, including failures.
    """
    pending = [root]
    while pending and not survey.vetoed:
        directory = pending.pop()
        # Ask for one more than the remaining budget: if the directory holds
        # more, the walk records an unreadable result rather than enumerating
        # millions of children it will never inspect.
        remaining = MAX_ENTRIES - survey.entries
        try:
            entries = scan_entries(directory, limit=remaining + 1)
        except OSError:
            survey.unreadable = True
            return
        survey.entries += len(entries)
        if survey.entries > MAX_ENTRIES:
            survey.unreadable = True
            return
        names = {entry.name for entry in entries}
        _record_names(names, survey)
        if survey.vetoed:
            return
        _record_families(directory, names, survey)
        below = _child_directories(directory, entries, device, survey)
        if below is None:
            return
        pending.extend(below)


def _child_directories(
    directory: Path, entries: tuple[Entry, ...], device: int, survey: _Survey
) -> list[Path] | None:
    """Return the plain child directories to survey next.

    A symbolic link or a cross-device directory sets the matching veto and
    stops the walk, because the candidate is already declined.

    Returns
    -------
    list[pathlib.Path] | None
        The child directories to visit, or ``None`` when a veto ended the walk.
    """
    below: list[Path] = []
    for entry in entries:
        if entry.is_symlink:
            survey.has_symlink = True
            return None
        child = directory / entry.name
        if _entry_device(child, device, survey):
            survey.has_cross_device = True
            return None
        if survey.unreadable:
            return None
        try:
            if entry.is_dir and not is_holding(child, survey.notices.renewed):
                below.append(child)
        except OSError:
            survey.unreadable = True
            return None
    return below


def _device_of(path: Path, survey: _Survey) -> int:
    """Return the device the candidate lives on, setting a root veto if needed.

    A candidate that is itself a symbolic link is recorded as the symlink veto
    rather than walked: discovery refuses link candidates before the fallback
    runs, but a direct caller of :func:`survey` must get the same refusal, or a
    record for the link target could admit a directory the base rule refuses.

    Returns
    -------
    int
        The candidate's device number, or ``-1`` when it cannot be read, so
        every descendant compares unequal and the cross-device veto applies.
    """
    try:
        status = os.lstat(path)
    except OSError:
        survey.unreadable = True
        return -1
    if stat.S_ISLNK(status.st_mode):
        survey.has_symlink = True
        return -1
    return status.st_dev


def _record_matched(path: Path, records: ProvenanceStore | None) -> bool:
    """Report whether a stored record still describes ``path``.

    A record supplements live evidence; it never replaces the Git, veto, or
    minimum-family checks. It is therefore read only after the walk has
    established that no veto applies.

    Returns
    -------
    bool
        Whether a record exists and revalidates against the live directory.
    """
    if records is None:
        return False
    try:
        return revalidate(records.read(path), path).matched
    except OSError:
        return False


def survey(
    path: Path,
    *,
    ownership: GitOwnership | None = None,
    records: ProvenanceStore | None = None,
    notices: ReadNotices,
) -> FallbackObservation:
    """Gather every fact the fallback decision needs about ``path``.

    Parameters
    ----------
    path : pathlib.Path
        Candidate directory the base classifier declined.
    ownership : GitOwnership | None, default=None
        Git query adapter. ``None`` uses the real Git-backed one.
    records : ProvenanceStore | None, default=None
        Provenance store consulted for a revalidated record, or ``None`` when
        no record may supplement the live evidence.
    notices : ReadNotices
        Told of each fingerprint record that needed a plain open, or went
        unread.

    Returns
    -------
    FallbackObservation
        Git's view, every veto observed, the validated families, and whether a
        record still matched.

    Examples
    --------
    >>> from pathlib import Path
    >>> observation = survey(Path("/nonexistent/candidate"), notices=DISCARD)
    >>> observation.git
    'absent'
    """
    accumulator = _Survey(notices=notices)
    device = _device_of(path, accumulator)
    if not accumulator.unreadable:
        _walk(path, device, accumulator)
    matched = not accumulator.vetoed and _record_matched(path, records)
    evidence_units = len(accumulator.families) + int(matched)
    query = git_ownership if ownership is None else ownership
    return FallbackObservation(
        git=git_view(
            path, vetoed=accumulator.vetoed, units=evidence_units, query=query
        ),
        has_source_marker=accumulator.has_source_marker,
        has_repository=accumulator.has_repository,
        has_symlink=accumulator.has_symlink,
        has_cross_device=accumulator.has_cross_device,
        unreadable=accumulator.unreadable,
        families=frozenset(accumulator.families),
        record_matched=matched,
    )


def checker_for(
    store: ProvenanceStore | None,
    *,
    on_normal_read: cabc.Callable[[Path], object],
    on_unread_file: cabc.Callable[[Path, Path], object],
) -> FallbackChecker:
    """Return a fallback checker that consults ``store`` for a record.

    The returned callable has the :class:`rust_cleanup.discovery.FallbackChecker`
    shape, so the sweep can inject it in place of the record-free default.

    Parameters
    ----------
    store : ProvenanceStore | None
        Store consulted for a revalidated record, or ``None`` to apply the
        live-evidence rule alone.
    on_normal_read : collections.abc.Callable[[Path], object]
        Given a candidate when a file of it, of any of the three families,
        needed a plain open, which can renew its access time, so that its age
        evidence can be reported as unavailable.
    on_unread_file : collections.abc.Callable[[Path, Path], object]
        Given a candidate and a file of it, of any of the three families, that
        could not be read, for a reason other than a refused ``O_NOATIME``.

    Returns
    -------
    FallbackChecker
        A callable accepting a candidate and returning its decline token.
    """

    def check(path: Path) -> str | None:
        """Apply the fallback rule, letting a matched record count once.

        Returns
        -------
        str | None
            ``None`` when accepted, otherwise the decline token.
        """
        notices = ReadNotices(
            renewed=functools.partial(on_normal_read, path),
            unread=functools.partial(on_unread_file, path),
        )
        return decline(survey(path, records=store, notices=notices))

    return check


def structural_veto(path: Path) -> str | None:
    """Return the tree-shape veto for ``path``, ignoring the evidence count.

    Reclamation re-applies discovery's rule immediately before deletion. The
    base classifier checks only the direct children for source markers, so a
    candidate that gained a cache marker and a *nested* manifest would be
    accepted by the base rule alone. This walk applies the same recursive vetoes
    the fallback uses, without the family minimum, so a nested checkout is
    refused whichever route admitted the candidate.

    Returns
    -------
    str | None
        The veto token, or ``None`` when no structural veto applies.
    """
    # The walk reads records only in passing, and none can change the veto, so
    # an unread one is not reported.
    accumulator = _Survey(notices=DISCARD)
    device = _device_of(path, accumulator)
    if not accumulator.unreadable:
        _walk(path, device, accumulator)
    return veto_reason(
        FallbackObservation(
            git=GIT_IGNORED,
            has_source_marker=accumulator.has_source_marker,
            has_repository=accumulator.has_repository,
            has_symlink=accumulator.has_symlink,
            has_cross_device=accumulator.has_cross_device,
            unreadable=accumulator.unreadable,
        )
    )
