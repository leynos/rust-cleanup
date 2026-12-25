"""Check the mount classifier and, on request, the access-time record.

The default tests use crafted ``mountinfo`` tables. With
``RUST_CLEANUP_CARGO_WITNESS`` set, real Cargo runs on the mount that holds the
checkout.
"""

import json
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - initializes a throwaway repository.
import typing as typ

import atime_support as atime
import cargo_witness_support as support
import pytest
import removal_harness as harness
import workload_baseline as baseline

from rust_cleanup import artefact_vocabulary as vocabulary
from rust_cleanup import cli
from rust_cleanup.config_loading import default_config_path, load_config

if typ.TYPE_CHECKING:
    from pathlib import Path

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
    """The prose follows from the record, which the mount witnesses reproduce."""
    classes = atime.RECORD["classes"]
    kept = ("upstream_keeps", "ours_keeps")

    assert classes["strict"] == classes["coalesced"], "strict and relatime differ"
    for name, seen in classes.items():
        assert [seen["rewrite"][k] for k in kept] == [False, True], name
        assert [seen["cp-a"][k] for k in kept] == [False, False], name
    fresh = classes["disabled"]["edit"]["atime"]
    assert "dep-lib-probe" in fresh, "a new file has no new atime on noatime"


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


def _config(directory: Path, root: str) -> Path:
    """Write a user's configuration that names a scan root.

    Returns
    -------
    Path
        The ``XDG_CONFIG_HOME`` that holds it.
    """
    (directory / "rust-cleanup").mkdir(parents=True)
    path = directory / "rust-cleanup/config.toml"
    path.write_text(f'[scan]\nroots = ["{root}"]\n', "utf-8")
    return directory


def test_the_baseline_refuses_a_configuration_naming_another_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The measurement deletes, so only the generated tree may be named."""
    home = _config(tmp_path / "config", str(tmp_path / "elsewhere"))
    monkeypatch.setattr(
        baseline, "environment", lambda _: {"XDG_CONFIG_HOME": str(home)}
    )
    generated: list[object] = []
    monkeypatch.setattr(baseline, "generate", lambda *made: generated.append(made))

    with pytest.raises(ValueError, match="also names"):
        baseline.run("default")

    assert not generated, "work began before the configuration was checked"


def test_the_baseline_record_has_the_shape_the_measurement_writes() -> None:
    """A record of a failed or empty sweep would be no baseline."""
    records = json.loads(baseline.RECORD.read_text("utf-8"))["records"]
    fields = "date size targets files_per_target targets_removed status"
    fields += " planning_scans process_scans seconds_to_first_removal"
    fields += " seconds_total peak_rss_kib"

    assert records, "nothing was recorded"
    for record in records:
        assert set(record) == set(fields.split()), "fields"
        assert record["status"] == 0, "the sweep failed"
        assert record["targets_removed"] > 0, "nothing was removed"


def test_the_baseline_does_not_read_the_users_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A user's own settings cannot widen what is measured."""
    home = _config(tmp_path / "config", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))

    private = baseline.environment(tmp_path / "private")

    config = load_config(default_config_path(private))
    baseline.check_roots(config, tmp_path / "tree")
    assert config.scan.roots is None, "a configured root survived"


@pytest.mark.parametrize(
    "run_unit",
    [
        ("build/a-0123456789abcdef", ".fingerprint/a-0123456789abcdef"),
        ("build/a/0123456789abcdef", "build/a/0123456789abcdef/fingerprint"),
    ],
    ids=["legacy", "per-unit"],
)
def test_the_share_under_build_script_run_units(
    run_unit: tuple[str, str], tmp_path: Path
) -> None:
    """Bytes of run units count against the whole target, in either layout."""
    unit, fingerprint = (tmp_path / "debug" / part for part in run_unit)
    (unit / "out").mkdir(parents=True)
    fingerprint.mkdir(parents=True, exist_ok=True)
    (unit / "out/gen.rs").write_bytes(b"x" * 30)
    (fingerprint / "run-build-script-build-script-build").touch()
    (tmp_path / "debug/other").write_bytes(b"x" * 70)

    assert baseline.build_script_share(tmp_path) == pytest.approx(0.3), "share"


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

        assert str(target) in printed, f"the target was not admitted: {printed}"
        renewed = {
            p.name for p, seen in atime.times(target).items() if seen != before[p]
        }
        assert bool(renewed) == fallback, renewed


@pytest.mark.cargo_witness
@pytest.mark.timeout(300)
def test_removing_one_unit_leaves_the_others_times() -> None:
    """The harness stands for pruning, which has no production code yet."""
    version = atime.RECORD["toolchains"][0]
    with support.probe_crate(support.require(version)) as crate:
        _require_moving_times()
        crate.cargo("build")
        profile = crate.profile()
        atime.backdate(crate.path)
        before = atime.times(crate.path / "target")
        unit = next(profile.glob(".fingerprint/probe-*/bin-probe")).parent
        locks = vocabulary.CERTIFIED_LOCKS.required
        with harness.held_unit(profile, unit, locks) as held:
            removed = harness.remove_members(held, harness.manifest(held.directory))
            assert removed, "nothing was removed"

        after = atime.times(crate.path / "target")

        assert after, "no other unit was left to compare"
        assert all(before[path] == seen for path, seen in after.items()), "renewed"
