"""Report how much of a Cargo target lies under build script run units.

Partial cleanup preserves those units. This only reads the target.
"""

import re
import sys
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


# The hash that names a unit's directory in the per-unit layout (design §11).
_HASH = re.compile(r"[0-9a-f]{16}")


def _unit_directories(marker: Path) -> tuple[Path, ...]:
    """List a run unit's directories, if ``marker`` is where Cargo puts one.

    In the legacy layout that is
    ``<profile>/.fingerprint/<name>-<hash>/run-build-script-*``, and the unit
    is that directory with ``<profile>/build/<name>-<hash>``. In the per-unit
    layout it is ``<profile>/build/<name>/<hash>/fingerprint/run-build-script-*``,
    with a hash of 16 hexadecimal digits, and the unit is ``<hash>``. A
    profile may lie at any depth.

    Returns
    -------
    tuple[Path, ...]
        None for a file that merely has a marker's name.
    """
    match marker.parts[-5:-1]:
        # Legacy: the fingerprint directory is named for its ``build``
        # sibling, and both are the unit's.
        case (*_, ".fingerprint", name):
            run = marker.parent
            return run, run.parent.parent / "build" / name
        case ("build", _, unit, "fingerprint") if _HASH.fullmatch(unit):
            return (marker.parent.parent,)
    return ()


def _files(directory: Path) -> set[Path]:
    """List the regular files below a directory, not following links.

    Returns
    -------
    set[Path]
        Each file once.
    """
    return {p for p in directory.rglob("*") if p.is_file(follow_symlinks=False)}


def build_script_share(target: Path) -> float:
    """Report the share of a target's bytes under build script run units.

    Only a marker in a fingerprint directory of Cargo's layout marks a unit,
    so that a file a build script merely writes cannot, and a file counts
    once. A target directory nested in the target, as a lint or coverage tool
    makes, holds units too, so no depth is assumed.

    Returns
    -------
    float
        Between 0 and 1, in either layout.

    Examples
    --------
    >>> build_script_share(Path("crate/target"))  # doctest: +SKIP
    0.0003
    """
    target = target.resolve()
    units = {
        directory
        for marker in target.rglob("run-build-script-*")
        if marker.is_file(follow_symlinks=False)
        for directory in _unit_directories(marker)
    }
    # A unit root that is a link, or lies past one, would count files elsewhere.
    held = set().union(*(_files(unit) for unit in units if unit.resolve() == unit))

    def size(files: set[Path]) -> int:
        """Add up the sizes of files.

        Returns
        -------
        int
            Bytes.
        """
        return sum(path.lstat().st_size for path in files)

    total = size(_files(target))
    return size(held) / total if total else 0.0


def print_share(target: Path) -> None:
    """Print the share of ``target`` under build script run units."""
    sys.stdout.write(f"{build_script_share(target):.3f}\n")
