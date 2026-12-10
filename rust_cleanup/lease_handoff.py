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
import os
import stat
import sys
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.lease_handle import Lease

LEASE_FDS_VARIABLE = "RUST_CLEANUP_LEASE_FDS"

# Named so the call site reads as a policy choice rather than a bare flag: the
# workload's children must inherit the lease descriptor.
_INHERITABLE = True

# Standard streams are never lease descriptors, and the workload already owns
# them.
_FIRST_LEASE_DESCRIPTOR = 3


def inherited_descriptors(leases: cabc.Sequence[Lease]) -> tuple[int, ...] | None:
    """Make every lease descriptor inheritable and return its number.

    Returns
    -------
    tuple[int, ...] | None
        The descriptor numbers, or ``None`` when the hand-off failed.
    """
    descriptors: list[int] = []
    for lease in leases:
        for descriptor in lease.descriptors:
            try:
                os.set_inheritable(descriptor, _INHERITABLE)
            except OSError:
                print(
                    "rust-cleanup-lease: cannot pass the build-tree lease to "
                    "the workload",
                    file=sys.stderr,
                )
                return None
            descriptors.append(descriptor)
    return tuple(descriptors)


def inherit_descriptors(descriptors: cabc.Iterable[int]) -> None:
    """Make each inherited descriptor inheritable, ignoring a lost one."""
    for descriptor in descriptors:
        with contextlib.suppress(OSError):
            os.set_inheritable(descriptor, _INHERITABLE)


def inherited_lease_descriptors(
    environment: cabc.Mapping[str, str],
) -> tuple[int, ...]:
    """Return validated lease descriptors inherited from an outer launcher.

    Returns
    -------
    tuple[int, ...]
        Open regular-file descriptors above the standard streams that are
        named by ``RUST_CLEANUP_LEASE_FDS``.
    """
    configured = environment.get(LEASE_FDS_VARIABLE, "")
    descriptors: list[int] = []
    for value in configured.split(","):
        descriptor = _validated_descriptor(value)
        if descriptor is not None:
            descriptors.append(descriptor)
    return tuple(descriptors)


def _validated_descriptor(value: str) -> int | None:
    """Return ``value`` as a plausible lease descriptor.

    Returns
    -------
    int | None
        A regular-file descriptor above the standard streams, or ``None``.
    """
    try:
        descriptor = int(value)
        status = os.fstat(descriptor)
    except ValueError, OSError, OverflowError:
        return None
    if descriptor < _FIRST_LEASE_DESCRIPTOR or not stat.S_ISREG(status.st_mode):
        return None
    return descriptor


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
