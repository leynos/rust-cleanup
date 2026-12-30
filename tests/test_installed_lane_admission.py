"""Check read-only hosted admission before installed qualification starts.

Controlled host and clock observations exercise installed_lane_admission and
its resource/refusal ordering. Actual command placement and failed retirement
are exercised separately by test_installed_qualification_cli.
"""

import os
import shutil
import typing as typ

import installed_lane_admission as admission
import pytest

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def hosted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Provide reported hosting metadata, not an actual hosted qualification.

    Returns
    -------
    dict
        A private root and sufficient injected space for the positive control.
    """
    monkeypatch.setattr(shutil, "which", lambda _: None)
    original = os.path.lexists
    monkeypatch.setattr(
        os.path,
        "lexists",
        lambda path: False if str(path) == "/dev/guild" else original(path),
    )
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _: shutil._ntuple_diskusage(100 * 1024**3, 10 * 1024**3, 90 * 1024**3),
    )
    return {
        "GITHUB_ACTIONS": "true",
        "RUNNER_ENVIRONMENT": "github-hosted",
        "RUNNER_OS": "Linux",
        "GITHUB_REPOSITORY": "leynos/rust-cleanup",
        "GITHUB_WORKSPACE": str(tmp_path),
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_WORKFLOW_REF": (
            "leynos/rust-cleanup/.github/workflows/installed-cargo.yml@"
            "refs/pull/144/merge"
        ),
        "GITHUB_WORKFLOW_SHA": "b" * 40,
        "GITHUB_RUN_ID": "123",
        "GITHUB_RUN_ATTEMPT": "1",
        "QUALIFICATION_HEAD": "a" * 40,
        "QUALIFICATION_BASE": "c" * 40,
        "HOME": str(tmp_path / "home"),
        "RUSTUP_AUTO_INSTALL": "0",
        "QUALIFICATION_STARTED": "2000",
    }


def test_reported_host_identity_keeps_workflow_and_candidate_distinct(
    tmp_path: Path, hosted: dict[str, str]
) -> None:
    """A valid preflight does not turn its reported metadata into a grant."""
    seen = admission.survey(tmp_path, hosted, "a" * 40, clock=lambda: 2000)
    assert seen["hosting"]["workflow_sha"] != seen["source"], (
        "A valid preflight does not turn its reported metadata into a grant"
    )
    assert seen["available_bytes"] > 12 * 1024**3, (
        "A valid preflight does not turn its reported metadata into a grant"
    )
    assert "readback" in seen["limits"], (
        "A valid preflight does not turn its reported metadata into a grant"
    )


def test_admission_survey_is_read_only(tmp_path: Path, hosted: dict[str, str]) -> None:
    """The OS query does not acquire the writing phase's evidence namespace."""
    before = {path.relative_to(tmp_path) for path in tmp_path.rglob("*")}
    sidecar = tmp_path.with_name(tmp_path.name + ".scratch")
    assert not sidecar.exists(), "fresh admission fixture has an evidence sidecar"
    admission.survey(tmp_path, hosted, "a" * 40, clock=lambda: 2000)
    assert {path.relative_to(tmp_path) for path in tmp_path.rglob("*")} == before, (
        "admission wrote under the checkout"
    )
    assert not sidecar.exists(), "admission created evidence before record_preflight"


@pytest.mark.parametrize(
    "name",
    [
        "CARGO_TARGET_DIR",
        "CARGO_BUILD_BUILD_DIR",
        "CARGO_BUILD_TARGET_DIR",
        "RUSTC_WRAPPER",
        "RUSTDOC",
        "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS",
        "BUILD_LIMITS_SOCKET",
        "BUILD_RESOURCE_LEASE_FDS",
        "RUST_CLEANUP_INSTALLED_STAGE",
        "RUST_CLEANUP_INSTALLED_RUNTIME",
        "PYTHONPATH",
        "UV_PROJECT",
    ],
)
def test_inherited_overrides_fail_before_a_fixture_can_hide_them(
    tmp_path: Path, hosted: dict[str, str], name: str
) -> None:
    """Each setting is rejected while its original presence remains observable."""
    with pytest.raises(ValueError, match="inherited qualification overrides"):
        admission.survey(
            tmp_path, hosted | {name: "foreign"}, "a" * 40, clock=lambda: 2000
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("RUNNER_ENVIRONMENT", "self-hosted"),
        ("QUALIFICATION_HEAD", "d" * 40),
        ("QUALIFICATION_BASE", "unknown"),
        ("GITHUB_RUN_ATTEMPT", "0"),
        ("GITHUB_RUN_ID", "-1"),
        ("GITHUB_WORKFLOW_SHA", "unknown"),
        ("RUSTUP_AUTO_INSTALL", "1"),
    ],
)
def test_unsupported_or_mismatched_run_context_is_refused(
    tmp_path: Path, hosted: dict[str, str], field: str, value: str
) -> None:
    """A caller flag cannot substitute for the complete declared run binding."""
    with pytest.raises(
        ValueError,
        match=r"hosted|hosting|pull-request|workflow|lane|automatic toolchain",
    ):
        admission.survey(
            tmp_path, hosted | {field: value}, "a" * 40, clock=lambda: 2000
        )


def test_managed_helper_refusal_does_not_depend_on_environment_sanitization(
    tmp_path: Path, hosted: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existing build admission is preserved instead of being bypassed."""
    monkeypatch.setattr(shutil, "which", lambda _: "/owned/build-limits-rustc")
    with pytest.raises(ValueError, match="managed host helper"):
        admission.survey(tmp_path, hosted, "a" * 40, clock=lambda: 2000)


def test_native_device_is_a_veto_even_when_helpers_are_absent(
    tmp_path: Path, hosted: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hiding an adapter from PATH does not establish unmanaged placement."""
    original = os.path.lexists
    monkeypatch.setattr(
        os.path, "lexists", lambda path: str(path) == "/dev/guild" or original(path)
    )
    with pytest.raises(ValueError, match="managed host device"):
        admission.survey(tmp_path, hosted, "a" * 40, clock=lambda: 2000)


@pytest.mark.parametrize("name", ["config", "config.toml"])
def test_both_cargo_configuration_names_veto_the_lane(
    tmp_path: Path, hosted: dict[str, str], name: str
) -> None:
    """Neither extensionless precedence nor malformed content is ignored."""
    config = tmp_path / ".cargo" / name
    config.parent.mkdir()
    config.write_text("malformed [ configuration")
    with pytest.raises(ValueError, match="Cargo configuration"):
        admission.survey(tmp_path, hosted, "a" * 40, clock=lambda: 2000)


def test_insufficient_space_refuses_before_any_toolchain_command(
    tmp_path: Path, hosted: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The hosted lane preserves the existing installed resource floor."""
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _: shutil._ntuple_diskusage(100 * 1024**3, 99 * 1024**3, 1024**3),
    )
    with pytest.raises(ValueError, match="insufficient headroom"):
        admission.survey(tmp_path, hosted, "a" * 40, clock=lambda: 2000)


@pytest.mark.parametrize("elapsed", [0, 1, 1139, 1140])
def test_native_budget_preserves_ten_minutes_for_finalization(elapsed: int) -> None:
    """The full native deadline fits only inside the remaining job envelope."""
    admission.require_native_budget(2000, clock=lambda: 2000 + elapsed)
    assert admission.JOB_SECONDS - elapsed - 180 * 60 >= 11 * 60, (
        "native deadline consumed the finalization and grace allowance"
    )


@pytest.mark.parametrize("elapsed", [-1, 1141, 1200, 12600])
def test_future_or_exhausted_native_budget_refuses(elapsed: int) -> None:
    """Unknown clock evidence or slow setup never starts native qualification."""
    with pytest.raises(ValueError, match="setup exhausted"):
        admission.require_native_budget(2000, clock=lambda: 2000 + elapsed)


@pytest.mark.parametrize("value", ["", "not-a-time", "20001", "0"])
def test_missing_future_or_stale_job_start_is_refused(value: str) -> None:
    """A missing or inconsistent start cannot silently extend the job budget."""
    with pytest.raises(ValueError, match="qualification start"):
        admission._started({"QUALIFICATION_STARTED": value}, clock=lambda: 20000)
