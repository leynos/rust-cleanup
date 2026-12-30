"""Qualify real pending custody separately for whole and partial fallback work."""

import contextlib
import dataclasses
import itertools
import typing as typ

import pytest
from attempt_support import ORDER
from matrix_fences import fenced
from test_combined_cli_roots import Selection, _prepare, _without_tree
from test_combined_sequence_support import plant
from test_group_pressure_faults import History
from test_group_survival_properties import _everything
from test_mixed_policy import Lab

from rust_cleanup import cli
from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.lease_registry import LeaseRegistry
from rust_cleanup.scan_root_expressions import builtin_scan_roots
from rust_cleanup.statsd_endpoint import STATSD_ENDPOINT_VARIABLE

if typ.TYPE_CHECKING:
    from pathlib import Path

_DEFAULTS = (".lody/repos", "Projects", "scratch", "worktrees", "work")


@dataclasses.dataclass(slots=True)
class Forest:
    """Bind each root's two vetoes and independent successful operations."""

    lab: Lab
    home: Path
    case: tuple[GroupLayout, str]
    roots: tuple[Path, ...] = dataclasses.field(init=False)
    active: Path = dataclasses.field(init=False)
    protected: tuple[Path, Path] = dataclasses.field(init=False)
    expected: dict[str, tuple[int, int, bytes]] = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Keep whole and retained group subjects in distinct reclaim units."""
        self.roots = builtin_scan_roots(self.home)
        assert self.roots == tuple(self.home / name for name in _DEFAULTS), self.roots
        for root in self.roots:
            root.mkdir(parents=True)
        self.active = self.home / self.case[1]
        fixture = Lab(self.active, self.lab.capture)
        fixture.target("cold", 1200)
        plant(fixture, self.case[0], "kept")
        self.protected = (
            fixture.target("protected-cold", 1200),
            # A missed fence must be visible before recovery stops the sweep.
            plant(fixture, self.case[0], "a-protected-kept"),
        )
        Lab(self.home / "unrelated", self.lab.capture).target("outside", 1200)
        _prepare(self.lab, Selection(self.roots), "--artefacts")
        self.expected = _everything(self.home)

    def command(self, *, released: bool = False) -> None:
        """Run the actual CLI selection and locking with private observations."""
        self.lab.roots = self.roots
        self.lab.history = History(self.lab.home, {self.active: (70, 70, 59)})
        self.lab.capture.readouterr()
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(cli, "cleanup_selected_roots", self.lab._sweep)
            code = cli.main(["--artefacts"])
        self.lab.errors = self.lab.capture.readouterr().err
        assert code == 0, self.lab.errors
        assert not any(self.lab.history.streams.values()), self.lab.history
        result = self.lab.result
        assert result.roots == self.roots, result
        assert (result.scanned_roots, result.failed_roots) == (5, 0), result
        if not released:
            whole, group = self.protected
            assert whole.is_dir(), "pending whole target was removed"
            for member in ORDER[self.case[0]]:
                assert (group / member).exists(), f"pending group lost {member}"
        assert result.deleted == 1, result
        assert len(result.group_records) == 1, result.group_records
        (row,) = result.group_records
        assert row.state == "completed", row
        assert tuple(map(str, row.completed_members)) == ORDER[self.case[0]], row

    def disk(self, *, released: bool) -> None:
        """Predict each removal by its subject, leaving every other inode alone."""
        whole, group = (
            self.protected
            if released
            else (self.active / "a/0/cold/target", self.active / "a/0/kept/target")
        )
        self.expected = _without_tree(
            self.expected, whole.relative_to(self.home).as_posix()
        )
        for member in ORDER[self.case[0]]:
            del self.expected[(group / member).relative_to(self.home).as_posix()]
        assert _everything(self.home) == self.expected, self.lab.errors
        (row,) = self.lab.result.group_records
        assert row.group.target == group, row


@pytest.mark.usefixtures("isolate_xdg")
@pytest.mark.parametrize(
    "case",
    list(itertools.product(tuple(GroupLayout), _DEFAULTS)),
    ids=lambda case: f"{case[0].value}-{case[1]}",
)
def test_every_fallback_root_respects_whole_and_partial_custody(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[GroupLayout, str],
) -> None:
    """Neither a whole veto nor universal refusal can mask a partial defect."""
    private_home = tmp_path / "home"
    private_home.mkdir(mode=0o700)
    monkeypatch.setenv("HOME", str(private_home))
    monkeypatch.chdir(private_home)
    monkeypatch.delenv(STATSD_ENDPOINT_VARIABLE, raising=False)
    forest = Forest(Lab(tmp_path, capsys), private_home, case)
    registry = LeaseRegistry(tmp_path / "leases")
    with contextlib.ExitStack() as held:
        for target in forest.protected:
            held.enter_context(fenced(registry, target))
        forest.command()
        report = forest.lab.result.artefact_report
        assert report is not None, forest.lab.errors
        assert report.planning_preserved.get("lease-custody-pending") == 1, report
        assert forest.lab.result.protection_reasons["lease-custody-pending"] >= 1, (
            forest.lab.result
        )
        forest.disk(released=False)
    forest.command(released=True)
    forest.disk(released=True)
    assert not forest.protected[0].exists(), forest.protected
