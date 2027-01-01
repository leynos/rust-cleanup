"""Read one Cargo profile's evidence, in either build layout.

The earlier layout keeps a profile's records in ``.fingerprint``, ``deps`` and
``incremental``. The per-unit layout keeps each unit's fingerprint and output
under ``build/<package>/<hash>``. The names prove nothing, so evidence is read
by content, through :mod:`rust_cleanup.cargo_artefacts`. Where a unit belongs is
:mod:`rust_cleanup.cargo_units`'s business: a ``build`` holding anything that
Cargo would not put there supplies nothing and declines the candidate.
"""

import contextlib
import dataclasses
import typing as typ

from rust_cleanup import cargo_artefacts, cargo_units

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup.cargo_units import Listing
    from rust_cleanup.read_notices import TargetNotices

# Containers the earlier layout writes directly inside a profile.
PROFILE_CONTAINERS = frozenset({".fingerprint", "deps", "incremental"})


@dataclasses.dataclass(frozen=True, slots=True)
class ProfileEvidence:
    """What one profile position supplies to the fallback.

    Attributes
    ----------
    families : frozenset[str]
        Artefact families validated by content.
    unrecognized : bool
        Whether a per-unit ``build`` holds an entry Cargo would not put there.
    """

    families: frozenset[str] = frozenset()
    unrecognized: bool = False


def _unit_families(unit: Path, listing: Listing, notices: TargetNotices) -> set[str]:
    """Return the families one unit's fingerprint and output validate.

    Returns
    -------
    set[str]
        The families found, possibly none.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.cargo_units import Listing
    >>> from rust_cleanup.read_notices import DISCARD
    >>> _unit_families(Path("/nonexistent"), Listing(10), DISCARD)
    set()
    """
    # The readers below list these in full, so the budget is drawn first.
    for name in ("fingerprint", "out"):
        with contextlib.suppress(FileNotFoundError):
            listing.entries(unit / name)
    found: set[str] = set()
    if cargo_artefacts.holds_fingerprint_record(unit / "fingerprint", notices=notices):
        found.add(cargo_artefacts.FAMILY_FINGERPRINT)
    if cargo_artefacts.holds_rustc_output(unit / "out"):
        found.add(cargo_artefacts.FAMILY_RUSTC_OUTPUT)
    return found


def profile_evidence(
    directory: Path, names: set[str], listing: Listing, *, notices: TargetNotices
) -> ProfileEvidence:
    """Read what ``directory`` supplies if it is a profile of either layout.

    Parameters
    ----------
    directory : pathlib.Path
        Directory in any position below a candidate.
    names : set[str]
        Names of its direct children.
    listing : Listing
        Lists its per-unit ``build``, within the budget of the whole walk.
    notices : TargetNotices
        As for :func:`~rust_cleanup.cargo_artefacts.profile_families`.

    Returns
    -------
    ProfileEvidence
        The validated families, and whether its per-unit ``build`` holds
        something unrecognized.

    Raises
    ------
    OSError
        If a directory that could supply evidence cannot be listed, or the
        budget runs out.

    Examples
    --------
    >>> from pathlib import Path
    >>> from rust_cleanup.cargo_units import Listing
    >>> from rust_cleanup.read_notices import DISCARD
    >>> debug = Path("/nonexistent/debug")
    >>> profile_evidence(debug, set(), Listing(1), notices=DISCARD).families
    frozenset()
    """  # ruff: ignore[extraneous-docstring-exception] - the reads raise it.
    shape = cargo_units.profile_shape(directory, names, listing)
    found: set[str] = set()
    for unit in shape.units:
        found |= _unit_families(unit, listing, notices)
    if not PROFILE_CONTAINERS.isdisjoint(names):
        found |= cargo_artefacts.profile_families(directory, notices=notices)
    return ProfileEvidence(frozenset(found), shape.unrecognized)
