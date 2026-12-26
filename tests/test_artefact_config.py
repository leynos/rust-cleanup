"""The artefact settings and day durations, as ``load_config`` resolves them.

Expected values are written out here or built from the drawn parts, never read
back from the code under test.
"""

import typing as typ
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from rust_cleanup.config import ConfigError, parse_duration
from rust_cleanup.config_loading import load_config

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from rust_cleanup.config import CleanupConfig

_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86_400}
# The largest number of seconds Python can turn into a float, which planning
# does when it subtracts a cutoff from the clock.
_LONGEST = 2**1024 - 2**970 - 1
_WHY_REFUSED = (
    "artefact age '48h' must be a whole number of days such as 2d or 7d; other "
    "units and bare numbers are refused because access times are only accurate "
    "to about a day"
)
_MODE_TTLS = (
    "normal_stale_after",
    "pressure_stale_after",
    "critical_stale_after",
)


def _load(
    text: str, overrides: cabc.Mapping[str, object] | None = None
) -> CleanupConfig:
    """Load a file holding ``text`` beneath the given command-line values.

    Returns
    -------
    CleanupConfig
        The effective configuration.
    """
    with TemporaryDirectory() as directory:
        path = Path(directory) / "config.toml"
        path.write_text(text, encoding="utf-8")
        return load_config(path, overrides)


@example(amount=7, padding="")
@given(amount=st.integers(1, 10**9), padding=st.sampled_from(["", "0", "000"]))
def test_every_unit_has_its_own_scale(amount: int, padding: str) -> None:
    """A day is 86,400 seconds and the older units keep their meaning."""
    for unit, seconds in _SECONDS.items():
        parsed = parse_duration(f"{padding}{amount}{unit}")
        assert parsed == amount * seconds, f"{unit} was scaled wrongly"


def test_seven_days_is_the_stated_number_of_seconds() -> None:
    """``7d`` means 604,800 seconds, and seven days of artefact age."""
    assert parse_duration("7d") == 604_800, "7d was not 604,800 seconds"
    config = _load("", {"artefact_stale_after": "7d"})
    assert config.artefacts.stale_after_days == 7, "7d was not seven days"


@pytest.mark.parametrize("key", _MODE_TTLS)
def test_a_mode_cutoff_accepts_days(key: str) -> None:
    """``d`` is part of the one duration grammar, not only the artefact age."""
    mode = key.split("_", maxsplit=1)[0]
    from_file = _load(f'[cleanup.{mode}]\nstale_after = "3d"\n')
    from_command_line = _load("", {key: "3d"})

    assert getattr(from_file, mode).stale_after == 259_200, "file"
    assert getattr(from_command_line, mode).stale_after == 259_200, "command line"


_WRONG_AGES = st.one_of(
    st.tuples(st.integers(1, 10**6), st.sampled_from(["s", "m", "h", "w", ""])).map(
        lambda drawn: f"{drawn[0]}{drawn[1]}"
    ),
    st.sampled_from(["0d", "00d", "-1d", "+1d", "1.5d", "7D", " 7d", "7 d", "d", ""]),
)


@example(age="48h")
@example(age="172800s")
@example(age="7")
@example(age="0d")
@example(age="7d\n")
@given(age=_WRONG_AGES)
def test_only_positive_whole_days_are_an_artefact_age(age: str) -> None:
    """Any other spelling is refused from the file and from the command line."""
    written = age.replace("\n", "\\n")
    with pytest.raises(ConfigError, match="stale_after"):
        _load(f'[cleanup.artefacts]\nstale_after = "{written}"\n')
    with pytest.raises(ConfigError, match="--artefact-stale-after"):
        _load("", {"artefact_stale_after": age})


def test_a_refused_unit_says_why() -> None:
    """The message gives the form to use and the reason for whole days."""
    with pytest.raises(ConfigError) as refused:
        _load("", {"artefact_stale_after": "48h"})

    assert str(refused.value) == f"--artefact-stale-after: {_WHY_REFUSED}", "text"


@pytest.mark.parametrize(
    "line",
    [
        "stale_after = 7",
        "stale_after = 1.5",
        "stale_after = true",
        'enabled = "false"',
        "enabled = 0",
        "stale = 2",
    ],
)
def test_a_wrong_type_or_unknown_key_is_refused(line: str) -> None:
    """The table holds a boolean and a duration string, and nothing else."""
    with pytest.raises(ConfigError, match=r"\[cleanup\.artefacts\]"):
        _load(f"[cleanup.artefacts]\n{line}\n")


def test_the_artefact_table_must_be_a_table() -> None:
    """A scalar of that name is not quietly ignored."""
    with pytest.raises(ConfigError, match=r"\[cleanup\.artefacts\] must be"):
        _load("[cleanup]\nartefacts = false\n")


@pytest.mark.parametrize(
    ("switched_off", "note"),
    [(False, ""), (True, " --no-artefacts does not skip this check.")],
    ids=["plain", "off"],
)
@pytest.mark.parametrize(
    "broken",
    [
        ('stale_after = "48h"', f"[cleanup.artefacts] stale_after: {_WHY_REFUSED}"),
        ('enabled = "no"', "[cleanup.artefacts] enabled must be true or false"),
    ],
    ids=["age", "switch"],
)
def test_a_broken_table_names_the_file_the_key_and_the_fix(
    tmp_path: Path, broken: tuple[str, str], note: str, *, switched_off: bool
) -> None:
    """An override or a switch does not excuse the file, and the error says so."""
    line, problem = broken
    path = tmp_path / "config.toml"
    path.write_text(f"[cleanup.artefacts]\n{line}\n", encoding="utf-8")
    overrides: dict[str, object] = {"artefact_stale_after": "7d"}
    if switched_off:
        overrides["no_artefacts"] = True

    with pytest.raises(ConfigError) as refused:
        load_config(path, overrides)

    expected = f"{problem} (in {path}). Correct or remove it.{note}"
    assert str(refused.value) == expected, "the error text differs"


@pytest.mark.parametrize("value", [False, "yes", 1])
def test_a_switch_given_by_a_library_caller_must_be_true(value: object) -> None:
    """A switch is either absent or set; no other value has a meaning."""
    for name in ("artefacts", "no_artefacts"):
        with pytest.raises(ConfigError, match="must be True"):
            _load("", {name: value})


def test_both_switches_together_are_refused() -> None:
    """A library caller cannot ask for on and off at once."""
    with pytest.raises(ConfigError, match="cannot be used together"):
        _load("", {"artefacts": True, "no_artefacts": True})


_TTLS = st.tuples(st.integers(1, 10**6), st.sampled_from("smhd")).map(
    lambda drawn: f"{drawn[0]}{drawn[1]}"
)


@given(
    in_file=st.dictionaries(st.sampled_from(_MODE_TTLS), _TTLS),
    given_on_command_line=st.dictionaries(st.sampled_from(_MODE_TTLS), _TTLS),
)
def test_the_default_age_does_not_follow_the_mode_cutoffs(
    in_file: dict[str, str], given_on_command_line: dict[str, str]
) -> None:
    """Whatever the mode cutoffs are, the artefact age stays at two days."""
    text = "".join(
        f'[cleanup.{key.split("_")[0]}]\nstale_after = "{ttl}"\n'
        for key, ttl in in_file.items()
    )

    config = _load(text, dict(given_on_command_line))

    assert config.artefacts.stale_after_days == 2, "the default age moved"
    assert config.artefacts.enabled is True, "the default switch moved"


@pytest.mark.parametrize(
    "value",
    [f"{_LONGEST}s", _LONGEST],
    ids=["text", "bare-integer"],
)
def test_the_longest_duration_that_survives_the_arithmetic_is_accepted(
    value: object,
) -> None:
    """The bound refuses nothing that planning could have used."""
    text = repr(value) if isinstance(value, str) else str(value)
    from_file = _load(f"[cleanup.normal]\nstale_after = {text}\n")
    from_command_line = _load("", {"normal_stale_after": value})

    assert from_file.normal.stale_after == _LONGEST, "file"
    assert from_command_line.normal.stale_after == _LONGEST, "command line"
    assert 0.0 - from_file.normal.stale_after < 0, "the arithmetic failed"


@pytest.mark.parametrize(
    "value",
    [f"{_LONGEST + 1}s", _LONGEST + 1, f"{'1' * 5000}s", f"{_LONGEST}m"],
    ids=["text", "bare-integer", "too-long-to-read", "in-minutes"],
)
def test_a_longer_duration_is_a_configuration_error(value: object) -> None:
    """It is refused from both sources, before planning can overflow."""
    text = repr(value) if isinstance(value, str) else str(value)
    with pytest.raises(ConfigError, match="too large"):
        _load(f"[cleanup.normal]\nstale_after = {text}\n")
    with pytest.raises(ConfigError, match="too large"):
        _load("", {"normal_stale_after": value})


def test_the_artefact_age_has_the_same_bound_in_seconds() -> None:
    """Days times 86,400 must stay inside the bound too."""
    longest = _LONGEST // 86_400

    accepted = _load("", {"artefact_stale_after": f"{longest}d"})

    assert accepted.artefacts.stale_after_days == longest, "the last age"
    for text, overrides in (
        (f'[cleanup.artefacts]\nstale_after = "{longest + 1}d"\n', {}),
        ("", {"artefact_stale_after": f"{longest + 1}d"}),
    ):
        with pytest.raises(ConfigError, match="too large"):
            _load(text, overrides)
