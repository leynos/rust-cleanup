"""Decide whether a mount's access times can be believed (design §11.7).

The rules only: what each source says about access times comes in as
:class:`AtimeOptions`, already read from the kernel by
:mod:`rust_cleanup.atime_mounts`. Nothing here opens, reads, or parses.

The class is a safety check on the evidence, not a list of approved filesystems.
"""

import typing as typ

from rust_cleanup.artefact_vocabulary import AtimeClass, PreservationReason

_WORKING = frozenset({AtimeClass.STRICT, AtimeClass.COALESCED})


class MountClass(typ.NamedTuple):
    """The class of one mount, and why it preserves partial candidates.

    Attributes
    ----------
    atime_class : AtimeClass
        Whether the mount's access times can be believed.
    reason : PreservationReason | None
        Why partial candidates are kept; ``None`` for ``strict`` and ``coalesced``.
    """

    atime_class: AtimeClass
    reason: PreservationReason | None = None


class AtimeOptions(typ.NamedTuple):
    """What one source says about a mount's access times.

    Attributes
    ----------
    unrecorded : bool
        No access time is recorded.
    relatime : bool
        A read moves the access time only if the old one is not newer than
        the modification or change time, or is over 24 hours old.
    """

    unrecorded: bool
    relatime: bool


class ListedMount(typ.NamedTuple):
    """One entry of the mount table that carries the wanted mount ID.

    Attributes
    ----------
    overlay : bool
        The filesystem type is ``overlay``.
    options : AtimeOptions
        What the entry says about access times.
    """

    overlay: bool
    options: AtimeOptions


def unavailable(reason: PreservationReason) -> MountClass:
    """Give the class that nothing could establish, for a reason.

    Parameters
    ----------
    reason : PreservationReason
        Why no class could be established.

    Returns
    -------
    MountClass
        ``unavailable`` with that reason.

    Examples
    --------
    >>> unavailable(PreservationReason.ATIME_OVERLAY).atime_class.value
    'unavailable'
    """
    return MountClass(AtimeClass.UNAVAILABLE, reason)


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


def _class_of(said: AtimeOptions) -> AtimeClass:
    """Class what one source says.

    Returns
    -------
    AtimeClass
        No times recorded wins over ``relatime``; neither is ``strict``.

    Examples
    --------
    >>> _class_of(AtimeOptions(unrecorded=False, relatime=True)).value
    'coalesced'
    """
    if said.unrecorded:
        return AtimeClass.DISABLED
    return AtimeClass.COALESCED if said.relatime else AtimeClass.STRICT


def classify_mount(
    listed: tuple[ListedMount, ...], reported: AtimeOptions
) -> MountClass:
    """Class a mount from its table entries and its live report.

    Parameters
    ----------
    listed : tuple[ListedMount, ...]
        Every table entry with the directory's mount ID.
    reported : AtimeOptions
        What the live filesystem report of the directory says.

    Returns
    -------
    MountClass
        The class both sources give, or ``unavailable`` with its reason.

    Examples
    --------
    >>> strict = AtimeOptions(unrecorded=False, relatime=False)
    >>> classify_mount((ListedMount(False, strict),), strict).atime_class.value
    'strict'
    >>> classify_mount((), strict).reason.value
    'atime-mount-unmatched'
    """
    if len(listed) != 1:
        return unavailable(PreservationReason.ATIME_MOUNT_UNMATCHED)
    if listed[0].overlay:
        return unavailable(PreservationReason.ATIME_OVERLAY)
    found = _class_of(listed[0].options)
    if found != _class_of(reported):
        return unavailable(PreservationReason.ATIME_SOURCES_DISAGREE)
    if found is AtimeClass.DISABLED:
        return MountClass(found, PreservationReason.ATIME_DISABLED)
    return MountClass(found)
