"""Pure profile-lock filesystem policy, separate from evidence acquisition.

This preserves the existing profile guard decision, including duplicate mount
IDs whose types are all accepted. The atime classifier has a stricter ambiguity
rule and cannot supply this lock-specific policy.
"""

import typing as typ

from rust_cleanup import mount_table
from rust_cleanup.artefact_vocabulary import PreservationReason

# File systems on which a lock excludes the writers this host can see. Cargo
# takes none on NFS, and no list of what does not exclude would be complete.
ACCEPTED_TYPES: typ.Final = frozenset({
    b"bcachefs",
    b"btrfs",
    b"ext2",
    b"ext3",
    b"ext4",
    b"f2fs",
    b"overlay",
    b"tmpfs",
    b"xfs",
    b"zfs",
})


def filesystem_reason(table: bytes, wanted: int) -> PreservationReason | None:
    """Return the existing guard policy decision for fresh mount bytes.

    For example, an unmatched ID is unknown, and a matching NFS entry is
    unsupported. Multiple matching accepted types preserve the old acceptance.

    Returns
    -------
    PreservationReason | None
        None only when at least one match exists and every type is accepted.
    """
    entries = mount_table.parse_mount_entries(table) or ()
    types = {entry.filesystem_type for entry in entries if entry.mount_id == wanted}
    if not types:
        return PreservationReason.GUARD_UNKNOWN
    if types <= ACCEPTED_TYPES:
        return None
    return PreservationReason.GUARD_FILESYSTEM_UNSUPPORTED
