"""Drive one serial installed qualification using the established test harness.

The workflow calls survey before provisioning, run afterwards, and publish even
after a failed run. This module never publishes a release or executes native
work outside its checked hosted lane. Failed stages are retained; generic
command cancellation is not reported as proof of descendant retirement.
"""

# Construct/serialize known test documents; all parsing uses defusedxml.
import dataclasses
import hashlib
import itertools
import json
import os
import shutil
import typing as typ
from pathlib import Path
from xml.etree.ElementTree import Element, tostring  # ruff: ignore[suspicious-xml-etree-import] - construct/serialize only

import installed_lane_admission as admission
import installed_lane_evidence as evidence
import installed_lane_results as results
import installed_lane_subject as subjects
from cuprum import ExecutionContext, sh
from defusedxml import ElementTree
from installed_lane_output import RECEIPT_LIMIT, BoundedLog, logged, record
from installed_wheel import identity, require

if typ.TYPE_CHECKING:
    import collections.abc as cabc

ROOT = Path(__file__).resolve().parents[1]
CASE_LIMIT = 64


def survey(source: str, environment: cabc.Mapping[str, str]) -> Path:
    """Refuse unsupported initial inputs before any toolchain lookup.

    Returns
    -------
    Path
        The leased evidence task; this phase launches no native command.
    """
    observed = admission.survey(ROOT, environment, source)
    task = evidence.area(ROOT, source, observed["hosting"])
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
    program = sh.make(subjects.PYTHON, catalogue=subjects.CATALOGUE)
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


def _negative_result(data: bytes) -> dict:
    """Refuse a copy of actual results with one successful case omitted.

    Returns
    -------
    dict
        A bounded actual-result control; it does not rerun or fake Cargo.

    Raises
    ------
    ValueError
        If the dropped-result defect is accepted.
    """
    root = ElementTree.fromstring(data)
    parent = next(node for node in root.iter() if node.find("testcase") is not None)
    removed = typ.cast("Element", parent.find("testcase"))
    require(removed is not None, "missing result control input")
    parent.remove(removed)
    try:
        results.terminals(tostring(root), 0)
    except ValueError as error:
        require(
            "missing terminal case" in str(error), "unrelated dropped-result refusal"
        )
        return {
            "control": "missing-actual-terminal",
            "refusal": str(error),
            "removed_name": removed.get("name"),
        }
    message = "missing actual terminal was accepted"
    raise ValueError(message)


def _retirement(task: Path) -> dict:
    """Report only independently inspectable remaining owned stage evidence.

    Returns
    -------
    dict
        Failed cases may already have retired; unknown state remains explicit.
    """
    try:
        stage = json.loads(results.small(task / "stage.json", RECEIPT_LIMIT))
        path = Path(stage["stage"])
        if path.parent != ROOT / "build" or not path.name.startswith(
            "installed-acceptance."
        ):
            return {"stage": "unknown namespace"}
        if not os.path.lexists(path):
            return {
                "stage": "absent",
                "failed_case_retention": (
                    "some assertions may follow successful case retirement"
                ),
            }
        if identity(path, private=True) != tuple(stage["identity"]):
            return {"stage": "changed identity"}
        cases = list(itertools.islice(path.glob("case-*"), CASE_LIMIT + 1))
        return {
            "stage": str(path),
            "remaining_case_names": [case.name for case in cases[:CASE_LIMIT]],
            "case_name_overflow": len(cases) > CASE_LIMIT,
            "descendant_retirement": "not established after failure",
        }
    except OSError, ValueError, KeyError, TypeError:
        return {"stage": "unavailable", "descendant_retirement": "not established"}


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


def execute(source: str, original: cabc.Mapping[str, str]) -> Path:
    """Prepare, witness and retire one exact local result before remote readback.

    Returns
    -------
    Path
        Evidence awaiting publication and independent verification.
    """
    observed = admission.survey(ROOT, original, source)
    task = evidence.area(ROOT, source, observed["hosting"])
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
        with (
            (task / "prepare.log").open("x", encoding="utf-8") as stream,
            BoundedLog(stream, 4 * results.MIB) as sink,
        ):
            subject = subjects.prepare(
                task, source, ExecutionContext(cwd=ROOT, env=environment), sink
            )
        _qualify(subject, task, environment, started=observed["started_at"])
    except BaseException as error:
        # Failure evidence must never hide the original exception or imply that
        # a generic command deadline proved all descendants retired.
        try:
            record(
                task / "failure.json",
                {
                    "status": "failed",
                    "exception": type(error).__name__,
                    "diagnostic": str(error)[:512],
                    "retirement": _retirement(task),
                },
            )
        except OSError as recording_error:
            error.add_note(
                "Failure evidence could not be written: "
                + type(recording_error).__name__
            )
        raise
    return task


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
    subject: subjects.Subject, task: Path, environment: dict[str, str], *, started: int
) -> None:
    """Bind actual controls, native results, revalidation and owned retirement."""
    before = subject.verify()
    record(task / "subject.json", before)
    _controls(subject, task, environment)
    admission.require_native_budget(started)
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
    record(task / "protocol-control.json", _negative_result(data))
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
    _retire(subject, task)
    record(
        task / "result.json",
        {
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
        },
    )


def publish(source: str, environment: cabc.Mapping[str, str]) -> Path:
    """Publish only a curated packet; no native process is started here.

    Returns
    -------
    Path
        The packet. Incomplete evidence fails while retaining diagnostics.
    """
    hosting = admission._hosting(ROOT, environment, source)
    task = evidence.area(ROOT, source, hosting)
    require(evidence.publish(task), "installed qualification packet is incomplete")
    return task / "publish"
