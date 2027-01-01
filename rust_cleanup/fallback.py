"""Conservative fallback evidence for partially cleaned Cargo output.

The base classifier in :mod:`rust_cleanup.cargo_layout` needs the root metadata
and a profile name Cargo wrote. A partial cleanup can remove either while
leaving real build output, which is the coverage gap this rule closes. The rule
is deliberately narrow, and it is a *decision* over values rather than a
filesystem walk: :mod:`rust_cleanup.fallback_survey` collects the facts and
:mod:`rust_cleanup.discovery` applies the answer.

A candidate is accepted only when all of the following hold:

1. Git owns the enclosing repository, the candidate is ignored by it, and it
   contains no tracked file at any depth.
2. The tree holds no veto: no source manifest, no repository metadata, no
   symbolic link, no cross-device entry, and no uninspectable directory.
3. The tree carries at least :data:`rust_cleanup.cargo_artefacts.MINIMUM_FAMILIES`
   validated artefact families, one of which may be replaced by a matched
   provenance record.

Every refusal returns one fixed token from :data:`TOKENS`, in a documented
precedence, so an operator can tell which rule declined a directory and a test
can pin the reason without depending on a real build.
"""

import dataclasses
import typing as typ

from rust_cleanup.cargo_artefacts import MINIMUM_FAMILIES
from rust_cleanup.read_notices import DISCARD

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


# Fixed omission tokens. They are part of the operator-facing contract and of
# the local receipts, so they are stable and never carry a path.
OMIT_FALLBACK_GIT = "fallback-not-git-ignored"
OMIT_FALLBACK_TRACKED = "fallback-tracked-descendant"
OMIT_FALLBACK_SOURCE = "fallback-source-marker"
OMIT_FALLBACK_REPOSITORY = "fallback-repository"
OMIT_FALLBACK_SYMLINK = "fallback-symlink"
OMIT_FALLBACK_CROSS_DEVICE = "fallback-cross-device"
OMIT_FALLBACK_UNREADABLE = "fallback-unreadable"
OMIT_FALLBACK_FAMILIES = "fallback-insufficient-evidence"

# Every fallback token, so a caller can recognize one without importing each
# constant.
TOKENS = frozenset({
    OMIT_FALLBACK_CROSS_DEVICE,
    OMIT_FALLBACK_FAMILIES,
    OMIT_FALLBACK_GIT,
    OMIT_FALLBACK_REPOSITORY,
    OMIT_FALLBACK_SOURCE,
    OMIT_FALLBACK_SYMLINK,
    OMIT_FALLBACK_TRACKED,
    OMIT_FALLBACK_UNREADABLE,
})

# Git's view of the candidate. ``IGNORED`` means the repository ignores the
# candidate and no tracked file lies beneath it. ``OWNED`` means the candidate
# itself is tracked or holds a tracked file.
GIT_IGNORED = "ignored"
GIT_OWNED = "owned"
GIT_ABSENT = "absent"


@dataclasses.dataclass(frozen=True, slots=True)
class FallbackObservation:
    """The facts the fallback decision reads, gathered by a survey.

    Attributes
    ----------
    git : str
        One of :data:`GIT_IGNORED`, :data:`GIT_OWNED`, or :data:`GIT_ABSENT`.
    has_source_marker : bool
        Whether a ``Cargo.toml`` or ``Cargo.lock`` lies anywhere beneath the
        candidate.
    has_repository : bool
        Whether repository metadata (``.git``, ``.hg``, ``.svn``) lies beneath
        the candidate.
    has_symlink : bool
        Whether any symbolic link lies beneath the candidate.
    has_cross_device : bool
        Whether any entry beneath the candidate lives on another device.
    unreadable : bool
        Whether part of the tree could not be inspected, so it was not seen.
    families : frozenset[str]
        Validated Cargo artefact families found beneath the candidate.
    record_matched : bool
        Whether a provenance record was revalidated against this directory.
    """

    git: str
    has_source_marker: bool = False
    has_repository: bool = False
    has_symlink: bool = False
    has_cross_device: bool = False
    unreadable: bool = False
    families: frozenset[str] = frozenset()
    record_matched: bool = False

    @property
    def evidence_units(self) -> int:
        """Count of independent evidence units.

        Returns
        -------
        int
            One unit per validated family, plus one for a matched provenance
            record.
        """
        return len(self.families) + int(self.record_matched)


def veto_reason(observation: FallbackObservation) -> str | None:
    """Return the first tree-shape veto, or ``None``.

    The vetoes are checked in a fixed order, so a directory that fails several
    records the same reason every run. Git ownership is checked before these,
    because it is the broadest question: a candidate no repository ignores is
    not a build directory at all.

    Parameters
    ----------
    observation : FallbackObservation
        Facts one survey gathered.

    Returns
    -------
    str | None
        The veto token, or ``None`` when the shape is acceptable.

    Examples
    --------
    >>> veto_reason(FallbackObservation("ignored", has_symlink=True))
    'fallback-symlink'
    >>> veto_reason(FallbackObservation("ignored")) is None
    True
    """
    if observation.has_source_marker:
        return OMIT_FALLBACK_SOURCE
    if observation.has_repository:
        return OMIT_FALLBACK_REPOSITORY
    if observation.has_symlink:
        return OMIT_FALLBACK_SYMLINK
    if observation.has_cross_device:
        return OMIT_FALLBACK_CROSS_DEVICE
    if observation.unreadable:
        return OMIT_FALLBACK_UNREADABLE
    return None


def git_reason(observation: FallbackObservation) -> str | None:
    """Return why Git does not vouch for the candidate, or ``None``.

    Parameters
    ----------
    observation : FallbackObservation
        Facts one survey gathered.

    Returns
    -------
    str | None
        ``OMIT_FALLBACK_TRACKED`` for an ignored candidate holding a tracked
        file, ``OMIT_FALLBACK_GIT`` for any other Git answer, otherwise
        ``None``.

    Examples
    --------
    >>> git_reason(FallbackObservation("ignored")) is None
    True
    >>> git_reason(FallbackObservation("owned"))
    'fallback-tracked-descendant'
    >>> git_reason(FallbackObservation("absent"))
    'fallback-not-git-ignored'
    """
    if observation.git == GIT_IGNORED:
        return None
    if observation.git == GIT_OWNED:
        return OMIT_FALLBACK_TRACKED
    return OMIT_FALLBACK_GIT


def needs_git(*, vetoed: bool, evidence_units: int) -> bool:
    """Report whether the Git answer could change the verdict.

    ``decline`` consults Git only after the structural veto and the evidence
    minimum, so a caller that would query Git can gate on this predicate instead
    of repeating that order. It is the single definition both the rule and the
    survey use.

    Parameters
    ----------
    vetoed : bool
        Whether a structural veto already declines the candidate.
    evidence_units : int
        Independent evidence units the survey found.

    Returns
    -------
    bool
        Whether Git's answer could still affect the decision.

    Examples
    --------
    >>> needs_git(vetoed=False, evidence_units=2)
    True
    >>> needs_git(vetoed=False, evidence_units=1)
    False
    >>> needs_git(vetoed=True, evidence_units=2)
    False
    """
    return not vetoed and evidence_units >= MINIMUM_FAMILIES


def git_view(
    ask: cabc.Callable[[], object], *, vetoed: bool, evidence_units: int
) -> str:
    """Take Git's view, asking only if the answer could change the verdict.

    The query can run a nested repository's program.

    Parameters
    ----------
    ask : collections.abc.Callable[[], object]
        Puts the question.
    vetoed : bool
        Whether a veto already declines the candidate.
    evidence_units : int
        The validated families and matched records found.

    Returns
    -------
    str
        ``ignored`` or ``owned`` as Git answered; otherwise ``absent``, which
        covers a question not put and one that failed.

    Examples
    --------
    >>> git_view(lambda: "ignored", vetoed=True, evidence_units=2)
    'absent'
    """
    asked = needs_git(vetoed=vetoed, evidence_units=evidence_units)
    answer = ask() if asked else GIT_ABSENT
    return str(answer) if answer in {GIT_IGNORED, GIT_OWNED} else GIT_ABSENT


def decline(observation: FallbackObservation) -> str | None:
    """Return the fixed reason the fallback declines a candidate, or ``None``.

    A candidate is accepted only when Git ignores it, no veto applies, and at
    least :data:`rust_cleanup.cargo_artefacts.MINIMUM_FAMILIES` evidence units
    agree.

    The reported reason follows the most useful explanation rather than the
    cheapest test. A structural veto describes the tree itself and is reported
    first. The evidence count follows, because "not enough Cargo evidence" is
    the direct successor of the base rule's ``unmarked-no-evidence`` and the
    most actionable explanation for an ordinary lookalike. Git's answer is
    reported last: for a directory outside any repository, losing to "no
    evidence" costs an operator nothing, because both facts must be fixed.

    Parameters
    ----------
    observation : FallbackObservation
        Facts one survey gathered.

    Returns
    -------
    str | None
        ``None`` when the candidate is accepted as partially cleaned Cargo
        output, otherwise the fixed token that declined it.

    Examples
    --------
    >>> two = frozenset({"fingerprint", "incremental"})
    >>> decline(FallbackObservation("ignored", families=two)) is None
    True
    >>> decline(FallbackObservation("ignored", families=frozenset({"a"})))
    'fallback-insufficient-evidence'
    >>> decline(FallbackObservation("absent", families=two))
    'fallback-not-git-ignored'
    >>> decline(FallbackObservation("absent", has_symlink=True))
    'fallback-symlink'
    """
    if (reason := veto_reason(observation)) is not None:
        return reason
    if observation.evidence_units < MINIMUM_FAMILIES:
        return OMIT_FALLBACK_FAMILIES
    return git_reason(observation)


def is_fallback_token(reason: str) -> bool:
    """Report whether ``reason`` is one of the fallback tokens.

    Parameters
    ----------
    reason : str
        Omission or protection reason token.

    Returns
    -------
    bool
        Whether the token belongs to this module.

    Examples
    --------
    >>> is_fallback_token("fallback-symlink")
    True
    >>> is_fallback_token("lookalike")
    False
    """
    return reason in TOKENS


class FallbackChecker(typ.Protocol):
    """Decide whether independent evidence admits a base-declined candidate."""

    def __call__(self, path: Path, /) -> str | None:
        """Return ``None`` when the fallback accepts ``path``.

        Parameters
        ----------
        path : pathlib.Path
            Candidate the base classifier declined.

        Returns
        -------
        str | None
            ``None`` when the candidate is accepted as partially cleaned Cargo
            output, otherwise the fixed token that declined it.
        """


# The callable shape both discovery and the re-check accept: a candidate and
# the optional fallback callable. Declared after the protocol so the alias can
# name it without a forward reference.
if typ.TYPE_CHECKING:
    import collections.abc as cabc

    type FallbackClassify = cabc.Callable[[Path, FallbackChecker | None], str | None]


def fallback_check(path: Path) -> str | None:
    """Survey ``path`` and apply the conservative fallback rule.

    This is the default :class:`FallbackChecker`. It asks Git for ownership and
    walks the tree once for vetoes and validated artefact families.

    Parameters
    ----------
    path : pathlib.Path
        Candidate the base classifier declined.

    Returns
    -------
    str | None
        ``None`` when accepted, otherwise the fallback's decline token.

    Examples
    --------
    >>> from pathlib import Path
    >>> fallback_check(Path("/nonexistent/candidate"))
    'fallback-unreadable'
    """
    from rust_cleanup import fallback_survey  # deferred: this module stays value-only.

    # This record-free default belongs to no sweep, so it reports nothing.
    return decline(fallback_survey.survey(path, notices=DISCARD))


def veto_token(path: Path) -> str | None:
    """Return the tree-shape veto for ``path``, ignoring the evidence count.

    Reclamation re-applies discovery's rule immediately before deletion. The
    base classifier checks only the direct children for source markers, so a
    candidate that gained a cache marker and a *nested* manifest would be
    accepted by the base rule alone. This walk applies the same recursive vetoes
    the fallback uses, without the family minimum, so a nested checkout is
    refused whichever route admitted the candidate.

    Parameters
    ----------
    path : Path
        Candidate about to be deleted.

    Returns
    -------
    str | None
        The veto token, or ``None`` when no structural veto applies.

    Examples
    --------
    >>> veto_token(Path("/nonexistent/candidate")) is None
    True
    """
    from rust_cleanup import fallback_survey  # deferred: keeps this module value-only.

    return fallback_survey.structural_veto(path)
