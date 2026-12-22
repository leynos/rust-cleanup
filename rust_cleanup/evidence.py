"""Adapter for re-applying discovery's acceptance rule before deletion.

The reclaimer asks its evidence port whether a planned directory is still
build output. Discovery owns that rule; this module adapts it to the port
without making the reclaimer import the discovery walker.

A target the base rule accepted is re-checked by the base rule alone. A
fallback-admitted candidate must be re-checked with the same independent
evidence that admitted it. Re-applying only the base rule would preserve every
partially cleaned target at the last moment, which would make the fallback
useless; skipping the re-check would let a directory become a checkout between
planning and deletion. The adapter therefore carries the same fallback callable
discovery used, so both passes ask the same question of the same tree.
"""

import dataclasses
import typing as typ

from rust_cleanup import discovery

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.fallback import FallbackChecker, FallbackClassify

# A directory that cannot be read is reported as declined rather than raised:
# the reclaimer protects any non-``None`` token, and an uninspectable directory
# is not evidence that its output is disposable.
UNREADABLE_EVIDENCE = "unreadable-evidence"


@dataclasses.dataclass(frozen=True, slots=True)
class DeclineReasonChecker:
    """Adapter exposing discovery's acceptance rule as the evidence port.

    The port is callable, so the reclaimer invokes it directly, as it does the
    activity port.

    Attributes
    ----------
    classify : FallbackClassify
        Acceptance rule applied to the candidate and the fallback callable;
        defaults to :func:`rust_cleanup.discovery.decline_reason`. A case that
        scripts the rule supplies its own callable, which must accept the same
        two arguments.
    fallback : FallbackChecker | None
        Independent-evidence fallback re-applied alongside the base rule, so a
        fallback-admitted candidate is re-checked on the same grounds. ``None``
        applies the base rule alone.
    base_accepted : frozenset[pathlib.Path]
        Canonical paths the base rule accepted at discovery, which the fallback
        and its vetoes are not applied to. A path not named here gets both.
    """

    classify: FallbackClassify = discovery.decline_reason
    fallback: FallbackChecker | None = None
    base_accepted: frozenset[Path] = frozenset()

    def __call__(self, path: Path, /) -> str | None:
        """Return why discovery would decline ``path``, or ``None``.

        An unreadable directory is reported as declined, so the caller treats
        it as lost evidence rather than as permission to delete. This port
        never raises ``OSError`` for an uninspectable candidate.

        Parameters
        ----------
        path : pathlib.Path
            Candidate directory about to be deleted.

        Returns
        -------
        str | None
            ``None`` when the directory is still accepted as build output,
            otherwise the fixed omission token that now declines it.
        """
        fallback = None if path in self.base_accepted else self.fallback
        try:
            return self.classify(path, fallback)
        except OSError:
            return UNREADABLE_EVIDENCE
