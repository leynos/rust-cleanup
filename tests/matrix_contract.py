"""Finite test inputs for one filesystem with two distinct reclaim units.

The subject is the retained unit. Its neighbour can be removed whole first.
A null trace level means that stage was never reached, even when its input
was prepared. The independent denominator lives in matrix_pairs.
"""

import hashlib
import itertools
import json
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

type Levels = dict[str, tuple[str, ...]]
type Row = dict[str, str | None]
type Pair = tuple[tuple[str, str], tuple[str, str]]
type Manifest = dict[str, dict[str, Row]]

AXES: Levels = {
    "prior": ("absent", "normal", "pressure", "critical"),
    "mode": ("normal", "pressure", "critical"),
    "whole_ttl": ("default", "custom"),
    "group_ttl": ("default", "cli1", "file3", "override7"),
    "activity": ("stale", "equal", "recent"),
    "evidence": ("older", "equal", "recent", "future", "unavailable"),
    "owner": ("free", "active", "uncertain"),
    "layout": ("legacy", "per-unit"),
    "access": ("strict", "coalesced", "disabled", "unavailable"),
    "lease": ("free", "held", "unknown", "fenced"),
    "protocol": ("present", "absent", "unlisted"),
    "run": ("dry", "real"),
    "outer": ("acquired", "busy", "unknown", "fenced"),
    "guard": ("acquired", "busy", "unsupported", "unknown"),
    "removal": ("success", "refusal", "partial"),
    "usage": ("known", "initial_loss", "reread_loss"),
}
LATE = ("outer", "guard", "removal")
SETUP: Levels = {k: v for k, v in AXES.items() if k not in {*LATE, "usage", "mode"}}
SETUP["initial"] = ("known", "unavailable")


def require(condition: object, detail: object) -> None:
    """Reject invalid evidence even when Python assertions are disabled.

    Raises
    ------
    AssertionError
        Include the violating identity, level or stage.
    """
    if not condition:
        raise AssertionError(detail)


def digest(value: object) -> str:
    """Return a stable full digest for schema, rows and receipts.

    Returns
    -------
    str
        The hexadecimal SHA-256 of the canonical JSON.

    Examples
    --------
    >>> digest({"a": 1, "b": 2}) == digest({"b": 2, "a": 1})
    True
    """
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _planning(row: Row) -> None:
    """Project the two independent short-circuit chains in the planning pass."""
    if row["owner"] != "free":
        row["lease"] = None
    if row["evidence"] == "unavailable":
        row["layout"] = None
    if row["evidence"] not in {"older", "equal"}:
        row["protocol"] = None
    if row["protocol"] != "present":
        row["access"] = None


def _dispatch(row: Row) -> None:
    """Mask downstream claims after the first veto on this exact subject."""
    vetoed = row["lease"] != "free" or row["access"] not in {"strict", "coalesced"}
    if row["run"] == "dry" or vetoed:
        row["outer"] = None
    if row["outer"] != "acquired":
        row["guard"] = None
    if row["guard"] != "acquired":
        row["removal"] = None


def _reread(row: Row) -> Row | None:
    """Locate the failed measurement after a whole target or a group attempt.

    Returns
    -------
    Row | None
        The reachable prefix, or None when no attempt can trigger a reread.
    """
    if row["run"] == "dry" or row["mode"] == "normal":
        return None
    if row["removal"]:
        return row
    if row["activity"] != "stale":
        return None
    # A lost whole reread stops this filesystem before any group claim.
    row["outer"] = row["guard"] = None
    return row


def project(raw: Row) -> Row | None:
    """Predict the reached stages or reject an impossible usage request.

    Returns
    -------
    Row | None
        The available observations, with unentered stages set to None.

    Examples
    --------
    >>> project({"usage":"initial_loss", "mode":"pressure"})["mode"] is None
    True
    """
    row = raw.copy()
    if row["usage"] == "initial_loss":
        available = {"prior", "whole_ttl", "group_ttl", "run", "usage"}
        return {k: v if k in available else None for k, v in row.items()}
    _planning(row)
    _dispatch(row)
    return _reread(row) if row["usage"] == "reread_loss" else row


def _assignment(setup: Row, trace: Row) -> Row:
    """Fill unspecified axes with defaults that permit all downstream stages.

    Returns
    -------
    Row
        The unprojected assignment including requested trace levels.
    """
    raw: Row = {k: v[0] for k, v in AXES.items()}
    raw.update(run="real", mode="pressure")
    raw.update((k, v) for k, v in setup.items() if k != "initial")
    if setup.get("initial") == "unavailable":
        raw["usage"] = "initial_loss"
    raw.update(trace)
    return raw


def _complete(setup: Row, trace: Row) -> dict[str, Row] | None:
    """Complete a partial row with eligible defaults, keeping every requested level.

    Returns
    -------
    dict[str, Row] | None
        Both projections if the required inputs and stages can coexist.
    """
    raw = _assignment(setup, trace)
    observed = project(raw)
    if not observed or not trace.items() <= observed.items():
        return None
    actual = {k: raw[k] for k in SETUP if k != "initial"}
    actual["initial"] = "unavailable" if raw["usage"] == "initial_loss" else "known"
    if not setup.items() <= actual.items():
        return None
    return {"setup": actual, "trace": observed}


def pairs(row: Row) -> set[Pair]:
    """Enumerate only co-observed levels in canonical axis order.

    Returns
    -------
    set[Pair]
        Only pairs whose two levels were reached.

    Examples
    --------
    >>> pairs({"run":"dry", "mode":"critical", "outer":None})
    {(('mode', 'critical'), ('run', 'dry'))}
    """
    levels = sorted((k, v) for k, v in row.items() if v is not None)
    return set(itertools.combinations(levels, 2))


def _seeds(spec: Levels) -> cabc.Iterator[Pair]:
    """Enumerate inputs without consulting the independent denominator.

    Yields
    ------
    Pair
        Each cross-axis combination once, in canonical order.
    """
    for a, b in itertools.combinations(sorted(spec), 2):
        for x, y in itertools.product(spec[a], spec[b]):
            yield (a, x), (b, y)


def _goals() -> set[tuple[str, Pair]]:
    """Generate pair seeds independently of the exclusion table.

    Returns
    -------
    set[tuple[str, Pair]]
        A finite set of named setup and execution pairs.
    """
    goals = {("setup", pair) for pair in _seeds(SETUP)}
    goals.update(("trace", pair) for pair in _seeds(AXES) if _complete({}, dict(pair)))
    return goals


def _pack(pool: set[tuple[str, Pair]]) -> dict[str, Row]:
    """Preserve prior requirements as each possible pair joins this row.

    Returns
    -------
    dict[str, Row]
        One assignment that covers at least one remaining goal.

    Raises
    ------
    AssertionError
        When the unfilled pairs are inconsistent.
    """
    requested: dict[str, Row] = {"trace": {}, "setup": {}}
    candidate = None
    for view, pair in sorted(pool, key=lambda x: (x[0] != "trace", x[1])):
        augmented = requested[view] | dict(pair)
        if not requested[view].items() <= augmented.items():
            continue
        merged = requested | {view: augmented}
        if trial := _complete(merged["setup"], merged["trace"]):
            requested, candidate = merged, trial
    if candidate is None:
        msg = "no progress on the remaining pairs"
        raise AssertionError(msg)
    return candidate


def generate() -> Manifest:
    """Pack trace goals first, then remaining input pairs in lexical order.

    Returns
    -------
    Manifest
        Stable row IDs with input and execution projections.

    Examples
    --------
    >>> len(generate())
    101
    """
    pool = _goals()
    rows: Manifest = {}
    while pool:
        row = _pack(pool)
        key = digest(row)[:12]
        require(key not in rows, f"duplicate row {key}")
        rows[key] = row
        for name, values in row.items():
            pool.difference_update((name, p) for p in pairs(values))
    return dict(sorted(rows.items()))
