"""Independent finite denominator, regression witnesses and rejection controls."""

import copy
import itertools

import pytest
from matrix_contract import AXES, SETUP, generate, pairs, project
from matrix_pairs import observe, universe, verify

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
        "lease": ("free", "unknown", "fenced"),
        "protocol": ("present", "absent"),
        "run": ("real", "dry"),
        "outer": ("acquired", "busy", "fenced"),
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
    assert len(expected) == 329, "unexpected number of boundary cases"
    assert actual == expected, (expected - actual, actual - expected)


def test_matrix_covers_the_reviewed_contract() -> None:
    """The oracle rejects vacuous completeness from a smaller pair universe."""
    assert generate() == ROWS, "unstable IDs or execution order"
    setup = observe(SETUP, {n: r["setup"] for n, r in ROWS.items()}, execution=False)
    trace = observe(AXES, {n: r["trace"] for n, r in ROWS.items()}, execution=True)
    assert (len(ROWS), setup["raw"], setup["witnessed"]) == (101, 656, 656), setup
    assert (trace["raw"], trace["witnessed"], trace["unique_witnesses"]) == (
        1311,
        1053,
        325,
    ), trace
    assert trace["exclusions"]["one group after whole"] == 6, trace["exclusions"]


@pytest.mark.parametrize(
    ("stage", "later", "invented"),
    [
        ("lease", "outer", "acquired"),
        ("outer", "guard", "acquired"),
        ("outer", "removal", "success"),
        ("outer", "usage", "reread_loss"),
    ],
)
def test_fence_precludes_later_credit(stage: str, later: str, invented: str) -> None:
    """Reject a false execution witness even when all ordinary rows remain."""
    traces = {n: r["trace"] for n, r in ROWS.items()}
    # Isolate one impossible pair. No incidental veto can explain rejection.
    traces["forged"] = dict.fromkeys(AXES) | {stage: "fenced", later: invented}
    with pytest.raises(AssertionError, match="unreachable pair"):
        observe(AXES, traces, execution=True)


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
