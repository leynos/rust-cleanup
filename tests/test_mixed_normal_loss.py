"""Exercise normal reread loss independently from pressure exit status."""

import typing as typ

import pytest
from test_artefact_preview import make_group
from test_combined_reclamation import _intact
from test_group_pressure_faults import UNAVAILABLE, _output
from test_mixed_policy import DAY, NOW, Lab
from test_mixed_pressure_state import _check, _seed

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.usefixtures("isolate_xdg")


@pytest.mark.parametrize("seeded", [False, True])
def test_normal_loss_preserves_the_prior_key_and_stops_only_one_volume(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], *, seeded: bool
) -> None:
    """Keep an absent or latched key despite normal selection and actual removal."""
    lab = Lab(tmp_path, capsys)
    prior = {"a": "pressure"} if seeded else {}
    _seed(lab, **prior)
    first = lab.target("first")
    later = lab.target("later")
    sibling = lab.target("sibling", volume="b")
    make_group(first, "a", NOW - 5 * DAY)
    make_group(later, "b", NOW - 4 * DAY)
    make_group(sibling, "c", NOW - 3 * DAY)
    lab.command({"a": (50, None), "b": (50, 90)}, "--artefacts")
    assert lab.errors.count("filesystem usage is unavailable") == 1, lab.errors
    assert not lab.result.unresolved_pressure, lab.result
    assert lab.leased == [first, sibling], lab.leased
    assert [(r.group.target, r.reason) for r in lab.result.group_records] == [
        (first, None),
        (later, UNAVAILABLE),
        (sibling, None),
    ], lab.result
    assert not _output(first, "a").exists(), first
    _intact(later, "b")
    assert not _output(sibling, "c").exists(), sibling
    _check(lab, **prior, b="normal")
