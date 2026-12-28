"""Pursue independent progress after a real partial failure or target veto."""

import dataclasses
import typing as typ

import pytest
from attempt_support import ORDER, failing
from matrix_attempts import adapt
from test_artefact_preview import make_group
from test_combined_reclamation import _intact
from test_combined_sequence_support import held_guards, plant, released_guards
from test_group_pressure_faults import RECOVERED, UNAVAILABLE, _output
from test_group_survival_properties import _everything
from test_mixed_policy import DAY, NOW, Lab
from test_mixed_pressure_state import _check, _seed

from rust_cleanup import group_execution
from rust_cleanup.artefact_vocabulary import GroupLayout

if typ.TYPE_CHECKING:
    from pathlib import Path, PurePosixPath

    from test_mixed_policy import Readings

    from rust_cleanup.artefact_vocabulary import PreservationReason
    from rust_cleanup.group_relisting import CheckedGroup

pytestmark = pytest.mark.usefixtures("isolate_xdg")


def _program(patch: pytest.MonkeyPatch, blocked: Path | None) -> list[Path]:
    """Inspect only test-scoped paths and return the exact observed order.

    Returns
    -------
    list[Path]
        The ordered program inspections as each acquired group is considered.
    """
    observed = []

    def running(target: Path) -> bool:
        """Supply a veto solely for the named target.

        Returns
        -------
        bool
            Whether a program was modelled as running.
        """
        observed.append(target)
        return target == blocked

    def bind(ports: group_execution.AttemptPorts) -> group_execution.AttemptPorts:
        """Keep the real profile guard and program scope.

        Returns
        -------
        group_execution.AttemptPorts
            The original ports with an injected process result.
        """
        return dataclasses.replace(ports, running=running)

    patch.setattr(
        group_execution, "AttemptPorts", adapt(group_execution.AttemptPorts, bind)
    )
    return observed


def _siblings(lab: Lab, layout: GroupLayout | None = None) -> tuple[Path, Path]:
    """Order two profiles in the same target before another eligible unit.

    Returns
    -------
    tuple[Path,Path]
        The first target and the younger independent target.
    """
    if layout is None:
        first = lab.target("first")
        make_group(first, "a", NOW - 6 * DAY)
    else:
        first = plant(lab, layout, days=6)
    later = lab.target("later")
    make_group(first, "b", NOW - 5 * DAY, "release")
    make_group(later, "c", NOW - 4 * DAY)
    return first, later


def _partial(patch: pytest.MonkeyPatch, home: Path, first: Path) -> None:
    """Fail only the second unlink of the guarded debug unit, in either layout."""
    real = group_execution.remove_group

    def remove(
        checked: CheckedGroup, completed: list[PurePosixPath]
    ) -> PreservationReason | None:
        """Leave later profiles and independent mounts undisturbed.

        Returns
        -------
        PreservationReason | None
            The real remover's outcome after the injected error.
        """
        if checked.group.target != first or str(checked.group.profile) != "debug":
            return real(checked, completed)
        held_guards(home, first, conditional=True)
        with pytest.MonkeyPatch.context() as fault:
            failing(fault, 1, PermissionError("second unlink"), after=False)
            return real(checked, completed)

    patch.setattr(group_execution, "remove_group", remove)


@pytest.mark.parametrize("layout", list(GroupLayout), ids=lambda layout: layout.value)
@pytest.mark.parametrize(
    "history",
    [
        ((82, 74), RECOVERED),
        ((82, 75, 74), None),
        ((82, None), UNAVAILABLE),
    ],
    ids=["recovered", "equality", "lost"],
)
def test_partial_in_one_volume(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    layout: GroupLayout,
    history: tuple[Readings, str | None],
) -> None:
    """Require one measured prefix and an independent successful filesystem."""
    lab = Lab(tmp_path, capsys)
    readings, stop = history
    _seed(lab, a="normal")
    first, later = _siblings(lab, layout)
    before = _everything(first / "debug")
    independent = lab.target("another", volume="b")
    make_group(independent, "d", NOW - 3 * DAY)
    with pytest.MonkeyPatch.context() as patch:
        calls = _program(patch, None)
        _partial(patch, tmp_path, first)
        lab.command(
            {"a": readings, "b": (97, 89)},
            "--artefacts",
            status=3 if stop == UNAVAILABLE else 0,
        )
    assert lab.leased == [first, independent], lab.leased
    assert calls == [first] * (1 if stop else 2) + [independent], calls
    removed = ORDER[layout][0]
    _check_records(lab, removed, stop, independent)
    del before[removed.removeprefix("debug/")]
    assert _everything(first / "debug") == before, (
        "wrong survivors after partial removal"
    )
    released_guards(tmp_path, first)
    assert _output(first, "b", "release").exists() == bool(stop), stop
    _intact(later, "c")
    assert not _output(independent, "d").exists(), independent
    assert (
        lab.errors.count("Warning: some artefact members could not be removed.") == 1
    ), lab.errors
    assert lab.result.unresolved_pressure == (stop == UNAVAILABLE), lab.errors
    _check(lab, a="normal" if stop == UNAVAILABLE else "pressure", b="critical")


def _check_records(lab: Lab, removed: str, stop: str | None, independent: Path) -> None:
    """Bind the sole confirmed loss and each later decision to the run."""
    failed, next_profile, next_unit, other = lab.result.group_records
    assert (failed.state, failed.reason) == ("failed", "removal-failed"), failed
    assert tuple(map(str, failed.completed_members)) == (removed,), failed
    assert next_profile.reason == stop, next_profile
    assert next_unit.reason == (stop or RECOVERED), next_unit
    assert other.state == "completed", other
    assert other.group.target == independent, other


@pytest.mark.parametrize("active", [True, False], ids=["late-program", "clear"])
def test_program_veto_across_profiles(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], *, active: bool
) -> None:
    """A running executable protects both profiles while another unit recovers."""
    lab = Lab(tmp_path, capsys)
    first, later = _siblings(lab)
    with pytest.MonkeyPatch.context() as patch:
        calls = _program(patch, first if active else None)
        lab.command({"a": (97, 89) if active else (97, 90, 90, 89)}, "--artefacts")
    assert calls == [first] * (1 if active else 2) + [later], calls
    assert lab.leased == [first, later], lab.leased
    first_group, second_group, last = lab.result.group_records
    for record in (first_group, second_group):
        assert record.state == ("preserved" if active else "completed"), record
        assert record.reason == ("active-build" if active else None), record
    assert _output(first, "a").exists() == active, active
    assert _output(first, "b", "release").exists() == active, active
    assert not _output(later, "c").exists(), later
    assert last.state == "completed", last
