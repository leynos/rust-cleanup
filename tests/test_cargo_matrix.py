"""Drift checks for the Cargo lock matrix; they need no pinned toolchain."""

import json
import re
from pathlib import Path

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


def test_design_states_the_versions_and_the_set() -> None:
    """Design §11.6 lists every observed version, its row, and each lock."""
    design = (ROOT / "docs/design-doc.md").read_text("utf-8")
    section = design.split("### 11.6.")[1].split("### 11.7.")[0]
    listed = dict(re.findall(r"(?m)^\| (\d[\d.]+) .*\| (yes|no) +\|$", section))
    rows = MATRIX["certified_rows"]
    locks = vocabulary.CERTIFIED_LOCKS

    assert listed == {
        seen["cargo"]: "yes" if seen["cargo"] in rows else "no"
        for seen in MATRIX["observed"]
    }, "version table differs"
    assert all(f"`{n}`" in section for n in locks.required | locks.conditional), "set"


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


def test_every_recorded_observation_is_read_by_a_test() -> None:
    """A key that no test reads would be a claim nobody checks."""
    sources = "".join(
        path.read_text("utf-8") for path in (ROOT / "tests").glob("test_cargo_*.py")
    )

    unread = [key for key in EVERY_ROW if f'EVERY_ROW["{key}"]' not in sources]

    assert not unread, "recorded but never checked"
