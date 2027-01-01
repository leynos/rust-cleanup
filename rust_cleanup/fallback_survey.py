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

from rust_cleanup import cargo_units
from rust_cleanup.bounded_reads import scan_entries
from rust_cleanup.fallback import (
    GIT_IGNORED,
    OMIT_FALLBACK_UNIT,
    FallbackObservation,
    decline,
    git_view,
    veto_reason,
)
from rust_cleanup.fallback_entries import child_directories
from rust_cleanup.fallback_git import QueryFailed, ask_git
from rust_cleanup.git_evidence import GitOwnership, git_ownership
from rust_cleanup.provenance import revalidate
from rust_cleanup.read_notices import DISCARD

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.provenance_store import ProvenanceStore
    from rust_cleanup.read_notices import ReadNotices, TargetNotices

# A partially cleaned target is still a build directory. A tree this large is
# declined rather than surveyed, which bounds the work one candidate can cost.
MAX_ENTRIES = 250_000

# Names that mark a source checkout. A partial cleanup never writes these.
SOURCE_MARKERS = frozenset({"Cargo.toml", "Cargo.lock"})

# Names that mark repository metadata for any supported version-control system.
REPOSITORY_MARKERS = frozenset({".git", ".hg", ".svn", ".bzr"})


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
    unrecognized_unit: bool = False
    families: set[str] = dataclasses.field(default_factory=set)
    entries: int = 0
    # A walk for the vetoes alone reads names, and no record.
    count_families: bool = True
    notices: TargetNotices = dataclasses.field(kw_only=True)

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

    def observation(self, git: str, *, matched: bool = False) -> FallbackObservation:
        """Freeze what has been gathered, with Git's answer.

        Returns
        -------
        FallbackObservation
            The facts the decision rule reads.
        """
        return FallbackObservation(
            git=git,
            has_source_marker=self.has_source_marker,
            has_repository=self.has_repository,
            has_symlink=self.has_symlink,
            has_cross_device=self.has_cross_device,
            unreadable=self.unreadable,
            families=frozenset(self.families),
            record_matched=matched,
            unrecognized_unit=self.unrecognized_unit,
        )


def _record_names(names: set[str], accumulator: _Survey) -> None:
    """Record the vetoes implied by a directory's child names."""
    if not SOURCE_MARKERS.isdisjoint(names):
        accumulator.has_source_marker = True
    if not REPOSITORY_MARKERS.isdisjoint(names):
        accumulator.has_repository = True
    if accumulator.entries > MAX_ENTRIES:
        accumulator.unreadable = True


def _record_evidence(directory: Path, names: set[str], survey: _Survey) -> None:
    """Add what a profile position supplies.

    A walk for the vetoes alone judges the shape of a per-unit ``build`` and
    reads no evidence file. A container that cannot be listed means part of the
    profile was never seen. The candidate is declined as unreadable, not the whole scan
    failed, because the fallback is optional evidence for one directory.
    """
    try:
        evidence = cargo_units.profile_evidence(
            directory,
            names,
            budget=MAX_ENTRIES - survey.entries,
            notices=survey.notices if survey.count_families else None,
        )
    except OSError:
        survey.unreadable = True
        return
    survey.families.update(evidence.families)
    survey.unrecognized_unit |= evidence.unrecognized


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
        judged = cargo_units.judged_names(directory.relative_to(root).parts, names)
        _record_evidence(directory, judged, survey)
        below = child_directories(directory, entries, device, survey)
        if below is None:
            return
        pending.extend(below)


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
    notices: TargetNotices,
) -> FallbackObservation:
    """Gather every fact the fallback decision needs about ``path``.

    Fingerprint records are opened with ``O_NOATIME``, so that reading them
    does not renew their access times, though a filesystem can accept the flag
    and ignore it. Where the flag is refused (``EPERM``), a plain open is tried,
    which can renew them; that open or the read can still fail. ``notices`` is
    told of the refusal.

    Parameters
    ----------
    path : pathlib.Path
        Candidate directory the base classifier declined.
    ownership : GitOwnership | None, default=None
        Git query adapter. ``None`` uses the real Git-backed one.
    records : ProvenanceStore | None, default=None
        Provenance store consulted for a revalidated record, or ``None`` when
        no record may supplement the live evidence.
    notices : TargetNotices
        Told of records and Git queries that gave less than asked.

    Returns
    -------
    FallbackObservation
        Git's view, every veto observed, the validated families, and whether a
        record still matched.

    Examples
    --------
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
    reporting = functools.partial(git_ownership, unanswered=notices.git_failed)
    query = reporting if ownership is None else ownership

    def ask() -> str | QueryFailed:
        """Ask Git, and note a failure to.

        Returns
        -------
        str | QueryFailed
            What :func:`~rust_cleanup.fallback_git.ask_git` gives.
        """
        answer = ask_git(path, query)
        if isinstance(answer, QueryFailed):
            notices.git_failed(answer.error)
        return answer

    refused = accumulator.vetoed or accumulator.unrecognized_unit
    git = git_view(ask, vetoed=refused, evidence_units=evidence_units)
    return accumulator.observation(git, matched=matched)


def checker_for(
    store: ProvenanceStore | None,
    *,
    notices: ReadNotices,
) -> FallbackChecker:
    """Return a fallback checker that consults ``store`` for a record.

    The returned callable has the :class:`rust_cleanup.discovery.FallbackChecker`
    shape, so the sweep can inject it in place of the record-free default.

    Parameters
    ----------
    store : ProvenanceStore | None
        Store consulted for a revalidated record, or ``None`` to apply the
        live-evidence rule alone.
    notices : ReadNotices
        Where each candidate's survey reports what it could not do.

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
        seen = notices.for_target(path)
        return decline(survey(path, records=store, notices=seen))

    return check


def structural_veto(path: Path) -> str | None:
    """Return the veto or unit refusal for ``path``, ignoring the evidence count.

    Reclamation re-applies discovery's rule immediately before deletion. The
    base classifier checks only the direct children for source markers, so a
    candidate that gained a cache marker and a *nested* manifest would be
    accepted by the base rule alone. This walk applies the same recursive vetoes
    the fallback uses, without the family minimum, so a nested checkout is
    refused whichever route admitted the candidate. An unrecognized per-unit
    ``build`` is refused too; the caller never asks about a directory the base
    rule accepted at discovery.

    Returns
    -------
    str | None
        The veto or refusal token, or ``None`` when neither applies.
    """
    # Vetoes and shape need names only: no record is read, so nothing is renewed.
    accumulator = _Survey(count_families=False, notices=DISCARD)
    device = _device_of(path, accumulator)
    if not accumulator.unreadable:
        _walk(path, device, accumulator)
    reason = veto_reason(accumulator.observation(GIT_IGNORED))
    if reason is None and accumulator.unrecognized_unit:
        return OMIT_FALLBACK_UNIT
    return reason
