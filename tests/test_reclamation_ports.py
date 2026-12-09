"""Contracts for the reclaimer's injected evidence and scope ports.

The reclaimer asks two live-filesystem questions before deleting: does
discovery still accept the directory, and is it still the planned path inside
an effective root? These contracts answer both through scripted ports, so the
policy is exercised without a directory tree, and each protection reason is
proved live rather than inferred from a real scan. The live adapters have
their own contracts in :mod:`test_reclamation_evidence`.
"""

import typing as typ
from unittest import mock

import pytest
from test_reclamation_support import (
    ReclaimCase,
    one_reason,
    phantom_plan,
    reclaim,
)

from rust_cleanup.diagnostics import PROTECT_EVIDENCE_LOST
from rust_cleanup.reclaim import ScopeStatus

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("decline", "scope_status", "is_deleted"),
    [
        pytest.param(None, ScopeStatus.IN_SCOPE, True, id="in-scope"),
        pytest.param(
            "not-build-output", ScopeStatus.IN_SCOPE, False, id="evidence-gone"
        ),
        pytest.param(None, ScopeStatus.LINK, False, id="link"),
        pytest.param(None, ScopeStatus.UNRESOLVABLE, False, id="unresolvable"),
        pytest.param(None, ScopeStatus.OUTSIDE_ROOTS, False, id="outside-roots"),
    ],
)
def test_the_evidence_and_scope_ports_decide_a_planned_deletion(
    tmp_path: Path,
    decline: str | None,
    scope_status: ScopeStatus,
    *,
    is_deleted: bool,
) -> None:
    """Each scripted live fact either permits the deletion or protects it."""
    plan = phantom_plan(tmp_path)
    evidence = mock.Mock(return_value=decline)
    scope = mock.Mock(scope_status=mock.Mock(return_value=scope_status))

    deleter = reclaim(
        plan,
        ReclaimCase(current_activity=100.0, evidence=evidence, scope_resolver=scope),
    )

    if is_deleted:
        assert deleter.deleted == [plan.candidates[0].path], (
            "an in-scope candidate with evidence was not deleted"
        )
        return
    assert not deleter.deleted, "a protected candidate was offered for deletion"
    one_reason(plan.diagnostics, PROTECT_EVIDENCE_LOST)
