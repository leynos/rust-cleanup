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


@pytest.mark.parametrize("previous", [None, "normal", "pressure", "critical"])
@pytest.mark.parametrize("source", ["a", "z"])
def test_normal_loss_preserves_the_prior_key_and_stops_only_one_volume(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    source: str,
    previous: str | None,
) -> None:
    """Keep an absent or latched key despite normal selection and actual removal."""
    lab = Lab(tmp_path, capsys)
    prior = {source: previous} if previous else {}
    _seed(lab, **prior)
    first = lab.target("first", volume=source)
    later = lab.target("later", volume=source)
    sibling = lab.target("sibling", volume="b")
    make_group(first, "a", NOW - 5 * DAY)
    make_group(later, "b", NOW - 4 * DAY)
    make_group(sibling, "c", NOW - 3 * DAY)
    lab.command({source: (50, None), "b": (50, 90)}, "--artefacts")
    assert lab.errors.count("filesystem usage is unavailable") == 1, lab.errors
    assert not lab.result.unresolved_pressure, lab.result
    modes = {d.identity.mount_point.name: d for d in lab.result.filesystems}
    assert modes[source].previous_mode == previous, modes
    assert modes[source].selected_mode == "normal", modes
    assert modes[source].exit_reached, modes
    assert modes["b"].selected_mode == "normal", modes
    expected_leases = [first, sibling] if source == "a" else [sibling, first]
    assert lab.leased == expected_leases, lab.leased
    source_records = [(first, None), (later, UNAVAILABLE)]
    independent = [(sibling, None)]
    expected = (
        source_records + independent if source == "a" else independent + source_records
    )
    assert [(r.group.target, r.reason) for r in lab.result.group_records] == expected, (
        lab.result
    )
    assert not _output(first, "a").exists(), first
    _intact(later, "b")
    assert not _output(sibling, "c").exists(), sibling
    _check(lab, **prior, b="normal")
