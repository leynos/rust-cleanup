"""Distinguish required whole rechecks from the one ordinary target inventory."""

import typing as typ
from types import SimpleNamespace

import pytest
import traversal_probe
from traversal_observer import Site, TraversalObserver

from rust_cleanup import activity, artefact_preview
from rust_cleanup.artefact_collect import ArtefactCollector
from rust_cleanup.artefact_contracts import TargetInventory

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_whole_activity_is_not_an_extra_ordinary_inventory(tmp_path: Path) -> None:
    """The real whole activity reader must retain its enclosing whole context."""
    root = tmp_path.resolve() / "roots"
    target = root / "project" / "target"
    target.mkdir(parents=True)
    processes = tmp_path / "processes"
    processes.mkdir()
    observer = TraversalObserver(root, processes)
    key = (str(target),)
    with (
        pytest.MonkeyPatch.context() as patch,
        observer.watch(patch),
        observer.during("whole", key),
    ):
        result = activity.inspect_activity(target)
    assert result.newest_mtime == float("-inf"), "the real empty inventory changed"
    assert observer.calls["inventory", key, "inventory"] == 0, (
        "whole recheck became an extra ordinary inventory"
    )
    assert observer.calls["whole-inventory", key, "inventory"] == 1, (
        "the whole target's activity recheck lost its own phase"
    )


@pytest.mark.parametrize(
    "exception",
    [ValueError("owned ordinary failure"), KeyboardInterrupt("owned cancellation")],
)
def test_nested_scope_preserves_exception_and_parent_context(
    tmp_path: Path, exception: BaseException
) -> None:
    """A failed nested operation retains its exact exception and restores lineage."""
    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    key = (str(tmp_path / "target"),)
    with (
        pytest.raises(type(exception)) as caught,
        observer.during("whole", key),
        observer.during("survey", key),
    ):
        raise exception
    assert caught.value is exception, "the nested observer replaced the exception"
    assert observer.phase == ("planning", ()), "parent context leaked"
    assert not observer.stack, "parent context leaked"
    assert all(scope.error is exception for scope in observer.scopes), (
        "failure provenance changed"
    )


def test_scope_cleanup_cannot_replace_an_original_cancellation(tmp_path: Path) -> None:
    """Keep the primary error when corrupted state makes qualification incomplete."""
    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    failure = KeyboardInterrupt("primary cancellation")

    def corrupt() -> None:
        """Corrupt only observation state, then raise the original cancellation."""
        observer.stack.clear()
        raise failure

    with (
        pytest.raises(KeyboardInterrupt) as caught,
        observer.during("whole", (str(tmp_path / "target"),)),
    ):
        corrupt()
    assert caught.value is failure, "lineage cleanup replaced primary cancellation"
    assert observer.unplaced == ["corrupt-lineage"], "corruption was silently accepted"
    with pytest.raises(AssertionError, match="incomplete traversal placement"):
        observer.summary()


def test_unknown_or_foreign_context_is_refused_before_work(tmp_path: Path) -> None:
    """Unknown labels and external targets cannot acquire plausible placement."""
    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    for phase, key in (("unknown", ()), ("whole", (str(tmp_path.parent / "foreign"),))):
        with (
            pytest.raises(AssertionError, match="traversal"),
            observer.during(phase, key),
        ):
            pytest.fail("invalid observation context was entered")


@pytest.mark.parametrize(
    "phase",
    [
        "discovery",
        "root",
        "enrolment",
        "enrol-one",
        "verify-enrolment",
        "survey",
        "veto",
        "whole",
        "process",
    ],
)
@pytest.mark.parametrize(
    "failure",
    [None, ValueError("owned failure"), KeyboardInterrupt("owned cancellation")],
)
def test_each_adapter_preserves_arguments_results_and_original_failure(
    tmp_path: Path, phase: str, failure: BaseException | None
) -> None:
    """Every declared boundary delegates once and restores the exact callable."""
    sentinel = object()
    target = tmp_path / "target"
    called = []

    def original(value: object, *, option: object) -> object:
        """Retain the actual arguments and return or raise the chosen identity.

        Returns
        -------
        object
            The exact sentinel, rather than an observer-created substitute.
        """
        called.append((value, option))
        if failure is not None:
            raise failure
        return sentinel

    owner = SimpleNamespace(operation=original)
    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    with pytest.MonkeyPatch.context() as patch:
        observer.wrap(patch, Site(owner, "operation", phase, lambda _: (str(target),)))
        if failure is None:
            assert owner.operation(target, option=sentinel) is sentinel, (
                "adapter replaced return identity"
            )
        else:
            with pytest.raises(type(failure)) as caught:
                owner.operation(target, option=sentinel)
            assert caught.value is failure, "adapter replaced original exception"
    assert owner.operation is original, "patched call site leaked"
    assert called == [(target, sentinel)], (
        "adapter changed arguments or delegated more than once"
    )
    assert observer.phase == ("planning", ()), "adapter context leaked"
    assert not observer.stack, "adapter context leaked"


def test_inventory_adapters_retain_collector_and_result_identity(
    tmp_path: Path,
) -> None:
    """Both captured imports delegate once with the exact caller-owned collector."""
    target = tmp_path / "target"
    collector, result = ArtefactCollector(target), TargetInventory(target, None)
    seen = []
    clock_reader = activity.newest_mtime

    def inventory(path: Path, actual: ArtefactCollector) -> TargetInventory:
        """Record arguments without becoming another target traversal.

        Returns
        -------
        object
            The exact original result object.
        """
        seen.append((path, actual))
        return result

    observer = TraversalObserver(tmp_path, tmp_path / "processes")
    with pytest.MonkeyPatch.context() as original:
        original.setattr(activity, "inventory_target", inventory)
        with pytest.MonkeyPatch.context() as patch, observer.watch(patch):
            for owner in (activity, artefact_preview):
                assert owner.inventory_target(target, collector) is result, (
                    "inventory result replaced"
                )
            assert activity.newest_mtime is clock_reader, (
                "activity selector identity changed"
            )
    assert seen == [(target, collector), (target, collector)], (
        "collector or delegation count changed"
    )


def test_failure_evidence_cannot_replace_original_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refused diagnostic file leaves the original failure object in flight."""
    message = "owned cancellation"
    original = KeyboardInterrupt(message)

    def interrupted(*_args: object) -> dict:
        """Raise the exact owned cancellation before any source fixture work."""
        raise original

    def refused(*_args: object) -> None:
        """Refuse a diagnostic independently of the original source failure.

        Raises
        ------
        PermissionError
            For the independently refused evidence write.
        """
        message = "owned evidence refusal"
        raise PermissionError(message)

    monkeypatch.setattr(traversal_probe, "run_schedule", interrupted)
    monkeypatch.setattr(traversal_probe, "write_report", refused)
    with pytest.raises(KeyboardInterrupt) as caught:
        traversal_probe._source(tmp_path, "observe:mutate", "legacy")
    assert caught.value is original, "diagnostic refusal replaced cancellation"
    assert original.__notes__ == ["failure evidence unavailable: PermissionError"], (
        "secondary evidence refusal lost its bounded diagnostic"
    )
