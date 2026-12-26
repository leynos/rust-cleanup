"""Generated field and value combinations for the telemetry emitter.

Each strategy labels what it draws as kept or refused, so the expected record
is fixed by construction rather than by repeating the emitter's rules.
"""

import json
import operator
import string
from pathlib import Path

import pytest
from conftest import RecordingSink
from hypothesis import event, example, given
from hypothesis import strategies as st

from rust_cleanup.observability import (
    BOOLEAN_FIELDS,
    COUNTER_FIELDS,
    FIELDS,
    LIFECYCLES,
    MODES,
    OPERATIONS,
    OUTCOMES,
    TOKEN_FIELDS,
    EventEmitter,
)

# Explicit alphabets are cheaper from a cold Hypothesis store: they need no
# UTF-8 codec table, which takes a second or more to build.
_PRINTABLE = st.text(alphabet=string.printable, max_size=8)
_STRUCTURED = st.one_of(
    st.lists(st.integers(), max_size=2),
    st.dictionaries(_PRINTABLE, st.integers(), max_size=2),
    st.tuples(st.sampled_from(sorted(OUTCOMES))),
    st.binary(max_size=4),
    st.just(Path("srv/secret")),
)
_NOT_TEXT = st.one_of(st.none(), st.booleans(), st.integers(), _STRUCTURED)
_TOKENS = st.builds(
    operator.add,
    st.sampled_from(string.ascii_lowercase),
    st.text(alphabet=string.ascii_lowercase + string.digits + "_", max_size=31),
)
_NOT_TOKENS = st.sampled_from(["", "Run", "1run", "_run", "run-1", "run\n", "a" * 33])
_IN_BOUNDS = st.one_of(
    st.sampled_from([0, 10**12, float(10**12)]),
    st.integers(min_value=0, max_value=10**12),
    st.floats(min_value=0, max_value=10**12),
)
_OUT_OF_BOUNDS = st.one_of(
    st.sampled_from([-1, 10**12 + 1, float("nan"), float("inf"), float("-inf")]),
    st.integers(max_value=-1),
    st.integers(min_value=10**12 + 1),
    st.floats(max_value=0, exclude_max=True),
    st.floats(min_value=10**12, exclude_min=True),
    st.booleans(),
    st.none(),
    _PRINTABLE,
    _STRUCTURED,
)


def _cases(
    names: st.SearchStrategy[str], values: st.SearchStrategy[object], *, kept: bool
) -> st.SearchStrategy[tuple[str, object, bool]]:
    """Label each drawn name and value with whether the record should hold it.

    Returns
    -------
    hypothesis.strategies.SearchStrategy[tuple[str, object, bool]]
        Name, value and label.
    """
    return st.tuples(names, values, st.just(kept))


_COUNTERS = st.sampled_from(sorted(COUNTER_FIELDS))
_FIELD_CASES = st.one_of(
    _cases(_COUNTERS, _IN_BOUNDS, kept=True),
    _cases(_COUNTERS, _OUT_OF_BOUNDS, kept=False),
    _cases(st.just("dry_run"), st.booleans(), kept=True),
    _cases(
        st.just("dry_run"),
        st.one_of(st.none(), st.integers(), _PRINTABLE, _STRUCTURED),
        kept=False,
    ),
    _cases(st.just("outcome"), st.sampled_from(sorted(OUTCOMES)), kept=True),
    _cases(st.just("mode"), st.sampled_from(sorted(MODES)), kept=True),
    _cases(st.just("outcome"), _TOKENS.filter(lambda t: t not in OUTCOMES), kept=False),
    _cases(st.just("mode"), _TOKENS.filter(lambda t: t not in MODES), kept=False),
    _cases(st.just("correlation"), _TOKENS, kept=True),
    _cases(
        st.sampled_from(["outcome", "mode", "correlation"]),
        st.one_of(_NOT_TOKENS, _NOT_TEXT),
        kept=False,
    ),
    # ``operation``, ``lifecycle`` and ``self`` would collide with parameters.
    _cases(
        st.one_of(st.sampled_from(["Deleted", "deleted_", "path"]), _TOKENS).filter(
            lambda name: name not in FIELDS | {"operation", "lifecycle", "self"}
        ),
        st.one_of(_IN_BOUNDS, _TOKENS, st.booleans()),
        kept=False,
    ),
)


@example(
    cases=[("deleted", 10**12, True), ("failed", 10**12 + 1, False)],
    operation="sweep",
    lifecycle="finish",
)
@example(
    cases=[("deleted", True, False), ("duration_ms", float("nan"), False)],
    operation="lock",
    lifecycle="start",
)
@given(
    cases=st.lists(_FIELD_CASES, max_size=8, unique_by=operator.itemgetter(0)),
    operation=st.sampled_from(["sweep", "deletion", "lock"]),
    lifecycle=st.sampled_from(["start", "finish"]),
)
def test_a_record_holds_exactly_the_fields_within_the_vocabulary(
    cases: list[tuple[str, object, bool]], operation: str, lifecycle: str
) -> None:
    """Every refused field is absent and every kept field keeps its value."""
    for name, _, kept in cases:
        event(f"{'kept' if kept else 'refused'} {name}")
    sink = RecordingSink()

    EventEmitter(sink=sink).emit(
        operation, lifecycle, **{name: value for name, value, _ in cases}
    )

    (record,) = sink.records
    expected = {name: value for name, value, kept in cases if kept}
    assert set(record) == {"operation", "lifecycle", *expected}, f"from {cases!r}"
    assert (record["operation"], record["lifecycle"]) == (operation, lifecycle), (
        "renamed"
    )
    for name, value in expected.items():
        if isinstance(value, float):
            # Three places, plus the float spacing near the upper bound.
            assert record[name] == pytest.approx(value, abs=0.0006), f"{name} moved"
        else:
            assert record[name] == value, f"{name} changed"
    json.dumps(record, allow_nan=False)


def test_the_vocabulary_is_the_documented_one() -> None:
    """Pin every set the properties draw on, so that none can drift unseen."""
    # ruff: ignore[split-static-string] - a word list reads better here.
    assert set(OPERATIONS) == set(
        "invocation sweep discovery lock state_load state_save deletion "
        "active_build_inspection filesystem_decision recovery_watermark "
        "unresolved_pressure sidecar_publication".split()
    ), "the operations drifted"
    assert set(LIFECYCLES) == {"start", "finish"}, "the lifecycles drifted"
    assert set(MODES) == {"normal", "pressure", "critical"}, "the modes drifted"
    # ruff: ignore[split-static-string] - a word list reads better here.
    assert set(OUTCOMES) == set(
        "completed failed acquired contended loaded absent malformed saved clean "
        "uncertain complete incomplete reached not_reached skipped unresolved".split()
    ), "the outcomes drifted"
    # ruff: ignore[split-static-string] - a word list reads better here.
    assert set(COUNTER_FIELDS) == set(
        "duration_ms scanned protected eligible deleted failed holdings "
        "filesystems unknown_activity unidentified omitted roots retry_rounds "
        "uncertain_inspections retried_processes unsettled_processes "
        "protected_active_build protected_changed protected_lease_held "
        "protected_lease_unknown protected_path_replaced".split()
    ), "the counters drifted"
    # ruff: ignore[split-static-string] - a word list reads better here.
    assert set(TOKEN_FIELDS) == set(
        "operation lifecycle outcome correlation mode".split()
    ), "the tokens drifted"
    assert set(BOOLEAN_FIELDS) == {"dry_run"}, "the flags drifted"
