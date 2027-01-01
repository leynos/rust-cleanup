"""Earlier-layout directories that sit beside units in one ``build``.

A Cargo upgrade leaves ``build/<package>-<hash>`` directories next to the
per-unit ``build/<package>/<hash>`` ones. Once a ``build`` holds a unit, each of
the former may hold only what the earlier layout writes.
"""

import os
import typing as typ

import pytest
from ext4_support import requires_git
from fallback_support import (
    accepted,
    build_candidate,
    omission_reason,
    per_unit_partial_target,
)
from git_repo_support import init_repository

from rust_cleanup.fallback import decline
from rust_cleanup.fallback_survey import survey
from rust_cleanup.read_notices import DISCARD

if typ.TYPE_CHECKING:
    from pathlib import Path

UNIT = "0123456789abcdef"
UNRECOGNIZED = "fallback-unrecognized-unit"


def _earlier(profile: Path, name: str, *entries: str) -> None:
    """Create a ``build/<package>-<hash>`` directory holding ``entries``.

    A trailing ``/`` makes a directory, and a trailing ``|`` a FIFO.
    """
    directory = profile / "build" / name
    directory.mkdir(parents=True)
    for entry in entries:
        if entry.endswith("/"):
            (directory / entry).mkdir()
        elif entry.endswith("|"):
            os.mkfifo(directory / entry.removesuffix("|"))
        else:
            (directory / entry).write_text("x", encoding="utf-8")


@requires_git
@pytest.mark.parametrize(
    "entry",
    [
        "notes.txt",
        "notes/",
        "out",
        "output/",
        "build-script-build/",
        # A name Cargo uses does not make a FIFO one of Cargo's files.
        "output|",
        "build-script-custom|",
    ],
)
def test_a_foreign_entry_in_an_earlier_directory_declines_a_per_unit_tree(
    tmp_path: Path, entry: str
) -> None:
    """Beside units, an earlier-layout directory is judged by what it holds."""
    repository = init_repository(tmp_path / "repo")
    candidate = per_unit_partial_target(repository)
    _earlier(candidate / "debug", f"other-{UNIT}", entry)

    assert omission_reason(repository, candidate) == UNRECOGNIZED, (
        "the earlier-layout directory was not judged"
    )


@requires_git
def test_a_build_holding_both_layouts_is_accepted(tmp_path: Path) -> None:
    """What a Cargo upgrade leaves behind, with a custom build script stem."""
    repository = init_repository(tmp_path / "repo")
    candidate = per_unit_partial_target(repository)
    profile = candidate / "debug"
    run = ["out/", "output", "root-output", "stderr", "invoked.timestamp"]
    _earlier(profile, f"demo-{UNIT}", *run)
    script = f"build_script_gen_things-{UNIT}"
    _earlier(
        profile,
        f"custom-{UNIT}",
        "build-script-gen-things",
        script,
        f"{script}.d",
        f"{script}.dwp",
        f"{script}.dSYM/",
    )
    _earlier(profile, f"meta-{UNIT}", "metabuild-meta", f"metabuild_meta-{UNIT}")
    _earlier(profile, f"empty-{UNIT}")

    assert accepted(repository, candidate), omission_reason(repository, candidate)


def test_an_earlier_tree_may_hold_a_foreign_file_as_before(tmp_path: Path) -> None:
    """Without a unit, the per-unit rule judges nothing."""
    candidate = build_candidate(tmp_path, "fingerprint", "metadata")
    _earlier(candidate / "debug", f"other-{UNIT}", "notes.txt")

    verdict = survey(candidate, ownership=lambda _: "ignored", notices=DISCARD)

    assert decline(verdict) is None, "the earlier layout's verdict changed"


@requires_git
def test_a_directory_fitting_neither_layout_declines(tmp_path: Path) -> None:
    """Cargo writes no ``<package>-<hash>`` holding both a unit and ``out``."""
    repository = init_repository(tmp_path / "repo")
    candidate = per_unit_partial_target(repository)
    _earlier(candidate / "debug", f"old-{UNIT}", f"{UNIT}/", "out/")

    assert omission_reason(repository, candidate) == UNRECOGNIZED, (
        "the mixed-up directory was accepted"
    )
