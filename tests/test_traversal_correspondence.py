"""Reject changed raw evidence even when summaries and physical facts agree."""

import copy
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from traversal_child import run_probe
from traversal_contract import attributed, listing_delta, same_listings


def _report(root: Path, rows: list[tuple[str, str]]) -> dict:
    """Construct finite raw-only comparison input without any filesystem access.

    Returns
    -------
    dict
        For example, separate roots normalize to identical relative directories.
    """
    return {
        "targets": {"cold": str(root / "roots/cold/target")},
        "raw": [(kind, str(root / path)) for kind, path in rows],
        "listings": [],
        "physical": {"sentinel": "preserved"},
    }


def test_changed_whole_ancestor_cannot_relabel_a_cold_inventory(
    tmp_path: Path,
) -> None:
    """Qualify a real positive first, then alter only copied ancestor identities."""
    original = run_probe(tmp_path / "case", "legacy", "observe:mutate")
    attributed(original)
    changed = copy.deepcopy(original)
    for scope in changed["scopes"]:
        for phase, key in scope["lineage"]:
            if phase == "whole" and key == [original["targets"]["cold"]]:
                key[0] = original["targets"]["fallback"]
    assert changed["raw"] == original["raw"], "control changed actual raw work"
    assert changed["physical"] == original["physical"], (
        "control changed positive removals"
    )
    with pytest.raises(AssertionError, match="nested whole target identity changed"):
        attributed(changed)


@pytest.mark.parametrize("changed", ["kind", "foreign-path"])
def test_changed_raw_cannot_hide_behind_unchanged_summary(changed: str) -> None:
    """Raw event kinds and paths remain evidence even if summaries are unchanged."""
    first = _report(Path("/owned/first"), [("os.scandir", "roots/cold/target")])
    second = _report(Path("/owned/second"), [("os.scandir", "roots/cold/target")])
    same_listings(first, second)
    if changed == "kind":
        second["raw"][0] = ("os.listdir", second["raw"][0][1])
    else:
        second["raw"].append(("os.scandir", "/owned/second/roots/fallback/target"))
    assert first["listings"] == second["listings"], "summary control changed"
    with pytest.raises(AssertionError, match="added or removed a traversal"):
        same_listings(first, second)


def test_same_path_event_order_cannot_hide_behind_equal_counts() -> None:
    """A per-directory ordering change is distinct from enumeration interleaving."""
    rows = [("os.scandir", "roots/cold/target"), ("os.listdir", "roots/cold/target")]
    first = _report(Path("/owned/first"), rows)
    second = _report(Path("/owned/second"), list(reversed(rows)))
    with pytest.raises(AssertionError, match="reordered event kinds for a path"):
        same_listings(first, second)


def test_cross_directory_interleaving_keeps_the_declared_partial_order() -> None:
    """Distinct directory enumeration can vary without changing either history."""
    first = _report(
        Path("/owned/first"),
        [
            ("os.scandir", "roots/cold/target"),
            ("os.listdir", "roots/retained/target"),
            ("os.listdir", "roots/cold/target"),
        ],
    )
    second = _report(
        Path("/owned/second"),
        [
            ("os.scandir", "roots/cold/target"),
            ("os.listdir", "roots/cold/target"),
            ("os.listdir", "roots/retained/target"),
        ],
    )
    same_listings(first, second)


EVENTS = st.lists(
    st.tuples(
        st.sampled_from(("os.scandir", "os.listdir")),
        st.sampled_from(("roots/cold/target", "roots/retained/target", "processes")),
    ),
    max_size=12,
)


@given(EVENTS, EVENTS)
@example([("os.scandir", "roots/cold/target")], [])
@example([], [("os.scandir", "roots/cold/target")])
def test_signed_raw_delta_matches_independent_list_counts(
    before: list[tuple[str, str]], after: list[tuple[str, str]]
) -> None:
    """Translation preserves exact additions and removals under a list oracle."""
    expected = {
        key: after.count(key) - before.count(key)
        for key in set(before) | set(after)
        if after.count(key) != before.count(key)
    }
    first = _report(Path("/owned/first"), before)
    second = _report(Path("/owned/second"), after)
    assert listing_delta(first, second) == expected, "signed raw delta changed"
    assert listing_delta(second, first) == {
        key: -value for key, value in expected.items()
    }, "reversing the comparison lost removals"
