"""Qualify combined and whole-only effects through the CLI's own root selection."""

import itertools
import typing as typ

import pytest
from attempt_support import ORDER
from relisting_support import HASH
from test_cargo_witness_atime import _times
from test_combined_sequence_support import plant
from test_group_pressure_faults import History
from test_group_survival_properties import _everything
from test_mixed_policy import Lab, stamp
from test_mixed_pressure_state import _check, _seed

from rust_cleanup import cli
from rust_cleanup.artefact_contracts import GroupCounts
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.config_loading import default_config_path
from rust_cleanup.locking import lock_path
from rust_cleanup.scan_root_expressions import builtin_scan_roots
from rust_cleanup.state import default_state_path
from rust_cleanup.statsd_endpoint import STATSD_ENDPOINT_VARIABLE

if typ.TYPE_CHECKING:
    from pathlib import Path

_DEFAULTS = (".lody/repos", "Projects", "scratch", "worktrees", "work")
_OPT_IN = "--artefacts"
_OFF = "--no-artefacts"
type Snapshot = dict[str, tuple[int, int, bytes]]


class Selection(typ.NamedTuple):
    """One command boundary with independently expected scan roots."""

    roots: tuple[Path, ...]
    config: str = ""
    positional: tuple[str, ...] = ()


def _select(lab: Lab, home: Path, source: str) -> Selection:
    """Plant eligible controls both inside and outside the requested scope.

    Returns
    -------
    Selection
        Root selection, file fragment and positional overrides.
    """
    defaults = builtin_scan_roots(home)
    assert defaults == tuple(home / name for name in _DEFAULTS), defaults
    configured = home / "configured"
    explicit = home / "positional"
    present = {"partial": defaults[1:], "absent": ()}.get(source, defaults)
    for root in (*present, configured, explicit, home / "unrelated"):
        fixture = Lab(root, lab.capture)
        fixture.target("cold", 1200)
        plant(fixture, GroupLayout.PER_UNIT, "kept")
    settings = '[scan]\nroots = ["~/configured", "~/missing"]\n'
    match source:
        case "file":
            return Selection((configured,), settings)
        case "positional":
            return Selection((explicit,), settings, (str(explicit),))
        case "empty":
            return Selection((), "[scan]\nroots = []\n")
        case _:
            return Selection(present)


def _prepare(lab: Lab, choice: Selection, flag: str) -> None:
    """Select pressure at 70 per cent, where untouched defaults select normal."""
    lab.config = default_config_path()
    lab.state = default_state_path()
    assert lab.config.is_relative_to(lab.home / "config"), lab.config
    assert lab.state.is_relative_to(lab.home / "state"), lab.state
    assert lock_path().is_relative_to(lab.home / "runtime"), lock_path()
    lab.config.parent.mkdir(mode=0o700)
    lab.state.parent.mkdir(mode=0o700)
    enabled = "false" if flag == _OPT_IN else "true"
    lab.config.write_text(
        choice.config
        + "[cleanup.pressure]\nenter_percent = 65\nexit_percent = 60\n"
        + f"[cleanup.artefacts]\nenabled = {enabled}\n",
        encoding="utf-8",
    )
    _seed(lab)


def _invoke(lab: Lab, choice: Selection, flag: str, *, dry: bool) -> None:
    """Use the real default config and lock, retaining the private sweep ports."""
    readings = (70, 60, 59) if flag == _OPT_IN else (70, 59)
    lab.roots = choice.roots
    lab.history = History(
        lab.home, dict.fromkeys(lab.roots, (70,) if dry else readings)
    )
    lab.last = None
    lab.calls = 0
    args = ["--dry-run"] if dry else []
    if flag:
        args.append(flag)
    lab.capture.readouterr()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cli, "cleanup_selected_roots", lab._sweep)
        code = cli.main([*args, *choice.positional])
    lab.errors = lab.capture.readouterr().err
    assert code == 0, lab.errors
    assert lab.calls == 1, lab.errors
    assert not any(lab.history.streams.values()), lab.history
    assert [e["outcome"] for e in lab.events("lock")] == ["acquired"], lab.errors
    _check_targets(lab, dry=dry)


def _check_targets(lab: Lab, *, dry: bool) -> None:
    """Compare per-root modes, whole counts and exact paths on each pass."""
    result = lab.result
    assert result.roots == lab.roots, result
    assert tuple(result) == (2 * len(lab.roots), len(lab.roots)), result
    assert {fs.identity.mount_point: fs.selected_mode for fs in result.filesystems} == (
        dict.fromkeys(lab.roots, "pressure")
    ), result
    whole = (
        result.planned_deletions
        if dry
        else tuple(path for fs in result.filesystems for path in fs.deleted_paths)
    )
    assert set(whole) == {root / "a/0/cold/target" for root in lab.roots}, result


def _preview(lab: Lab, choice: Selection, flag: str) -> None:
    """Check exact planned groups without granting permission for mutation."""
    before = stamp(lab.state)
    _invoke(lab, choice, flag, dry=True)
    assert stamp(lab.state) == before, lab.state
    assert not lab.leased, lab.leased
    assert not lab.result.group_records, lab.result
    preview = lab.result.artefacts
    if flag == _OFF:
        assert preview is None, preview
        return
    assert preview is not None, lab.result
    assert len(preview.planned) == len(choice.roots), preview
    assert {(row.group.target, row.group.hash) for row in preview.planned} == {
        (root / "a/0/kept/target", HASH) for root in choice.roots
    }, preview


def _executed(lab: Lab, flag: str) -> None:
    """Require actual completions for every opted-in group, including member order."""
    result = lab.result
    if flag != _OPT_IN:
        assert result.artefact_report is None, result
        assert not result.group_records, result
        return
    report = result.artefact_report
    assert report is not None, result
    total = len(lab.roots)
    members = ORDER[GroupLayout.PER_UNIT]
    assert report.counts == GroupCounts(0, total, 0, 0, total * len(members), total), (
        report
    )
    assert {row.group.target for row in result.group_records} == {
        root / "a/0/kept/target" for root in lab.roots
    }, result.group_records
    for row in result.group_records:
        assert (row.group.hash, row.group.layout, row.state) == (
            HASH,
            GroupLayout.PER_UNIT,
            "completed",
        ), row
        assert tuple(map(str, row.completed_members)) == members, row


def _without_tree(snapshot: Snapshot, whole: str) -> Snapshot:
    """Compute the effect of an independently expected whole deletion.

    Returns
    -------
    Snapshot
        Keep similarly prefixed siblings such as target-old.
    """
    return {
        key: value
        for key, value in snapshot.items()
        if key != whole and not key.startswith(whole + "/")
    }


def _survivors(
    home: Path, roots: tuple[Path, ...], flag: str, before: Snapshot
) -> Snapshot:
    """Compute the exact retained set independently of the outcome.

    Returns
    -------
    Snapshot
        Expected names, kinds, inode numbers and contents in the entire home.
    """
    expected = before.copy()
    members = ORDER[GroupLayout.PER_UNIT] if flag == _OPT_IN else ()
    for root in roots:
        prefix = (root / "a/0").relative_to(home)
        whole = (prefix / "cold/target").as_posix()
        assert whole in before, whole
        expected = _without_tree(expected, whole)
        for member in members:
            del expected[(prefix / "kept/target" / member).as_posix()]
    return expected


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    "case",
    list(
        itertools.product(
            (_OPT_IN, _OFF, ""),
            ("fallback", "partial", "absent", "file", "positional", "empty"),
        )
    ),
    ids=lambda case: f"{case[0] or 'file-only'}-{case[1]}",
)
def test_combined_cli_roots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[str, str],
) -> None:
    """All root sources constrain both strategies, even with removable neighbours."""
    flag, source = case
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(home)
    monkeypatch.delenv(STATSD_ENDPOINT_VARIABLE, raising=False)
    lab = Lab(tmp_path, capsys)
    choice = _select(lab, home, source)
    _prepare(lab, choice, flag)
    before = _everything(home)
    paths = [home / name for name in before]
    clocks = _times(paths, directories=False)
    _preview(lab, choice, flag)
    assert _everything(home) == before, choice
    assert _times(paths, directories=False) == clocks, choice
    _invoke(lab, choice, flag, dry=False)
    _executed(lab, flag)
    assert _everything(home) == _survivors(home, choice.roots, flag, before), choice
    _check(lab, **dict.fromkeys(map(str, choice.roots), "pressure"))
