"""Pass build-tree lease descriptors into a managed workload.

The launcher makes every held lease descriptor inheritable and publishes the
numbers in ``RUST_CLEANUP_LEASE_FDS``. A supervisor that closes descriptors by
default can pass the same numbers on. This module validates an inherited value
before trusting it, so a stale or unrelated descriptor never reaches the
workload.

Lease descriptors name regular lock files. Standard streams and non-regular
descriptors are refused, and an unrepresentable number is ignored rather than
aborting the launcher.
"""

import contextlib
import itertools
import os
import stat
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from rust_cleanup.lease_handle import Lease

LEASE_FDS_VARIABLE = "RUST_CLEANUP_LEASE_FDS"

# Named so the call site reads as a policy choice rather than a bare flag: the
# workload's children must inherit the lease descriptor.
_INHERITABLE = True
_NOT_INHERITED = False

# Standard streams are never lease descriptors, and the workload already owns
# them.
_FIRST_LEASE_DESCRIPTOR = 3


def _inherit_selected(
    leases: cabc.Sequence[Lease], *, seen: set[tuple[int, int]] | None
) -> tuple[int, ...] | None:
    """Select descriptors for workload inheritance.

    Strict offers pass one open description per file identity. Leave aliases
    owned by their original leases but close them at exec. Legacy workloads
    continue to inherit the entire batch.

    Returns
    -------
    tuple[int, ...] | None
        The descriptor numbers, or ``None`` when the hand-off failed.
    """
    original: dict[int, bool] = {}
    descriptors: list[int] = []
    batches = (lease.descriptors for lease in leases)
    for descriptor in itertools.chain.from_iterable(batches):
        # Repeating a number must not turn off the right already selected for
        # that number. Distinct aliases still go through inode deduplication.
        if seen is not None and descriptor in original:
            continue
        try:
            if _prepare_descriptor(descriptor, original, seen):
                descriptors.append(descriptor)
        except OSError:
            _restore_inheritance(original)
            return None
    return tuple(descriptors)


def prepare_strict_descriptors(leases: cabc.Sequence[Lease]) -> tuple[int, ...] | None:
    """Prepare one inheritable descriptor per strict lock identity.

    Parameters
    ----------
    leases : Sequence[Lease]
        Acquired leases, including any aliases of the same lock.

    Returns
    -------
    tuple[int, ...] | None
        Selected rights in encounter order, or ``None`` after attempted rollback.

    Examples
    --------
    >>> prepare_strict_descriptors([])
    ()
    """
    identities: set[tuple[int, int]] = set()
    return _inherit_selected(leases, seen=identities)


def prepare_inherited_descriptors(
    leases: cabc.Sequence[Lease],
) -> tuple[int, ...] | None:
    """Change descriptor inheritance flags to make every legacy lease inheritable.

    Parameters
    ----------
    leases : Sequence[Lease]
        Acquired leases to pass to the legacy workload.

    Returns
    -------
    tuple[int, ...] | None
        All descriptor numbers in order, or ``None`` after attempted rollback.

    Examples
    --------
    >>> prepare_inherited_descriptors([])
    ()
    """
    return _inherit_selected(leases, seen=None)


# Preserve the legacy spelling used before strict custody was introduced.
inherited_descriptors = prepare_inherited_descriptors


def _prepare_descriptor(
    descriptor: int,
    original: dict[int, bool],
    seen: set[tuple[int, int]] | None,
) -> bool:
    """Record rollback state and prepare one inheritance decision.

    Returns
    -------
    bool
        Whether this descriptor belongs in the offer.

    Descriptor query and flag errors propagate to the batch rollback boundary.
    """
    if descriptor not in original:
        original[descriptor] = os.get_inheritable(descriptor)
    if seen is not None:
        info = os.fstat(descriptor)
        identity = (info.st_dev, info.st_ino)
        if identity in seen:
            os.set_inheritable(descriptor, _NOT_INHERITED)
            return False
        seen.add(identity)
    os.set_inheritable(descriptor, _INHERITABLE)
    return True


def _restore_inheritance(original: cabc.Mapping[int, bool]) -> None:
    """Attempt prior flags on every descriptor preparation inspected.

    For example, a refused first restoration does not hide later attempts.
    Kernel failures mean a restored flag cannot be guaranteed.
    """
    for descriptor, inheritable in original.items():
        with contextlib.suppress(OSError):
            os.set_inheritable(descriptor, inheritable)


def inherit_descriptors(descriptors: cabc.Iterable[int]) -> bool:
    """Make each inherited descriptor inheritable.

    Returns
    -------
    bool
        Whether every descriptor was made inheritable.
    """
    for descriptor in descriptors:
        try:
            os.set_inheritable(descriptor, _INHERITABLE)
        except OSError:
            return False
    return True


def listed_descriptors(environment: cabc.Mapping[str, str]) -> tuple[int, ...]:
    """Return every descriptor number the environment lists as a lease.

    This is the raw list, without the registry validation
    :func:`inherited_lease_descriptors` applies. A caller that listed a
    descriptor as a lease must not also be given it as a diagnostic marker,
    even when the registry cannot confirm it, so the check needs the list as
    written rather than as validated.

    Returns
    -------
    tuple[int, ...]
        The parsed descriptor numbers, skipping values that are not integers.
    """
    listed = environment.get(LEASE_FDS_VARIABLE, "").split(",")
    return tuple(
        descriptor
        for descriptor in map(_parsed_descriptor, listed)
        if descriptor is not None
    )


def _parsed_descriptor(value: str) -> int | None:
    """Return ``value`` as an integer, or ``None`` when it is not one.

    Returns
    -------
    int | None
        The descriptor number, or ``None``.
    """
    try:
        return int(value)
    except ValueError:
        return None


def inherited_lease_descriptors(
    environment: cabc.Mapping[str, str], lock_directory: Path
) -> tuple[int, ...]:
    """Return validated lease descriptors inherited from an outer launcher.

    Returns
    -------
    tuple[int, ...]
        Open registry lock-file descriptors above the standard streams that
        are named by ``RUST_CLEANUP_LEASE_FDS``.
    """
    configured = environment.get(LEASE_FDS_VARIABLE, "")
    descriptors: list[int] = []
    for value in configured.split(","):
        descriptor = _validated_descriptor(value, lock_directory)
        if descriptor is not None:
            descriptors.append(descriptor)
    return tuple(descriptors)


def _validated_descriptor(value: str, lock_directory: Path) -> int | None:
    """Return ``value`` as a plausible lease descriptor.

    Returns
    -------
    int | None
        A registry lock-file descriptor above the standard streams, or
        ``None``.
    """
    try:
        descriptor = int(value)
        status = os.fstat(descriptor)
    except ValueError, OSError, OverflowError:
        return None
    if descriptor < _FIRST_LEASE_DESCRIPTOR or not stat.S_ISREG(status.st_mode):
        return None
    if not _names_registry_lock(status, lock_directory):
        return None
    return descriptor


def _names_registry_lock(status: os.stat_result, lock_directory: Path) -> bool:
    """Report whether ``status`` names one of the registry's lock files.

    Returns
    -------
    bool
        Whether the device and inode match a persistent ``.lock`` entry.
    """
    try:
        entries = tuple(lock_directory.glob("*.lock"))
    except OSError:
        return False
    for entry in entries:
        try:
            candidate = entry.stat()
        except OSError:
            continue
        if (candidate.st_dev, candidate.st_ino) == (status.st_dev, status.st_ino):
            return True
    return False


def handoff_environment(
    environment: cabc.Mapping[str, str],
    lock_directory: Path,
    own: cabc.Iterable[int],
) -> dict[str, str] | None:
    """Make every lease descriptor inheritable and name them for the workload.

    Descriptors this launcher inherited from an outer one are passed on beside
    its own.

    Parameters
    ----------
    environment : collections.abc.Mapping[str, str]
        Environment the workload would otherwise receive.
    lock_directory : pathlib.Path
        Registry an inherited descriptor must belong to.
    own : collections.abc.Iterable[int]
        Lock descriptors this launcher holds.

    Returns
    -------
    dict[str, str] | None
        The workload's environment, or ``None`` when a descriptor cannot be
        made inheritable.

    Examples
    --------
    >>> import pathlib
    >>> handoff_environment({}, pathlib.Path("/nonexistent"), ())
    {'RUST_CLEANUP_LEASE_FDS': ''}
    """
    inherited = inherited_lease_descriptors(environment, lock_directory)
    descriptors = tuple(dict.fromkeys((*inherited, *own)))
    if not inherit_descriptors(descriptors):
        return None
    return child_environment(environment, descriptors)


def child_environment(
    environment: cabc.Mapping[str, str], descriptors: cabc.Sequence[int]
) -> dict[str, str]:
    """Return the workload environment naming the inherited descriptors.

    Returns
    -------
    dict[str, str]
        The supplied environment with the descriptor numbers published.
    """
    child = dict(environment)
    child[LEASE_FDS_VARIABLE] = ",".join(str(fd) for fd in descriptors)
    return child
