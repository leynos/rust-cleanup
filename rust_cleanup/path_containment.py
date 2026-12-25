"""Containment between canonical paths, decided on their text.

A sweep asks this of every path every build holds, for every candidate, and
building ``Path.parents`` for each cost more than the rest of the decision.
Every path given here must already be canonical: then one lies inside another
exactly when its text starts with the other's text and a separator.
"""

import os
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def any_within(paths: cabc.Iterable[Path], roots: cabc.Iterable[Path]) -> bool:
    """Return whether any path is one of the roots or nested below one.

    Returns
    -------
    bool
        Whether any of ``paths`` lies inside any of ``roots``.
    """
    names = {str(root) for root in roots}
    # ``join`` with nothing adds the separator unless the path ends in one.
    prefixes = tuple(os.path.join(name, "") for name in names)  # ruff: ignore[os-path-join]
    return any(text in names or text.startswith(prefixes) for text in map(str, paths))


def any_overlaps(paths: cabc.Iterable[Path], target: Path) -> bool:
    """Return whether any path lies inside ``target``, or ``target`` inside it.

    A named output is a precise location, unlike a working directory that may
    merely contain the build. Deleting either path would disturb a build
    writing to the other, so nesting in either direction is protection.

    Returns
    -------
    bool
        Whether any of ``paths`` equals, contains or is contained by ``target``.
    """
    named = tuple(paths)
    return any_within(named, (target,)) or any(
        any_within((target,), (path,)) for path in named
    )
