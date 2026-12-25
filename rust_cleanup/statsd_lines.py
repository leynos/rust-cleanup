"""Render one bounded telemetry record as StatsD metric lines.

This is the pure half of the export: no socket, no configuration, and no clock.
It derives every name from the record vocabulary in
:mod:`rust_cleanup.observability`, so the exporter cannot acquire a second naming
scheme, and it drops anything outside that vocabulary rather than encoding it.

Three series families exist, all derived from one finish record:

- ``rust_cleanup.<operation>.span`` counts every completed boundary.
- ``rust_cleanup.<operation>.duration`` is the span's measured duration, sent
  with the StatsD ``ms`` type: that type names the unit, so the segment drops
  the field's ``_ms`` suffix rather than repeating it.
- ``rust_cleanup.<operation>.<field>`` counts each bounded numeric field.

Only ``outcome``, ``mode``, and ``dry_run`` become tags, and all three are
always written: a tag a record omits is sent as :data:`UNSET_LABEL` rather than
left out. Prometheus requires one label set per metric name, and the record
vocabulary makes a tag optional, so filling the gap here keeps a future
emission site from splitting a metric family.
"""

import math
import typing as typ
from decimal import Decimal

from rust_cleanup.observability import COUNTER_FIELDS, MODES, OPERATIONS, OUTCOMES

if typ.TYPE_CHECKING:
    import collections.abc as cabc

METRIC_PREFIX = "rust_cleanup"
UNSET_LABEL = "unset"
_DURATION_FIELD = "duration_ms"
_DURATION_SERIES = "duration"
# The tags a record may contribute. Each is validated against its own fixed
# vocabulary below, so a forged value cannot become a StatsD tag.
_LABEL_FIELDS = ("outcome", "mode", "dry_run")
_NEVER_EXPORTED = frozenset({"operation", "lifecycle", "correlation"})
_MAX_COUNTER = 10**12
# The two labels whose value is a token, paired with the fixed set it must
# belong to. Keeping the map beside the vocabulary leaves one rule for both
# rather than a chain that grows with each vocabulary.
_TOKEN_VOCABULARIES = {"outcome": OUTCOMES, "mode": MODES}


def render_statsd_lines(record: cabc.Mapping[str, object]) -> list[str]:
    """Render one record as StatsD lines, dropping anything unbounded.

    Only a finish record whose operation is in the fixed vocabulary is
    exported. Every numeric field must be one the vocabulary defines, and every
    tag must come from its own fixed set, so a forged record cannot widen the
    series or smuggle a path into a label.

    Parameters
    ----------
    record : collections.abc.Mapping[str, object]
        Record to render, as the emitter would have validated it.

    Returns
    -------
    list[str]
        One metric line per exported series, in record order, starting with the
        span count. A record outside the vocabulary renders as no lines.

    Examples
    --------
    >>> render_statsd_lines({"operation": "lock", "lifecycle": "finish",
    ...                      "outcome": "acquired"})
    ['rust_cleanup.lock.span:1|c|#outcome:acquired,mode:unset,dry_run:unset']
    >>> render_statsd_lines({"operation": "sweep", "lifecycle": "start"})
    []
    """
    operation = _exportable_operation(record)
    if operation is None:
        return []
    tags = _tag_suffix(record)
    lines = [f"{_metric_name(operation, 'span')}:1|c{tags}"]
    for field, value in record.items():
        rendered = _field_line(operation, field, value, tags)
        if rendered is not None:
            lines.append(rendered)
    return lines


def _exportable_operation(record: cabc.Mapping[str, object]) -> str | None:
    """Return the record's operation when the record is exportable.

    Returns
    -------
    str | None
        The operation name for a finish record inside the vocabulary, otherwise
        ``None``.
    """
    operation = record.get("operation")
    if record.get("lifecycle") != "finish":
        return None
    if not isinstance(operation, str) or operation not in OPERATIONS:
        return None
    return operation


def _field_line(operation: str, field: str, value: object, tags: str) -> str | None:
    """Render one counter or timer line, or ``None`` when it is not exportable.

    Returns
    -------
    str | None
        The rendered line, or ``None`` when the field is not a bounded numeric
        field of the telemetry vocabulary.
    """
    if field in _NEVER_EXPORTED or field not in COUNTER_FIELDS:
        return None
    number = _bounded_number(value)
    if number is None:
        return None
    if field == _DURATION_FIELD:
        series = _DURATION_SERIES
        return f"{_metric_name(operation, series)}:{_format_number(number)}|ms{tags}"
    return f"{_metric_name(operation, field)}:{_format_number(number)}|c{tags}"


def _bounded_number(value: object) -> int | float | None:
    """Return a finite, non-negative counter value, or ``None``.

    The emitter bounds every record it produces; this re-check keeps the sink
    safe when a caller hands it a record directly.

    Returns
    -------
    int | float | None
        The value to export, or ``None`` when it is not a bounded number.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if not math.isfinite(value) or not 0 <= value <= _MAX_COUNTER:
        return None
    return value


def _format_number(value: int | float) -> str:
    """Format a metric value without exponent notation.

    The value is written as the record carries it: the emitter is the only
    place a counter is rounded, and re-rounding here would turn a sub-0.5
    reading such as a 0.0005 ms duration into 0.001. Only exponent notation,
    which StatsD readers may not accept, is replaced.

    Returns
    -------
    str
        The value in plain decimal form, without a trailing fractional zero.
    """
    if isinstance(value, int):
        return str(value)
    # abs() only changes -0.0, which passes the lower bound.
    text = format(Decimal(repr(abs(value))), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _metric_name(operation: str, suffix: str) -> str:
    """Return the StatsD name for one operation and series suffix.

    Returns
    -------
    str
        The dot-separated name the exporter mapping translates.
    """
    return f"{METRIC_PREFIX}.{operation}.{suffix}"


def _tag_suffix(record: cabc.Mapping[str, object]) -> str:
    """Return the DogStatsD tag section for a record's bounded labels.

    Every label is written on every line. A record that omits one sends
    :data:`UNSET_LABEL`, because Prometheus rejects a metric family whose
    series disagree about their label names.

    Returns
    -------
    str
        A ``|#name:value,...`` section in the fixed label order.
    """
    tags = [f"{name}:{_label_value(name, record.get(name))}" for name in _LABEL_FIELDS]
    return f"|#{','.join(tags)}"


def _label_value(name: str, value: object) -> str:
    """Return one label's value, or the unset sentinel outside its vocabulary.

    Returns
    -------
    str
        The tag value, or :data:`UNSET_LABEL` when the value is absent or
        outside the fixed set the label accepts.
    """
    if name == "dry_run":
        return str(value).lower() if isinstance(value, bool) else UNSET_LABEL
    if not isinstance(value, str):
        return UNSET_LABEL
    vocabulary = _TOKEN_VOCABULARIES.get(name, frozenset())
    return value if value in vocabulary else UNSET_LABEL
