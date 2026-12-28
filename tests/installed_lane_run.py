"""Drive one serial installed qualification using the established test harness.

The workflow calls survey before provisioning, run afterwards, and publish even
after a failed run. This module never publishes a release or executes native
work outside its checked hosted lane. Failed stages are retained; generic
command cancellation is not reported as proof of descendant retirement.
"""

import dataclasses
import functools
import hashlib
import os
import shutil
import time
import typing as typ
from pathlib import Path

import installed_lane_admission as admission
import installed_lane_evidence as evidence
import installed_lane_results as results
import installed_lane_subject as subjects
from cuprum import ExecutionContext
from installed_capture import python_command
from installed_lane_failure import record_failure
from installed_lane_output import BoundedLog, logged, record
from installed_lane_protocol import missing_terminal
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ROOT = Path(__file__).resolve().parents[1]


def record_preflight(
    source: str,
    environment: cabc.Mapping[str, str],
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> Path:
    """Refuse unsupported initial inputs before any toolchain lookup.

    Returns
    -------
    Path
        The leased evidence task; this phase launches no native command.
    """
    observed = admission.survey(ROOT, environment, source, clock=clock)
    task = evidence.ensure_task(ROOT, source, observed["hosting"], clock=clock)
    require(
        not os.path.lexists(task / "preflight.json"),
        "preflight already recorded for this attempt",
    )
    record(task / "preflight.json", observed)
    return task


def _environment(original: cabc.Mapping[str, str], task: Path) -> dict[str, str]:
    """Pass only necessary tool locations to packaging and pytest.

    Returns
    -------
    dict
        No workflow credential, caller pytest selection or output override.
    """
    selected = {
        key: original[key]
        for key in ("PATH", "HOME", "CARGO_HOME", "RUSTUP_HOME")
        if key in original
    }
    return selected | {
        "LANG": "C.UTF-8",
        "UV_CACHE_DIR": str(task / "download-cache"),
        "RUSTUP_AUTO_INSTALL": "0",
    }


def _pytest(
    context: ExecutionContext,
    task: Path,
    stem: str,
    base: Path,
) -> int:
    """Run fixed selectors with an owned empty pytest base and bounded streams.

    Returns
    -------
    int
        Actual pytest status. Passing stdout is explicitly emitted by -rP.
    """
    require(stem in {"native", "controls"}, "unknown qualification lane")
    targets = (
        results.CONTROL_SELECTORS
        if stem == "controls"
        else ("tests/test_installed_recovery.py",)
    )
    require(not os.path.lexists(base), "pytest base already exists")
    identity(base.parent, private=True)
    base.mkdir(mode=0o700)
    require(not tuple(base.iterdir()), "pytest base is not empty")
    identity(base, private=True)
    program = python_command()
    command = program(
        "-m",
        "pytest",
        "-q",
        "-rP",
        "-n",
        "0",
        "--maxfail=1",
        "-p",
        "installed_lane_junit",
        "--qualification-junit-maxbytes="
        + str(results.XML_LIMIT if stem == "native" else results.MIB),
        "--qualification-junit-cases=" + str(17 if stem == "native" else 7),
        "-o",
        "xfail_strict=True",
        "--basetemp=" + str(base),
        "--junitxml=" + str(task / (stem + ".xml")),
        *targets,
    )
    limit = 8 * results.MIB if stem == "native" else 4 * results.MIB
    seconds = 180 * 60 if stem == "native" else 300
    with (
        (task / (stem + ".log")).open("x", encoding="utf-8") as stream,
        BoundedLog(stream, limit) as sink,
    ):
        context = dataclasses.replace(
            context, env={**(context.env or {}), "PYTHONPATH": str(ROOT / "tests")}
        )
        status = logged(command, context, sink, seconds)
    if status == 0:
        path = task / (stem + ".xml")
        results.junit_completion(
            results.small(path, results.XML_LIMIT if stem == "native" else results.MIB),
            results.small(path.with_name(path.name + ".complete.json"), results.MIB),
            results.XML_LIMIT if stem == "native" else results.MIB,
        )
    return status


def _retire(subject: subjects.Subject, task: Path) -> None:
    """Preserve the exact wheel before retiring only its original successful stage."""
    require(
        not tuple(subject.stage.glob("case-*")), "a failed or retained case remains"
    )
    archives = tuple((subject.stage / "wheels").glob("*.whl"))
    require(len(archives) == 1, "changed wheel count before retirement")
    data = results.small(archives[0], evidence.FILES["candidate.whl"])
    require(
        hashlib.sha256(data).hexdigest() == subject.digest,
        "changed wheel before preservation",
    )
    with (task / "candidate.whl").open("xb") as stream:
        stream.write(data)
    require(
        subjects.support._stage(subject.stage) == subject.location,
        "changed stage before retirement",
    )
    require(
        shutil.rmtree.avoids_symlink_attacks, "unsafe stage retirement implementation"
    )
    shutil.rmtree(subject.stage)
    require(not os.path.lexists(subject.stage), "stage retirement incomplete")


def execute(
    source: str,
    original: cabc.Mapping[str, str],
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> Path:
    """Prepare, witness and retire one exact local result before remote readback.

    Returns
    -------
    Path
        Evidence awaiting publication and independent verification.
    """
    observed = admission.survey(ROOT, original, source, clock=clock)
    task = evidence.ensure_task(ROOT, source, observed["hosting"], clock=clock)
    require(
        os.path.lexists(task / "preflight.json"), "pre-provision admission is missing"
    )
    require(
        not os.path.lexists(task / "execution-survey.json"),
        "this attempt already started",
    )
    record(task / "execution-survey.json", observed)
    environment = _environment(original, task)
    try:
        subject = _prepare(task, source, environment)
        _qualify(
            subject,
            task,
            environment,
            native_budget=functools.partial(
                admission.require_native_budget, observed["started_at"], clock=clock
            ),
        )
    except BaseException as error:
        record_failure(ROOT, task, error)
        raise
    return task


def _prepare(task: Path, source: str, environment: dict[str, str]) -> subjects.Subject:
    """Prepare the exact subject within its bounded packaging log.

    Returns
    -------
    Subject
        The original installer result, with failure evidence owned by execute.
    """
    with (
        (task / "prepare.log").open("x", encoding="utf-8") as stream,
        BoundedLog(stream, 4 * results.MIB) as sink,
    ):
        return subjects.prepare(
            task, source, ExecutionContext(cwd=ROOT, env=environment), sink
        )


def _controls(
    subject: subjects.Subject, task: Path, environment: dict[str, str]
) -> None:
    """Run all existing semantic and pin controls before the native lane."""
    pins = subjects.pin_controls(subject)
    controls_status = _pytest(
        ExecutionContext(cwd=ROOT, env=environment),
        task,
        "controls",
        subject.stage / "controls-pytest",
    )
    controls = results.semantic_controls(
        results.small(task / "controls.xml", results.MIB), controls_status
    )
    record(
        task / "controls.json",
        {"pins": pins, "semantic_cases": controls, "status": controls_status},
    )


def _qualify(
    subject: subjects.Subject,
    task: Path,
    environment: dict[str, str],
    *,
    native_budget: cabc.Callable[[], None],
) -> None:
    """Bind actual controls, native results, revalidation and owned retirement."""
    before = subject.verify()
    record(task / "subject.json", before)
    _controls(subject, task, environment)
    native_budget()
    status, cases, rows = _native(subject, task, environment)
    _verify_after(subject, task, before)
    _retire(subject, task)
    record(task / "result.json", _completion(subject, status, cases, rows))


def _native(
    subject: subjects.Subject, task: Path, environment: dict[str, str]
) -> tuple[int, list[str], dict]:
    """Run and validate actual native terminals before any post-verification.

    Returns
    -------
    tuple
        Actual status, complete case identities and retained observations.
    """
    native = subject.environment(environment) | {
        "RUST_CLEANUP_CARGO_WITNESS": "required",
        "RUST_CLEANUP_INSTALLED_ADMISSION": "unmanaged-serial",
    }
    status = _pytest(
        ExecutionContext(cwd=ROOT, env=native),
        task,
        "native",
        subject.stage / "native-pytest",
    )
    data = results.small(task / "native.xml", results.XML_LIMIT)
    cases = results.terminals(data, status)
    rows = results.observations(
        results.small(task / "native.log", 8 * results.MIB).decode()
    )
    record(task / "protocol-control.json", missing_terminal(data))
    return status, cases, rows


def _verify_after(subject: subjects.Subject, task: Path, before: dict) -> None:
    """Revalidate the installed subject before recording evidence or retirement."""
    after = subject.verify()
    require(after == before, "installed subject changed during qualification")
    record(
        task / "after-subject.json",
        {
            "matches_before": True,
            "wheel_pins": after["wheel_pins"],
            "source": subject.source,
            "runtime": subject.runtime,
        },
    )


def _completion(
    subject: subjects.Subject, status: int, cases: list[str], rows: dict
) -> dict:
    """Project a result only after the caller has verified actual retirement.

    Returns
    -------
    dict
        Local success awaiting independent downloaded-packet verification.
    """
    return {
        "status": "passed-local",
        "pytest_status": status,
        "terminal_cases": cases,
        "case_summary": {
            name: {
                "observations": len(records),
                "teardown": True,
                "removed_members": len(
                    next(row["removed"] for row in records if "removed" in row)
                ),
            }
            for name, records in rows.items()
        },
        "stage_removed": True,
        "source": subject.source,
        "runtime": subject.runtime,
        "wheel_sha256": subject.digest,
        "remote_readback": "not yet established",
        "limits": [
            "Serial unmanaged hosted installed recovery only.",
            "No Buildlimits, strict owner-loss, scale or universal race claim.",
            "Observed compiler identities are not a commit allowlist.",
        ],
    }


def publish(
    source: str,
    environment: cabc.Mapping[str, str],
    *,
    clock: cabc.Callable[[], float] = time.time,
) -> Path:
    """Publish only a curated packet; no native process is started here.

    Returns
    -------
    Path
        The packet. Incomplete evidence fails while retaining diagnostics.
    """
    hosting = admission._hosting(ROOT, environment, source)
    task = evidence.ensure_task(ROOT, source, hosting, clock=clock)
    require(evidence.publish(task), "installed qualification packet is incomplete")
    return task / "publish"
