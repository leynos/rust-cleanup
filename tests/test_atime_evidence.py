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
from pathlib import PurePosixPath

import atime_support as atime
import cargo_removal_support as removal
import cargo_witness_support as support
import pytest

from rust_cleanup import cli

if typ.TYPE_CHECKING:
    from pathlib import Path

H = "0123456789abcdef"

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
    for scenarios in classes.values():
        assert set(scenarios) == set(atime.SCENARIOS), "scenarios"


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
        assert classes["strict"][scenario]["atime"], scenario
        assert not classes["strict"][scenario]["mtime"], scenario
    for name, seen in classes.items():
        assert [seen["rewrite"][k] for k in kept] == [False, True], name
        assert [seen["new-entry"][k] for k in kept] == [False, True], name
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

    assert not atime.observe(target)["ours_keeps"], "old throughout"
    os.utime(target / "debug" / directory)
    seen = atime.observe(target)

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
        pytest.skip(f"the mount cannot be classed: {reason}")

    atime.check_records(support.WORK / "atime", toolchain, found)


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


def _require_moving_times() -> None:
    """Skip where no read moves a time, so "unchanged" would show nothing."""
    found, _ = atime.classify(support.WORK)
    if found not in {"strict", "coalesced"}:
        pytest.skip(f"access times cannot be shown to move on a {found} mount")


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

    Roadmap 2.1.2 has to change the second.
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
        after = atime.times(target)
        assert after.keys() == before.keys(), "a dry run changed what is there"
        renewed = {p.name for p, seen in after.items() if seen != before[p]}
        assert bool(renewed) == fallback, renewed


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
        assert not [n for n in names if (profile / n).exists()], "some of it stayed"

        after = _tree(profile.parent)
        expected = {k: v for k, v in before.items() if k not in gone}
        assert after.keys() == expected.keys(), "something else went or appeared"
        # Removing an entry moves the mtime of the directory that held it, so
        # exactly the surviving parents differ.
        parents = {str(PurePosixPath(path).parent) for path in gone} - gone
        moved = {k for k, seen in after.items() if seen != expected[k]}
        assert moved == parents, f"differs: {moved ^ parents}"
