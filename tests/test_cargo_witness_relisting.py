"""Real Cargo's groups are listed again as planning listed them."""

from pathlib import PurePosixPath

import cargo_witness_support as support
import pytest
import relisting_support as planning
from cargo_witness_profile import layout_of

from rust_cleanup.group_relisting import CheckedGroup

pytestmark = [pytest.mark.cargo_witness, pytest.mark.timeout(300)]


@support.ROWS
@pytest.mark.parametrize("commands", ["build", "check", "build doc"])
def test_every_group_of_a_real_build_revalidates(row: dict, commands: str) -> None:
    """In the layout the row writes, with no change between."""
    with support.probe_crate(support.require(row["cargo"])) as crate:
        for command in commands.split():
            crate.cargo(command)
        judged = planning.invocation()
        groups = [
            group
            for group in planning.planned(crate.path / "target", judged)
            if group.profile == PurePosixPath("debug")
        ]

        assert groups, f"no group after {commands}"
        for group in groups:
            seen = planning.checked(group, judged)
            assert isinstance(seen, CheckedGroup), (seen, group.roots)
            assert str(group.layout) == layout_of(crate.profile()), "other layout"
