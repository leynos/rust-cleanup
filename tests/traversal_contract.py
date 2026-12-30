"""Independent declarations for the three-target source traversal schedule.

The count matrix follows the fixture roles and directed mode, not the measured
counter. For example, preview can enrol the aggregate but never an individual
target or attempt a whole/group removal.
"""

import collections
import re
from pathlib import Path

from matrix_contract import require


def _leaf(scope: dict) -> tuple[str, list[str]]:
    """Read one full identity without collapsing target/profile/grammar/hash.

    Returns
    -------
    tuple
        The most specific phase and its key.
    """
    return scope["lineage"][-1]


def _expected(report: dict) -> dict[str, int]:
    """Declare mode counts independently from measured wrappers.

    Returns
    -------
    dict
        The fixed three-target matrix under its named input assumptions.
    """
    observation, operation, *identity = report["mode"].split(":")
    require(
        observation in {"observe", "disabled"}, "quiet row has no scope qualification"
    )
    expected = {"discovery": 1, "root": 1, "enrolment": 1, "inventory": 3}
    if operation == "preview":
        expected.update(process=1, survey=1)
    else:
        expected.update({
            "process": 4 if operation == "mutate" and observation != "disabled" else 3,
            "survey": 3 if identity else 4,
            "enrol-one": 3,
            "verify-enrolment": 3 if identity else 6,
            "whole": 2,
            "whole-inventory": 2,
        })
        if operation == "mutate" and observation != "disabled":
            expected.update(group=1, classifier=1, executable=1, revalidation=1)
    return expected


def _identities(report: dict, expected: dict[str, int]) -> None:
    """Keep target multiplicities and the complete group key independent of totals."""
    targets = report["targets"]
    group = [targets["retained"], "debug", report["layout"], "0123456789abcdef"]
    require(
        [_leaf(s)[1] for s in report["scopes"] if _leaf(s)[0] == "group"]
        == ([group] if expected.get("group") else []),
        "group full identity correspondence",
    )
    for phase in ("inventory", "enrol-one", "verify-enrolment"):
        found = collections.Counter(
            _leaf(scope)[1][0] for scope in report["scopes"] if _leaf(scope)[0] == phase
        )
        times = (
            2
            if phase == "verify-enrolment"
            and not report["mode"].endswith(":unavailable")
            else 1
        )
        required = dict.fromkeys(targets.values(), times) if expected.get(phase) else {}
        require(found == required, phase + " full target correspondence")


def _intervals(scopes: list[dict], raw: list, targets: dict) -> None:
    """Reconcile nested lineages with raw intervals and declared fixture paths."""
    for scope in scopes:
        _interval(scope, scopes, raw, targets)


def _interval(scope: dict, scopes: list[dict], raw: list, targets: dict) -> None:
    """Validate one original interval before its parent and path correspondence."""
    require(
        scope["returned"] and scope["error"] is None,
        "incomplete scope returned qualification",
    )
    begin, end = scope["start"], scope["end"]
    require(
        type(begin) is int and type(end) is int and 0 <= begin <= end <= len(raw),
        "invalid raw interval",
    )
    _parent(scope, scopes)
    _placed_paths(scope, raw[begin:end], targets)


def _parent(scope: dict, scopes: list[dict]) -> None:
    """Require exactly one enclosing complete lineage prefix for a nested interval."""
    ancestors = scope["lineage"][:-1]
    if not ancestors:
        return
    parents = [
        p
        for p in scopes
        if p["lineage"] == ancestors
        and p["start"] <= scope["start"]
        and scope["end"] <= p["end"]
    ]
    require(len(parents) == 1, "missing or misplaced parent interval")


def attributed(report: dict) -> None:
    """Require declared calls, identities and independently placed raw intervals."""
    expected = _expected(report)
    require(
        collections.Counter(_leaf(s)[0] for s in report["scopes"]) == expected,
        "declared phase count correspondence",
    )
    _identities(report, expected)
    _intervals(report["scopes"], report["raw"], report["targets"])
    observation, operation, *_ = report["mode"].split(":")
    _ordered(report["scopes"], "off" if observation == "disabled" else operation)


def _placed_paths(scope: dict, events: list, targets: dict) -> None:
    """Check distinctive directories within declared operation intervals."""
    kind, key = _leaf(scope)
    _whole_ancestor(scope)
    paths = [Path(path) for _, path in events]
    _target_paths(kind, key, paths)
    if kind == "survey":
        require(key == [targets["fallback"]], "fallback attributed to another target")
    if kind in {"whole", "whole-inventory"}:
        require(
            key[0] in {targets["cold"], targets["fallback"]},
            "whole phase attributed to retained target",
        )
    if kind == "process":
        require(
            len(paths) == 1 and paths[0].name == "processes",
            "process scope lost actual enumeration",
        )


def _whole_ancestor(scope: dict) -> None:
    """Bind each whole activity inventory to its original whole target."""
    kind, key = _leaf(scope)
    if kind != "whole-inventory":
        return
    ancestors = [
        parent_key for phase, parent_key in scope["lineage"][:-1] if phase == "whole"
    ]
    require(
        ancestors and all(ancestor == key for ancestor in ancestors),
        "nested whole target identity changed",
    )


def _target_paths(kind: str, key: list[str], paths: list[Path]) -> None:
    """Target-local operations cannot acquire paths from another target."""
    if kind in {"inventory", "whole-inventory", "survey", "veto", "revalidation"}:
        target = Path(key[0])
        require(paths, "required target scope lost its raw interval")
        require(
            all(path.is_relative_to(target) for path in paths),
            "target scope contains a foreign traversal",
        )
        if kind in {"inventory", "whole-inventory", "survey"}:
            require(target in paths, "target root absent from declared interval")


def _ordered(scopes: list[dict], operation: str) -> None:
    """Require partial order without depending on directory enumeration order."""
    positions = {
        kind: [s for s in scopes if _leaf(s)[0] == kind]
        for kind in ("discovery", "inventory", "whole", "group")
    }
    discovery = positions["discovery"][0]
    require(
        all(discovery["end"] <= s["start"] for s in positions["inventory"]),
        "inventory shifted into discovery",
    )
    if operation != "preview":
        _planning_before_whole(positions["inventory"], positions["whole"])
    if operation == "mutate":
        group = positions["group"][0]
        require(
            all(w["end"] <= group["start"] for w in positions["whole"]),
            "group work preceded whole checks",
        )


def _planning_before_whole(inventories: list[dict], wholes: list[dict]) -> None:
    """Every ordinary inventory finishes before any whole operation begins."""
    require(
        all(i["end"] <= w["start"] for i in inventories for w in wholes),
        "whole check preceded fixed planning",
    )


def _event_histories(report: dict) -> dict[str, list[str]]:
    """Keep chronological event kinds at each normalized owned directory.

    Returns
    -------
    dict
        Separate directories may interleave; a directory's own history cannot.
    """
    root = Path(report["targets"]["cold"]).parents[2]
    found: dict[str, list[str]] = {}
    for kind, name in report["raw"]:
        require(
            kind in {"os.scandir", "os.listdir"} and isinstance(name, str),
            "unknown raw listing event",
        )
        path = Path(name)
        require(path.is_relative_to(root), "foreign raw listing root")
        parts = (
            "$holding"
            if re.fullmatch(r"\.rust-cleanup-removing-[0-9a-f]{16}", part)
            else part
            for part in path.relative_to(root).parts
        )
        found.setdefault("/".join(parts), []).append(kind)
    return found


def _event_counts(histories: dict[str, list[str]]) -> collections.Counter:
    """Count raw event/path pairs without merging distinct event kinds.

    Returns
    -------
    collections.Counter
        For example, listdir and scandir at one path remain separate keys.
    """
    return collections.Counter(
        (kind, path) for path, kinds in histories.items() for kind in kinds
    )


def listing_delta(first: dict, second: dict) -> dict[tuple[str, str], int]:
    """Retain signed raw deltas, including removed observations.

    Returns
    -------
    dict
        One removed event has value minus one; zero entries are omitted.
    """
    before = _event_counts(_event_histories(first))
    after = _event_counts(_event_histories(second))
    return {
        key: delta
        for key in before.keys() | after.keys()
        if (delta := after[key] - before[key]) != 0
    }


def same_listings(first: dict, second: dict) -> None:
    """Compare raw per-directory histories and independent physical outcomes.

    Only owned case roots and certified random holding components normalize.
    Cross-directory enumeration interleaving is deliberately unspecified.
    """
    before = _event_histories(first)
    after = _event_histories(second)
    require(
        _event_counts(before) == _event_counts(after),
        "observation added or removed a traversal",
    )
    require(before == after, "observation reordered event kinds for a path")
    require(
        first["physical"] == second["physical"], "observation changed physical outcomes"
    )
