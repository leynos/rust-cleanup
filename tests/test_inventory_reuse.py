"""One walk's entries are enough to select groups.

``INV-reusable``: each corpus tree is walked once, then removed, and design
§11.2's selection is made from the collected records alone. The production
grouping takes records, so it has nothing else to read.
"""

import shutil
import time
import typing as typ

import pytest
import upstream_corpus_support as support

from rust_cleanup.activity import inventory_target
from rust_cleanup.artefact_collect import ArtefactCollector

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "tree", support.CORPUS["trees"], ids=[t["name"] for t in support.CORPUS["trees"]]
)
def test_the_collected_entries_give_the_recorded_selection(
    tree: dict, tmp_path: Path
) -> None:
    """Nothing but the walk's entries is needed to select as recorded."""
    now = float(int(time.time()))  # whole seconds, so the limit is exact
    target = support.build_tree(tree, tmp_path, now)
    collector = ArtefactCollector(target)
    inventory_target(target, collector)
    shutil.rmtree(target)

    assert collector.device is not None, "the target was not read"
    assert not collector.partial, "something was not read"
    selected = support.selected_from(collector.device, collector.members, now)

    assert selected == set(tree["ours_selected"]), tree["why"]
