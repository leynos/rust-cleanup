"""Verify the independent clocks in the public command on real target trees."""

import operator
import os
import tempfile
import typing as typ
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from relisting_support import write_unit
from test_artefact_preview import _sweep, _target, make_group
from test_combined_contracts import CASES
from test_combined_reclamation import _intact
from test_group_pressure_faults import _output
from test_mixed_policy import _AGE, _MODES, DAY, NOW, Lab, _readings

from rust_cleanup.artefact_vocabulary import GroupLayout
from rust_cleanup.config_loading import load_config
from rust_cleanup.lease_registry import LeaseRegistry

if typ.TYPE_CHECKING:
    from rust_cleanup.lease_handle import Lease
    from rust_cleanup.reclaim import LeaseStatus

pytestmark = pytest.mark.usefixtures("isolate_xdg")


class Choices(typ.NamedTuple):
    """List the expected whole paths and retained group hash digits."""

    whole: tuple[Path, ...]
    digits: str


class Durations(typ.NamedTuple):
    """Pair a mode's default TTL with the override under test."""

    mode: str
    default: int
    custom: int


def _check_choices(lab: Lab, mode: str, flags: list[str], choices: Choices) -> None:
    """Check frozen paths and actual terminal identities against literal sets."""
    whole, digits = choices
    lab.command({"a": (_MODES[mode],)}, "--dry-run", "--artefacts", *flags)
    preview = lab.result
    assert preview.planned_deletions == whole, preview
    assert preview.artefacts is not None, preview
    expected = {digit * 16 for digit in digits}
    assert {r.group.hash for r in preview.artefacts.planned} == expected, preview
    attempts = len(digits) if mode == "normal" else len(whole) + len(digits)
    lab.command(
        {"a": _readings(mode, attempts)},
        "--artefacts",
        *flags,
        status=3 if not attempts and mode != "normal" else 0,
    )
    real = lab.result
    assert tuple(real) == (preview.scanned, len(whole)), real
    assert tuple(real.filesystems[0].deleted_paths) == whole, real
    assert real.filesystems[0].selected_mode == mode, real
    assert {r.group.hash for r in real.group_records} == expected, real
    assert all(r.state == "completed" for r in real.group_records), real
    assert real.artefact_report is not None, real
    assert real.artefact_report.counts.completed == len(digits), real


@pytest.mark.parametrize(
    "durations",
    [
        Durations("normal", 7200, 14400),
        Durations("pressure", 600, 1200),
        Durations("critical", 120, 240),
    ],
    ids=["normal", "pressure", "critical"],
)
@pytest.mark.parametrize("source", ["default", "cli", "toml"])
def test_boundary_clocks(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    durations: Durations,
    source: str,
) -> None:
    """Observe strict whole cutoff and inclusive two-day limit together."""
    lab = Lab(tmp_path, capsys)
    mode = durations.mode
    ttl = durations.default if source == "default" else durations.custom
    flags = []
    if source == "toml":
        lab.config.write_text(
            f'[cleanup.{mode}]\nstale_after = "{ttl}s"\n', encoding="utf-8"
        )
    if source == "cli":
        flags = [f"--{mode}-stale-after", f"{ttl}s"]
    newer = lab.target("newer", ttl - 1)
    equal = lab.target("equal", ttl)
    older = lab.target("older", ttl + 1)
    recent = lab.target("recent")
    for delta, digit in enumerate("abc", -1):
        make_group(recent, digit, NOW - 2 * DAY - delta)
    assert (equal / "build.o").stat().st_mtime_ns == (NOW - ttl) * 10**9, equal
    _check_choices(lab, mode, flags, Choices((older,), "bc"))
    assert lab.result.filesystems[0].cutoff_seconds == ttl, lab.result
    assert tuple(lab.result) == (4, 1), lab.result
    assert not older.exists(), older
    assert newer.exists(), newer
    assert equal.exists(), equal
    _intact(recent, "a")
    for digit in "bc":
        assert not _output(recent, digit).exists(), digit


@pytest.mark.parametrize("case", CASES["limit_cases"], ids=operator.itemgetter("name"))
def test_fixed_age_population(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: dict
) -> None:
    """Vary the policy without moving any of the four observed ages."""
    lab = Lab(tmp_path, capsys)
    mode = case["mode"]
    flags = [f"--{mode}-stale-after", f"{case['mode_ttl_seconds']}s"]
    if case["file"]:
        lab.config.write_text(
            f'[cleanup.artefacts]\nstale_after = "{case["file"]}"\n', encoding="utf-8"
        )
    if case["command_line"]:
        flags.extend([_AGE, case["command_line"]])
    target = lab.target("retained")
    for digit in "1237":
        make_group(target, digit, NOW - int(digit) * DAY)
    if case["expected_days"] is None:
        lab.command({"a": ()}, "--artefacts", *flags, status=2)
        for digit in "1237":
            _intact(target, digit)
        return
    wanted = {1: "1237", 2: "237", 3: "37", 7: "7"}[case["expected_days"]]
    _check_choices(lab, mode, flags, Choices((), wanted))
    for digit in "1237":
        assert _output(target, digit).exists() == (digit not in wanted), case


def _age_fixture(target: Path, case: dict) -> Path:
    """Translate corpus timestamps without introducing fresh directory evidence.

    Returns
    -------
    Path
        The real per-unit directory with an independently retained target.
    """
    write_unit(target, GroupLayout.PER_UNIT, unit_hash="a" * 16)
    unit = target / "debug/build/p" / ("a" * 16)
    fingerprint = unit / "fingerprint"
    times = case["fingerprint_times_seconds"]
    shift = NOW - CASES["time_model"]["now_seconds"]
    (fingerprint / "lib-p").unlink()
    names = ("lib-p", "lib-p.json")[: len(times)]
    for name, (access, change) in zip(names, times, strict=True):
        child = fingerprint / name
        child.touch()
        os.utime(child, ns=((shift + access) * 10**9, (shift + change) * 10**9))
    stamps = case["directory_mtimes_seconds"]
    assert len(stamps) in {1, 2}, case
    for directory in (unit, fingerprint, unit / "out", unit / "out/deep", unit / "run"):
        used = shift + (stamps[-1] if directory.name == "out" else stamps[0])
        os.utime(directory, ns=(used * 10**9, used * 10**9))
    return unit


@pytest.mark.parametrize("case", CASES["age_cases"], ids=operator.itemgetter("name"))
def test_per_unit_age_cases(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], case: dict
) -> None:
    """Changing only an owned output directory can renew a whole group."""
    lab = Lab(tmp_path, capsys)
    target = lab.target("retained")
    unit = _age_fixture(target, case)
    eligible = case["expected"] == "eligible"
    flags = [_AGE, f"{case['stale_after_days']}d"]
    _check_choices(lab, "normal", flags, Choices((), "a" if eligible else ""))
    assert unit.exists() != eligible, case
    if not eligible:
        assert (unit / "out/deep/libp.rlib").is_file(), case


def test_inverted_durations_change_whole_scope_only(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The same four-minute target changes strategy with the critical TTL."""
    lab = Lab(tmp_path, capsys)
    for ttl in (120, 900):
        lab.turn += 1
        target = lab.target("crossing", 240)
        make_group(target, "a", NOW - 4 * DAY)
        whole = (target,) if ttl == 120 else ()
        _check_choices(
            lab,
            "critical",
            ["--critical-stale-after", f"{ttl}s"],
            Choices(whole, "" if whole else "a"),
        )
        assert target.exists() == (ttl == 900), target
        assert not _output(target, "a").exists(), target


def test_invalidated_pressure_target_never_reclassifies_its_unit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A late whole veto leaves its retained sibling outside the group plan."""
    lab = Lab(tmp_path, capsys)
    candidate = lab.target("target/first")
    sibling = lab.target("target/second")
    independent = lab.target("other")
    for digit, target in zip("abc", (candidate, sibling, independent), strict=True):
        make_group(target, digit, NOW - 4 * DAY)
    lab.command({"a": (82,)}, "--dry-run", "--artefacts")
    preview = lab.result.artefacts
    assert preview is not None, lab.result
    assert {r.group.target for r in preview.planned} == {
        candidate,
        sibling,
        independent,
    }, preview
    old = NOW - 800
    os.utime(candidate / "build.o", (old, old))
    lab.command({"a": (82,)}, "--dry-run", "--artefacts")
    assert lab.result.planned_deletions == (candidate,), lab.result
    preview = lab.result.artefacts
    assert preview is not None, lab.result
    assert [r.group.target for r in preview.planned] == [independent], preview
    acquire = LeaseRegistry.try_exclusive

    def renew(registry: LeaseRegistry, path: Path) -> tuple[LeaseStatus, Lease | None]:
        """Refresh the target immediately before outer acquisition.

        Returns
        -------
        tuple
            The registry's ordinary answer.
        """
        if path == candidate:
            os.utime(candidate / "build.o", (NOW, NOW))
        return acquire(registry, path)

    monkeypatch.setattr(LeaseRegistry, "try_exclusive", renew)
    lab.command({"a": (82, 74)}, "--artefacts")
    assert lab.result.protection_reasons["revalidation-changed"] == 1, lab.result
    assert lab.leased == [candidate, independent], lab.leased
    assert [r.group.target for r in lab.result.group_records] == [independent], (
        lab.result
    )
    assert not _output(independent, "c").exists(), independent
    _intact(candidate, "a")
    _intact(sibling, "b")


def _projection(volume: Path, initial: int, ttl: int, days: int) -> set[str]:
    """Compare twins without letting a budget cap or recovery mask ages.

    Returns
    -------
    set
        The observed stale hashes, stripped of fixture-specific paths.
    """
    config = load_config(
        volume / "config.toml",
        {
            "normal_stale_after": ttl,
            "pressure_stale_after": ttl,
            "critical_stale_after": ttl,
            "artefact_stale_after": f"{days}d",
        },
    )
    target = _target(volume, "recent", NOW - 1)
    for digit in "1237":
        make_group(target, digit, NOW - int(digit) * DAY)
    outcome = _sweep(
        volume,
        config=config,
        now=NOW,
        dry_run=False,
        prune_groups=True,
        lease_guard=LeaseRegistry(volume / "leases"),
        usage_getter=lambda _: initial,
        monotonic=lambda: 0.0,
    )
    assert tuple(outcome) == (1, 0), outcome
    assert outcome.filesystems[0].cutoff_seconds == ttl, outcome
    assert outcome.unresolved_pressure == (initial != 50), outcome
    assert all(r.state == "completed" for r in outcome.group_records), outcome
    removed = {d for d in "1237" if not _output(target, d).exists()}
    assert {r.group.hash[0] for r in outcome.group_records} == removed, outcome
    return removed


@settings(max_examples=12, deadline=None)
@given(st.sampled_from((50, 82, 97)), st.integers(2, 10 * DAY), st.integers(1, 7))
@example(97, 8 * DAY, 7)
@example(82, 3, 1)
def test_ttl_substitution_preserves_a_retained_population(
    initial: int,
    ttl: int,
    days: int,
) -> None:
    """Vary whole duration across both sides of the group age limit."""
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        left = _projection(root / "short", initial, ttl, days)
        right = _projection(root / "long", initial, ttl + 8 * DAY, days)
    expected = {d for d in "1237" if int(d) >= days}
    assert left == right == expected, (initial, ttl, days)


def test_atime_only_renewal_keeps_a_known_group(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A past read alone protects the first of two otherwise stale peers."""
    lab = Lab(tmp_path, capsys)
    held = lab.target("recent")
    old = NOW - 4 * DAY
    unit = make_group(held, "a", old)
    make_group(held, "b", old)
    child = held / f"debug/.fingerprint/p-{unit}/lib-p"
    os.utime(child, ns=((NOW - DAY) * 10**9, old * 10**9))
    _check_choices(lab, "critical", [], Choices((), "b"))
    _intact(held, "a")
    assert child.stat().st_atime_ns == (NOW - DAY) * 10**9, child
    assert not _output(held, "b").exists(), held


@pytest.mark.parametrize("mode", list(_MODES))
def test_group_age_keeps_whole_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: str
) -> None:
    """Require the same oldest-first plan and attempts while group choices change."""
    for age, digits in (("1d", "27"), ("7d", "7")):
        home = tmp_path / age
        lab = Lab(home, capsys)
        # The oldest target sorts last by name. Both precede every group.
        oldest = lab.target("z", 2 * DAY)
        later = lab.target("a", DAY)
        retained = lab.target("retained")
        for digit in "27":
            make_group(retained, digit, NOW - int(digit) * DAY)
        _check_choices(lab, mode, [_AGE, age], Choices((oldest, later), digits))
        assert lab.leased == [oldest, later, retained], lab.leased
        assert not oldest.exists(), oldest
        assert not later.exists(), later
        assert not _output(retained, "7").exists(), retained
        assert _output(retained, "2").exists() == (age == "7d"), retained
