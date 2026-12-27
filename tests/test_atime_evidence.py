"""Check the mount classifier and, on request, the access-time record.

The default tests use crafted ``mountinfo`` tables. With
``RUST_CLEANUP_CARGO_WITNESS`` set, real Cargo runs on the mount that holds the
checkout.
"""

import os
import re
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - initializes a throwaway repository.
import time
import typing as typ
from pathlib import Path, PurePosixPath

import atime_support as atime
import cargo_removal_support as removal
import cargo_witness_support as support
import pytest

from rust_cleanup import cli

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    type _Times = cabc.Mapping[typ.Any, tuple[int, int]]

H = "0123456789abcdef"
_LIBRARY = "debug/lib-probe/lib-probe"

# A noatime bind of a filesystem mounted relatime: field 6 is per mount, the
# trailing options belong to the superblock.
TABLE = (
    "36 1 8:1 / /srv rw,relatime shared:1 - ext4 /dev/sda1 rw\n"
    "90 36 8:1 /x /mnt rw,noatime - ext4 /dev/sda1 rw,relatime\n"
    "91 36 8:2 / /strict rw - xfs /dev/sdb rw\n"
)


@pytest.mark.parametrize(
    ("mount_id", "flags", "expected"),
    [
        (36, os.ST_RELATIME, ("coalesced", "")),
        (90, os.ST_NOATIME, ("disabled", "atime-disabled")),
        (91, 0, ("strict", "")),
        (90, os.ST_RELATIME, ("unavailable", "atime-sources-disagree")),
        (92, 0, ("unavailable", "atime-mount-unmatched")),
    ],
)
def test_a_mount_is_classed_from_its_own_entry(
    mount_id: int, flags: int, expected: tuple[str, str]
) -> None:
    """The per-mount options and ``statvfs`` must agree."""
    assert atime.classify_sources(mount_id, TABLE, flags) == expected, "class"


def test_the_record_covers_every_class_and_scenario() -> None:
    """A scenario without a record, or the reverse, proves nothing."""
    classes = atime.RECORD["classes"]

    assert sorted(classes) == ["coalesced", "disabled", "strict"], "classes"
    assert atime.RECORD["toolchains"], "no toolchain: every witness would be skipped"
    for scenarios in classes.values():
        assert set(scenarios) == set(atime.SCENARIOS), "scenarios"
        assert all(seen["files"] for seen in scenarios.values()), "no files"


def test_the_record_shows_what_design_11_7_states() -> None:
    """Each sentence is in the design, and the record shows it."""
    design = (atime.ROOT / "docs/design-doc.md").read_text("utf-8")
    prose = " ".join(design.split())
    classes = atime.RECORD["classes"]
    kept = ("upstream_keeps", "ours_keeps")

    for sentence in (
        "`strictatime` and `relatime` mounts gave the same record.",
        "A no-op `build`, `check`, or `test` renews `atime` and writes nothing.",
        "such as dep-info after an edit, has a fresh `atime` on a `noatime` mount",
        "rewritten without being read keeps its old `atime`",
        "rule would take it and this design's keeps it.",
        "A copy that preserves times looks as old as its source.",
        "moves only that directory's `mtime`",
    ):
        assert sentence in prose, f"design §11.7 no longer says: {sentence}"
    assert classes["strict"] == classes["coalesced"], "strict and relatime differ"
    for scenario in ("build", "check", "test"):
        assert _LIBRARY in classes["strict"][scenario]["atime"], scenario
        assert not classes["strict"][scenario]["mtime"], scenario
    for name, seen in classes.items():
        assert [seen["rewrite"][k] for k in kept] == [False, True], name
        assert [seen["new-entry"][k] for k in kept] == [False, True], name
        for scenario, written in (("rewrite", [_LIBRARY]), ("new-entry", [])):
            found = [seen[scenario]["atime"], seen[scenario]["mtime"]]
            assert found == [[], written], f"{name}: {scenario} moved other files"
        assert [seen["cp-a"][k] for k in kept] == [False, False], name
        assert [seen["cp-a"][k] for k in ("atime", "mtime")] == [[], []], name
    fresh = classes["disabled"]["edit"]["atime"]
    assert "debug/lib-probe/dep-lib-probe" in fresh, "a new file has no new atime"


def test_a_copy_that_preserves_times_has_its_sources_times(tmp_path: Path) -> None:
    """The record's ``cp-a`` scenario copies so; its copy is as old as this."""
    source = tmp_path / "target"
    unit = source / "debug/.fingerprint" / f"probe-{H}"
    unit.mkdir(parents=True)
    for name, age in (("lib-probe", 5), ("lib-probe.json", 7)):
        (unit / name).write_text("x", "utf-8")
        old = time.time() - age * 86400
        os.utime(unit / name, (old, old + 60))
    before = {p.relative_to(source): seen for p, seen in atime.times(source).items()}

    copy = atime.SCENARIOS["cp-a"][1](typ.cast("support.Crate", None), source)

    after = {p.relative_to(copy): seen for p, seen in atime.times(copy).items()}
    assert len(before) == 2, "nothing was compared"
    assert after == before, "the copy does not have its source's times"


@pytest.mark.parametrize(
    ("fingerprint", "directory"),
    [
        (f".fingerprint/probe-{H}", f".fingerprint/probe-{H}"),
        (f"build/probe/{H}/fingerprint", f"build/probe/{H}/fingerprint"),
        (f"build/probe/{H}/fingerprint", f"build/probe/{H}"),
        (f"build/probe/{H}/fingerprint", f"build/probe/{H}/out"),
    ],
    ids=["legacy", "per-unit-fingerprint", "per-unit-unit", "per-unit-out"],
)
def test_an_own_directory_alone_can_keep_a_unit(
    fingerprint: str, directory: str, tmp_path: Path
) -> None:
    """Old files under a recently changed own directory: only we keep it."""
    target = tmp_path / "target"
    (target / "debug" / fingerprint).mkdir(parents=True)
    (target / "debug" / directory).mkdir(exist_ok=True)
    (target / "debug" / fingerprint / "lib-probe").touch()
    atime.backdate(tmp_path)

    assert not atime.observe(target, time.time())["ours_keeps"], "old throughout"
    os.utime(target / "debug" / directory)
    seen = atime.observe(target, time.time())

    assert not seen["upstream_keeps"], "a file's atime moved"
    assert seen["ours_keeps"], "the directory's mtime was not counted"


def test_noatime_leaves_a_group_that_is_only_read_looking_unused() -> None:
    """Neither rule sees a read or a no-op build, so the class must preserve.

    This covers the test-side classifier and the wording of design §11.7 only:
    no production classifier exists yet, and roadmap 2.1.2 tests the real one.
    """
    design = (atime.ROOT / "docs/design-doc.md").read_text("utf-8")
    bullet = design.split("- `disabled` when both sources")[1].split("\n- ")[0]

    assert atime.preserves("disabled"), "a disabled mount no longer preserves"
    assert "preserve partial candidates" in " ".join(bullet.split()), "design §11.7"
    for scenario in ("read", "build", "check", "test"):
        seen = atime.RECORD["classes"]["disabled"][scenario]
        assert _LIBRARY in seen["files"], f"{scenario}: the library was not seen"
        assert not seen["atime"], f"{scenario}: atime moved on a noatime mount"
        assert not seen["mtime"], f"{scenario}: a fingerprint was written"
        assert not seen["upstream_keeps"], scenario
        assert not seen["ours_keeps"], scenario


@pytest.mark.cargo_witness
@pytest.mark.timeout(300)
@pytest.mark.parametrize("version", atime.RECORD["toolchains"])
def test_the_checkout_mount_behaves_as_recorded(version: str) -> None:
    """Whatever class the checkout is on, Cargo does there what is recorded."""
    toolchain = support.require(version)
    support.WORK.mkdir(parents=True, exist_ok=True)
    found, reason = atime.classify(support.WORK)
    if found == "unavailable":
        _cannot_witness(f"the mount cannot be classed: {reason}")

    atime.check_records(support.WORK, toolchain, found)


def _assert_admitted(printed: str, target: Path) -> None:
    """Require a line that only an admitted target gets.

    A busy machine may make the planner protect it; that is still admission. A
    declined directory is printed as ``Not a target``.
    """
    admitted = r"  (Would delete \(mode=\w+\)|Keeping \(protected\))"
    line = f"^{admitted}: {re.escape(str(target))}$"
    assert re.search(line, printed, re.MULTILINE), printed


def test_admission_is_told_from_a_declined_directory(tmp_path: Path) -> None:
    """Every output names the path; only two lines show it was admitted."""
    for line in ("Would delete (mode=normal)", "Keeping (protected)"):
        _assert_admitted(f"  {line}: {tmp_path}\n", tmp_path)
    with pytest.raises(AssertionError, match="Not a target"):
        _assert_admitted(f"  Not a target (no-evidence): {tmp_path}\n", tmp_path)


def _cannot_witness(reason: str) -> None:
    """Skip, or fail where the witnesses are required to run."""
    if os.environ.get(support.MODE_VARIABLE) == "required":
        pytest.fail(reason)
    pytest.skip(reason)


def test_a_required_witness_does_not_skip(monkeypatch: pytest.MonkeyPatch) -> None:
    """In required mode a mount that shows nothing is a failure."""
    monkeypatch.setenv(support.MODE_VARIABLE, "required")
    with pytest.raises(pytest.fail.Exception):
        _cannot_witness("no times move")
    monkeypatch.setenv(support.MODE_VARIABLE, "1")
    with pytest.raises(pytest.skip.Exception):
        _cannot_witness("no times move")


def _a_read_advances_atime(
    directory: Path, read: cabc.Callable[[Path], object]
) -> bool:
    """Read an old file made for the purpose, on the mount under test.

    Returns
    -------
    bool
        Whether its access time moved.
    """
    probe = directory / f"atime-control-{os.getpid()}"
    probe.write_bytes(b"x")
    try:
        old = time.time() - 5 * 86400
        os.utime(probe, (old, old))
        read(probe)
        return probe.stat().st_atime > old + 86400
    finally:
        probe.unlink()


def test_the_control_fails_a_required_witness_where_nothing_moves(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A mount classed as moving times is not believed until a read moves one."""
    monkeypatch.setenv(support.MODE_VARIABLE, "required")
    monkeypatch.setattr(atime, "classify", lambda _: ("coalesced", ""))
    monkeypatch.setattr(support, "WORK", tmp_path)

    with pytest.raises(pytest.fail.Exception, match="did not advance"):
        _require_moving_times(lambda _: None)


def _require_moving_times(
    read: cabc.Callable[[Path], object] = Path.read_bytes,
) -> None:
    """Skip where no read moves a time, so "unchanged" would show nothing."""
    found, _ = atime.classify(support.WORK)
    if found not in {"strict", "coalesced"}:
        _cannot_witness(f"access times cannot be shown to move on a {found} mount")
    if not _a_read_advances_atime(support.WORK, read):
        _cannot_witness("a read on this mount did not advance an access time")


def _dry_run(root: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Preview a sweep of one root.

    Returns
    -------
    str
        What the command printed.
    """
    assert cli.main([str(root), "--dry-run", "--verbose"]) == 0, "dry run failed"
    return capsys.readouterr().out


@pytest.mark.cargo_witness
@pytest.mark.timeout(300)
@pytest.mark.parametrize("fallback", [False, True], ids=["marked", "fallback"])
def test_what_a_dry_run_does_to_access_times(
    fallback: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - a parameter of the case.
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A marked target keeps its times; the fallback reader renews some today.

    Roadmap 2.1.2 has to change the second, and 1.2.3 stays open until it has.
    """
    version = atime.RECORD["toolchains"][0]
    with support.probe_crate(support.require(version)) as crate:
        _require_moving_times()
        crate.cargo("build")
        target = crate.path / "target"
        if fallback:
            (crate.path / ".gitignore").write_text("target\n", "utf-8")
            git = shutil.which("git") or "git"
            subprocess.run([git, "init", "-q", str(crate.path)], check=True)  # ruff: ignore[subprocess-without-shell-equals-true] - fixed git command.
            (target / ".rustc_info.json").unlink(missing_ok=True)
            (target / "CACHEDIR.TAG").unlink()
        atime.backdate(crate.path)
        before = atime.times(target)

        printed = _dry_run(crate.path, capsys)

        _assert_admitted(printed, target.resolve())
        _assert_dry_run_times(before, atime.times(target), fallback=fallback)


def _assert_dry_run_times(before: _Times, after: _Times, *, fallback: bool) -> None:
    """Compare fingerprint times, each an ``atime`` and ``mtime``, around a dry run.

    No ``mtime`` may move. A marked target's ``atime`` stays; the fallback
    reader must be seen to advance at least one.
    """
    assert before, "there was nothing to compare"
    assert after.keys() == before.keys(), "a dry run changed what is there"
    written = [p for p in before if after[p][1] != before[p][1]]
    assert not written, f"a dry run wrote: {written}"
    if fallback:
        advanced = [p for p in before if after[p][0] > before[p][0]]
        assert advanced, "no access time advanced"
    else:
        assert after == before, "an access time moved"


@pytest.mark.parametrize(
    ("before", "after", "fallback", "message"),
    [
        ({}, {}, False, "nothing to compare"),
        ({}, {}, True, "nothing to compare"),
        ({"f": (1, 1)}, {"f": (1, 2)}, True, "wrote"),
        ({"f": (1, 1)}, {"f": (1, 1)}, True, "no access time advanced"),
        ({"f": (2, 1)}, {"f": (1, 1)}, True, "no access time advanced"),
        ({"f": (1, 1)}, {"f": (2, 1)}, False, "an access time moved"),
    ],
)
def test_the_dry_run_comparison_refuses_a_weaker_fact(
    before: _Times,
    after: _Times,
    fallback: bool,  # ruff: ignore[boolean-annotated-positional-parameter] - a parameter of the case.
    message: str,
) -> None:
    """An empty snapshot or an ``mtime`` alone shows nothing about reading."""
    with pytest.raises(AssertionError, match=message):
        _assert_dry_run_times(before, after, fallback=fallback)


def _tree(target: Path) -> dict[str, tuple[int, ...]]:
    """Read every entry's times; a directory's ``atime`` moves when listed.

    Returns
    -------
    dict[str, tuple[int, ...]]
        By relative path: a file's access and modification times, or a
        directory's modification time.
    """
    seen = {}
    for path in target.rglob("*"):
        found = path.lstat()
        times = (found.st_mtime_ns,)
        if not path.is_dir():
            times = (found.st_atime_ns, *times)
        seen[str(path.relative_to(target))] = times
    return seen


@pytest.mark.cargo_witness
@pytest.mark.timeout(300)
@pytest.mark.parametrize("version", atime.RECORD["toolchains"])
def test_removing_one_unit_leaves_the_others_times(version: str) -> None:
    """The harness stands for pruning, which has no production code yet."""
    with support.probe_crate(support.require(version)) as crate:
        _require_moving_times()
        crate.cargo("build")
        profile = crate.profile()
        atime.backdate(crate.path)
        unit = next(u for u in removal.units(profile) if u.kind == "bin")
        before = _tree(profile.parent)

        names, _ = removal.remove_whole(profile, unit)
        gone = {f"{profile.name}/{name}" for name in names}
        assert gone, "nothing was removed"
        assert gone <= before.keys(), "what went was not there before"
        assert not [n for n in names if (profile / n).exists()], "some of it stayed"

        after = _tree(profile.parent)
        expected = {k: v for k, v in before.items() if k not in gone}
        assert any("lib-" in k for k in expected), "no other unit's file is left"
        assert after.keys() == expected.keys(), "something else went or appeared"
        # Removing an entry moves the mtime of the directory that held it, so
        # exactly the surviving parents differ.
        parents = {str(PurePosixPath(path).parent) for path in gone} - gone
        moved = {k for k, seen in after.items() if seen != expected[k]}
        assert moved == parents, f"differs: {moved ^ parents}"
