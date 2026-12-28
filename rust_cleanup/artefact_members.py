"""Say why the members of a group keep it whole (design §11.2).

A member that is not a plain file or directory of the target's own device keeps
its group, so does one named like a Cargo lock, and so does anything strictly
inside a root that marks a target of its own or a removal from one. Names are
judged; nothing is opened.
"""

import typing as typ

from rust_cleanup.artefact_vocabulary import (
    CACHEDIR_TAG,
    HOLDING_PREFIX,
    FileType,
    PreservationReason,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.artefact_contracts import Member

# What Cargo writes into a target directory of its own.
ROOT_MARKER = ".rustc_info.json"
_TARGET_MARKS = frozenset({ROOT_MARKER, CACHEDIR_TAG})
# Above a profile Cargo writes its cache marker, so only these mark a directory.
ABOVE_MARKS = frozenset({ROOT_MARKER})


def may_mark_a_target(name: str) -> bool:
    """Say whether an entry of this name could mark a target.

    Returns
    -------
    bool
        For Cargo's two files and the name of a holding directory.
    """
    return name in _TARGET_MARKS or name.startswith(HOLDING_PREFIX)


def name_of(member: Member) -> str:
    """Give the last part of a member's path.

    Parameters
    ----------
    member : Member
        One collected entry.

    Returns
    -------
    str
        The name.
    """
    return member.relative_path.rpartition("/")[2]


def is_lock_name(name: str) -> bool:
    """Say whether a name is one of Cargo's lock files'.

    Parameters
    ----------
    name : str
        One part of a path.

    Returns
    -------
    bool
        Whether it reads like ``.cargo-lock``; such a file is never removed.

    Examples
    --------
    >>> is_lock_name(".cargo-build-lock"), is_lock_name("Cargo.lock")
    (True, False)
    """
    return name.startswith(".cargo") and name.endswith("lock")


def marks_a_target(member: Member) -> bool:
    """Say whether an entry's name marks a target, or a removal from one.

    Containers and the members of a group are judged by this one rule.

    Parameters
    ----------
    member : Member
        One collected entry.

    Returns
    -------
    bool
        ``True`` for Cargo's two files and for a holding directory.

    Examples
    --------
    >>> from rust_cleanup.artefact_contracts import Member
    >>> tag = Member("debug/deps/CACHEDIR.TAG", FileType.FILE, 1, 2, 3, 4, 5)
    >>> marks_a_target(tag)
    True
    """
    name = name_of(member)
    # A holding directory marks only as a directory.
    return may_mark_a_target(name) and (
        name in _TARGET_MARKS or member.file_type is FileType.DIRECTORY
    )


def _kind_reason(device: int, listed: tuple[Member, ...]) -> PreservationReason | None:
    """Check links, foreign devices and unsupported kinds in refusal order.

    Returns
    -------
    PreservationReason | None
        The first applicable refusal across the entire group, before name checks.
    """
    if any(member.file_type is FileType.LINK for member in listed):
        return PreservationReason.MEMBER_LINK
    if any(member.device != device for member in listed):
        return PreservationReason.MEMBER_OTHER_DEVICE
    if any(member.file_type is FileType.OTHER for member in listed):
        return PreservationReason.UNRECOGNIZED_UNIT_ENTRY
    return None


def member_reason(
    device: int, roots: cabc.Iterable[Member], members: cabc.Iterable[Member]
) -> PreservationReason | None:
    """Say why a group's members keep it whole.

    Parameters
    ----------
    device : int
        The target's own device.
    roots : collections.abc.Iterable[Member]
        The group's top-level members.
    members : collections.abc.Iterable[Member]
        The roots and everything beneath them.

    Returns
    -------
    PreservationReason | None
        A link, another device, something that is neither a file nor a
        directory, a lock's name, or a mark below a root; else ``None``.

    Examples
    --------
    >>> member_reason(1, (), ()) is None
    True
    """
    listed = tuple(members)
    if reason := _kind_reason(device, listed):
        return reason
    if any(is_lock_name(name_of(member)) for member in listed):
        return PreservationReason.UNRECOGNIZED_UNIT_ENTRY
    return _nested_reason(roots, listed)


def _nested_reason(
    roots: cabc.Iterable[Member], listed: tuple[Member, ...]
) -> PreservationReason | None:
    """Check for marks strictly below a group root.

    Returns
    -------
    PreservationReason | None
        A nested target refusal, or no refusal for a mark at the root itself.
    """
    tops = {root.relative_path for root in roots}
    if any(m.relative_path not in tops and marks_a_target(m) for m in listed):
        return PreservationReason.NESTED_TARGET_ROOT
    return None
