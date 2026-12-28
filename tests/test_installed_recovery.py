"""Guarded removal and ordinary recovery through an installed wheel (3.2.3)."""

import dataclasses
import re
import resource
import shutil
import time
import typing as typ

import cargo_removal_support as removal
import cargo_witness_support as witness
import installed_support as support
import pytest
import pytest_bdd
import pytest_bdd.parsers
from cargo_witness_profile import layout_of, lock_names
from test_installed_cargo_cleanup import exercise
from test_installed_cargo_evidence import (
    Build,
    Fresh,
    compare_pairs,
    dep_info,
    fresh_pair,
    library_unit,
    parse,
)
from test_installed_cargo_port import REVISIONS, cargo, resolve, verify_binary
from test_installed_files import note, snapshot

if typ.TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.cargo_witness,
    pytest.mark.timeout(600),
]
pytest_bdd.scenarios("features/installed_recovery.feature")
HOSTS = ("1.99.1", "1.100.1")


@pytest.fixture(scope="session")
def candidate() -> support.Candidate:
    """Require the exact certified product before running any cases.

    Returns
    -------
    Candidate
        Verified wheel and source identity.
    """
    installed = support.require_candidate()
    assert __debug__, "recovery assertions must run"
    rows = [(row["cargo"], row["layout"]) for row in witness.rows()]
    assert rows == [
        (version, "legacy" if version != "1.100.1" else "per-unit")
        for version in REVISIONS
    ], rows
    return installed


@dataclasses.dataclass(frozen=True, slots=True)
class Project:
    """One workspace and the unchanging profile arguments for all its commands."""

    case: support.Case
    crate: witness.Crate
    profile: Path
    args: tuple[str, ...]
    layout: str

    def command(self, *words: str) -> Build:
        """Verify each Cargo invocation's actual profile and reported outputs.

        Returns
        -------
        Build
            Compiler artefacts in this case only.
        """
        output = cargo(self.case, self.crate.toolchain, (*words, *self.args))
        status = snapshot(self.case)
        unique = {(v.st_dev, v.st_ino): v.st_blocks for v in status.values()}
        note(
            target_allocated_sample_bytes=sum(unique.values()) * 512,
            available_bytes=shutil.disk_usage(self.case.root).free,
        )
        assert layout_of(self.profile) == self.layout, self.profile
        assert (self.profile / ".fingerprint").is_dir() == (self.layout == "legacy"), (
            self.profile
        )
        assert any(self.profile.glob("build/*/*/fingerprint")) == (
            self.layout == "per-unit"
        ), self.profile
        if words == ("test",):
            for test in ("passes", "integrates"):
                assert re.search(rf"^test {test} \.\.\. ok$", output, re.MULTILINE), (
                    test
                )
        built = parse(output, self.case.target)
        note(
            command=list(words),
            layout=self.layout,
            profile=str(self.profile.relative_to(self.case.target)),
            locks=sorted(lock_names(self.profile)),
        )
        return built

    def locks(self, key: str) -> None:
        """Require the complete real lock set for the build history."""
        expected = set(witness.EVERY_ROW[key])
        assert lock_names(self.profile) == expected, self.profile
        assert all((self.profile / name).is_file() for name in expected), self.profile

    def sequence(self, removed: frozenset[Path] = frozenset()) -> tuple[Fresh, Build]:
        """Exercise a five-command recovery sequence with two fresh controls.

        Returns
        -------
        tuple
            Qualified repeat and the compiler observations used to select a unit.
        """
        initial = self.command(*removal.BUILD)
        self.locks("locks_after_build")
        if removed:
            assert initial.library()["fresh"] is False, "expected a recompile"
            assert all(p.exists() for p in removed), "incomplete ordinary build"
        verify_binary(self.case, self.profile)
        self.command("check", "--all-targets")
        self.command("test")
        prior = self.command(*removal.BUILD)
        allowed = dep_info(self.profile, prior)
        before = snapshot(self.case)
        repeat = self.command(*removal.BUILD)
        after = snapshot(self.case)
        fresh = fresh_pair((prior, repeat), (before, after), allowed, self.profile)
        return fresh, repeat


def workspace(case: support.Case, version: str, vector: str) -> Project:
    """Write the standard fixture with one selected host, triple or custom profile.

    Returns
    -------
    Project
        A stable argument vector and its actual profile path.
    """
    tool = resolve(case, version)
    crate = witness.Crate.create(case.project, tool)
    if vector != "check":
        removal.write_workspace(crate.path)
    profile = crate.profile()
    args = ()
    match vector:
        case "custom":
            args = ("--profile", "acceptance")
            profile = crate.profile("acceptance")
            with (case.project / "Cargo.toml").open("a", encoding="utf-8") as manifest:
                manifest.write('\n[profile.acceptance]\ninherits = "dev"\n')
        case "triple":
            args = ("--target", tool.host)
            profile = crate.profile(triple=True)
    layout = next(r["layout"] for r in witness.rows() if r["cargo"] == version)
    return Project(case, crate, profile, args, layout)


@dataclasses.dataclass(frozen=True, slots=True)
class Trial:
    """One independently listed version and argument vector."""

    candidate: support.Candidate
    version: str
    vector: str


@pytest_bdd.given(
    pytest_bdd.parsers.parse(
        "an admitted wheel and Cargo {version} for the {vector} profile"
    ),
    target_fixture="trial",
)
def admitted(candidate: support.Candidate, version: str, vector: str) -> Trial:
    """Validate each concrete row against the independently certified matrix.

    Returns
    -------
    Trial
        A checked candidate and one authorized profile.
    """
    assert vector in {"host", "custom", "triple", "check"}, vector
    assert version in (HOSTS if vector == "check" else REVISIONS), version
    return Trial(candidate, version, vector)


@pytest_bdd.when(
    "the installed command prunes a mixed-age workspace and Cargo rebuilds it",
    target_fixture="recovery",
)
def recover_workspace(trial: Trial) -> tuple[support.Case, float, Fresh, Fresh]:
    """Remove one old group, recover and check both no-change pairs.

    Returns
    -------
    tuple
        Scope, start time and independently verified fresh pairs.
    """
    assert trial.vector != "check", trial.vector
    started = time.monotonic()
    with trial.candidate.case() as case:
        note(version=trial.version, vector=trial.vector, case=case.root.name)
        project = workspace(case, trial.version, trial.vector)
        baseline, built = project.sequence()
        unit = library_unit(project.profile, built, check=False)
        generated = [p for p in built.generated if p.is_relative_to(project.profile)]
        assert len(generated) == 1, generated
        if trial.vector == "triple":
            host = project.crate.profile()
            assert host != project.profile, host
            assert removal.units(host), host
            note(host_dependencies=sorted(u.name for u in removal.units(host)))
        removed = exercise(case, project.profile, unit, generated[0])
        restored, rebuilt = project.sequence(removed)
        compare_pairs(project.profile, baseline, restored)
        assert library_unit(project.profile, rebuilt, check=False).name == unit.name, (
            unit.name
        )
        if trial.vector == "host" and trial.version in HOSTS:
            case.prepare_clean()
            cargo(case, project.crate.toolchain, ("clean",))
            assert not (project.profile / "probe").exists(), project.profile
            assert not unit.fingerprint.exists(), unit.name
            assert project.command(*removal.BUILD).library()["fresh"] is False, (
                "clean should invalidate the build"
            )
            verify_binary(case, project.profile)
    return case, started, baseline, restored


@pytest_bdd.then("the recovered library matches its fresh repeat and the case is gone")
def recovered_workspace(recovery: tuple[support.Case, float, Fresh, Fresh]) -> None:
    """Confirm successful recovery and teardown before emitting a receipt."""
    case, started, baseline, restored = recovery
    assert baseline.identities, "no records"
    assert baseline.identities == restored.identities, "fresh pair mismatch"
    finished(case, started)


@pytest_bdd.when(
    "the installed command prunes a checked library before its first build",
    target_fixture="checked_recovery",
)
def recover_check(trial: Trial) -> tuple[support.Case, float, set[str], set[str]]:
    """Recover a checked library before its first ordinary build.

    Returns
    -------
    tuple
        The scope, start time and both observed lock sets.
    """
    candidate, version = trial.candidate, trial.version
    assert trial.vector == "check", trial.vector
    started = time.monotonic()
    with candidate.case() as case:
        note(version=version, vector="check", case=case.root.name)
        project = workspace(case, version, "check")
        checked = project.command("check")
        project.locks("locks_after_check")
        unit = library_unit(project.profile, checked, check=True)
        removed = exercise(case, project.profile, unit)
        project.locks("locks_after_check")
        recovered = project.command("check")
        assert recovered.library()["fresh"] is False, (
            "check did not restore the library"
        )
        assert all(p.exists() for p in removed), removed
        assert library_unit(project.profile, recovered, check=True).name == unit.name, (
            unit.name
        )
        project.locks("locks_after_check")
        prior = set(lock_names(project.profile))
        project.command("build")
        project.locks("locks_after_build")
        after = set(lock_names(project.profile))
        assert after > prior, "no conditional lock appeared"
    return case, started, prior, after


@pytest_bdd.then("check restores the library and build adds the conditional lock")
def recovered_check(
    checked_recovery: tuple[support.Case, float, set[str], set[str]],
) -> None:
    """Check the observed lock transition and successful teardown."""
    case, started, prior, after = checked_recovery
    assert after > prior, "no conditional lock appeared"
    note(locks_after_check=sorted(prior), locks_after_build=sorted(after))
    finished(case, started)


def finished(case: support.Case, started: float) -> None:
    """Report successful teardown separately from command completion."""
    assert not case.root.exists(), case.root
    note(
        case=case.root.name,
        teardown=True,
        seconds=round(time.monotonic() - started, 4),
        session_max_child_rss_kib=resource.getrusage(
            resource.RUSAGE_CHILDREN
        ).ru_maxrss,
    )
