"""Generate bounded histories for the effect observer's delivery invariants.

Terminal histories use pure synthetic records and an independent set oracle.
Prefix histories use the real remover and the handwritten attempt_support
order, retaining physical survivor checks from test_reclamation_effects.
"""

import collections
import dataclasses
import tempfile
from pathlib import Path, PurePosixPath

import hypothesis as hyp
import pytest
from attempt_support import ORDER
from hypothesis import strategies as st
from reclamation_effects import Effects, key_of
from test_group_survival_properties import _everything
from test_reclamation_effects import _group, _prefix, _run

from rust_cleanup.artefact_contracts import ArtefactGroup, GroupDisposition
from rust_cleanup.artefact_vocabulary import GroupLayout, GroupState


@hyp.given(st.lists(st.integers(0, 7), max_size=24), st.integers(1, 8))
def test_terminal_history_is_unique_and_bounded(keys: list[int], limit: int) -> None:
    """Every duplicate or overflow remains uncertain across later deliveries."""
    effects = Effects(limit=limit)
    accepted: set[int] = set()
    expected: collections.Counter[str] = collections.Counter()
    for value in keys:
        if value in accepted:
            expected["duplicate-delivery"] += 1
        elif len(accepted) == limit:
            expected["terminal-budget"] += 1
        else:
            accepted.add(value)
        group = ArtefactGroup(
            Path("owned") / str(value),
            PurePosixPath("debug"),
            "0" * 16,
            GroupLayout.LEGACY,
            0,
        )
        effects.record(GroupDisposition(group, GroupState.FAILED))
        assert {int(key[0].name) for key in effects.delivered} == accepted, (
            "delivery storage differs from independent accepted-key history"
        )
        assert effects.uncertain == expected, "a refusal was lost or misclassified"
        assert effects.first_group is None, "failed records cannot supply completion"
    if expected:
        with pytest.raises(ValueError, match="uncertain reclamation"):
            effects.require_consistent()
    else:
        effects.require_consistent()


@hyp.given(st.sampled_from(list(GroupLayout)), st.integers(0, 10))
def test_only_a_full_physical_prefix_can_qualify_completion(
    layout: GroupLayout,
    position: int,
) -> None:
    """Matching delivered members are insufficient when the real prefix is short."""
    count = min(position, len(ORDER[layout]))
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        group = _group(root, layout)
        before = _everything(group.target)
        effects = Effects(limit=len(before))
        fault = (
            None
            if count == len(ORDER[layout])
            else (count, PermissionError("owned prefix"))
        )
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Effects, "record", lambda *_: None)
            (record,) = _run(group, effects, root / "home", fault=fault)
        assert isinstance(record, GroupDisposition), record
        _prefix(group, before, effects, ORDER[layout][:count])
        effects.record(
            dataclasses.replace(record, state=GroupState.COMPLETED, reason=None)
        )
        assert (effects.first_group is not None) == (count == group.entries), (
            "completion must require the complete independently observed prefix"
        )
        assert len(effects.confirmed[key_of(group)]) == count, (
            "physical prefix mismatch"
        )
