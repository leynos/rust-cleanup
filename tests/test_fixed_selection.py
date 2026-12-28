"""The combined pass freezes all group choices before the first operation."""

import functools
import typing as typ
from unittest import mock

from conftest import synthetic_identity
from test_artefact_preview import DAY, OLD, _sweep, _target, make_group

from rust_cleanup import artefact_preview
from rust_cleanup.artefact_inventory import GroupBudget
from rust_cleanup.artefact_vocabulary import PreservationReason
from rust_cleanup.reclamation import Reclaimer

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_a_later_filesystem_can_displace_the_first_group(tmp_path: Path) -> None:
    """No filesystem may run before even a later budget winner is known."""
    first = _target(tmp_path, "a")
    second = _target(tmp_path, "b")
    make_group(first)
    make_group(second, "b", OLD - DAY)
    history = mock.Mock()
    budget = functools.partial(GroupBudget, max_groups=1)
    with (
        mock.patch.object(artefact_preview, "GroupBudget", budget),
        mock.patch.object(
            artefact_preview,
            "inventory_target",
            wraps=artefact_preview.inventory_target,
        ) as walk,
        mock.patch.object(Reclaimer, "reclaim", autospec=True) as reclaim,
    ):
        history.attach_mock(walk, "walk")
        history.attach_mock(reclaim, "execute")
        outcome = _sweep(
            tmp_path, identity_getter=lambda p: synthetic_identity(p.parent)
        )

    assert [call[0] for call in history.mock_calls] == [
        "walk",
        "walk",
        "execute",
        "execute",
    ], history.mock_calls
    assert outcome.artefacts is not None, "missing selection"
    (winner,) = outcome.artefacts.planned
    assert winner.group.target == second, "the older group must win"
    assert outcome.artefacts.preserved == {PreservationReason.RUN_GROUP_CAP: 1}, (
        "the displaced group must be counted"
    )
