"""Run mixed-policy CLI cases with fixed time and a new state reader each turn."""

import dataclasses
import typing as typ

import pytest
from conftest import InactiveBuilds, make_target, recorded_lines, synthetic_identity
from test_artefact_preview import make_group
from test_group_pressure_faults import History, _output

from rust_cleanup import cli
from rust_cleanup.state import StateStore
from rust_cleanup.sweep import cleanup_selected_roots

if typ.TYPE_CHECKING:
    from pathlib import Path

    from rust_cleanup import CleanupOutcome, CleanupRun

NOW = 1_800_000_000
DAY = 86_400
pytestmark = pytest.mark.usefixtures("isolate_xdg")
type Readings = tuple[float | None, ...]


def stamp(path: Path) -> tuple[int, int, bytes] | None:
    """Observe replacement or writes even if the JSON decodes identically.

    Returns
    -------
    tuple | None
        The file identity, modification time and bytes, or absence.
    """
    if not path.exists():
        return None
    status = path.stat()
    return status.st_ino, status.st_mtime_ns, path.read_bytes()


@dataclasses.dataclass(slots=True)
class Lab:
    """One private state path with fresh disposable roots for each invocation."""

    home: Path
    capture: pytest.CaptureFixture[str]
    turn: int = 0
    last: CleanupOutcome | None = None
    errors: str = ""
    history: History = dataclasses.field(init=False)
    roots: tuple[Path, ...] = ()
    calls: int = 0

    state: Path = dataclasses.field(init=False)
    config: Path = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Keep policy and state paths stable when the scan roots rotate."""
        self.state = self.home / "saved.json"
        self.config = self.home / "policy.toml"

    @property
    def leased(self) -> list[Path]:
        """Expose the current invocation's requests, including refusals."""
        return self.history.leased

    @property
    def result(self) -> CleanupOutcome:
        """Require the actual sweep result for a successful call."""
        assert self.last is not None, self.errors
        return self.last

    def target(self, name: str, age: int = 30, volume: str = "a") -> Path:
        """Keep the chosen volume identity across new scan roots.

        Returns
        -------
        Path
            The marked target with independent build.o activity.
        """
        return make_target(self.home / volume / str(self.turn), name, NOW - age)

    def events(self, operation: str) -> list[dict[str, object]]:
        """Collect the named finish records of this command.

        Returns
        -------
        list
            Matching events in delivery order.
        """
        return [
            r
            for r in recorded_lines(self.errors)
            if r["operation"] == operation and r["lifecycle"] == "finish"
        ]

    def _sweep(self, roots: tuple[Path, ...], run: CleanupRun) -> CleanupOutcome:
        """Bound the real sweep to the supplied synthetic volumes.

        Returns
        -------
        CleanupOutcome
            The actual result, kept before command rendering.
        """
        self.calls += 1
        assert roots == self.roots, roots
        with pytest.MonkeyPatch.context() as patch:
            registry = self.history.trace_leases(patch)
            isolated = dataclasses.replace(
                run,
                now=float(NOW),
                monotonic=lambda: 0.0,
                identity_getter=lambda p: synthetic_identity(
                    next(m for m in self.history.streams if p.is_relative_to(m))
                ),
                state_store=StateStore(self.state),
                lease_guard=registry,
                usage_getter=self.history.usage,
                active_build_detector=InactiveBuilds(),
            )
            self.last = cleanup_selected_roots(roots, isolated)
        return self.last

    def command(
        self, streams: dict[str, Readings], *flags: str, status: int = 0
    ) -> None:
        """Check status, scope, exact read count and preview immutability."""
        by_mount = {self.home / name: values for name, values in streams.items()}
        self.history = History(self.home, by_mount)
        self.roots = tuple(m / str(self.turn) for m in by_mount)
        self.calls = 0
        self.last = None
        before = stamp(self.state)
        self.capture.readouterr()
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(cli, "cleanup_selected_roots", self._sweep)
            try:
                actual = cli.main([
                    "--config",
                    str(self.config),
                    *flags,
                    *map(str, self.roots),
                ])
            except SystemExit as error:
                actual = error.code
        self.errors = self.capture.readouterr().err
        assert actual == status, self.errors
        assert self.calls == int(status != 2), self.errors
        if status != 2:
            assert not any(by_mount.values()), self.history
        if "--dry-run" in flags or status == 2:
            assert before == stamp(self.state), self.state
            assert not self.leased, self.leased


_MODES = {"normal": 50, "pressure": 82, "critical": 97}
_AGE = "--artefact-stale-after"


def _readings(mode: str, attempts: int) -> tuple[int, ...]:
    """Hold pressure until the last expected attempt.

    Returns
    -------
    tuple
        One reading per measured operation, with pressure recovery at the end.
    """
    if mode == "normal":
        return (_MODES[mode],) + (90,) * attempts
    if not attempts:
        return (_MODES[mode],)
    threshold = 75 if mode == "pressure" else 90
    return (_MODES[mode],) + (threshold,) * (attempts - 1) + (threshold - 1,)


class Consent(typ.NamedTuple):
    """Pair each policy source with the expected preview and removal switches."""

    flags: tuple[str, ...]
    setting: str
    preview: bool
    removed: bool


@pytest.mark.parametrize(
    "case",
    [
        Consent((), "true", preview=True, removed=False),
        Consent((_AGE, "1d"), "true", preview=True, removed=False),
        Consent((), "false", preview=False, removed=False),
        Consent(("--no-artefacts",), "true", preview=False, removed=False),
        Consent(("--artefacts",), "false", preview=True, removed=True),
    ],
    ids=["file", "duration", "disabled", "rollback", "override"],
)
def test_explicit_consent_and_rollback(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: Consent,
) -> None:
    """Whole removal survives every opt-out and preview grants no consent."""
    flags, setting, preview, removed = case
    lab = Lab(tmp_path, capsys)
    lab.config.write_text(
        f"[cleanup.artefacts]\nenabled = {setting}\n", encoding="utf-8"
    )
    cold = lab.target("cold", DAY)
    held = lab.target("retained")
    make_group(held, "a", NOW - 4 * DAY)
    lab.command({"a": (82,)}, "--dry-run", *flags)
    assert (lab.result.artefacts is not None) == preview, lab.result
    assert lab.result.planned_deletions == (cold,), lab.result
    lab.command({"a": _readings("pressure", 1 + int(removed))}, *flags)
    assert (lab.result.artefact_report is not None) == removed, lab.result
    assert not cold.exists(), cold
    assert _output(held, "a").exists() != removed, held


@pytest.mark.parametrize(
    ("table", "flags"),
    [
        ("", [_AGE, "2"]),
        ("", [_AGE, "9" * 310 + "d"]),
        ("", ["--artefacts", "--no-artefacts"]),
        ("stale_after = true", [_AGE, "2d"]),
        ('stale_after = "48h"', ["--no-artefacts"]),
    ],
)
def test_invalid_age_blocks_even_whole_selection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], table: str, flags: list[str]
) -> None:
    """Decline malformed settings before scanning an eligible whole target."""
    lab = Lab(tmp_path, capsys)
    lab.config.write_text(f"[cleanup.artefacts]\n{table}\n", encoding="utf-8")
    cold = lab.target("cold", DAY)
    lab.command({"a": ()}, *flags, status=2)
    assert cold.exists(), cold
    assert lab.errors.strip(), flags
