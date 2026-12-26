"""Generated properties for duration spellings and configuration precedence.

The named examples and error cases live in ``test_config_and_pressure``. These
properties search the valid domain: they compare two spellings of one duration,
and they build an effective policy first, then hand each setting to the loader
through the source that should supply it.
"""

import dataclasses
from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import event, example, given, settings
from hypothesis import strategies as st

from rust_cleanup.config import DEFAULT_CONFIG, parse_duration
from rust_cleanup.config_loading import load_config

_AMOUNTS = st.integers(min_value=1, max_value=10**9)
_PADDING = st.sampled_from(["", "0", "00", "000"])
_DURATIONS = st.tuples(st.integers(1, 10**6), st.sampled_from("smh")).map(
    lambda drawn: f"{drawn[0]}{drawn[1]}"
)
# A value the command line shadows may be any valid one, even one that would
# break the ordering rules, so a leak from the file shows as an error too.
_PERCENTS = st.integers(0, 100)


@example(amount=1, padding="")
@example(amount=10**9, padding="000")
@given(amount=_AMOUNTS, padding=_PADDING)
def test_each_larger_unit_is_sixty_of_the_next(amount: int, padding: str) -> None:
    """Seconds are literal, and ``m`` and ``h`` each scale by sixty."""
    assert parse_duration(f"{padding}{amount}s") == amount, "seconds were scaled"
    assert parse_duration(f"{padding}{amount}m") == parse_duration(f"{60 * amount}s"), (
        "a minute is not sixty seconds"
    )
    assert parse_duration(f"{padding}{amount}h") == parse_duration(f"{60 * amount}m"), (
        "an hour is not sixty minutes"
    )


@dataclasses.dataclass(frozen=True, slots=True)
class _Layered:
    """The two layers handed to the loader and the policy they should yield."""

    toml: str
    overrides: dict[str, object]
    expected: dict[str, object]


def _default_settings() -> dict[str, int]:
    """Return the built-in value of each of the seven settings.

    Returns
    -------
    dict[str, int]
        Values keyed by command-line override name.
    """
    return {
        f"{mode}_{field.name}": getattr(getattr(DEFAULT_CONFIG, mode), field.name)
        for mode in ("normal", "pressure", "critical")
        for field in dataclasses.fields(getattr(DEFAULT_CONFIG, mode))
    }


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
    shadowed: object = None

    @property
    def expected(self) -> object:
        """The value the loaded policy should hold for this setting."""
        return parse_duration(self.value) if isinstance(self.value, str) else self.value


def _assemble(settings_drawn: list[_Setting]) -> _Layered:
    """Place each value in the layers its source names.

    Returns
    -------
    _Layered
        The file text, the overrides and the expected settings.
    """
    overrides: dict[str, object] = {}
    tables: dict[str, list[str]] = {}
    for setting in settings_drawn:
        if setting.source in {"cli", "cli-over-toml"}:
            overrides[setting.name] = setting.value
        if setting.source in {"toml", "cli-over-toml"}:
            mode, key = setting.name.split("_", maxsplit=1)
            written = setting.value if setting.source == "toml" else setting.shadowed
            tables.setdefault(mode, []).append(f"{key} = {written!r}")
    toml = "".join(
        f"[cleanup.{mode}]\n" + "\n".join(lines) + "\n"
        for mode, lines in tables.items()
    )
    expected = {setting.name: setting.expected for setting in settings_drawn}
    return _Layered(toml, overrides, expected)


@st.composite
def _layered_policies(draw: st.DrawFn) -> _Layered:
    """Build the file text, the overrides and the policy they should produce.

    Returns
    -------
    _Layered
        One constructed valid input and its expected result.
    """
    defaults = _default_settings()
    sources = {
        name: draw(st.sampled_from(["default", "toml", "cli", "cli-over-toml"]))
        for name in defaults
    }
    # Watermarks left to their defaults constrain the drawn ones.
    watermarks = _percentages(
        draw,
        {
            name: value
            for name, value in defaults.items()
            if name.endswith("_percent") and sources[name] == "default"
        },
    )
    drawn = []
    for name, source in sources.items():
        event(f"{name} from {source}")
        if source == "default":
            drawn.append(_Setting(name, source, defaults[name]))
        elif name in watermarks:
            drawn.append(_Setting(name, source, watermarks[name], draw(_PERCENTS)))
        else:
            drawn.append(_Setting(name, source, draw(_DURATIONS), draw(_DURATIONS)))
    return _assemble(drawn)


@given(_layered_policies())
@settings(deadline=None)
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
