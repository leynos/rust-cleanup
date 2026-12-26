"""Contracts for rendering one bounded record as StatsD metric lines.

The renderer is the pure half of the export, so these tests pin the series
derived from a record and the label set every line carries. They also pin what
it refuses: a start boundary, an operation outside the vocabulary, a
non-numeric or non-finite counter, a forged label value, and any value that
could name a path or a secret.
"""

import math
import typing as typ

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup.observability import COUNTER_FIELDS, MODES, OPERATIONS, OUTCOMES
from rust_cleanup.statsd_lines import (
    METRIC_PREFIX,
    UNSET_LABEL,
    render_statsd_lines,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# Every line carries these tags, in this order. A metric family whose series
# disagree on label names is rejected by Prometheus, so the order and the
# presence of each label are part of the contract.
_LABEL_FIELDS = ("outcome", "mode", "dry_run")


def _tags(line: str) -> dict[str, str]:
    """Return a line's DogStatsD tags as a mapping.

    Returns
    -------
    dict[str, str]
        The tag names and values in the order they were written.
    """
    _, separator, tag_text = line.partition("|#")
    assert separator, f"line carries no tag section: {line!r}"
    return dict(pair.split(":", 1) for pair in tag_text.split(","))


def _metric(line: str) -> str:
    """Return the name and value halves of a line, without its tags.

    Returns
    -------
    str
        The ``name:value|type`` prefix.
    """
    return line.split("|#", maxsplit=1)[0]


def test_finish_record_renders_one_span_one_timer_and_one_counter_per_field() -> None:
    """A finish record becomes exactly the series its fields describe."""
    lines = render_statsd_lines({
        "operation": "deletion",
        "lifecycle": "finish",
        "outcome": "completed",
        "mode": "pressure",
        "duration_ms": 12.346,
        "deleted": 3,
        "failed": 1,
    })

    tags = "|#outcome:completed,mode:pressure,dry_run:unset"
    assert len(lines) == 4, f"one record rendered {len(lines)} series"
    assert _metric(lines[0]) == "rust_cleanup.deletion.span:1|c", (
        "the span count is not the first series"
    )
    assert _metric(lines[1]) == "rust_cleanup.deletion.duration:12.346|ms", (
        "the duration was not sent as a millisecond timer"
    )
    assert _metric(lines[2]) == "rust_cleanup.deletion.deleted:3|c", (
        "the deleted counter changed"
    )
    assert _metric(lines[3]) == "rust_cleanup.deletion.failed:1|c", (
        "the failed counter changed"
    )
    assert all(_tags(line) == _tags(lines[0]) for line in lines), (
        "the series disagree about their label set"
    )
    assert _tags(lines[0]) == {
        "outcome": "completed",
        "mode": "pressure",
        "dry_run": UNSET_LABEL,
    }, "the label values changed"
    assert tags not in _metric(lines[0]), "the tags leaked into the metric name"


def _duration_lines(value: float) -> list[str]:
    """Render one sweep record holding only a duration.

    Returns
    -------
    list[str]
        The rendered lines that name the duration series.
    """
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "duration_ms": value,
    })
    return [line for line in lines if ".duration:" in line]


def test_the_duration_series_is_a_timer_and_uses_exponent_free_values() -> None:
    """A duration is sent with the millisecond type the exporter converts."""
    (line,) = _duration_lines(0.0005)

    assert line == (
        "rust_cleanup.sweep.duration:0.0005|ms|#outcome:unset,mode:unset,dry_run:unset"
    ), "a small duration was not sent as a millisecond timer"


@pytest.mark.parametrize(
    "record",
    [
        {"operation": "sweep", "lifecycle": "start"},
        {"operation": "sk_live_51h8xq", "lifecycle": "finish"},
        {"lifecycle": "finish"},
        {"operation": "sweep"},
    ],
)
def test_a_record_outside_the_vocabulary_renders_nothing(
    record: cabc.Mapping[str, object],
) -> None:
    """Only a finish boundary of a known operation is exportable."""
    assert not render_statsd_lines(record), (
        f"a non-exportable record produced lines: {record!r}"
    )


def test_every_label_is_written_even_when_the_record_omits_it() -> None:
    """A metric family keeps one label set whichever record emits it."""
    (line,) = render_statsd_lines({"operation": "lock", "lifecycle": "finish"})

    assert list(_tags(line).items()) == [
        ("outcome", UNSET_LABEL),
        ("mode", UNSET_LABEL),
        ("dry_run", UNSET_LABEL),
    ], "an omitted label was not sent as the unset sentinel"
    assert tuple(_tags(line)) == _LABEL_FIELDS, "the label order changed"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("outcome", "sk_live_51h8xq"),
        ("mode", "sk_live_51h8xq"),
        ("outcome", "/home/user/.ssh/id_rsa"),
        ("mode", "critical\ninjected"),
        ("dry_run", "true"),
        ("scanned", "/home/user/target"),
        ("deleted", -1),
        ("failed", 10**15),
        ("duration_ms", float("nan")),
        ("duration_ms", float("inf")),
        ("omitted", True),
    ],
)
def test_values_outside_the_vocabulary_are_never_exported(
    field: str, value: object
) -> None:
    """A forged label is dropped and a forged counter is never sent."""
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "outcome": "completed",
        field: value,
    })

    serialized = "\n".join(lines)
    for leaked in ("sk_live", "/home/user", "injected", "nan", "inf"):
        assert leaked not in serialized.lower(), f"{leaked!r} reached the exporter"
    if field in _LABEL_FIELDS:
        assert _tags(lines[0])[field] == UNSET_LABEL, (
            f"{field} accepted a value outside its vocabulary"
        )
    else:
        assert [line for line in lines if f".{field}:" in line] == [], (
            f"{field} exported an unbounded value"
        )


def test_the_correlation_token_and_lifecycle_are_never_exported() -> None:
    """Per-run tokens travel as neither a tag nor part of the name."""
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "outcome": "completed",
        "correlation": "run_abc123",
    })

    serialized = "\n".join(lines)
    assert "run_abc123" not in serialized, "the correlation token was exported"
    for line in lines:
        assert set(_tags(line)) == set(_LABEL_FIELDS), "an extra label was exported"


def test_every_exported_name_and_label_comes_from_the_fixed_vocabulary() -> None:
    """Names and labels are the vocabulary's, not a second naming scheme."""
    operation = "filesystem_decision"
    record = {
        "operation": operation,
        "lifecycle": "finish",
        "outcome": "completed",
        "mode": "normal",
        "dry_run": True,
        **dict.fromkeys(COUNTER_FIELDS, 1),
    }

    lines = render_statsd_lines(record)

    assert operation in OPERATIONS, "the test record left the vocabulary"
    assert len(lines) == len(COUNTER_FIELDS) + 1, (
        "a counter field was dropped from an all-valid record"
    )
    for line in lines:
        name = _metric(line).partition(":")[0]
        prefix, exported_operation, series = name.split(".", maxsplit=2)
        assert prefix == METRIC_PREFIX, "a metric left the package prefix"
        assert exported_operation == operation, "the operation name drifted"
        assert series in COUNTER_FIELDS | {"span", "duration"}, (
            f"an unexpected series was exported: {series}"
        )
        assert _tags(line)["outcome"] in OUTCOMES, "an outcome left the vocabulary"
        assert _tags(line)["mode"] in MODES, "a mode left the vocabulary"
        assert _tags(line)["dry_run"] == "true", "the dry-run flag was not exported"


def test_the_series_names_are_distinct_for_every_counter_field() -> None:
    """Each counter field maps to one series, so two fields cannot collide."""
    record = {
        "operation": "sweep",
        "lifecycle": "finish",
        **dict.fromkeys(COUNTER_FIELDS, 1),
    }

    names = [
        _metric(line).split(":", maxsplit=1)[0] for line in render_statsd_lines(record)
    ]

    assert len(names) == len(set(names)), f"two fields share a series: {sorted(names)}"
    assert "rust_cleanup.sweep.duration" in names, "the duration series is missing"


@pytest.mark.parametrize(
    ("value", "rendered"),
    [
        (12.346, "12.346"),
        (3, "3"),
        (0.0005, "0.0005"),
        (250.0, "250"),
        (1e-5, "0.00001"),
    ],
)
def test_a_value_is_written_as_the_record_carries_it(
    value: float, rendered: str
) -> None:
    """Rounding belongs to the emitter, and no value is written in exponent form.

    A sub-millisecond duration is a real reading, so re-rounding it here would
    silently lose it. The emitter rounds every counter to three places, so an
    in-range value never renders in exponent form; the fallback exists for a
    record supplied directly with one that would, which the last case exercises.
    """
    (line,) = _duration_lines(value)

    assert _metric(line) == f"rust_cleanup.sweep.duration:{rendered}|ms", (
        f"{value!r} was not written as the record carries it"
    )
    assert "e" not in _metric(line).split(":", maxsplit=1)[1].lower(), (
        "a value rendered in exponent form"
    )


@pytest.mark.parametrize(
    ("value", "rendered"),
    [
        pytest.param(1.2345678e-05, "0.000012345678", id="many-digits"),
        pytest.param(1e-07, "0.0000001", id="below-six-decimals"),
        pytest.param(-0.0, "0", id="negative-zero"),
    ],
)
def test_a_tiny_value_keeps_every_digit(value: float, rendered: str) -> None:
    """A value ``repr`` writes with an exponent loses no digit when expanded.

    The emitter rounds to three places, so only a record handed straight to the
    renderer can carry such a value. Negative zero passes the lower bound and
    must not be sent with a sign.
    """
    (line,) = _duration_lines(value)

    assert _metric(line) == f"rust_cleanup.sweep.duration:{rendered}|ms", (
        f"{value!r} was not written in full"
    )


@pytest.mark.parametrize(
    ("flag", "tagged"),
    [pytest.param(False, "false", id="false"), pytest.param(True, "true", id="true")],
)
def test_the_dry_run_flag_is_written_as_its_boolean_value(
    *, flag: bool, tagged: str
) -> None:
    """A real sweep tags ``dry_run:false``; only an absent flag is ``unset``.

    The operator queries separate real sweeps from dry runs by this tag, so a
    bare-truthiness check that rendered ``False`` as ``unset`` would put both in
    the same series and still pass the presence-only tests.
    """
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "outcome": "completed",
        "dry_run": flag,
    })

    assert _tags(lines[0])["dry_run"] == tagged, (
        f"a {flag!r} flag was tagged {_tags(lines[0])['dry_run']!r}"
    )


@example(10**12)
@example(10**12 + 1)
@given(st.integers())
def test_render_never_emits_a_negative_or_oversized_counter(value: int) -> None:
    """Any integer outside the vocabulary bound is dropped, never written.

    The renderer is the last guard before the exporter, so no integer, however
    large or negative, may become a metric line.
    """
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "deleted": value,
    })

    written = [line for line in lines if ".deleted:" in line]
    if 0 <= value <= 10**12:
        assert written, "a bounded counter was dropped"
    else:
        assert not written, f"an out-of-range value was written: {value!r}"


@given(st.floats(allow_nan=True, allow_infinity=True))
def test_render_never_emits_a_non_finite_timer(value: float) -> None:
    """A NaN or infinite duration is dropped, so a parser never sees it."""
    durations = _duration_lines(value)
    if math.isfinite(value) and 0 <= value <= 10**12:
        assert durations, "an in-range finite duration was dropped"
    else:
        assert not durations, f"an out-of-range duration was written: {value!r}"


@given(
    outcome=st.text(min_size=1),
    mode=st.text(min_size=1),
)
def test_an_out_of_vocabulary_label_is_always_replaced_by_unset(
    outcome: str, mode: str
) -> None:
    """Any label text outside its vocabulary becomes the unset sentinel."""
    lines = render_statsd_lines({
        "operation": "sweep",
        "lifecycle": "finish",
        "outcome": outcome,
        "mode": mode,
    })

    assert _tags(lines[0])["outcome"] == (
        outcome if outcome in OUTCOMES else UNSET_LABEL
    ), f"the outcome tag changed for {outcome!r}"
    assert _tags(lines[0])["mode"] == (mode if mode in MODES else UNSET_LABEL), (
        f"the mode tag changed for {mode!r}"
    )
