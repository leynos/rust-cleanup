"""Translate neutral environment offers for supervised lease custody.

The launcher classifies inherited fields, excludes marker aliases and encodes
the verified child offer. Socket messages belong to the custody arm adapter.
"""

import re
import typing as typ

from rust_cleanup.custody_policy import OfferKind, refuses_offer
from rust_cleanup.lease_handoff import LEASE_FDS_VARIABLE, listed_descriptors

if typ.TYPE_CHECKING:
    import collections.abc as cabc

OFFER = "BUILD_RESOURCE_LEASE_FDS"
CONTROL = "BUILD_RESOURCE_LEASE_CONTROL"
_MAX_LOCKS = 16
_FIRST_FD = 3


def marker_conflicts(environment: cabc.Mapping[str, str]) -> tuple[int, ...]:
    """Collect possible lease and control numbers before reporting refusal.

    Parse even malformed envelopes conservatively. No descriptor collected
    here is trusted for custody or closed by the launcher.

    Returns
    -------
    tuple[int, ...]
        Candidate aliases to exclude from refusal-marker writes.
    """
    fields = [environment.get(name, "") for name in (OFFER, CONTROL)]
    numbers = re.findall(r"[0-9]+", ",".join(fields))
    return listed_descriptors(environment) + listed_descriptors({
        LEASE_FDS_VARIABLE: ",".join(numbers)
    })


def incompatible(environment: cabc.Mapping[str, str], *, strict: bool) -> bool:
    """Refuse nested v1 and mixed offers before opening any new descriptors.

    Returns
    -------
    bool
        True for a received neutral offer, or inherited legacy leases in v1.
    """
    return refuses_offer(offer_kind(environment), strict=strict)


def offer_kind(environment: cabc.Mapping[str, str]) -> OfferKind:
    """Classify a received envelope before applying launcher policy.

    Parameters
    ----------
    environment : Mapping[str, str]
        Incoming workload environment.

    Returns
    -------
    OfferKind
        Neutral fields take precedence over a legacy descriptor list.

    Examples
    --------
    >>> offer_kind({CONTROL: "", LEASE_FDS_VARIABLE: "4"}) is OfferKind.NEUTRAL
    True
    """
    if OFFER in environment or CONTROL in environment:
        return OfferKind.NEUTRAL
    if LEASE_FDS_VARIABLE in environment:
        return OfferKind.LEGACY
    return OfferKind.ABSENT


def offer_is_locally_valid(
    environment: cabc.Mapping[str, str], locks: tuple[int, ...]
) -> bool:
    """Validate the bounded unique lock descriptors for one strict offer.

    Returns
    -------
    bool
        Whether the locks and execution environment permit a strict offer.

    Examples
    --------
    An empty descriptor tuple is refused before socket or process creation.
    """
    if not 0 < len(locks) <= _MAX_LOCKS or min(locks) < _FIRST_FD:
        return False
    return len(set(locks)) == len(locks) and not incompatible(environment, strict=True)


def child_environment(
    environment: cabc.Mapping[str, str], locks: tuple[int, ...], control: int
) -> dict[str, str]:
    """Encode a v1 offer for the verified adapter.

    Returns
    -------
    dict[str, str]
        Caller environment with neutral descriptor and control offers.
    """
    return {
        **environment,
        OFFER: "v1:" + ",".join(map(str, locks)),
        CONTROL: f"v1:{control}",
    }
