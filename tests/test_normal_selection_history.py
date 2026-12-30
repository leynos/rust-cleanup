"""Observe the production sweep across whole invalidations and queued builds."""

import os
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import test_lease_workflow_support as workflow
from conftest import make_target
from hypothesis import example, given, settings
from hypothesis import strategies as st
from test_artefact_preview import OLD, RECENT, _sweep, make_group
from test_combined_reclamation import _intact, arrange

from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    import pytest

    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.reclaim import LeaseStatus


def _freeze(
    root: Path, registry: LeaseRegistry, invalidations: list[bool]
) -> tuple[Path, dict[Path, bool], list[Path]]:
    """Prove all groups qualify before ageing one whole per shared unit.

    Returns
    -------
    tuple
        Independent target, whole targets with late changes and retained siblings.
    """
    independent = make_target(root / "root", "kept", RECENT)
    make_group(independent)
    selected = {}
    siblings = []
    for index, changed in enumerate(invalidations):
        unit = root / "root" / str(index) / "target"
        cold = make_target(unit, "cold", RECENT)
        other = make_target(unit, "other", RECENT)
        make_group(cold, "b")
        make_group(other, "c")
        selected[cold] = changed
        siblings.append(other)
    before = _sweep(root, lease_guard=registry)
    assert before.artefacts is not None, before
    assert {r.group.target for r in before.artefacts.planned} == {
        independent,
        *selected,
        *siblings,
    }, before
    for cold in selected:
        os.utime(cold / "build.o", (OLD, OLD))

    frozen = _sweep(root, lease_guard=registry)
    assert set(frozen.planned_deletions) == selected.keys(), frozen
    return independent, selected, siblings


@settings(max_examples=12, deadline=None)
@given(st.lists(st.booleans(), min_size=1, max_size=4))
@example([True, False])
def test_whole_invalidation_never_admits_a_descendant_or_sibling(
    invalidations: list[bool],
) -> None:
    """Each outer target directory defines a separate unit by construction."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        registry = LeaseRegistry(root / "leases")
        acquire = registry.try_exclusive
        independent, selected, siblings = _freeze(root, registry, invalidations)

        def change(path: Path) -> tuple[LeaseStatus, Lease | None]:
            """Refresh a selected whole only after the plan has frozen.

            Returns
            -------
            tuple
                The private registry's actual response.
            """
            if selected.get(path):
                os.utime(path / "build.o", (RECENT, RECENT))
            return acquire(path)

        with mock.patch.object(registry, "try_exclusive", side_effect=change) as calls:
            result = _sweep(
                root, lease_guard=registry, dry_run=False, prune_groups=True
            )
        assert calls.call_args_list[-1] == mock.call(independent), calls
        assert calls.call_count == len(selected) + 1, calls
        (record,) = result.group_records
        assert record.group.target == independent, record
        assert record.state == "completed", record
        for cold, changed in selected.items():
            assert not record.group.target.is_relative_to(cold), record
            assert cold.exists() == changed, cold
            if changed:
                _intact(cold, "b")
        for other in siblings:
            _intact(other, "c")


def test_queued_launcher_keeps_a_group_until_release(
    tmp_path: Path, isolate_xdg: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A waiting writer protects its group while a real independent group goes."""
    site = arrange(tmp_path, isolate_xdg, monkeypatch)
    project = workflow.workspace(site.root, "queued", RECENT)
    target = project / "target"
    make_group(target, "c")
    site.preview({(target, "c" * 16), (site.recent, "a" * 16)})
    build = workflow.start_barrier_build(tmp_path, project)
    try:
        workflow.wait_for(build.ready.exists, "the writer never reached the barrier")
        result = site.command()
        assert result.protection_reasons["lease-held"] == 1, result
        _intact(target, "c")
        (control,) = result.group_records
        assert control.group.target == site.recent, control
        assert control.state == "completed", control
        build.release.write_text("release", encoding="utf-8")
        _, error = build.launcher.communicate(timeout=workflow.BARRIER_TIMEOUT)
        assert build.launcher.returncode == 0, error
    finally:
        workflow.terminate_launcher(build.launcher)
    assert build.sentinel.exists(), build
    (released,) = site.command().group_records
    assert released.group.target == target, released
    assert released.state == "completed", released
    assert not list((target / "debug/deps").iterdir()), target
