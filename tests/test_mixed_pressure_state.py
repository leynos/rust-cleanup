"""Observe independent mode histories through real command invocations."""

import json
import os
import stat
import typing as typ
from pathlib import Path

import pytest
import pytest_bdd
from conftest import InactiveBuilds
from pytest_bdd import parsers
from test_artefact_preview import make_group
from test_combined_reclamation import _intact
from test_group_pressure_faults import RECOVERED, UNAVAILABLE, _output
from test_mixed_policy import DAY, NOW, Lab, stamp

from rust_cleanup.reclaim import BuildStatus

if typ.TYPE_CHECKING:
    from test_mixed_policy import Readings

pytestmark = pytest.mark.usefixtures("isolate_xdg")
pytest_bdd.scenarios("features/mixed_pressure_state.feature")
_UNRELATED = "/unrelated\x00123"


def _document(home: Path, modes: dict[str, str]) -> dict[str, object]:
    """Derive the committed schema independently of the state adapter.

    Returns
    -------
    dict
        The expected version and all keys, including the unrelated entry.
    """
    keys = {
        f"{home / volume}\x00{home.stat().st_dev}": mode
        for volume, mode in modes.items()
    }
    return {"version": 1, "filesystems": {_UNRELATED: "pressure", **keys}}


def _seed(lab: Lab, **modes: str) -> None:
    """Start from explicit private bytes rather than the writer under test."""
    lab.state.write_text(json.dumps(_document(lab.home, modes)), encoding="utf-8")
    lab.state.chmod(0o600)


def _check(lab: Lab, **modes: str) -> None:
    """Verify the complete document and permissions after replacement."""
    found = json.loads(lab.state.read_bytes())
    assert found == _document(lab.home, modes), found
    assert stat.S_IMODE(lab.state.stat().st_mode) == 0o600, lab.state


@pytest_bdd.given(
    "a fresh command state with an unrelated filesystem", target_fixture="lab"
)
def private(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Lab:
    """Keep prior documents and later sweeps in one isolated home.

    Returns
    -------
    Lab
        The fresh command environment.
    """
    lab = Lab(tmp_path, capsys)
    _seed(lab)
    return lab


def _expire(lab: Lab, reading: int, mode: str) -> None:
    """Distinguish critical from pressure with a four-minute target."""
    lab.turn += 1
    cold = lab.target("four-minutes", 240)
    held = lab.target("retained")
    make_group(held, "a", NOW - 4 * DAY)
    lab.command({"a": (reading,)}, "--dry-run", "--artefacts")
    whole = mode == "critical"
    assert lab.result.planned_deletions == ((cold,) if whole else ()), lab.result
    assert lab.result.filesystems[0].selected_mode == mode, lab.result
    tails = {"normal": (90,), "pressure": (74,), "critical": (94, 89)}
    lab.command({"a": (reading, *tails[mode])}, "--artefacts")
    assert lab.result.filesystems[0].selected_mode == mode, lab.result
    assert cold.exists() != whole, cold
    assert lab.leased == ([cold, held] if whole else [held]), lab.leased
    assert not _output(held, "a").exists(), held
    _check(lab, a=mode)


@pytest_bdd.when(
    parsers.parse("an initial reading of {reading:d} selects {mode} before recovery")
)
@pytest_bdd.then(
    parsers.parse("the next reading of {reading:d} selects {mode} for new candidates")
)
def observe_selection(lab: Lab, reading: int, mode: str) -> None:
    """Run the same selection checks before and after persisting a mode."""
    _expire(lab, reading, mode)


def test_custom_exits_and_threshold_changes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Interpret a saved mode against the newly configured exit threshold."""
    lab = Lab(tmp_path, capsys)
    _seed(lab, a="critical")
    lab.config.write_text("[cleanup.critical]\nexit_percent = 70\n", encoding="utf-8")
    held = lab.target("kept")
    make_group(held, "a", NOW - 3 * DAY)
    lab.command({"a": (72, 69)}, "--artefacts")
    _check(lab, a="critical")
    assert not _output(held, "a").exists(), held
    lab.config.write_text("[cleanup.pressure]\nexit_percent = 0\n", encoding="utf-8")
    lab.turn += 1
    held = lab.target("new")
    make_group(held, "b", NOW - 3 * DAY)
    lab.command({"a": (72, 0)}, "--artefacts", status=3)
    _check(lab, a="pressure")
    assert not _output(held, "b").exists(), held
    lab.turn += 1
    lab.target("again")
    lab.command({"a": (0,)}, "--artefacts", status=3)
    _check(lab, a="pressure")


def test_initial_loss_preserves_absence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An initial failure cannot establish unresolved pressure or a new mode."""
    lab = Lab(tmp_path, capsys)
    _seed(lab)
    target = lab.target("unknown")
    make_group(target, "a", NOW - 3 * DAY)
    for flags in (["--dry-run"], []):
        lab.command({"a": (None,)}, "--artefacts", *flags)
        assert lab.result.filesystems[0].recovery_unavailable, lab.result
        assert not lab.result.unresolved_pressure, lab.result
        assert not lab.leased, lab.leased
        assert not lab.events("artefact_deletion"), lab.errors
        assert not lab.events("recovery_watermark"), lab.errors
        tally = lab.result.artefact_report
        assert tally is not None, lab.result
        assert tally.initially_planned == 0, tally
        assert tally.unexamined == {"inventory-unavailable": 1}, tally
        _intact(target, "a")
        _check(lab)


_CASES: dict[str, Readings] = {
    "initial": (None,),
    "whole": (82, None),
    "group": (82, None),
    "partial": (82, None),
    "before-groups": (82, 74),
    "equal": (82, 75),
}


def _fail_metadata(patch: pytest.MonkeyPatch, target: Path) -> None:
    """Select by held directory identity even when another volume runs first."""
    fingerprint = target / "debug/.fingerprint" / ("p-" + "a" * 16)
    expected = fingerprint.stat()
    unlink = os.unlink

    def reject(name: str, *, dir_fd: int | None = None) -> None:
        """Fail at metadata without interfering with identically named siblings.

        Raises
        ------
        PermissionError
            Only for the original held fingerprint.
        """
        if dir_fd is not None and os.path.samestat(expected, os.fstat(dir_fd)):
            assert not _output(target, "a").exists(), target
            raise PermissionError(name)
        unlink(name, dir_fd=dir_fd)

    patch.setattr(os, "unlink", reject)


class Isolation(typ.NamedTuple):
    """Pair the isolated failure with a mount sorting before or after its peer."""

    fault: str
    source: str


@pytest.mark.parametrize(
    "case",
    [pytest.param(Isolation(f, s), id=f"{f}-{s}") for f in _CASES for s in ("a", "z")],
)
def test_sibling_uses_its_own_budget(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: Isolation,
) -> None:
    """Reverse the order on one device without changing the other mount."""
    lab = Lab(tmp_path, capsys)
    fault, source = case
    _seed(lab, **{source: "normal"})
    first = lab.target("first", volume=source)
    other = lab.target("other", volume="m")
    make_group(first, "a", NOW - 4 * DAY)
    make_group(other, "d", NOW - 4 * DAY)
    make_group(other, "e", NOW - 3 * DAY)
    make_group(other, "f", NOW - 2 * DAY)
    whole = fault in {"whole", "before-groups"}
    if whole:
        lab.target("whole", DAY, source)
    if fault != "equal":
        make_group(first, "b", NOW - 3 * DAY, "release")
    if fault == "partial":
        _fail_metadata(monkeypatch, first)
    status = 0 if fault in {"initial", "before-groups"} else 3
    lab.command(
        {source: _CASES[fault], "m": (97, 90, 89)}, "--artefacts", status=status
    )
    _check_sibling(lab, other)
    _check_source(lab, source, fault)
    _check_effects(lab, first, fault)


def _check_sibling(lab: Lab, other: Path) -> None:
    """Compare every ordering and fault to the same relative sibling trace."""
    readings = [v for m, v in lab.history.reads if m.name == "m"]
    assert readings == [97, 90, 89], lab.history
    assert lab.leased.count(other) == 1, lab.leased
    records = [r for r in lab.result.group_records if r.group.target == other]
    first, second, tail = records
    for record, digit in ((first, "d"), (second, "e")):
        unit = digit * 16
        directory = Path(f"debug/.fingerprint/p-{unit}")
        output = _output(other, digit).relative_to(other)
        assert record.group.hash == unit, record
        assert (record.state, record.reason) == ("completed", None), record
        children = directory / "lib-p", directory / "lib-p.json"
        assert record.completed_members == (output, *children, directory), record
        assert not (other / output).exists(), output
        assert not (other / directory).exists(), directory
    assert tail.group.hash == "f" * 16, tail
    assert (tail.state, tail.reason) == ("preserved", RECOVERED), tail
    assert not tail.completed_members, tail
    _intact(other, "f")
    (stage,) = (e for e in lab.events("artefact_deletion") if e["mode"] == "critical")
    assert {
        "outcome": "completed",
        "groups_completed": 2,
        "groups_failed": 0,
        "groups_preserved": 1,
        "completed_member_paths": 8,
        "affected_retained_targets": 1,
    }.items() <= stage.items(), stage


def test_failed_reread_keeps_absent_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Losing usage after a real deletion must not create a first saved mode."""
    lab = Lab(tmp_path, capsys)
    _seed(lab)
    target = lab.target("retained")
    make_group(target, "a", NOW - 3 * DAY)
    _intact(target, "a")
    lab.command({"a": (82, None)}, "--artefacts", status=3)
    mount = tmp_path / "a"
    assert lab.history.reads == [(mount, 82), (mount, None)], lab.history
    assert not _output(target, "a").exists(), target
    _check(lab)


def _check_events(lab: Lab, fault: str) -> None:
    """Require one inventory and one finish per reached filesystem stage."""
    failed = _CASES[fault][-1] is None
    reached = 1 if fault == "initial" else 2
    assert lab.errors.count("filesystem usage is unavailable") == int(failed), (
        lab.errors
    )
    assert len(lab.events("artefact_inventory")) == 1, lab.errors
    assert len(lab.events("artefact_deletion")) == reached, lab.errors
    assert len(lab.events("recovery_watermark")) == reached, lab.errors


def _check_source(lab: Lab, source: str, fault: str) -> None:
    """Separate initial absence from a failed reread and measured exhaustion."""
    modes = {d.identity.mount_point.name: d for d in lab.result.filesystems}
    assert modes["m"].exit_reached, modes
    assert modes[source].recovery_unavailable == (fault == "initial"), modes
    assert modes[source].exit_reached == (fault in {"initial", "before-groups"}), modes
    failed = _CASES[fault][-1] is None
    _check(lab, m="critical", **{source: "normal" if failed else "pressure"})
    assert modes[source].deleted == int(fault in {"whole", "before-groups"}), modes
    _check_events(lab, fault)


def _check_effects(lab: Lab, first: Path, fault: str) -> None:
    """Verify the exact observed records and surviving members on the source."""
    records = [r for r in lab.result.group_records if r.group.target == first]
    if fault == "initial":
        assert not records, records
        assert len(lab.leased) == 1, lab.leased
        _intact(first, "a")
        return
    assert len(lab.leased) == 2, lab.leased
    if fault in {"whole", "before-groups"}:
        assert first not in lab.leased, lab.leased
        _intact(first, "a")
    else:
        assert records[0].state == ("failed" if fault == "partial" else "completed"), (
            records
        )
        assert not _output(first, "a").exists(), first
    if fault == "partial":
        assert [first / p for p in records[0].completed_members] == [
            _output(first, "a")
        ], records
        assert (first / "debug/.fingerprint" / ("p-" + "a" * 16) / "lib-p").exists(), (
            first
        )
    if fault != "equal":
        reason = RECOVERED if fault == "before-groups" else UNAVAILABLE
        assert records[-1].reason == reason, records
        assert _output(first, "b", "release").exists(), first


@pytest.mark.parametrize("status", [BuildStatus.ACTIVE, BuildStatus.UNCERTAIN])
def test_critical_respects_a_writer(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    status: BuildStatus,
) -> None:
    """A protected unit survives even with an independent positive control."""
    lab = Lab(tmp_path, capsys)
    protected = lab.target("protected")
    control = lab.target("control")
    make_group(protected, "a", NOW - 4 * DAY)
    make_group(control, "b", NOW - 3 * DAY)
    monkeypatch.setattr(
        InactiveBuilds,
        "detect",
        lambda _, path: status if path == protected else BuildStatus.FREE,
    )
    lab.command({"a": (97, 89)}, "--artefacts")
    _intact(protected, "a")
    assert not _output(control, "b").exists(), control
    assert protected not in lab.leased, lab.leased


def test_failed_state_replace_cannot_undo_removal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fatal state error takes precedence over unresolved pressure."""
    lab = Lab(tmp_path, capsys)
    _seed(lab, a="normal")
    before = stamp(lab.state)
    target = lab.target("retained")
    make_group(target, "a", NOW - 3 * DAY)
    replace = Path.replace

    def fail(path: Path, destination: Path) -> Path:
        """Reject only the attempted replacement of the state file.

        Returns
        -------
        Path
            The unrelated replacement destination.

        Raises
        ------
        OSError
            On the private state path.
        """
        if destination == lab.state:
            msg = "scripted replacement error"
            raise OSError(msg)
        return replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail)
    lab.command({"a": (82, 75)}, "--artefacts", status=1)
    assert stamp(lab.state) == before, lab.state
    assert not _output(target, "a").exists(), target
    assert "scripted replacement error" in lab.errors, lab.errors
    assert not tuple(tmp_path.glob(".saved.json.*")), tmp_path


def test_latched_pressure_changes_only_on_a_new_initial_observation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A recovered invocation at 77 keeps pressure selected at 76."""
    lab = Lab(tmp_path, capsys)
    _seed(lab, a="pressure")
    _expire(lab, 77, "pressure")
    _expire(lab, 76, "pressure")
    _expire(lab, 74, "normal")
