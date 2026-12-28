"""Generated records for the StatsD renderer's own refusals and written text.

The renderer is handed records directly here, as a forged record would arrive,
so nothing relies on the emitter having filtered them first.
"""

from hypothesis import example, given
from hypothesis import strategies as st
from telemetry_vocabulary import COUNTER_FIELDS, MODES, OPERATIONS, OUTCOMES

from rust_cleanup.statsd_lines import render_statsd_lines

_LABELS = ("outcome", "mode", "dry_run")
_BOUNDED = st.one_of(st.integers(0, 10**12), st.floats(0, 10**12))
_COUNTERS = st.sampled_from(sorted(COUNTER_FIELDS))
_ACCEPTED = st.builds(
    lambda operation, counters, labels: {
        "operation": operation,
        "lifecycle": "finish",
        **counters,
        **labels,
    },
    st.sampled_from(sorted(OPERATIONS)),
    st.dictionaries(_COUNTERS, _BOUNDED, max_size=3),
    st.fixed_dictionaries(
        {},
        optional={
            "outcome": st.sampled_from(sorted(OUTCOMES)),
            "mode": st.sampled_from(sorted(MODES)),
            "dry_run": st.booleans(),
        },
    ),
)
_UNKNOWN_NAMES = st.one_of(
    st.sampled_from(["Deleted", "deleted_", "duration", "span", "correlation"]),
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=1, max_size=20),
).filter(lambda name: name not in COUNTER_FIELDS | {*_LABELS, "operation", "lifecycle"})
_STRUCTURED = st.sampled_from([[1], {"a": 1}, (1,), {1}, b"1"])
_REFUSED_NUMBERS = st.one_of(
    st.sampled_from([True, False, float("nan"), float("inf"), float("-inf")]),
    st.sampled_from([-1, 10**12 + 1, "7", None]),
    st.integers(max_value=-1),
    st.floats(min_value=10**12, exclude_min=True),
    _STRUCTURED,
)
_REFUSED_LABELS = st.one_of(
    st.sampled_from(["Completed", "true", "sk_live", "/srv/x", "a\nb", 1, None]),
    _STRUCTURED,
)


def _series(lines: list[str]) -> dict[tuple[str, str], str]:
    """Identify each line by its full series name and StatsD type.

    Returns
    -------
    dict[tuple[str, str], str]
        Written number keyed by name and type, one entry for each line.
    """
    series: dict[tuple[str, str], str] = {}
    for line in lines:
        head, kind = line.split("|")[:2]
        name, text = head.split(":")
        series[name, kind] = text
    assert len(series) == len(lines), f"a series was written twice: {lines}"
    return series


def _timer_or_counter(operation: object, field: str) -> tuple[str, str]:
    """Name the series a numeric field belongs to.

    Returns
    -------
    tuple[str, str]
        The duration timer, or the counter named after the field.
    """
    if field == "duration_ms":
        return f"rust_cleanup.{operation}.duration", "ms"
    return f"rust_cleanup.{operation}.{field}", "c"


@example(
    record={"operation": "sweep", "lifecycle": "finish", "deleted": 10**12},
    unknown={"deleted_": 1},
    refused=({"failed": 10**12 + 1, "scanned": True}, {"mode": "/srv/x"}),
)
@given(
    record=_ACCEPTED,
    unknown=st.dictionaries(_UNKNOWN_NAMES, _BOUNDED, min_size=1, max_size=3),
    refused=st.tuples(
        st.dictionaries(_COUNTERS, _REFUSED_NUMBERS, max_size=3),
        st.dictionaries(st.sampled_from(_LABELS), _REFUSED_LABELS),
    ),
)
def test_a_refused_field_changes_no_line(
    record: dict[str, object],
    unknown: dict[str, object],
    refused: tuple[dict[str, object], dict[str, object]],
) -> None:
    """Neither an unknown name nor a refused value can add or alter a series."""
    counters, labels = refused
    additions = {**unknown, **counters, **labels}
    forged = record | {k: v for k, v in additions.items() if k not in record}

    lines = render_statsd_lines(record)
    # Two empty or stripped outputs would also compare equal, so the accepted
    # record's own values, names and labels must be there first.
    operation = record["operation"]
    expected = {
        _timer_or_counter(operation, name): value
        for name, value in record.items()
        if name in COUNTER_FIELDS
    }
    written = {key: float(text) for key, text in _series(lines[1:]).items()}
    assert written == expected, f"{record!r} was not written whole"
    assert lines[0].startswith(f"rust_cleanup.{operation}.span:1|c|"), "no span"
    tags = "|#" + ",".join(
        f"{name}:{str(record.get(name, 'unset')).lower()}" for name in _LABELS
    )
    for line in lines:
        assert line.startswith(f"rust_cleanup.{operation}."), f"misnamed {line}"
        assert line.endswith(tags), f"{line} is not labelled {tags}"
    assert render_statsd_lines(forged) == lines, f"{additions!r} changed the lines"


@example(value=0.1234567)
@example(value=5e-324)
@example(value=-0.0)
@example(value=float(10**12))
@given(value=st.floats(min_value=-0.0, max_value=10**12))
def test_a_written_value_reads_back_as_the_record_value(value: float) -> None:
    """A counter and a timer are written in full, unsigned and exponent-free."""
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "deleted": value,
        "duration_ms": value,
    })

    written = _series(lines[1:])
    counter = ("rust_cleanup.sweep.deleted", "c")
    timer = ("rust_cleanup.sweep.duration", "ms")
    assert set(written) == {counter, timer}, f"{value!r} was exported as {lines}"
    for text in written.values():
        # ruff: ignore[float-equality-comparison] - exact read-back is the claim.
        assert float(text) == value, f"{value!r} was written {text}"
        assert not set(text) & set("eE+-"), f"{value!r} was written {text}"
