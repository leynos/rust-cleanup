"""Contracts for reading Cargo's global options.

The accepted and rejected forms were observed with nightly Cargo, where ``-C``
is available.
"""

import re
import typing as typ

import pytest
from cargo_resolution_support import cargo_environment, make_workspace, write_config
from hypothesis import given
from hypothesis import strategies as st

from rust_cleanup.cargo_command import _global_words
from rust_cleanup.cargo_dirs import build_lease_units
from rust_cleanup.cargo_wrapper import parse_invocation
from rust_cleanup.lease_identity import LeaseIdentityError
from rust_cleanup.lease_launch_dependencies import LaunchDependencies
from rust_cleanup.lease_launcher import main

if typ.TYPE_CHECKING:
    from pathlib import Path

_CLUSTER = re.compile(r"-(?P<flags>[vqVh]*)(?:(?P<option>[CZ])(?P<rest>.*))?")


@pytest.mark.parametrize(
    ("words", "chdir"),
    [
        (("-Cd",), "d"),
        (("-C=d",), "d"),
        (("-C==d",), "=d"),
        (("-C", "=d"), "=d"),
        (("-vC", "d"), "d"),
        (("-vvCd",), "d"),
        (("-qC=d",), "d"),
        (("-C/work/endsZ",), "/work/endsZ"),
        (("-CendsC",), "endsC"),
        (("-Zunstable-options", "-C", "d"), "d"),
        (("-vZ", "unstable-options", "-Cd"), "d"),
        (("-Z=unstable-options",), None),
        (("-ZC",), None),
    ],
    ids=lambda value: " ".join(value) if isinstance(value, tuple) else str(value),
)
def test_a_short_cluster_is_read_from_the_left(
    words: tuple[str, ...], chdir: str | None
) -> None:
    """The first ``C`` or ``Z`` takes the rest of the word, else the next one."""
    arguments = ("cargo", *words, "ci")

    invocation = parse_invocation(arguments, {})

    assert invocation.chdir == chdir, "the directory change was misread"
    assert _global_words(invocation.cargo_argv).subcommand == len(words), (
        "the subcommand was misplaced"
    )


@pytest.mark.parametrize("cluster", ["-x", "-xCd", "-vj4", "-pCore"])
def test_an_unknown_short_option_is_refused(cluster: str) -> None:
    """What it takes is unknown, so the subcommand cannot be placed."""
    with pytest.raises(LeaseIdentityError, match="short option"):
        parse_invocation(("cargo", cluster, "build"), {})


@pytest.mark.parametrize("words", [("build", "-pCore"), ("nextest", "run", "-Cd")])
def test_only_a_global_c_changes_directory(words: tuple[str, ...]) -> None:
    """After the subcommand ``-C`` is not Cargo's, which rejects it there."""
    assert parse_invocation(("cargo", *words), {}).chdir is None, "it moved"


def test_an_alias_behind_an_attached_directory_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A directory ending in ``Z`` does not swallow the subcommand."""
    workspace = make_workspace(tmp_path / "endsZ")
    write_config(workspace, '[alias]\nci = "build --target-dir elsewhere"\n')
    words = ("cargo", "-Zunstable-options", f"-C{workspace}", "ci")
    environment = cargo_environment(tmp_path)

    with pytest.raises(LeaseIdentityError, match="alias"):
        build_lease_units(tmp_path, words, environment)

    started: list[object] = []
    monkeypatch.chdir(tmp_path)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    dependencies = LaunchDependencies(workload=lambda *call: started.append(call) or 0)
    status = main(["--", *words], dependencies=dependencies)
    assert status == 2, "the launcher must refuse the alias"
    assert not started, "the alias was started"


def _reference(words: list[str]) -> tuple[int, list[str]] | None:
    """Read global short options the plain way, as a check on the parser.

    Returns
    -------
    tuple[int, list[str]] | None
        The subcommand's position and every ``-C`` value, or ``None`` when a
        cluster must be refused.
    """
    chdirs: list[str] = []
    index = 0
    while words[index].startswith("-"):
        match = _CLUSTER.fullmatch(words[index])
        if match is None:
            return None
        value = match["rest"]
        if match["option"] and not value:
            index += 1
            value = words[index]
        elif match["option"]:
            value = value.removeprefix("=")
        if match["option"] == "C":
            chdirs.append(value)
        index += 1
    return index, chdirs


@given(
    st.lists(
        st.one_of(
            st.text("vqVhCZ=dx", min_size=1, max_size=6).map("-".__add__),
            st.sampled_from(["d", "unstable-options"]),
        ).filter(lambda word: word != "--"),
        max_size=4,
    )
)
def test_the_parser_agrees_with_the_reference(words: list[str]) -> None:
    """Over generated clusters, with a subcommand that ends the options."""
    # Two ending words, so a trailing value option still has a subcommand.
    arguments = [*words, "ci", "end"]
    expected = _reference(arguments)

    if expected is None:
        with pytest.raises(LeaseIdentityError):
            _global_words(arguments)
        return
    found = _global_words(arguments)

    assert (found.subcommand, list(found.chdirs)) == expected, "readings differ"
