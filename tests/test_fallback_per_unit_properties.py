"""Generated ``build`` contents for the fallback's layout rule.

The named cases sit in ``test_fallback_per_unit`` and
``test_fallback_per_unit_earlier``. Here each generated entry carries its own
expected answer, written from Cargo's sources rather than read from the rule.
"""

import os
import tempfile
import typing as typ
from pathlib import Path

from fallback_support import per_unit_partial_target
from hypothesis import example, given, settings
from hypothesis import strategies as st

from rust_cleanup.fallback import decline
from rust_cleanup.fallback_survey import survey
from rust_cleanup.read_notices import DISCARD

UNIT = "0123456789abcdef"
UNRECOGNIZED = "fallback-unrecognized-unit"


class _Entry(typ.NamedTuple):
    """One direct child of an earlier-layout directory."""

    name: str
    kind: str
    is_cargos: bool


_RUN_FILES = ["output", "root-output", "stderr", "invoked.timestamp"]
_STEMS = st.sampled_from(["build", "main", "gen-things", "a.b", UNIT])
_SCRIPTS = st.one_of(
    _STEMS.map(lambda stem: f"build-script-{stem}"),
    _STEMS.map(lambda stem: f"build_script_{stem}-{UNIT}.d"),
    _STEMS.map(lambda stem: f"metabuild-{stem}"),
    _STEMS.map(lambda stem: f"metabuild_{stem}-{UNIT}"),
)
_CARGOS = st.one_of(
    st.just(_Entry("out", "directory", is_cargos=True)),
    st.sampled_from(_RUN_FILES).map(lambda name: _Entry(name, "file", is_cargos=True)),
    _SCRIPTS.map(lambda name: _Entry(name, "file", is_cargos=True)),
    _SCRIPTS.map(lambda name: _Entry(f"{name}.dSYM", "directory", is_cargos=True)),
)
_KINDS = st.sampled_from(["file", "directory", "fifo"])
_FOREIGN = st.one_of(
    # Names Cargo never uses there, some of them close to one it does.
    st.builds(
        _Entry,
        st.sampled_from(["notes.txt", "outs", "output.txt", "my-build-script-a"]),
        _KINDS,
        is_cargos=st.just(value=False),
    ),
    # Cargo's names on something Cargo would not make.
    st.sampled_from(["file", "fifo"]).map(
        lambda kind: _Entry("out", kind, is_cargos=False)
    ),
    st.builds(
        _Entry,
        st.one_of(st.sampled_from(_RUN_FILES), _SCRIPTS),
        st.sampled_from(["directory", "fifo"]),
        is_cargos=st.just(value=False),
    ),
)
# Mostly Cargo's own entries, so that one foreign entry often stands alone.
_ENTRIES = st.lists(
    st.one_of(_CARGOS, _CARGOS, _CARGOS, _FOREIGN),
    max_size=6,
    unique_by=lambda entry: entry.name,
)


def _make(path: Path, kind: str) -> None:
    """Create one entry of a kind."""
    match kind:
        case "directory":
            path.mkdir()
        case "fifo":
            os.mkfifo(path)
        case _:
            path.write_text("x", encoding="utf-8")


def _verdict(candidate: Path) -> str | None:
    """Decide as a Git-ignored candidate.

    Returns
    -------
    str | None
        The fallback's token, or ``None`` when it admits the candidate.
    """
    return decline(survey(candidate, ownership=lambda _: "ignored", notices=DISCARD))


# The examples give each way of misjudging an entry one that always shows it.
@settings(max_examples=80)
@example(
    entries=[
        _Entry("stderr", "file", is_cargos=True),
        _Entry("notes.txt", "file", is_cargos=False),
    ]
)
@example(entries=[_Entry("build-script-build", "directory", is_cargos=False)])
@example(entries=[_Entry("my-build-script-a", "file", is_cargos=False)])
@example(entries=[_Entry("out", "file", is_cargos=False)])
@example(entries=[_Entry("output", "fifo", is_cargos=False)])
@given(entries=_ENTRIES)
def test_an_earlier_directory_fits_exactly_when_each_entry_does(
    entries: list[_Entry],
) -> None:
    """Beside a unit, one entry that Cargo would not write declines the tree."""
    with tempfile.TemporaryDirectory() as root:
        candidate = per_unit_partial_target(Path(root))
        earlier = candidate / "debug" / "build" / f"other-{UNIT}"
        earlier.mkdir()
        for entry in entries:
            _make(earlier / entry.name, entry.kind)

        found = _verdict(candidate)

    fits = all(entry.is_cargos for entry in entries)
    assert found == (None if fits else UNRECOGNIZED), "an entry was misjudged"


_JUDGED = ["", "demo", f"demo/{UNIT}", f"other-{UNIT}"]
_CONTENTS = [f"demo/{UNIT}/out", f"demo/{UNIT}/run", f"other-{UNIT}/out"]
_FOLDERS = st.lists(
    st.sampled_from(["tool", "build", "debug", "deps", "demo-x", UNIT]), max_size=4
)


@settings(max_examples=80)
@example(place="", folders=[])
@example(place="demo", folders=[])
@example(place=f"demo/{UNIT}", folders=[])
@example(place=f"demo/{UNIT}/out", folders=["build", "tool", UNIT])
@given(place=st.sampled_from(_JUDGED + _CONTENTS), folders=_FOLDERS)
def test_one_foreign_file_declines_a_tree_unless_a_build_wrote_it(
    place: str, folders: list[str]
) -> None:
    """At any depth, only what lies below ``out`` or ``run`` is not judged."""
    with tempfile.TemporaryDirectory() as root:
        candidate = per_unit_partial_target(Path(root))
        build = candidate / "debug" / "build"
        for contents in _CONTENTS:
            (build / contents).mkdir(parents=True, exist_ok=True)
        before = _verdict(candidate)
        folder = build.joinpath(place, *folders)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "notes.txt").write_text("keep", encoding="utf-8")

        found = _verdict(candidate)

    assert before is None, "the tree did not qualify to begin with"
    expected = None if place in _CONTENTS else UNRECOGNIZED
    assert found == expected, "the file's place was misjudged"
