"""Exercise real external CLI refusals without admitting any native command.

The successful three-phase path is the independently verified hosted workflow.
These BDD scenarios supplement it at the actual local command boundary, with
an unsupported reported placement and a fresh private attempt namespace.
"""

import dataclasses
import io
import secrets
from pathlib import Path

import pytest_bdd
from cuprum import ExecutionContext
from installed_capture import logged, python_command
from installed_retirement_fixture import (
    FailedStage,
    copy_command,
    prepare,
    require_failed_publication,
)
from installed_stream import BoundedLog
from installed_wheel import SYSTEM
from pytest_bdd import parsers

pytest_bdd.scenarios("features/installed_qualification.feature")


@dataclasses.dataclass(slots=True)
class Refusal:
    """One explicitly unsupported invocation and its actual process result."""

    root: Path
    script: Path
    environment: dict[str, str]
    task: Path
    status: int | None = None
    output: str = ""


@pytest_bdd.given(
    "the actual installed qualification command and a private attempt identity",
    target_fixture="refusal",
)
def command(tmp_path: Path) -> Refusal:
    """Declare a unique evidence namespace without creating it.

    Returns
    -------
    Refusal
        Reported identity never supplies a native admission grant.
    """
    root = tmp_path / "source-fixture"
    root.mkdir(mode=0o700)
    script = copy_command(root)
    run = str(2**62 + secrets.randbits(60))
    task = (
        root.with_name(root.name + ".scratch") / "evidence" / f"installed-cargo-{run}-1"
    )
    assert not task.exists(), "CLI refusal fixture collided with an existing attempt"
    return Refusal(
        root,
        script,
        SYSTEM
        | {
            "GITHUB_ACTIONS": "true",
            "RUNNER_ENVIRONMENT": "unsupported",
            "GITHUB_RUN_ID": run,
            "GITHUB_RUN_ATTEMPT": "1",
        },
        task,
    )


@pytest_bdd.when(
    parsers.parse('the phase "{phase}" runs without supported hosted placement')
)
def unsupported(refusal: Refusal, phase: str) -> None:
    """Run the real CLI through the established bounded command boundary."""
    assert phase in {"survey", "run", "publish"}, "unknown external phase"
    command = python_command()(
        "-s",
        str(refusal.script),
        "a" * 40,
        "--phase",
        phase,
    )
    with io.StringIO() as stream, BoundedLog(stream, 1024 * 1024) as sink:
        refusal.status = logged(
            command,
            ExecutionContext(cwd=refusal.root, env=refusal.environment),
            sink,
            30,
        )
        refusal.output = stream.getvalue()


@pytest_bdd.then("host admission refuses before qualification evidence is created")
def refused(refusal: Refusal) -> None:
    """Require the actual host diagnostic, rather than an unrelated failure."""
    assert refusal.status is not None, "CLI phase did not execute"
    assert refusal.status != 0, "unsupported CLI phase succeeded"
    assert "not the isolated hosted lane" in refusal.output, (
        "CLI refused for an unrelated reason"
    )
    assert not refusal.task.exists(), (
        "unsupported CLI phase wrote qualification evidence"
    )


@pytest_bdd.given(
    "a synthetic owned stage whose real directory removal was refused",
    target_fixture="retirement",
)
def retired(tmp_path: Path) -> FailedStage:
    """Use actual permissions and removal; no packaging or Cargo is simulated.

    Returns
    -------
    FailedStage
        Real failed retirement facts over a non-executable synthetic stage.
    """
    return prepare(tmp_path / "source-fixture")


@pytest_bdd.when(
    "the real publish command curates that failed attempt", target_fixture="publication"
)
def publish_failed(retirement: FailedStage) -> tuple[int, str]:
    """Run the exact command bytes with real incomplete evidence and no native work.

    Returns
    -------
    tuple
        Actual status and bounded diagnostics from the failed publish phase.
    """
    script = copy_command(retirement.root)
    command = python_command()("-s", str(script), "a" * 40, "--phase", "publish")
    with io.StringIO() as stream, BoundedLog(stream, 1024 * 1024) as sink:
        status = logged(
            command,
            ExecutionContext(cwd=retirement.root, env=retirement.environment),
            sink,
            30,
        )
        return status, stream.getvalue()


@pytest_bdd.then(
    "publication fails and preserves the failed stage without success evidence"
)
def incomplete(retirement: FailedStage, publication: tuple[int, str]) -> None:
    """Require a real failure packet to lack the success contract."""
    status, output = publication
    assert status != 0, "failed retirement CLI publication succeeded"
    assert "installed qualification packet is incomplete" in output, (
        "publication failed for an unrelated reason"
    )
    require_failed_publication(retirement)
