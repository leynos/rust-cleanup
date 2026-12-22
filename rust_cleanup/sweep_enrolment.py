"""Enrolment of verified output directories during a sweep.

An accepted target is positively verified Cargo output, so a sweep records it
for a later partial cleanup. That record must be tied to the directory that
passed admission, not merely to a reused path: discovery returns paths, so a
replacement can arrive between discovery, resolution, and the identity read.

The helpers here take explicit ports rather than the sweep itself, so the
enrolment policy is testable on its own and the sweep stays a sequencer.
"""

import dataclasses
import typing as typ

from rust_cleanup.provenance_identity import directory_identity

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.discovery import FallbackChecker
    from rust_cleanup.filesystem import ResolvedTarget
    from rust_cleanup.provenance_store import ProvenanceStore
    from rust_cleanup.reclaim import FileIdentityGetter


@dataclasses.dataclass(frozen=True, slots=True)
class Enrolment:
    """The ports and policy one sweep's enrolment needs.

    Attributes
    ----------
    provenance : ProvenanceStore
        Store that receives one record per verified directory.
    admission : FallbackChecker
        Independent-evidence fallback re-applied before the record is written.
    identity_of : FileIdentityGetter
        Live device and inode reader used to catch a replaced directory.
    warn : collections.abc.Callable[[str], None]
        Sink for the one bounded warning a storage failure produces.
    dry_run : bool
        Whether the sweep writes nothing, including records.
    """

    provenance: ProvenanceStore
    admission: FallbackChecker
    identity_of: FileIdentityGetter
    warn: cabc.Callable[[str], None]
    dry_run: bool

    def enrol_targets(
        self,
        targets: cabc.Iterable[ResolvedTarget],
        base_accepted: frozenset[Path] = frozenset(),
    ) -> None:
        """Record every accepted target, skipping a dry run and a replacement.

        Enrolment never fails a sweep: a directory that cannot be identified or
        written simply has no record, which is the safe direction.

        Parameters
        ----------
        targets : collections.abc.Iterable[ResolvedTarget]
            Identified targets whose layout discovery accepted.
        base_accepted : frozenset[pathlib.Path], default=frozenset()
            Targets the base rule accepted, re-checked by that rule alone.
        """
        if self.dry_run:
            return
        for target in targets:
            admission = None if target.path in base_accepted else self.admission
            try:
                self._enrol_one(target, admission)
            except OSError:
                self.warn("Warning: cannot record a verified output directory")

    def _enrol_one(
        self, target: ResolvedTarget, admission: FallbackChecker | None
    ) -> None:
        """Record ``target`` only while it is still the directory discovery saw.

        The identity is captured between two verifications, so the identity the
        record stores is the one that passed admission. A replacement in the
        interval either changes the inode or is caught by the second check.
        """
        if not self._still_verified(target, admission):
            return
        found = directory_identity(target.path)
        if found is None:
            return
        if not self._still_verified(target, admission):
            return
        if self.provenance.enrol(target.path, found) is None:
            self.warn("Warning: cannot record a verified output directory")

    def _still_verified(
        self, target: ResolvedTarget, admission: FallbackChecker | None
    ) -> bool:
        """Report whether ``target`` is unchanged and still accepted output.

        Returns
        -------
        bool
            Whether the live device and inode still match discovery's record and
            the directory still passes discovery's admission rule.
        """
        if self.identity_of(target.path) != target.identity:
            return False
        return _admission_reason(target.path, admission) is None


def _admission_reason(path: Path, admission: FallbackChecker | None) -> str | None:
    """Return discovery's decline token for ``path``, or ``None``.

    Returns
    -------
    str | None
        The decline token, or ``None`` when the directory is still accepted.
    """
    from rust_cleanup import discovery  # deferred: keeps the import graph acyclic.

    return discovery.decline_reason(path, admission)
