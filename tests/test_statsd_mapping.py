"""Contracts for the shipped ``statsd_exporter`` mapping.

The mapping is deployment configuration, but it is also the only place a StatsD
segment becomes a Prometheus series. These tests keep it derived from the record
vocabulary: every counter field has a mapping, no mapping names a field the
vocabulary does not define, every mapping carries the same label set, and the
exporter configuration parses as YAML.
"""

import typing as typ
from pathlib import Path

import pytest
import yaml
from telemetry_vocabulary import COUNTER_FIELDS, DELETION_COUNTERS, INVENTORY_COUNTERS

from rust_cleanup.statsd_lines import METRIC_PREFIX, render_statsd_lines

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_MAPPING_PATH = Path("examples/statsd_exporter/mapping.yml")


def _table(value: object, context: str) -> cabc.Mapping[str, object]:
    """Return one YAML table, failing the contract when it is not a table.

    Returns
    -------
    collections.abc.Mapping[str, object]
        The validated table.
    """
    assert isinstance(value, dict), f"{context} is not a YAML table: {value!r}"
    return typ.cast("cabc.Mapping[str, object]", value)


def _mapping() -> cabc.Mapping[str, object]:
    """Return the parsed mapping document.

    Returns
    -------
    collections.abc.Mapping[str, object]
        The YAML document's top-level mapping.
    """
    document = yaml.safe_load(_MAPPING_PATH.read_text(encoding="utf-8"))
    return _table(document, "the mapping document")


def _rules() -> list[cabc.Mapping[str, object]]:
    """Return the mapping rules in order.

    Returns
    -------
    list[collections.abc.Mapping[str, object]]
        One mapping table per ``mappings`` entry.

    """
    rules = _mapping().get("mappings")
    assert isinstance(rules, list), "the mapping has no mappings list"
    return [_table(rule, "a mapping rule") for rule in rules]


def _matched_segment(rule: cabc.Mapping[str, object]) -> str:
    """Return the series segment a rule's match expression selects.

    Returns
    -------
    str
        The third dot-separated segment of the match expression.

    """
    match = rule.get("match")
    assert isinstance(match, str), f"a mapping rule has no match: {rule!r}"
    prefix, _, segment = match.rpartition(".")
    assert prefix == f"{METRIC_PREFIX}.*", f"a rule matches outside the prefix: {match}"
    return segment


def _labels(rule: cabc.Mapping[str, object]) -> cabc.Mapping[str, object]:
    """Return a rule's label table.

    Returns
    -------
    collections.abc.Mapping[str, object]
        The rule's label names and fallback values.

    """
    return _table(rule.get("labels"), f"the labels of {rule.get('match')!r}")


def _name(rule: cabc.Mapping[str, object]) -> str:
    """Return a rule's Prometheus series name.

    Returns
    -------
    str
        The name the exporter builds.

    """
    name = rule.get("name")
    assert isinstance(name, str), f"a mapping rule names no series: {rule!r}"
    return name


def test_the_mapping_document_parses_with_the_documented_defaults() -> None:
    """The example is valid YAML with a histogram observer default."""
    defaults = _table(_mapping().get("defaults"), "the defaults table")

    assert defaults.get("observer_type") == "histogram", (
        "durations would be exposed as non-aggregable summaries"
    )


def test_every_counter_field_and_the_two_derived_series_are_mapped() -> None:
    """Each vocabulary counter and both derived series has one rule."""
    mapped = {_matched_segment(rule) for rule in _rules()}
    expected = set(COUNTER_FIELDS - {"duration_ms"}) | {"duration", "span"}

    assert mapped == expected, (
        "the mapping drifted from the record vocabulary: "
        f"missing {sorted(expected - mapped)}, extra {sorted(mapped - expected)}"
    )


def test_every_rule_carries_the_same_label_set() -> None:
    """No metric family can be split by a rule with a different label set."""
    label_sets = [tuple(sorted(_labels(rule))) for rule in _rules()]

    assert label_sets, "the mapping has no rules"
    assert len(set(label_sets)) == 1, f"rules disagree on labels: {label_sets}"
    assert set(label_sets[0]) == {"outcome", "mode", "dry_run"}, (
        "the exported labels drifted from the sink's tag set"
    )


def test_every_rule_takes_its_labels_from_the_event_tags() -> None:
    """A label literal would overwrite the record's validated value."""
    missing = [
        rule.get("match") for rule in _rules() if rule.get("honor_labels") is not True
    ]

    assert not missing, f"rules would not honour the event tags: {missing}"


def test_every_rule_names_a_unique_prometheus_series() -> None:
    """Two rules cannot map to the same Prometheus name."""
    names = [_name(rule) for rule in _rules()]

    assert len(names) == len(set(names)), f"two mappings share a name: {sorted(names)}"
    assert all("${1}" in name for name in names), (
        f"a mapping does not interpolate the operation name: {names}"
    )


def test_the_timer_rule_names_the_converted_unit() -> None:
    """The exporter converts milliseconds to seconds, so the name says seconds."""
    timers = [rule for rule in _rules() if _matched_segment(rule) == "duration"]

    assert len(timers) == 1, "the duration series has no single mapping"
    assert _name(timers[0]).endswith("_seconds"), (
        "the timer series does not name the unit the exporter converts to"
    )


def test_artefact_counters_have_one_exact_mapping_each() -> None:
    """Operation substitution keeps inventory and deletion preservation separate."""
    fields = INVENTORY_COUNTERS | DELETION_COUNTERS
    mapped = [
        (_matched_segment(rule), _name(rule))
        for rule in _rules()
        if _matched_segment(rule) in fields
    ]
    expected = [(field, f"rust_cleanup_${{1}}_{field}_total") for field in fields]

    assert sorted(mapped) == sorted(expected), (
        "artefact counter names or multiplicities"
    )


@pytest.mark.parametrize(
    ("operation", "counters", "mode"),
    [
        ("artefact_inventory", INVENTORY_COUNTERS, None),
        ("artefact_deletion", DELETION_COUNTERS, "normal"),
    ],
)
def test_artefact_counters_keep_their_operation_and_tags(
    operation: str, counters: frozenset[str], mode: str | None
) -> None:
    """Count groups preserved at each stage without exporting correlation."""
    record: dict[str, object] = {
        "operation": operation,
        "lifecycle": "finish",
        "outcome": "completed",
        "dry_run": False,
        "correlation": "run_a11ce0",
        **dict.fromkeys(sorted(counters), 10**12),
    }
    if mode is not None:
        record["mode"] = mode
    tags = f"|c|#outcome:completed,mode:{mode or 'unset'},dry_run:false"
    prefix = f"rust_cleanup.{operation}"

    rendered = render_statsd_lines(record)
    assert rendered, "finish record was dropped"
    assert rendered[0] == f"{prefix}.span:1{tags}", "missing span"
    expected = [f"{prefix}.{field}:1000000000000{tags}" for field in sorted(counters)]
    assert rendered[1:] == expected, "a counter was lost, mislabelled or leaked a field"

    record["groups_preserved"] = 10**12 + 1

    assert render_statsd_lines(record) == [
        line for line in rendered if "groups_preserved" not in line
    ], "only the out-of-range counter should be omitted"
