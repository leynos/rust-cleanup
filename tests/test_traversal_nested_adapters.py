"""Qualify nested failure restoration at the observer's captured source sites.

These injected failures exercise the actual watch bindings, not native Cargo or
process lifetime. The context property independently checks every unwind;
test_traversal_matrix retains real held-group interruption and guard-release checks.
"""

import annotationlib
import inspect
import typing as typ
from types import SimpleNamespace

import pytest
import traversal_observer as observed
from traversal_inputs import captured_sites
from traversal_observer import TraversalObserver

from rust_cleanup.bounded_reads import ReadNotices, unheeded
from rust_cleanup.proc_reader import ProcReader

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


class Call(typ.NamedTuple):
    """Original positional and keyword objects for one captured source binding."""

    args: tuple
    kwargs: dict[str, object]


def _arguments(name: str, target: Path) -> Call:
    """Supply a complete call shape without invoking the product method.

    Returns
    -------
    Call
        For example, survey receives its required notices by keyword, and
        per-target enrolment receives its explicit admission callback.
    """
    entry = SimpleNamespace(path=target)
    instance = object()
    return {
        "scan_roots": Call(
            ([target],), {"fallback_check": unheeded, "mount_check": unheeded}
        ),
        "scan_target_dirs": Call(
            (target,), {"fallback_check": unheeded, "mount_check": unheeded}
        ),
        "_enrol_one": Call((instance, entry), {"admission": unheeded}),
        "_still_verified": Call((instance, entry), {"admission": unheeded}),
        "enrol_targets": Call(
            (instance, [entry]), {"base_accepted": frozenset({target})}
        ),
        "protection": Call((instance, object(), entry), {}),
        "survey": Call(
            (target,), {"notices": ReadNotices(unheeded, unheeded), "ownership": None}
        ),
        "snapshot": Call((), {}),
    }.get(name, Call((target,), {}))


def _bind(site: Boundary, call: Call) -> None:
    """Refuse a fixture call that the original unpatched signature cannot bind."""
    inspect.signature(
        getattr(site.owner, site.name), annotation_format=annotationlib.Format.STRING
    ).bind(*call.args, **call.kwargs)


def _assert_call(name: str, calls: list, processes: Path, expected: Call) -> None:
    """Check original object identity, retaining the explicit snapshot adaptation."""
    assert len(calls) == 1, "captured adapter did not delegate exactly once"
    actual, keywords = calls[0]
    if name == "snapshot":
        assert len(actual) == 1, "snapshot changed its argument count"
        assert actual[0] is processes, "snapshot changed its process root"
        assert set(keywords) == {"reader"}, "snapshot lost its reader keyword"
        assert isinstance(keywords["reader"], ProcReader), (
            "snapshot lost its measured reader"
        )
    else:
        assert len(actual) == len(expected.args), (
            "captured adapter changed delegated argument count"
        )
        assert all(
            value is wanted for value, wanted in zip(actual, expected.args, strict=True)
        ), "captured adapter changed delegated argument identity"
        assert keywords.keys() == expected.kwargs.keys(), (
            "captured adapter changed delegated keywords"
        )
        assert all(keywords[key] is value for key, value in expected.kwargs.items()), (
            "captured adapter changed delegated keyword identity"
        )


@pytest.mark.parametrize("site", SITES)
@pytest.mark.parametrize("terminal", ["return", "error", "cancel"])
def test_captured_adapter_restores_parent_before_its_exit(
    tmp_path: Path, site: Boundary, terminal: str
) -> None:
    """Each actual binding preserves identity and parent state at the catch site."""
    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    target = tmp_path / "target"
    key = (str(target),)
    call = _arguments(site.name, target)
    _bind(site, call)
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
                    assert operation(*call.args, **call.kwargs) is result, (
                        "adapter changed return identity"
                    )
                else:
                    with pytest.raises(type(failure)) as caught:
                        operation(*call.args, **call.kwargs)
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
    _assert_call(site.name, calls, observer.processes, call)


@pytest.mark.parametrize("site", SITES)
def test_captured_calls_bind_original_signature(tmp_path: Path, site: Boundary) -> None:
    """Reject a fixture call that the real unpatched source could not accept."""
    _bind(site, _arguments(site.name, tmp_path / "target"))
