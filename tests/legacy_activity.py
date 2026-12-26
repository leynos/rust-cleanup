"""The activity walk as it stood before the target inventory, frozen.

The body of ``rust_cleanup.activity.inspect_activity`` at commit f68e5e9, copied
so that later walks are compared with code they do not share. Do not tidy it or
follow later changes: a difference from it is a change of behaviour. It stays
until group cleanup (roadmap 2.1.2) is merged.

It is not wholly frozen: ``entered_directories`` and ``CACHEDIR_TAG`` come from
production, so a change to either would move both sides unseen. Neither
``rust_cleanup/holding.py`` nor the marker name may change in roadmap 2.1.1.
"""

import os
from pathlib import Path

from rust_cleanup.activity import ActivityInspection
from rust_cleanup.cargo_layout import CACHEDIR_TAG
from rust_cleanup.holding import entered_directories


def legacy_inspect_activity(directory: Path) -> ActivityInspection:
    """Inspect a target's newest non-marker mtime as the frozen walk did.

    Returns
    -------
    ActivityInspection
        The newest artefact mtime, or an explicitly uncertain result.

    Examples
    --------
    >>> legacy_inspect_activity(Path("no-such-directory")).uncertain
    True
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
