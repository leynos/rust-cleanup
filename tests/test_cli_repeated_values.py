"""Check every occurrence of a repeated option, not only the one that wins.

A repeated scalar option keeps its last value. argparse converted each
occurrence as it met it, so a bad value was refused even when a good one
followed. Scripts that append overrides to a base command line rely on both.
"""

import typing as typ

import pytest

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cli_support import Observed

USAGE_ERROR = 2

_PERCENT_FLAGS = (
    "--pressure-enter-percent",
    "--pressure-exit-percent",
    "--critical-enter-percent",
    "--critical-exit-percent",
)


@pytest.mark.parametrize("flag", _PERCENT_FLAGS)
@pytest.mark.parametrize("bad", ["abc", "1.5", "0x10", ""])
def test_a_bad_percentage_is_refused_even_when_a_good_one_follows(
    invoke: cabc.Callable[..., Observed], flag: str, bad: str
) -> None:
    """An earlier invalid occurrence is a usage error, not silently replaced."""
    seen = invoke(f"{flag}={bad}", flag, "70", "root")

    assert seen.status == USAGE_ERROR, f"{bad!r} was accepted: {seen.stderr!r}"
    assert f"Invalid value for {flag}" in seen.stderr, "the option was not named"
    assert repr(bad) in seen.stderr, "the refused value was not shown"
    assert seen.roots is None, "a sweep ran after a usage error"


@pytest.mark.parametrize("flag", _PERCENT_FLAGS)
@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        pytest.param(("{}", "60", "{}", "70", "root"), 70, id="spaced"),
        pytest.param(("{}=60", "root", "{}=70"), 70, id="around-a-path"),
    ],
)
def test_good_repeats_of_a_percentage_keep_the_last_value(
    invoke: cabc.Callable[..., Observed],
    flag: str,
    argv: tuple[str, ...],
    expected: int,
) -> None:
    """Each option still takes one value, and the last occurrence wins."""
    seen = invoke(*(word.format(flag) for word in argv))

    assert seen.status == 0, seen.stderr
    assert seen.overrides == {flag[2:].replace("-", "_"): expected}, (
        "the last value did not win"
    )
    assert seen.roots == ("root",), "the option swallowed or lost a path"


def test_a_percentage_takes_one_word_and_leaves_the_next_as_a_path(
    invoke: cabc.Callable[..., Observed],
) -> None:
    """Collecting every occurrence must not collect the words that follow one."""
    seen = invoke("--pressure-enter-percent", "70", "root", "other")

    assert seen.status == 0, seen.stderr
    assert seen.roots == ("root", "other"), "a path was read as a percentage"


@pytest.mark.parametrize("flag", ["--dry-run", "--verbose"])
def test_a_bad_flag_value_is_refused_even_when_the_flag_repeats(
    invoke: cabc.Callable[..., Observed], flag: str
) -> None:
    """``--flag=VALUE`` is checked on every occurrence too."""
    seen = invoke(f"{flag}=maybe", flag, "root")

    assert seen.status == USAGE_ERROR, seen.stderr
    assert seen.roots is None, "a sweep ran after a usage error"
