"""Fixed vocabularies of the combined cleanup in design section 11.

The records and plans that carry them are in
:mod:`rust_cleanup.artefact_contracts`. The preview and guarded execution share
these states. :class:`PreservationReason` also says why an inventory lists
no groups.
"""

import dataclasses
import enum
import re
import typing as typ

# Cargo's layout names (design §11.2): containers, skips, hashes, and depths.
CONTAINERS = frozenset({".fingerprint", "build", "deps", "native"})
SKIPPED = frozenset({"incremental", "examples", "doc"})
HASHED = re.compile(r"[^.]*-([0-9a-fA-F]{16})(\..*)?")
# What a directory holds, one or the other, to be a profile.
PROFILE_ENTRIES = (".fingerprint", "build")
PROFILE_DEPTHS = (1, 2)
# Cargo writes this marker only when it creates the target directory itself.
CACHEDIR_TAG = "CACHEDIR.TAG"
# How the name of a directory that holds a removal begins (see ``holding``).
HOLDING_PREFIX = ".rust-cleanup-removing-"


class GroupLayout(enum.StrEnum):
    """Which Cargo layout a group belongs to."""

    LEGACY = "legacy"
    PER_UNIT = "per-unit"


def hash_of(name: str) -> str | None:
    """Give the hash that joins an entry to its group.

    Returns
    -------
    str | None
        ``None`` for a name that carries none.
    """
    match = HASHED.fullmatch(name)
    return match[1] if match else None


class FileType(enum.StrEnum):
    """What an entry is, read without following a link."""

    FILE = "file"
    DIRECTORY = "directory"
    LINK = "link"
    OTHER = "other"


class GuardResult(enum.StrEnum):
    """Outcome of asking for the profile mutation guard."""

    ACQUIRED = "acquired"
    BUSY = "busy"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class AtimeClass(enum.StrEnum):
    """Access-time behaviour of the mount holding a fingerprint directory."""

    DISABLED = "disabled"
    COALESCED = "coalesced"
    STRICT = "strict"
    UNAVAILABLE = "unavailable"


class PreservationReason(enum.StrEnum):
    """Why a group, entry, or profile was, or would be, kept."""

    ACTIVE_BUILD = "active-build"
    LEASE_HELD = "lease-held"
    LEASE_CUSTODY_PENDING = "lease-custody-pending"
    LEASE_UNKNOWN = "lease-unknown"
    WHOLE_TARGET_IN_UNIT = "whole-target-in-unit"
    BATCH_GROUP_CAP = "batch-group-cap"
    BATCH_HOLD_TIME = "batch-hold-time"
    CANCELLED = "cancelled"
    GUARD_BUSY = "guard-busy"
    GUARD_LOCK_MISSING = "guard-lock-missing"
    GUARD_LOCK_UNLISTED = "guard-lock-unlisted"
    GUARD_UNKNOWN = "guard-unknown"
    GUARD_FILESYSTEM_UNSUPPORTED = "guard-filesystem-unsupported"
    ATIME_DISABLED = "atime-disabled"
    ATIME_MOUNT_UNMATCHED = "atime-mount-unmatched"
    ATIME_OVERLAY = "atime-overlay"
    ATIME_SOURCES_DISAGREE = "atime-sources-disagree"
    ATIME_UNREADABLE = "atime-unreadable"
    ATIME_EVIDENCE_READ_REFUSED = "atime-evidence-read-refused"
    # Includes an empty fingerprint directory.
    FINGERPRINT_UNKNOWN = "fingerprint-unknown"
    REVALIDATION_CHANGED = "revalidation-changed"
    REMOVAL_FAILED = "removal-failed"
    RECOVERY_WATERMARK = "recovery-watermark"
    USAGE_UNAVAILABLE = "usage-unavailable"
    INVENTORY_UNAVAILABLE = "inventory-unavailable"
    ORPHAN_ENTRY = "orphan-entry"
    UNRECOGNIZED_NAME = "unrecognized-name"
    AMBIGUOUS_BUILD_ENTRY = "ambiguous-build-entry"
    UNRECOGNIZED_UNIT_ENTRY = "unrecognized-unit-entry"
    UNSUPPORTED_LAYOUT = "unsupported-layout"
    NESTED_TARGET_ROOT = "nested-target-root"
    MEMBER_LINK = "member-link"
    MEMBER_OTHER_DEVICE = "member-other-device"
    UNWITNESSED_KIND = "unwitnessed-kind"
    NO_OUTPUT = "no-output"
    SHARED_FINGERPRINT = "shared-fingerprint"
    RUN_GROUP_CAP = "run-group-cap"


class MountClass(typ.NamedTuple):
    """The class of one mount, and why it preserves partial candidates."""

    atime_class: AtimeClass
    reason: PreservationReason | None = None

    @property
    def preservation_reason(self) -> PreservationReason | None:
        """Give the veto used when planning or checking the mount again.

        Returns
        -------
        PreservationReason | None
            Only a working class without a veto permits a candidate.

        Examples
        --------
        >>> MountClass(AtimeClass.DISABLED).preservation_reason.value
        'atime-disabled'
        """
        if self.reason is not None or not preserves(self.atime_class):
            return self.reason
        if self.atime_class is AtimeClass.DISABLED:
            return PreservationReason.ATIME_DISABLED
        return PreservationReason.ATIME_UNREADABLE


_WORKING = frozenset({AtimeClass.STRICT, AtimeClass.COALESCED})


def preserves(mount_class: AtimeClass) -> bool:
    """Report whether partial candidates on a mount of this class are kept.

    ``disabled`` protects what is only read: neither age rule sees such a use.

    Parameters
    ----------
    mount_class : AtimeClass
        The class of the mount holding a fingerprint directory.

    Returns
    -------
    bool
        ``True`` for every class but ``strict`` and ``coalesced``.

    Examples
    --------
    >>> preserves(AtimeClass.DISABLED), preserves(AtimeClass.COALESCED)
    (True, False)
    """
    return mount_class not in _WORKING


class GroupState(enum.StrEnum):
    """What happened, or in a preview would happen, to one group."""

    PLANNED = "planned"
    COMPLETED = "completed"
    FAILED = "failed"
    PRESERVED = "preserved"


@dataclasses.dataclass(frozen=True, slots=True)
class LockSet:
    """Lock names of a profile guard.

    Required locks must exist; conditional locks are taken when present.
    ``CERTIFIED_LOCKS`` is the certified set.
    """

    required: frozenset[str]
    conditional: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        """Refuse a set with nothing required or a name with two roles.

        Raises
        ------
        ValueError
            If the set is meaningless.
        """
        if not self.required or self.required & self.conditional:
            msg = "a lock set needs required names that are not also conditional"
            raise ValueError(msg)


# The set witnessed with real Cargo; docs/design/cargo-lock-matrix.json names
# the versions, and design §11.6 says what it does not cover.
CERTIFIED_LOCKS: typ.Final = LockSet(
    required=frozenset({".cargo-lock", ".cargo-build-lock"}),
    conditional=frozenset({".cargo-artifact-lock"}),
)


def lock_file_shortfall(
    present: frozenset[str], locks: LockSet
) -> PreservationReason | None:
    """Report why the lock files visible in a profile rule it out.

    ``None`` does not mean the guard is acquired, only that it may be tried.

    Parameters
    ----------
    present : frozenset[str]
        Names of the regular files in the profile.
    locks : LockSet
        The certified set.

    Returns
    -------
    PreservationReason | None
        A missing required lock, else an unlisted Cargo lock name, else ``None``.
    """
    if not locks.required <= present:
        return PreservationReason.GUARD_LOCK_MISSING
    unlisted = present - locks.required - locks.conditional
    if any(n.startswith(".cargo") and n.endswith("lock") for n in unlisted):
        return PreservationReason.GUARD_LOCK_UNLISTED
    return None
