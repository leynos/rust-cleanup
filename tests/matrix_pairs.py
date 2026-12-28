"""Independently derive the pair universe and require actual witnesses.

A pair is an interaction on the same retained subject. Multiple-unit
sequences have their own labels and do not fill a missing subject pair.
The denominator never depends on the chosen rows or cleaner decisions.
"""

import collections
import itertools
import typing as typ

from matrix_contract import (
    AXES,
    LATE,
    SETUP,
    Levels,
    Manifest,
    Pair,
    Row,
    digest,
    require,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

type Universe = dict[Pair, str | None]
type Witnesses = dict[Pair, list[str]]

SCHEMA = "6c230e6f83eea81d4f2ac4d631fe6447105c0897f603ce4c7f8b7ecc8b7d5503"
PLAN = "6e105fe1f389ac8cae208d9598fa5038028f6cf3af81d0dafbfb1b550fdc205a"


class _Veto(typ.NamedTuple):
    """Map a blocking input to stages that cannot coexist with it."""

    axis: str
    levels: tuple[str, ...]
    stages: tuple[str, ...]
    reason: str

    def applies(self, pair: Row) -> bool:
        """Check both orientations without assuming lexical order is causal.

        Returns
        -------
        bool
            Whether one observed level precludes the other axis.
        """
        return pair.get(self.axis) in self.levels and bool(
            pair.keys() & set(self.stages)
        )


# The first applicable rule owns the reason. Each describes a *pair* of
# incompatible observations, independent of how project() masks a whole row.
_UNMEASURED = {"usage", "run", "prior", "whole_ttl", "group_ttl"}
_REFUSED = ("busy", "unknown", "fenced")
_UNGUARDED = ("busy", "unknown", "unsupported")
_YOUNG = ("recent", "future", "unavailable")
_WRITER = ("active", "uncertain")
_MISSING = ("absent", "unlisted")
_VETOES = (
    _Veto(
        "usage", ("initial_loss",), tuple(AXES.keys() - _UNMEASURED), "no measured plan"
    ),
    _Veto("owner", _WRITER, ("lease",), "ownership precedes lease"),
    _Veto("evidence", ("unavailable",), ("layout",), "partial listing"),
    _Veto(
        "evidence", _YOUNG, ("protocol", "access"), "age precedes protocol and access"
    ),
    _Veto("protocol", _MISSING, ("access",), "protocol precedes access"),
    _Veto("evidence", _YOUNG, LATE, "evidence prevents dispatch"),
    _Veto("run", ("dry",), LATE, "run prevents dispatch"),
    _Veto("lease", ("held", "unknown", "fenced"), LATE, "lease prevents dispatch"),
    _Veto("owner", _WRITER, LATE, "owner prevents dispatch"),
    _Veto("protocol", _MISSING, LATE, "protocol prevents dispatch"),
    _Veto("access", ("disabled", "unavailable"), LATE, "mount veto"),
    _Veto("outer", _REFUSED, ("guard", "removal"), "outer refusal"),
    _Veto("guard", _UNGUARDED, ("removal",), "inner refusal"),
)


def _cross_axis(spec: Levels) -> cabc.Iterator[Pair]:
    """Enumerate pairs of tagged levels independently of the row generator.

    Yields
    ------
    Pair
        All combinations of two distinct axes in stable axis order.
    """
    levels = [(axis, value) for axis in sorted(spec) for value in spec[axis]]
    for left, right in itertools.combinations(levels, 2):
        if left[0] != right[0]:
            yield left, right


def _exclusion(d: Row) -> str | None:
    """Preserve the first applicable exclusion in stage order.

    Returns
    -------
    str | None
        A reason, or None if both stages are reachable.
    """
    if d.get("usage") == "reread_loss":
        if d.get("run") == "dry" or d.get("mode") == "normal":
            return "no reread"
        if d.get("outer") in _REFUSED or d.get("guard") in _UNGUARDED:
            return "one group after whole"
    return next((rule.reason for rule in _VETOES if rule.applies(d)), None)


def universe(spec: Levels, *, execution: bool) -> Universe:
    """Return every raw pair and its exclusion reason, if any.

    Returns
    -------
    dict[Pair, str | None]
        The reason for each exclusion, or None for a legal pair.

    Examples
    --------
    >>> universe({"run": ("dry",), "guard": ("busy",)}, execution=True)
    {(('guard', 'busy'), ('run', 'dry')): 'run prevents dispatch'}
    """
    return {
        pair: _exclusion(dict(pair)) if execution else None
        for pair in _cross_axis(spec)
    }


def _levels(
    spec: Levels, name: str, row: Row, *, execution: bool
) -> list[tuple[str, str]]:
    """Validate a complete observation before ignoring unreached levels.

    Returns
    -------
    list[tuple[str, str]]
        Only reached levels, sorted by axis.
    """
    require(row.keys() == spec.keys(), ("wrong axes", name, row.keys() ^ spec.keys()))
    reached = []
    for axis, level in row.items():
        require(
            level in spec[axis] or (level is None and execution),
            ("unknown level", name, axis, level),
        )
        if level is not None:
            reached.append((axis, level))
    return sorted(reached)


def _observations(
    spec: Levels, rows: dict[str, Row], *, execution: bool
) -> cabc.Iterator[tuple[str, Pair]]:
    """Associate each co-observed pair with the exact row that reached it.

    Yields
    ------
    tuple[str, Pair]
        A row identifier and one observed pair in canonical order.
    """
    for name, row in rows.items():
        usable = _levels(spec, name, row, execution=execution)
        for pair in itertools.combinations(usable, 2):
            yield name, pair


def _witnesses(
    raw: Universe, required: set[Pair], observations: cabc.Iterable[tuple[str, Pair]]
) -> Witnesses:
    """Reject both fabricated pairs and missing coverage before counting.

    Returns
    -------
    Witnesses
        The verified membership list for each feasible pair.
    """
    found = collections.defaultdict(list)
    for name, pair in observations:
        require(pair in required, ("unreachable pair", name, pair, raw.get(pair)))
        found[pair].append(name)
    missing = required - found.keys()
    require(not missing, ("missing pair", sorted(missing)[:5]))
    return found


def _membership(found: Witnesses) -> str:
    """Bind exact pair identities and all witnessing rows to the receipt.

    Returns
    -------
    str
        The canonical witness digest, independent of observation order.
    """
    return digest([(pair, sorted(names)) for pair, names in sorted(found.items())])


def observe(spec: Levels, rows: dict[str, Row], *, execution: bool) -> dict:
    """Check every reached level and count pair witnesses and gaps.

    Returns
    -------
    dict
        Counts and an independently reproducible witness digest.
    """
    raw = universe(spec, execution=execution)
    required = {pair for pair, why in raw.items() if not why}
    found = _witnesses(raw, required, _observations(spec, rows, execution=execution))
    counts = collections.Counter(f"{a}/{b}" for (a, _), (b, _) in required)
    exclusions = collections.Counter(why for why in raw.values() if why)
    return {
        "raw": len(raw),
        "witnessed": len(found),
        "exclusions": dict(sorted(exclusions.items())),
        "axis_pairs": dict(sorted(counts.items())),
        "unique_witnesses": sum(len(w) == 1 for w in found.values()),
        "witness_digest": _membership(found),
    }


def _validate_run(plan: Manifest, observed: Manifest) -> None:
    """Require the exact schema, assignment, row IDs and per-row observations."""
    require(digest([AXES, SETUP]) == SCHEMA, "changed schema")
    require(digest(plan) == PLAN, "changed assignment or duplicate row")
    require(
        observed.keys() == plan.keys(),
        ("incomplete run", plan.keys() ^ observed.keys()),
    )
    for key, actual in observed.items():
        require(actual == plan[key], ("unexpected observation", key, actual, plan[key]))


def verify(plan: Manifest, observed: Manifest) -> dict:
    """Require exactly the reviewed plan and the same observations per row.

    Returns
    -------
    dict
        The complete pair totals and evidence digests.
    """
    _validate_run(plan, observed)
    return {
        "schema": SCHEMA,
        "plan": PLAN,
        "setup": observe(
            SETUP, {n: r["setup"] for n, r in observed.items()}, execution=False
        ),
        "trace": observe(
            AXES, {n: r["trace"] for n, r in observed.items()}, execution=True
        ),
    }
