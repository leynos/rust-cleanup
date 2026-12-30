"""Independent finite denominator, regression witnesses and rejection controls."""

import copy
import itertools
import typing as typ

import pytest
from matrix_contract import AXES, SETUP, generate, pairs, project
from matrix_pairs import observe, universe, verify

if typ.TYPE_CHECKING:
    from matrix_contract import Row

ROWS = generate()


def test_small_model_has_no_uncertified_exclusions() -> None:
    """Exhaust every flow-changing dimension with equivalent values collapsed."""
    spec = {
        "mode": ("normal", "pressure"),
        "activity": ("stale", "equal"),
        "evidence": ("older", "equal", "recent", "unavailable"),
        "owner": ("free", "active"),
        "layout": ("legacy", "per-unit"),
        "access": ("strict", "disabled"),
        "lease": ("free", "unknown"),
        "protocol": ("present", "absent"),
        "run": ("real", "dry"),
        "outer": ("acquired", "busy"),
        "guard": ("acquired", "unknown"),
        "removal": ("success", "partial"),
        "usage": ("initial_loss", "known", "reread_loss"),
    }
    actual = set()
    for levels in itertools.product(*spec.values()):
        projected = project(dict(zip(spec, levels, strict=True)))
        if projected:
            actual.update(pairs(projected))
    expected = {p for p, reason in universe(spec, execution=True).items() if not reason}
    assert len(expected) == 297, "unexpected number of boundary cases"
    assert actual == expected, (expected - actual, actual - expected)


def test_matrix_covers_the_reviewed_contract() -> None:
    """The oracle rejects vacuous completeness from a smaller pair universe."""
    assert generate() == ROWS, "unstable IDs or execution order"
    setup = observe(SETUP, {n: r["setup"] for n, r in ROWS.items()}, execution=False)
    trace = observe(AXES, {n: r["trace"] for n, r in ROWS.items()}, execution=True)
    assert (len(ROWS), setup["raw"], setup["witnessed"]) == (89, 622, 622), setup
    assert (trace["raw"], trace["witnessed"], trace["unique_witnesses"]) == (
        1214,
        992,
        299,
    ), trace
    assert trace["exclusions"]["one group after whole"] == 5, trace["exclusions"]


def test_unique_witness_cannot_be_dropped() -> None:
    """Use a specific first witness found independently in the covered rows."""
    traces = {n: r["trace"] for n, r in ROWS.items()}
    supply = {n: pairs(r) for n, r in traces.items()}
    key = next(
        i
        for i, p in supply.items()
        if p - set().union(*(s for j, s in supply.items() if i != j))
    )
    del traces[key]
    with pytest.raises(AssertionError, match="missing pair"):
        observe(AXES, traces, execution=True)


@pytest.mark.parametrize(
    ("axis", "value", "message"),
    [
        ("guard", "acquired", "unreachable pair"),
        ("layout", "third", "unknown level"),
        ("group_ttl", None, "wrong axes"),
    ],
)
def test_forged_observation_fails(axis: str, value: str | None, message: str) -> None:
    """Dry-run credit cannot be fabricated by marking an uncalled guard."""
    dry = next(r["trace"] for r in ROWS.values() if r["trace"]["run"] == "dry")
    forged = dry.copy()
    if value is None:
        del forged[axis]
    else:
        forged[axis] = value
    with pytest.raises(AssertionError, match=message):
        observe(AXES, {"forged": forged}, execution=True)


def test_swapped_valid_setup_still_fails() -> None:
    """A different command source cannot inherit another row's evidence."""
    forged = copy.deepcopy(ROWS)
    next(iter(forged.values()))["setup"]["whole_ttl"] = (
        "custom"
        if next(iter(ROWS.values()))["setup"]["whole_ttl"] == "default"
        else "default"
    )
    with pytest.raises(AssertionError, match="unexpected observation"):
        verify(ROWS, forged)


def test_incomplete_lifecycle_cannot_attest() -> None:
    """Cancellation after a successful call still requires completed teardown."""
    from matrix_receipt import Run

    run = Run()
    node = "test_combined_sequences.py::test_example"
    run.record(node, "setup", None)
    run.record(node, "call", None)
    with pytest.raises(AssertionError, match="incomplete phases"):
        run.finish()
    with pytest.raises(AssertionError, match="wrong phase"):
        run.record(node, "call", None)


def test_duplicate_ids_cannot_reuse_a_passing_result() -> None:
    """Even different paths cannot reach the same assignment twice."""
    from matrix_receipt import Run

    run = Run()
    key, row = next(iter(ROWS.items()))
    test = f"test_combined_matrix.py::test_combined_matrix[{key}]"
    observed = {
        "name": key,
        **row,
        "status": 0,
        "reads": [70],
        "confirmed": 0,
        "policy": {},
        "guards": [],
        "terminal": [],
    }
    run.record(test, "setup", None)
    run.record(test, "call", observed)
    other = "copy/" + test
    run.record(other, "setup", None)
    with pytest.raises(AssertionError, match="duplicate ID"):
        run.record(other, "call", observed)


@pytest.mark.parametrize("removal", ["success", "partial", "refusal"])
def test_normal_loss_requires_actual_group_entry(removal: str) -> None:
    """A stale whole alone spends no normal reading, even before a guard veto."""
    row: Row = {axis: values[0] for axis, values in AXES.items()}
    row.update(run="real", mode="normal", usage="reread_loss", removal=removal)
    assert project(row) == row, row
    assert project(row | {"run": "dry"}) is None, row
    assert project(row | {"guard": "busy"}) is None, row
    assert project(row | {"outer": "unknown"}) is None, row
    assert project(row | {"evidence": "recent"}) is None, row
