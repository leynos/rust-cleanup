"""Newest-artefact activity inspection for one target directory.

Activity is the newest modification time anywhere in a target's tree, excluding
the cache marker Cargo writes when it creates the directory. It is an
observation, not a build-completion protocol, so anything that cannot be
established safely is reported as uncertain: a caller preserves such a
candidate rather than guessing that it is stale.

Keeping this walk apart from :mod:`rust_cleanup.discovery` leaves discovery
responsible for deciding *what* is a candidate, and this module for measuring
*when* a candidate was last touched.
"""

import dataclasses
import os
from pathlib import Path

from rust_cleanup.artefact_contracts import TargetInventory
from rust_cleanup.artefact_vocabulary import PreservationReason
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.holding import entered_directories


@dataclasses.dataclass(frozen=True, slots=True)
class ActivityInspection:
    """Newest artefact mtime of a target, or why that value is unknown.

    Attributes
    ----------
    newest_mtime : float | None
        Newest non-marker mtime, negative infinity for an empty target, or
        ``None`` when inspection could not establish it.
    uncertain : bool
        Whether the mtime is unknown. Kept separate from the value so callers
        can distinguish "established as empty" from "not established".
    """

    newest_mtime: float | None
    uncertain: bool


def inspect_activity(directory: Path) -> ActivityInspection:
    """Inspect the newest non-marker mtime of a target directory.

    Empty targets use negative infinity, making them safely eligible for every
    positive cutoff. Any unreadable or disappearing path is reported as
    uncertain, so callers preserve it rather than guessing that it is stale.

    Parameters
    ----------
    directory : Path
        Target directory whose newest artefact mtime is measured.

    Returns
    -------
    ActivityInspection
        The newest artefact mtime, or an explicitly uncertain result.
    """
    newest = float("-inf")
    errors: list[OSError] = []

    def collect_error(error: OSError) -> None:
        """Record a traversal error for conservative handling after the walk."""
        errors.append(error)

    try:
        for root, dirs, files in os.walk(directory, onerror=collect_error):
            # Held content is no longer in use, however new its marker is.
            dirs[:] = entered_directories(
                Path(root), dirs, collect_error, lambda _holding: None
            )
            for filename in files:
                if filename == CACHEDIR_TAG:
                    continue
                try:
                    newest = max(newest, (Path(root) / filename).stat().st_mtime)
                except OSError:
                    return ActivityInspection(None, uncertain=True)
    except OSError:
        return ActivityInspection(None, uncertain=True)
    if errors:
        return ActivityInspection(None, uncertain=True)
    return ActivityInspection(newest, uncertain=False)


def partial_inventory(target: Path, inspection: ActivityInspection) -> TargetInventory:
    """Translate a whole-target inspection into an inventory without groups.

    An activity adapter walks no groups, so the inventory lists none, names no
    preserved entry, and reports its partial evidence as unavailable.

    Parameters
    ----------
    target : Path
        Target directory the inspection describes.
    inspection : ActivityInspection
        What the adapter reported. An uncertain mtime is not carried over.

    Returns
    -------
    TargetInventory
        An inventory with no groups and unavailable partial evidence.
    """
    return TargetInventory(
        target,
        None if inspection.uncertain else inspection.newest_mtime,
        unavailable=PreservationReason.INVENTORY_UNAVAILABLE,
    )


def newest_mtime(target_path: Path) -> float | None:
    """Return newest file mtime, or ``None`` when inspection is unsafe.

    Parameters
    ----------
    target_path : Path
        Target directory whose newest artefact mtime is returned.

    Returns
    -------
    float | None
        Newest file mtime, negative infinity for an empty target, or ``None``
        when inspection cannot safely establish activity.
    """
    return inspect_activity(target_path).newest_mtime
