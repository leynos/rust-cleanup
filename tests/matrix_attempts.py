"""Wrap a live invocation and inject faults only inside the private tree."""

import contextlib
import dataclasses
import fcntl
import typing as typ
from unittest import mock

import pytest
from attempt_support import failing
from matrix_contract import require

from rust_cleanup import artefact_preview, group_execution, profile_guard

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path, PurePosixPath

    from matrix_trace import Probe

    from rust_cleanup.artefact_vocabulary import PreservationReason
    from rust_cleanup.group_relisting import CheckedGroup
    from rust_cleanup.profile_guard import GuardOutcome
    from rust_cleanup.reclamation import Reclaimer
    from rust_cleanup.sweep_telemetry import SweepTrace


def adapt[**P, T](
    make: cabc.Callable[P, T], modify: cabc.Callable[[T], T]
) -> cabc.Callable[P, T]:
    """Change a constructed port without duplicating its constructor signature.

    Returns
    -------
    collections.abc.Callable
        The original factory followed by the local observation.

    Examples
    --------
    >>> adapt(str, str.upper)("ready")
    'READY'
    """

    def factory(*args: P.args, **kwargs: P.kwargs) -> T:
        """Apply the observer once.

        Returns
        -------
        T
            The adapted port.
        """
        return modify(make(*args, **kwargs))

    return factory


def _watch_selection(probe: Probe, patch: pytest.MonkeyPatch) -> None:
    """Observe the freeze result that supplies the later removal assertions."""
    freeze = group_execution.freeze_groups

    def capture(
        request: cabc.Callable[[], artefact_preview.FixedSelection],
        trace: SweepTrace,
        reclaimer: Reclaimer,
    ) -> tuple[artefact_preview.FixedSelection, group_execution.GroupExecution | None]:
        """Capture the fixed result once without re-running a plan.

        Returns
        -------
        tuple
            The original selection and any real execution state.
        """
        result = freeze(request, trace, reclaimer)
        probe.frozen.append(result[0])
        return result

    patch.setattr(group_execution, "freeze_groups", capture)


def instrument_attempt(probe: Probe, patch: pytest.MonkeyPatch) -> None:
    """Wrap existing attempt ports without bypassing entry accounting."""
    make = group_execution.AttemptPorts

    def bind(actual: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
        """Adapt the classifier, guard and remover at their call site.

        Returns
        -------
        group_execution.AttemptPorts
            The existing ports with only the directed observations attached.
        """

        @contextlib.contextmanager
        def guard(path: Path, profile: PurePosixPath) -> cabc.Generator[GuardOutcome]:
            """Keep actual guard acquisition and lock release.

            Yields
            ------
            GuardOutcome
                The acquired guard or the original refusal.
            """
            require(path == probe.subject.target, path)
            with pytest.MonkeyPatch.context() as fault:
                _disturb(probe, fault)
                with actual.guard(path, profile) as answer:
                    probe.guards.append(answer.result.value)
                    probe.observe("guard", answer.result.value)
                    yield answer

        def remove(
            checked: CheckedGroup, completed: list[PurePosixPath]
        ) -> PreservationReason | None:
            """Fail inside the original remover at a known member.

            Returns
            -------
            PreservationReason | None
                The outcome from the original removal callback.
            """
            steps = {"partial": 1, "refusal": 0}
            step = steps.get(probe.subject.trace["removal"])
            group = checked.group
            probe.mutations.append(group.hash)
            with pytest.MonkeyPatch.context() as fault:
                if step is not None:
                    failing(
                        fault, step, PermissionError("planned failure"), after=False
                    )
                (fixed,) = probe.frozen
                (slot,) = fixed.preview.planned
                require(slot.group == group, "remover left the frozen selection")
                probe.timeline.group(group, None)
                result = actual.remove(checked, completed)
                probe.timeline.group(group, tuple(map(str, completed)))
            outcome = (
                "success" if result is None else ("partial" if completed else "refusal")
            )
            probe.observe("removal", outcome)
            return result

        return dataclasses.replace(
            actual,
            guard=guard,
            remove=remove,
            classifier=lambda: probe,
            running=lambda _: False,
        )

    patch.setattr(group_execution, "AttemptPorts", adapt(make, bind))
    _watch_selection(probe, patch)


def _disturb(probe: Probe, patch: pytest.MonkeyPatch) -> None:
    """Change only the disposable subject's lock evidence."""
    lock = probe.subject.profile / ".cargo-lock"

    match probe.subject.trace["guard"]:
        case "busy":
            stream = probe.release.enter_context(lock.open("rb"))
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        case "unsupported":
            lock.unlink()
        case "unknown":
            failure = OSError("scripted name inspection failed")
            patch.setattr(profile_guard, "_lock_names", mock.Mock(side_effect=failure))
