"""Survey an isolated hosted qualification before fixtures can alter its inputs.

This test-only preflight supplements the existing unmanaged Cargo port. Hosting
context is reported evidence that must also match the downloaded Actions run;
environment flags alone are not authentication or a compiler grant.
"""

import os
import platform
import re
import shutil
import sys
import time
import typing as typ
from pathlib import Path

import installed_support as support
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    import collections.abc as cabc

REPOSITORY = "leynos/rust-cleanup"
WORKFLOW = "/.github/workflows/installed-cargo.yml@"
SETUP_SECONDS = 19 * 60
JOB_SECONDS = 210 * 60
REDIRECTIONS = frozenset({
    "PYTHONPATH",
    "PYTHONHOME",
    "PYTHONOPTIMIZE",
    "PYTHONUSERBASE",
    "PYTHONSTARTUP",
    "UV_PROJECT",
    "UV_PROJECT_ENVIRONMENT",
    "UV_WORKING_DIRECTORY",
    "UV_BUILD_BACKEND",
})


def inherited(environment: cabc.Mapping[str, str]) -> None:
    """Reject inherited controls before pytest's isolation fixture removes them.

    For example, an inherited CARGO_TARGET_DIR is refused, even if a later
    command would otherwise override it with a private path.
    """
    bad = set(environment) & REDIRECTIONS
    for name in environment:
        if name.startswith((
            "PYTEST_",
            "BUILD_LIMITS_",
            "BUILD_RESOURCE_LEASE_",
            "DF12_CARGO_",
            "RUST_CLEANUP_LEASE_",
            "RUST_CLEANUP_INSTALLED_",
        )):
            bad.add(name)
        if name.startswith(("RUSTC", "RUSTDOC", "RUSTFLAGS")):
            bad.add(name)
        if name.startswith("CARGO_") and name not in {"CARGO_HOME", "CARGO_TERM_COLOR"}:
            bad.add(name)
    require(not bad, "inherited qualification overrides: " + ", ".join(sorted(bad)))


def _hosting(root: Path, environment: cabc.Mapping[str, str], source: str) -> dict:
    """Validate the finite reported Actions identity before any native lookup.

    Returns
    -------
    dict
        The reported run and workflow, kept separate from the candidate commit.
    """
    require(
        __debug__ and sys.version_info[:2] == (3, 14),
        "qualification requires assertions and Python 3.14",
    )
    require(
        re.fullmatch(r"[0-9a-f]{40}", source) is not None, "invalid candidate commit"
    )
    required = {
        "GITHUB_ACTIONS": "true",
        "RUNNER_ENVIRONMENT": "github-hosted",
        "RUNNER_OS": "Linux",
        "GITHUB_REPOSITORY": REPOSITORY,
    }
    require(
        all(environment.get(key) == value for key, value in required.items()),
        "not the isolated hosted lane",
    )
    require(platform.system() == "Linux", "unsupported qualification platform")
    require(environment.get("GITHUB_WORKSPACE") == str(root), "wrong hosted workspace")
    event = environment.get("GITHUB_EVENT_NAME")
    require(
        event in {"pull_request", "workflow_dispatch"},
        "unsupported qualification event",
    )
    workflow, revision = _workflow(environment)
    numbers = {
        key: environment.get(key, "") for key in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")
    }
    require(
        all(value.isdecimal() and 0 < int(value) < 2**64 for value in numbers.values()),
        "invalid hosted run identity",
    )
    head, base = _subject(environment, source, typ.cast("str", event))
    return {
        "repository": REPOSITORY,
        "event": event,
        "workflow_ref": workflow,
        "workflow_sha": revision,
        "run_id": numbers["GITHUB_RUN_ID"],
        "attempt": numbers["GITHUB_RUN_ATTEMPT"],
        "head": head,
        "base": base or None,
    }


def _workflow(environment: cabc.Mapping[str, str]) -> tuple[str, str]:
    """Keep workflow provenance distinct from the candidate revision.

    Returns
    -------
    tuple[str, str]
        Valid reported workflow ref and exact workflow commit.
    """
    workflow = environment.get("GITHUB_WORKFLOW_REF", "")
    revision = environment.get("GITHUB_WORKFLOW_SHA", "")
    require(
        workflow.startswith(REPOSITORY + WORKFLOW)
        and re.fullmatch(r"[0-9a-f]{40}", revision) is not None,
        "invalid workflow identity",
    )
    return workflow, revision


def _subject(
    environment: cabc.Mapping[str, str], source: str, event: str
) -> tuple[str, str]:
    """Refuse a moved PR head or an ambiguous explicitly requested dispatch.

    Returns
    -------
    tuple[str, str]
        Candidate head and PR base; a dispatch has no inferred PR base.
    """
    head = environment.get("QUALIFICATION_HEAD", "")
    base = environment.get("QUALIFICATION_BASE", "")
    if event == "pull_request":
        require(
            head == source and re.fullmatch(r"[0-9a-f]{40}", base) is not None,
            "wrong pull-request subject",
        )
    else:
        require(head == source and not base, "ambiguous dispatch subject")
    return head, base


def survey(
    root: Path,
    environment: cabc.Mapping[str, str],
    source: str,
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> dict:
    """Refuse unsupported placement, configuration and resources before lookup.

    Returns
    -------
    dict
        An observed preflight, not an admission token or a native test result.
    """
    inherited(environment)
    hosting = _hosting(root, environment, source)
    identity(root)
    require(not os.path.lexists("/dev/guild"), "managed host device present")
    require(
        not any(
            shutil.which(name)
            for name in ("build-limits-rustc", "build-limits-rustdoc", "guildmaster")
        ),
        "managed host helper present",
    )
    home = Path(environment.get("HOME", ""))
    require(home.is_absolute(), "missing qualification home")
    cargo = Path(environment.get("CARGO_HOME", str(home / ".cargo")))
    require(cargo.is_absolute(), "relative Cargo home")
    locations = {
        home / ".cargo",
        cargo,
        *(path / ".cargo" for path in (root, *root.parents)),
    }
    require(
        not any(
            os.path.lexists(path / name)
            for path in locations
            for name in ("config", "config.toml")
        ),
        "Cargo configuration is unsupported",
    )
    require(
        environment.get("RUSTUP_AUTO_INSTALL") == "0",
        "automatic toolchain installation must be disabled",
    )
    support._space(root)
    usage = shutil.disk_usage(root)
    return {
        "hosting": hosting,
        "started_at": _started(environment, clock=clock),
        "source": source,
        "platform": platform.platform(),
        "python": sys.version,
        "available_bytes": usage.free,
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "managed_device": False,
        "managed_helpers": [],
        "cargo_configuration": [],
        "limits": (
            "Reported hosting needs independent Actions run and artefact readback; "
            "no Buildlimits grant claim."
        ),
    }


def _started(
    environment: cabc.Mapping[str, str], *, clock: cabc.Callable[[], float] = time.time
) -> int:
    """Read the recorded job start supplied by the workflow's API step.

    Returns
    -------
    int
        Epoch seconds. Missing, future and stale starts refuse qualification.
    """
    value = environment.get("QUALIFICATION_STARTED", "")
    require(value.isdecimal(), "missing qualification start")
    started = int(value)
    require(0 <= clock() - started < JOB_SECONDS, "invalid qualification start")
    return started


def require_native_budget(
    started: int, *, clock: cabc.Callable[[], float] = time.time
) -> None:
    """Preserve finalization time before starting the 180-minute native lane.

    For example, twenty minutes of setup refuses instead of consuming the
    ten-minute evidence allowance. The extra minute covers cancellation grace.
    """
    require(
        0 <= clock() - started <= SETUP_SECONDS,
        "setup exhausted the native qualification budget",
    )
