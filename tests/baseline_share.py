"""Report how much of a Cargo target lies under build script run units.

Partial cleanup preserves those units. This only reads the target.
"""

import sys
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


def build_script_share(target: Path) -> float:
    """Report the share of a target's bytes under build script run units.

    Returns
    -------
    float
        Between 0 and 1, in either layout.
    """
    target = target.resolve()
    units: set[Path] = set()
    for marker in target.rglob("run-build-script-*"):
        if not marker.is_file(follow_symlinks=False):
            continue
        run = marker.parent
        if run.name == "fingerprint":
            units.add(run.parent)  # per-unit: the fingerprint is inside
        else:
            # Legacy: the fingerprint directory is named for its ``build``
            # sibling, and both are the unit's.
            units |= {run, run.parent.parent / "build" / run.name}

    # A unit root that is a link, or lies past one, would count files elsewhere.
    units = {unit for unit in units if unit.resolve() == unit}

    def size(directory: Path) -> int:
        """Add up the regular files below a directory.

        Returns
        -------
        int
            Bytes, not following links.
        """
        found = directory.rglob("*")
        return sum(p.lstat().st_size for p in found if p.is_file(follow_symlinks=False))

    total = size(target)
    return sum(size(unit) for unit in units) / total if total else 0.0


def print_share(target: Path) -> None:
    """Print the share of ``target`` under build script run units."""
    sys.stdout.write(f"{build_script_share(target):.3f}\n")
