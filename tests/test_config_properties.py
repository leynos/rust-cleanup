"""Generated properties for duration spellings and configuration precedence.

The named examples and error cases live in ``test_config_and_pressure``. These
properties search the valid domain: they compare two spellings of one duration,
and they build an effective policy first, then hand each setting to the loader
through the source that should supply it.
"""

import dataclasses
from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import event, example, given
from hypothesis import strategies as st

from rust_cleanup.config import parse_duration
from rust_cleanup.config_loading import load_config

_AMOUNTS = st.integers(min_value=1, max_value=10**9)
_PADDING = st.sampled_from(["", "0", "00", "000"])
# Written out here, so that the oracle shares no arithmetic with the parser.
_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86_400}
_DURATIONS = st.tuples(st.integers(1, 10**6), st.sampled_from("smhd"))
_DEFAULTS = {
    "normal_stale_after": 7200,
    "pressure_stale_after": 600,
    "pressure_enter_percent": 80,
    "pressure_exit_percent": 75,
    "critical_stale_after": 120,
    "critical_enter_percent": 95,
    "critical_exit_percent": 90,
}
_ARTEFACT_DEFAULTS = {"artefacts_enabled": True, "artefacts_stale_after_days": 2}
_DAYS = st.integers(1, 10**6)
_SOURCES = st.sampled_from(["default", "toml", "cli", "cli-over-toml"])
# A value the command line shadows may be any valid one, even one that would
# break the ordering rules, so a leak from the file shows as an error too.
_PERCENTS = st.integers(0, 100)


@example(amount=1, padding="")
@example(amount=10**9, padding="000")
@given(amount=_AMOUNTS, padding=_PADDING)
def test_every_unit_has_its_own_scale(amount: int, padding: str) -> None:
    """Seconds are literal; a minute, an hour, and a day are 60, 3,600, 86,400."""
    for unit, seconds in _SECONDS.items():
        parsed = parse_duration(f"{padding}{amount}{unit}")
        assert parsed == amount * seconds, f"{unit} was scaled wrongly"


@dataclasses.dataclass(frozen=True, slots=True)
class _Layered:
    """The two layers handed to the loader and the policy they should yield."""

    toml: str
    overrides: dict[str, object]
    expected: dict[str, object]


def _percentages(draw: st.DrawFn, fixed: dict[str, int]) -> dict[str, int]:
    """Draw watermarks that obey the ordering rules around the fixed ones.

    ``fixed`` holds the watermarks left to their defaults. Every range below is
    non-empty whichever of them are fixed, so nothing is filtered out.

    Returns
    -------
    dict[str, int]
        All four watermarks.
    """
    chosen = dict(fixed)

    def _pick(name: str, low: int, high: int) -> int:
        """Keep a fixed watermark, or draw one in range.

        Returns
        -------
        int
            The effective watermark.
        """
        if name not in chosen:
            chosen[name] = draw(st.integers(low, high), label=name)
        return chosen[name]

    pressure_enter = _pick(
        "pressure_enter_percent",
        fixed.get("pressure_exit_percent", 0) + 1,
        fixed.get("critical_enter_percent", 100) - 1,
    )
    _pick("pressure_exit_percent", 0, pressure_enter - 1)
    critical_enter = _pick(
        "critical_enter_percent",
        max(pressure_enter, fixed.get("critical_exit_percent", 0)) + 1,
        100,
    )
    _pick("critical_exit_percent", 0, critical_enter - 1)
    return chosen


@dataclasses.dataclass(frozen=True, slots=True)
class _Setting:
    """One setting, the source that supplies it and the value it should take."""

    name: str
    source: str
    value: object
    expected: int
    shadowed: object = None


def _file_tables(settings_drawn: list[_Setting]) -> dict[str, list[str]]:
    """Keep file settings in drawn table and setting order.

    Returns
    -------
    dict[str, list[str]]
        For example, a TOML pressure setting supplies a pressure table line.
    """
    tables: dict[str, list[str]] = {}
    for setting in settings_drawn:
        if setting.source in {"toml", "cli-over-toml"}:
            mode, key = setting.name.split("_", maxsplit=1)
            written = setting.value if setting.source == "toml" else setting.shadowed
            tables.setdefault(mode, []).append(f"{key} = {written!r}")
    return tables


def _assemble(settings_drawn: list[_Setting]) -> _Layered:
    """Place each value in the layers its source names.

    Returns
    -------
    _Layered
        The file text, the overrides and the expected settings.
    """
    overrides = {
        setting.name: setting.value
        for setting in settings_drawn
        if setting.source in {"cli", "cli-over-toml"}
    }
    tables = _file_tables(settings_drawn)
    toml = "".join(
        f"[cleanup.{mode}]\n" + "\n".join(lines) + "\n"
        for mode, lines in tables.items()
    )
    expected: dict[str, object] = {s.name: s.expected for s in settings_drawn}
    return _Layered(toml, overrides, expected)


def _enabled_layer(draw: st.DrawFn, source: str) -> _Layered:
    """Draw an effective switch and shadow its opposite when both are given.

    Returns
    -------
    _Layered
        The enabled setting alone, including its expected value.
    """
    key = "artefacts_enabled"
    if source == "default":
        return _Layered("", {}, {key: _ARTEFACT_DEFAULTS[key]})
    enabled = draw(st.booleans())
    if source == "toml":
        return _Layered(f"enabled = {str(enabled).lower()}\n", {}, {key: enabled})
    option = "artefacts" if enabled else "no_artefacts"
    shadow = (
        f"enabled = {str(not enabled).lower()}\n" if source == "cli-over-toml" else ""
    )
    return _Layered(shadow, {option: True}, {key: enabled})


def _age_layer(draw: st.DrawFn, source: str) -> _Layered:
    """Draw a whole-day limit and any underlying file value.

    Returns
    -------
    _Layered
        The age setting alone, including its expected day count.
    """
    key = "artefacts_stale_after_days"
    if source == "default":
        return _Layered("", {}, {key: _ARTEFACT_DEFAULTS[key]})
    days = draw(_DAYS)
    if source == "toml":
        return _Layered(f'stale_after = "{days}d"\n', {}, {key: days})
    shadow = f'stale_after = "{draw(_DAYS)}d"\n' if source == "cli-over-toml" else ""
    return _Layered(shadow, {"artefact_stale_after": f"{days}d"}, {key: days})


def _combine(first: _Layered, second: _Layered, header: str = "") -> _Layered:
    """Combine disjoint settings in file order.

    Returns
    -------
    _Layered
        Both settings under a shared header, or two complete tables.
    """
    return _Layered(
        header + first.toml + second.toml,
        first.overrides | second.overrides,
        first.expected | second.expected,
    )


def _artefact_layers(draw: st.DrawFn) -> _Layered:
    """Place the two artefact settings, whose spellings differ by source.

    Returns
    -------
    _Layered
        The table's text, the overrides and the two expected settings.
    """
    sources = {name: draw(_SOURCES, label=name) for name in _ARTEFACT_DEFAULTS}
    enabled = _enabled_layer(draw, sources["artefacts_enabled"])
    age = _age_layer(draw, sources["artefacts_stale_after_days"])
    for name, chosen in sources.items():
        event(f"{name} from {chosen}")
    return _combine(enabled, age, "[cleanup.artefacts]\n")


def _mode_layers(draw: st.DrawFn) -> _Layered:
    """Place the mode cutoffs and watermarks.

    Returns
    -------
    _Layered
        The tables' text, the overrides and the expected settings.
    """
    sources = {name: draw(_SOURCES) for name in _DEFAULTS}
    # Watermarks left to their defaults constrain the drawn ones.
    watermarks = _percentages(
        draw,
        {
            name: value
            for name, value in _DEFAULTS.items()
            if name.endswith("_percent") and sources[name] == "default"
        },
    )
    drawn = []
    for name, source in sources.items():
        event(f"{name} from {source}")
        if source == "default":
            drawn.append(_Setting(name, source, _DEFAULTS[name], _DEFAULTS[name]))
        elif name in watermarks:
            value = watermarks[name]
            drawn.append(_Setting(name, source, value, value, draw(_PERCENTS)))
        else:
            (amount, unit), (other, scale) = draw(_DURATIONS), draw(_DURATIONS)
            seconds = amount * _SECONDS[unit]
            shadowed = f"{other}{scale}"
            drawn.append(_Setting(name, source, f"{amount}{unit}", seconds, shadowed))
    return _assemble(drawn)


@st.composite
def _layered_policies(draw: st.DrawFn) -> _Layered:
    """Build the file text, the overrides and the policy they should produce.

    Returns
    -------
    _Layered
        One constructed valid input and its expected result.
    """
    return _combine(_mode_layers(draw), _artefact_layers(draw))


@given(_layered_policies())
def test_the_command_line_outranks_the_file_and_the_file_the_defaults(
    layered: _Layered,
) -> None:
    """Each setting comes from the highest source that supplies it."""
    with TemporaryDirectory() as directory:
        path = Path(directory) / "config.toml"
        path.write_text(layered.toml, encoding="utf-8")
        config = load_config(path, layered.overrides)

    loaded = {
        name: getattr(getattr(config, name.split("_")[0]), name.split("_", 1)[1])
        for name in layered.expected
    }
    assert loaded == layered.expected, (
        f"file {layered.toml!r} with overrides {layered.overrides!r}"
    )
