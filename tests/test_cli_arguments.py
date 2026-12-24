"""Pin the command-line grammar of ``rust-cleanup``.

These cases describe what an operator can type and what the command does with
it: which spellings are accepted, what each one means, and which mistakes end
as a usage error with status 2 and a message on standard error. They run
``rust_cleanup.cli.main`` with the sweep, the lock, and the configuration
loader replaced by recorders, so the parser is the only thing under test. They
were written against the argparse parser and must keep passing for any parser
that replaces it; a case marked DELIBERATE CHANGE records where Cyclopts
differs on purpose.
"""

import contextlib
import io
import typing as typ
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from rust_cleanup.cli_arguments import parse_arguments

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from cli_support import Observed

USAGE_ERROR = 2


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        pytest.param(("root",), (("root",), False, False), id="one-path"),
        pytest.param(("root", "other"), (("root", "other"), False, False), id="paths"),
        pytest.param(
            ("root", "root"), (("root",), False, False), id="repeat-collapses"
        ),
        pytest.param(("-n", "root"), (("root",), True, False), id="short-dry-run"),
        pytest.param(("--dry-run", "root"), (("root",), True, False), id="dry-run"),
        pytest.param(("-v", "root"), (("root",), False, True), id="short-verbose"),
        pytest.param(("--verbose", "root"), (("root",), False, True), id="verbose"),
        pytest.param(("-n", "-v", "root"), (("root",), True, True), id="short-pair"),
        pytest.param(("-nv", "root"), (("root",), True, True), id="short-bundle"),
        pytest.param(("-vn", "root"), (("root",), True, True), id="short-bundle-rev"),
        pytest.param(
            ("--dry-run", "--dry-run", "root"),
            (("root",), True, False),
            id="repeat-flag",
        ),
        pytest.param(("root", "--dry-run"), (("root",), True, False), id="flag-last"),
        pytest.param(("--", "root"), (("root",), False, False), id="separator"),
        pytest.param(("--", "-dash"), (("-dash",), False, False), id="dash-path"),
        pytest.param(("-n", "--", "-dash"), (("-dash",), True, False), id="flag-dash"),
    ],
)
def test_flags_and_paths_are_read_as_documented(
    invoke: cabc.Callable[..., Observed],
    argv: tuple[str, ...],
    expected: tuple[tuple[str, ...], bool, bool],
) -> None:
    """Short and long flags, bundled shorts, and ``--`` select the sweep."""
    seen = invoke(*argv)

    assert seen.status == 0, seen.stderr
    assert (seen.roots, seen.dry_run, seen.verbose) == expected, (
        "the arguments were read differently"
    )
    assert seen.config_path is None, "an unrequested configuration path appeared"
    assert seen.overrides == {}, "an unrequested policy override appeared"


def test_a_path_after_the_separator_is_never_an_option(
    invoke: cabc.Callable[..., Observed],
) -> None:
    """Text that looks like a flag is a path once ``--`` has been given."""
    seen = invoke("--", "--dry-run")

    assert seen.status == 1, "a flag-like path was treated as an option"
    assert "Path does not exist" in seen.stderr, "the missing path was not reported"
    assert seen.roots is None, "a sweep ran for a missing path"


def test_a_lone_dash_is_a_path(invoke: cabc.Callable[..., Observed]) -> None:
    """A single ``-`` names a directory, so without one the run fails."""
    seen = invoke("-")

    assert seen.status == 1, "a lone dash was not read as a path"
    assert "Path does not exist" in seen.stderr, "the missing path was not reported"
    assert seen.roots is None, "a sweep ran for a missing path"


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        pytest.param(
            ("--normal-stale-after", "3h"),
            (None, {"normal_stale_after": "3h"}),
            id="spaced",
        ),
        pytest.param(
            ("--normal-stale-after=3h",),
            (None, {"normal_stale_after": "3h"}),
            id="equals",
        ),
        pytest.param(
            ("--normal-stale-after", "1h", "--normal-stale-after", "2h"),
            (None, {"normal_stale_after": "2h"}),
            id="last-value-wins",
        ),
        pytest.param(
            ("--normal-stale-after", "-5"),
            (None, {"normal_stale_after": "-5"}),
            id="negative-text-is-a-value",
        ),
        pytest.param(
            ("--normal-stale-after", ""),
            (None, {"normal_stale_after": ""}),
            id="empty-text",
        ),
        pytest.param(
            ("--pressure-enter-percent", "70"),
            (None, {"pressure_enter_percent": 70}),
            id="integer",
        ),
        pytest.param(
            ("--pressure-enter-percent=70",),
            (None, {"pressure_enter_percent": 70}),
            id="integer-equals",
        ),
        pytest.param(
            ("--pressure-enter-percent", "-5"),
            (None, {"pressure_enter_percent": -5}),
            id="negative-integer",
        ),
        pytest.param(
            ("--pressure-enter-percent", "+70"),
            (None, {"pressure_enter_percent": 70}),
            id="signed-integer",
        ),
        pytest.param(
            ("--pressure-enter-percent", "7_0"),
            (None, {"pressure_enter_percent": 70}),
            id="underscored-integer",
        ),
        pytest.param(
            ("--pressure-enter-percent", " 70"),
            (None, {"pressure_enter_percent": 70}),
            id="padded-integer",
        ),
        pytest.param(("--config", "a.toml"), (Path("a.toml"), {}), id="config-spaced"),
        pytest.param(("--config=a.toml",), (Path("a.toml"), {}), id="config-equals"),
        pytest.param(
            ("--config", "a.toml", "--config", "b.toml"),
            (Path("b.toml"), {}),
            id="config-last-wins",
        ),
        pytest.param(("--config", ""), (Path(), {}), id="config-empty-is-here"),
    ],
)
def test_policy_values_are_typed_and_the_last_one_wins(
    invoke: cabc.Callable[..., Observed],
    argv: tuple[str, ...],
    expected: tuple[Path | None, dict[str, object]],
) -> None:
    """Each option reaches the loader with its own type, last repeat winning."""
    seen = invoke(*argv, "root")

    assert seen.status == 0, seen.stderr
    assert (seen.config_path, seen.overrides) == expected, (
        "an option reached the loader changed"
    )


@pytest.mark.parametrize(
    ("argv", "mentions"),
    [
        pytest.param(("--bogus", "root"), "--bogus", id="unknown-long"),
        pytest.param(("-x", "root"), "-x", id="unknown-short"),
        pytest.param(("-dash",), "-dash", id="dash-path-without-separator"),
        pytest.param(("-nr",), "-r", id="bundle-with-unknown-short"),
        pytest.param(("--no-dry-run", "root"), "--no-dry-run", id="no-negative-flag"),
        pytest.param(
            ("--no-verbose", "root"), "--no-verbose", id="no-negative-verbose"
        ),
        pytest.param(("--version",), "--version", id="no-version-flag"),
        pytest.param(("-V",), "-V", id="no-short-version-flag"),
        pytest.param(
            ("--pressure-enter-percent", "abc", "root"),
            "abc",
            id="percent-not-a-number",
        ),
        pytest.param(
            ("--pressure-enter-percent", "1.5", "root"), "1.5", id="percent-fraction"
        ),
        pytest.param(
            ("--pressure-enter-percent", "0x10", "root"), "0x10", id="percent-hex"
        ),
        pytest.param(
            ("--pressure-enter-percent", "", "root"),
            "--pressure-enter-percent",
            id="percent-empty",
        ),
        pytest.param(
            ("--pressure-enter-percent",),
            "--pressure-enter-percent",
            id="percent-missing-value",
        ),
        pytest.param(
            ("--normal-stale-after",),
            "--normal-stale-after",
            id="duration-missing-value",
        ),
        pytest.param(
            ("--normal-stale-after", "--dry-run", "root"),
            "--normal-stale-after",
            id="option-swallowing-a-flag",
        ),
        pytest.param(
            ("--config", "--dry-run", "root"), "--config", id="config-swallowing-a-flag"
        ),
    ],
)
def test_a_usage_error_exits_two_on_standard_error_before_anything_runs(
    invoke: cabc.Callable[..., Observed], argv: tuple[str, ...], mentions: str
) -> None:
    """Mistakes in the grammar end the run with status 2 and a message."""
    seen = invoke(*argv)

    assert seen.status == USAGE_ERROR, f"status {seen.status}: {seen.stderr!r}"
    assert mentions in seen.stderr, f"the message omitted {mentions!r}"
    assert not seen.stdout, "a usage error wrote to standard output"
    assert seen.roots is None, "a sweep ran after a usage error"
    assert seen.config_path is None, "configuration loaded after a usage error"


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_lists_the_whole_interface_and_exits_zero(
    invoke: cabc.Callable[..., Observed], flag: str
) -> None:
    """Help goes to standard output, names every option, and succeeds."""
    seen = invoke(flag)

    assert seen.status == 0, "help did not succeed"
    assert not seen.stderr, "help wrote to standard error"
    for name in (
        "--dry-run",
        "-n",
        "--verbose",
        "-v",
        "--config",
        "--normal-stale-after",
        "--pressure-enter-percent",
        "--pressure-exit-percent",
        "--pressure-stale-after",
        "--critical-enter-percent",
        "--critical-exit-percent",
        "--critical-stale-after",
        "PATH",
    ):
        assert name in seen.stdout, f"help omitted {name}"
    assert seen.roots is None, "help ran a sweep"


def test_abbreviated_long_options_are_refused(
    invoke: cabc.Callable[..., Observed],
) -> None:
    """DELIBERATE CHANGE: a prefix of a long option is not that option.

    argparse resolved an unambiguous prefix such as ``--dry``. Cyclopts does
    not, which also stops a future option from silently changing what an old
    abbreviation means. The message suggests the full name.
    """
    seen = invoke("--dry", "root")

    assert seen.status == USAGE_ERROR, seen.stderr
    assert "--dry" in seen.stderr, "the message omitted the abbreviation"
    assert "--dry-run" in seen.stderr, "the message did not suggest the full name"
    assert seen.roots is None, "a sweep ran after an abbreviation"


def test_a_flag_may_take_an_explicit_boolean(
    invoke: cabc.Callable[..., Observed],
) -> None:
    """DELIBERATE CHANGE: ``--flag=VALUE`` is accepted for the two flags.

    argparse refused a value after a flag. Cyclopts reads it as a boolean, so
    ``--dry-run=false`` is a real run. ``--no-dry-run`` stays unknown.
    """
    read = {
        text: invoke(f"--dry-run={text}", "root").dry_run
        for text in ("true", "1", "false")
    }

    assert read == {"true": True, "1": True, "false": False}, (
        "an explicit boolean was misread"
    )


def test_paths_may_follow_a_flag(invoke: cabc.Callable[..., Observed]) -> None:
    """DELIBERATE CHANGE: paths may be interleaved with options.

    argparse accepted only one run of paths and failed with an "unrecognized
    arguments" error when options split them.
    """
    seen = invoke("root", "--dry-run", "other")

    assert seen.status == 0, seen.stderr
    assert seen.roots == ("root", "other"), "interleaved paths were not gathered"


def test_a_spaced_word_after_a_flag_is_a_path_not_its_value() -> None:
    """A flag takes no separate value; only ``--flag=VALUE`` sets a boolean.

    ``--verbose false`` turns verbose output on and treats ``false`` as a path,
    so a user who wants it off must write ``--verbose=false``.
    """
    spaced = parse_arguments(["--verbose", "false"])
    equals = parse_arguments(["--verbose=false", "root"])

    assert (spaced.verbose, spaced.paths) == (True, (Path("false"),)), (
        "the word after a flag was taken as its value"
    )
    assert equals.verbose is False, "--verbose=false did not turn verbosity off"


def test_trust_output_collects_each_repeat_in_order() -> None:
    """``--trust-output`` takes one path per occurrence, spaced or with ``=``."""
    parsed = parse_arguments(["--trust-output", "a", "--trust-output=b", "root"])

    assert parsed.trust_output == ("a", "b"), "the repeated option was not collected"
    assert parsed.paths == (Path("root"),), "a path after the option was swallowed"


def test_trust_output_refuses_a_sweep_path_beside_it(
    invoke: cabc.Callable[..., Observed],
) -> None:
    """Enrolment and a positional scan path are a usage conflict, status 2."""
    seen = invoke("--trust-output", "root", "other")

    assert seen.status == USAGE_ERROR, seen.stderr
    assert "--trust-output" in seen.stderr, "the message did not name the option"
    assert seen.roots is None, "a sweep ran beside enrolment"


@pytest.mark.parametrize("text", ["none", "null"])
def test_a_value_spelled_like_nothing_is_taken_literally(text: str) -> None:
    """A directory or value named ``none`` or ``null`` is not an absent one."""
    parsed = parse_arguments([
        "--trust-output",
        text,
        "--normal-stale-after",
        text,
        "--config",
        text,
        text,
    ])

    assert parsed.trust_output == (text,), "the trusted path was dropped"
    assert parsed.overrides.normal_stale_after == text, "the value was dropped"
    assert parsed.config == Path(text), "the configuration path was dropped"
    assert parsed.paths == (Path(text),), "the scan path was dropped"


@settings(max_examples=200, deadline=None)
@given(text=st.one_of(st.text(), st.integers().map(str)))
def test_a_percentage_is_accepted_exactly_when_int_accepts_it(text: str) -> None:
    """The converter agrees with ``int`` on every string and rejects the rest.

    The named cases above stay as readable regressions; this covers the open
    range, such as Unicode digits, other whitespace and repeated underscores.
    """
    argv = (f"--pressure-enter-percent={text}",)
    try:
        expected = int(text)
    except ValueError:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), pytest.raises(SystemExit) as caught:
            parse_arguments(argv)
        assert caught.value.code == USAGE_ERROR, "a bad percentage was accepted"
        assert "--pressure-enter-percent" in stderr.getvalue(), (
            "the error did not name the option"
        )
    else:
        parsed = parse_arguments(argv)
        assert parsed.overrides.pressure_enter_percent == expected, (
            "the converter disagreed with int"
        )
