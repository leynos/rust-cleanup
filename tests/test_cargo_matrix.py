"""Drift checks for the Cargo lock matrix; they need no pinned toolchain."""

import json
import re
from pathlib import Path

import pytest
from cargo_witness_profile import layout_of

from rust_cleanup import artefact_vocabulary as vocabulary

ROOT = Path(__file__).parents[1]
MATRIX = json.loads((ROOT / "docs/design/cargo-lock-matrix.json").read_text("utf-8"))
EVERY_ROW = MATRIX["every_row"]


def test_matrix_names_the_certified_set() -> None:
    """The matrix and the code state one lock set."""
    recorded = MATRIX["certified_locks"]
    locks = vocabulary.CERTIFIED_LOCKS

    assert set(recorded["required"]) == locks.required, "required locks differ"
    assert set(recorded["conditional"]) == locks.conditional, "conditional differ"


def _design_section() -> str:
    """Return design §11.6.

    Returns
    -------
    str
        The section's text.
    """
    design = (ROOT / "docs/design-doc.md").read_text("utf-8")
    return design.split("### 11.6.")[1].split("### 11.7.")[0]


def _table_differences(section: str) -> list[str]:
    """Compare every cell of the version table with the matrix.

    Returns
    -------
    list[str]
        The versions whose row differs, is missing, or is extra.
    """
    table = re.findall(r"(?m)^\| (\d[\d.]+) +\|(.+)\|(.+)\|(.+)\|$", section)
    listed = {}
    for version, locks, layout, certified in table:
        names = set(re.findall(r"`([^`]+)`", locks))
        if locks.strip() == "all three":
            names = set(EVERY_ROW["locks_after_build"])
        listed[version] = (names, layout.strip(), certified.strip())
    recorded = {
        seen["cargo"]: (
            set(seen.get("locks", EVERY_ROW["locks_after_build"])),
            seen["layout"],
            "yes" if seen["cargo"] in MATRIX["certified_rows"] else "no",
        )
        for seen in MATRIX["observed"]
    }
    return sorted(v for v in {*listed, *recorded} if listed.get(v) != recorded.get(v))


def test_design_states_the_versions_and_the_set() -> None:
    """Design §11.6 lists every observed version, its row, and each lock."""
    section = _design_section()
    locks = vocabulary.CERTIFIED_LOCKS

    assert not _table_differences(section), "version table differs"
    assert all(f"`{n}`" in section for n in locks.required | locks.conditional), "set"


@pytest.mark.parametrize(
    ("cell", "wrong"),
    [("all three", "`.cargo-lock` only"), ("per-unit", "legacy"), ("yes", "no")],
)
def test_a_wrong_table_cell_is_found(cell: str, wrong: str) -> None:
    """Each column is compared, so a seeded wrong cell is reported."""
    row = next(
        line for line in _design_section().splitlines() if line.startswith("| 1.100.1")
    )
    seeded = _design_section().replace(row, row.replace(cell, wrong))

    assert _table_differences(seeded) == ["1.100.1"], seeded


def test_only_observed_versions_with_the_required_locks_have_rows() -> None:
    """A row needs an observation, and its profiles pass the lock-name rule."""
    observed = {seen["cargo"]: seen for seen in MATRIX["observed"]}
    certified = MATRIX["certified_rows"]

    assert set(certified) <= set(observed), "a row nobody observed"
    for version, seen in observed.items():
        names = seen.get("locks", EVERY_ROW["locks_after_build"])
        shortfall = vocabulary.lock_file_shortfall(
            frozenset(names), vocabulary.CERTIFIED_LOCKS
        )
        assert (shortfall is None) == (version in certified), version


def test_build_lock_claim_follows_from_the_single_lock_record() -> None:
    """The commands only ``.cargo-build-lock`` blocks are derived, not asserted."""
    commands = set(EVERY_ROW["commands"])
    blocked = {
        lock: commands if listed == "every command" else set(listed)
        for lock, listed in EVERY_ROW["single_lock_blocks"].items()
    }

    only = blocked[".cargo-build-lock"] - blocked[".cargo-lock"]
    assert sorted(only) == EVERY_ROW["only_build_lock_blocks"], "claim differs"


@pytest.mark.parametrize(
    ("made", "layout"),
    [
        (".fingerprint", "legacy"),
        ("build/p/h/fingerprint", "per-unit"),
        ("d", "unknown"),
    ],
)
def test_a_layout_is_read_from_the_tree(tmp_path: Path, made: str, layout: str) -> None:
    """A wrongly recorded layout would differ from what is read."""
    (tmp_path / made).mkdir(parents=True)

    assert layout_of(tmp_path) == layout, made


def test_design_and_matrix_name_the_same_commands() -> None:
    """A command dropped from either side would go unwitnessed unnoticed."""
    section = " ".join(_design_section().split())
    every = section.split("required locks blocked ")[1].split("with and without")[0]
    newest = section.split("the same held for ")[1].split(". ")[0]
    also = {name for seen in MATRIX["observed"] for name in seen.get("also", [])}
    commands = {name.removesuffix(" probe") for name in EVERY_ROW["commands"]}
    blocks = EVERY_ROW["single_lock_blocks"].values()
    named = {n for listed in blocks if isinstance(listed, list) for n in listed}

    assert set(re.findall(r"`([^`]+)`", every)) == commands, "commands differ"
    assert set(re.findall(r"`([^`]+)`", newest)) == also, "newest row differs"
    assert named <= also | set(EVERY_ROW["commands"]), "blocks an unrun command"


def test_the_record_of_partial_removal_is_bounded() -> None:
    """A spare entry would excuse a loss, or preserve a kind nobody witnessed."""
    recorded = EVERY_ROW["partial_removal"]
    adr = next((ROOT / "docs").glob("adr-001-*.md")).read_text("utf-8")
    sentence = adr.split("Some files are not restored")[1].split("Split")[0]

    absent = set(recorded["absent_after_a_passing_build"])
    assert set(re.findall(r"`([^`]+)`", sentence)) == absent, "A3 differs"
    assert set(recorded["preserved_kinds"]) == {"run-build-script"}, "no witness"


def test_every_eligible_kind_is_built_by_a_witnessed_command() -> None:
    """A kind no command builds would be eligible without a witness."""
    recorded = EVERY_ROW["partial_removal"]
    built = set().union(*recorded["kinds_built"].values())

    assert set(recorded["eligible_kinds"]) <= built, "eligible but never built"


def test_every_recorded_observation_is_named_in_a_test_module() -> None:
    """A key that no test module subscripts would be a claim nobody checks.

    This reads source text: it does not show that the value is asserted.
    """
    sources = "".join(
        path.read_text("utf-8") for path in (ROOT / "tests").glob("test_cargo_*.py")
    )

    unread = [key for key in EVERY_ROW if f'EVERY_ROW["{key}"]' not in sources]

    assert not unread, "recorded but never checked"
