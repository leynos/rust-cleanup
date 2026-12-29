"""Qualify nested failure restoration at the observer's captured source sites.

These injected failures exercise the actual watch bindings, not native Cargo or
process lifetime. The context property independently checks every unwind;
traversal_matrix retains real held-group interruption and guard-release checks.
"""

import typing as typ
from types import SimpleNamespace

import pytest
import traversal_observer as observed
from traversal_inputs import captured_sites
from traversal_observer import TraversalObserver

if typ.TYPE_CHECKING:
    from pathlib import Path


class Boundary(typ.NamedTuple):
    """One captured source binding and its declared enclosing fixture scope."""

    owner: object
    name: str
    phase: str
    parent: str


SITES = (
    Boundary(observed.sweep_discovery, "scan_roots", "discovery", "discovery"),
    Boundary(observed.discovery, "scan_target_dirs", "root", "discovery"),
    Boundary(
        observed.sweep_enrolment.Enrolment, "enrol_targets", "enrolment", "enrolment"
    ),
    Boundary(
        observed.sweep_enrolment.Enrolment, "_enrol_one", "enrol-one", "enrolment"
    ),
    Boundary(
        observed.sweep_enrolment.Enrolment,
        "_still_verified",
        "verify-enrolment",
        "enrol-one",
    ),
    Boundary(observed.fallback_survey, "survey", "survey", "verify-enrolment"),
    Boundary(observed.fallback_survey, "structural_veto", "veto", "revalidation"),
    Boundary(observed.deletion_checks.DeletionChecks, "protection", "whole", "whole"),
    Boundary(
        observed.active_build.ProcActiveBuildDetector, "snapshot", "process", "whole"
    ),
)


def _arguments(name: str, target: Path) -> tuple:
    """Supply the existing captured signature without invoking the product method.

    Returns
    -------
    tuple
        For example, protection receives its record in the third position.
        The placeholders are only passed to the injected sentinel function.
    """
    entry = SimpleNamespace(path=target)
    return {
        "_enrol_one": (None, entry),
        "_still_verified": (None, entry),
        "protection": (None, None, entry),
        "snapshot": (),
        "enrol_targets": (),
    }.get(name, (target,))


def _assert_call(name: str, calls: list, processes: Path, args: tuple) -> None:
    """Check the snapshot's reader adaptation separately from unchanged delegates."""
    assert len(calls) == 1, "captured adapter did not delegate exactly once"
    if name == "snapshot":
        assert calls[0][0] == (processes,), "snapshot changed its process root"
        assert set(calls[0][1]) == {"reader"}, "snapshot lost its measured reader"
    else:
        assert calls == [(args, {})], "captured adapter changed delegated arguments"


@pytest.mark.parametrize("site", SITES)
@pytest.mark.parametrize("terminal", ["return", "error", "cancel"])
def test_captured_adapter_restores_parent_before_its_exit(
    tmp_path: Path, site: Boundary, terminal: str
) -> None:
    """Each actual binding preserves identity and parent state at the catch site."""
    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    target = tmp_path / "target"
    key = (str(target),)
    args = _arguments(site.name, target)
    result = SimpleNamespace(uncertain=False)
    failure = {
        "return": None,
        "error": ValueError("owned adapter failure"),
        "cancel": KeyboardInterrupt("owned adapter cancellation"),
    }[terminal]
    calls = []
    before = captured_sites()

    def original(*actual: object, **options: object) -> object:
        """Record the delegated identity before returning or raising the sentinel.

        Returns
        -------
        object
            The exact positive-control sentinel.
        """
        calls.append((actual, options))
        assert observer.phase[0] == site.phase, (
            "captured adapter never entered its phase"
        )
        assert observer.stack[-1].lineage[-2] == (site.parent, key), (
            "captured adapter lost the actual parent lineage"
        )
        if failure is not None:
            raise failure
        return result

    with pytest.MonkeyPatch.context() as inject:
        inject.setattr(site.owner, site.name, original)
        with observer.during(site.parent, key):
            parent_stack = tuple(observer.stack)
            with pytest.MonkeyPatch.context() as patch, observer.watch(patch):
                operation = getattr(site.owner, site.name)
                assert operation is not original, "captured watch site was omitted"
                if failure is None:
                    assert operation(*args) is result, "adapter changed return identity"
                else:
                    with pytest.raises(type(failure)) as caught:
                        operation(*args)
                    assert caught.value is failure, "adapter changed exception identity"
                assert observer.phase == (site.parent, key), (
                    "captured adapter failed intermediate parent phase restoration"
                )
                assert tuple(observer.stack) == parent_stack, (
                    "captured adapter failed intermediate parent stack restoration"
                )
            assert not observer.active, "audit activity leaked after watch"
            assert getattr(site.owner, site.name) is original, (
                "captured callable was not restored"
            )
        assert observer.phase == ("planning", ()), "final parent phase leaked"
        assert not observer.stack, "final parent stack leaked"
    assert captured_sites() == before, "another captured callable leaked"
    _assert_call(site.name, calls, observer.processes, args)
