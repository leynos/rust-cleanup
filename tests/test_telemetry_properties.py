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
    COUNTER_FIELDS,
    FIELDS,
    MODES,
    OUTCOMES,
    EventEmitter,
)

# Explicit alphabets: the Unicode tables behind ``from_regex`` and bare
# ``text`` take over a second to build from cold, which trips ``too_slow``.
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


@example(cases=[("deleted", 10**12, True), ("failed", 10**12 + 1, False)])
@example(cases=[("deleted", True, False), ("duration_ms", float("nan"), False)])
@given(cases=st.lists(_FIELD_CASES, max_size=8, unique_by=operator.itemgetter(0)))
def test_a_record_holds_exactly_the_fields_within_the_vocabulary(
    cases: list[tuple[str, object, bool]],
) -> None:
    """Every refused field is absent and every kept field keeps its value."""
    for name, _, kept in cases:
        event(f"{'kept' if kept else 'refused'} {name}")
    sink = RecordingSink()

    EventEmitter(sink=sink).emit(
        "sweep", "finish", **{name: value for name, value, _ in cases}
    )

    (record,) = sink.records
    expected = {name: value for name, value, kept in cases if kept}
    assert set(record) == {"operation", "lifecycle", *expected}, f"from {cases!r}"
    for name, value in expected.items():
        if isinstance(value, float):
            # Three places, plus the float spacing near the upper bound.
            assert record[name] == pytest.approx(value, abs=0.0006), f"{name} moved"
        else:
            assert record[name] == value, f"{name} changed"
    json.dumps(record, allow_nan=False)
