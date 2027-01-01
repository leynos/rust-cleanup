"""Run the jobs that report a failed schedule, with stand-ins around them.

``test_scheduled_workflows`` holds the text of these jobs. Here ``act`` runs
them on this machine, without a container: the jobs they wait for are replaced
by ones with a planned result, and the shared action by one that records its
inputs, so nothing reaches GitHub. The job under test is not changed.
"""

import itertools
import json
import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import] - the tests drive the installed act.
import typing as typ

import pytest
import yaml
from test_scheduled_workflows import SCHEDULED

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_ACT_VALIDATION") != "1",
    reason="runs under `make test WITH_ACT=1`",
)

RESULTS = ("success", "failure", "cancelled", "skipped")
RECORDER = {
    "name": "Record the inputs",
    "description": "Stand in for the action that writes the issue",
    "inputs": {
        name: {"description": name} for name in ("lane", "needs", "include-cancelled")
    },
    "runs": {
        "using": "composite",
        "steps": [
            {
                "shell": "bash",
                "env": {"SEEN": "${{ toJSON(inputs) }}"},
                "run": 'printf "%s" "$SEEN" > "$RECORD/inputs.json"',
            }
        ],
    },
}


def _act(
    root: Path, event: str, jobs: cabc.Mapping[str, typ.Any], *, status: int
) -> tuple[Path, str]:
    """Run *jobs* for *event* with the recorder in place of the shared action.

    Returns
    -------
    tuple[pathlib.Path, str]
        The directory that the jobs write to, and the log for a message. ``act``
        must exit with *status*, which is 1 when a job is planned to fail.
    """
    act = shutil.which("act")
    assert act is not None, "RUN_ACT_VALIDATION=1 requires act on PATH"
    record, actions = root / "record", root / "actions"
    recorder = actions / ".github/actions/report-scheduled-failure/action.yml"
    workflow = root / "workflow.yml"
    for directory in (record, recorder.parent, root / "home"):
        directory.mkdir(parents=True)
    recorder.write_text(yaml.safe_dump(RECORDER), encoding="utf-8")
    workflow.write_text(
        yaml.safe_dump({"name": "report", "on": [event], "jobs": dict(jobs)}),
        encoding="utf-8",
    )
    command = [act, event, "--workflows", str(workflow), "--concurrent-jobs", "4"]
    command += ["--platform", "ubuntu-latest=-self-hosted"]
    command += ["--env", f"RECORD={record}"]
    for uses in (job["steps"][0].get("uses") for job in jobs.values()):
        if uses is not None:
            pinned = uses.replace("/.github/actions/report-scheduled-failure", "")
            command += ["--local-repository", f"{pinned}={actions}"]
    done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - resolved act and generated jobs, no shell.
        command,
        capture_output=True,
        text=True,
        check=False,
        cwd=root,
        env={"PATH": os.environ["PATH"], "HOME": str(root / "home")},
        timeout=60,
    )
    log = done.stdout + done.stderr
    assert done.returncode == status, log[-2000:]
    return record, log


def _planned(result: str) -> dict[str, typ.Any]:
    """Build a job that ends with this result.

    Returns
    -------
    dict[str, Any]
        A job that is skipped, or leaves a file with its own name and then
        succeeds or fails.
    """
    end = "false" if result == "failure" else "true"
    return {
        "runs-on": "ubuntu-latest",
        "if": "false" if result == "skipped" else "true",
        "steps": [{"run": f'touch "$RECORD/$GITHUB_JOB"; {end}'}],
    }


@pytest.mark.parametrize("name", sorted(SCHEDULED))
@pytest.mark.parametrize(
    ("event", "last"),
    [
        ("schedule", "failure"),
        ("schedule", "success"),
        ("schedule", "skipped"),
        ("push", "failure"),
    ],
)
def test_the_job_reports_only_a_failed_schedule(
    tmp_path: Path, name: str, event: str, last: str
) -> None:
    """The action gets this workflow's name and every job's result, or nothing."""
    report = SCHEDULED[name]["report-failure"]
    results = dict.fromkeys(report["needs"], "success") | {report["needs"][-1]: last}
    jobs = {job: _planned(result) for job, result in results.items()}

    jobs["report-failure"] = report
    record, log = _act(tmp_path, event, jobs, status=int(last == "failure"))

    # An error in act fails the run too, and would otherwise read as no report.
    expected = {job for job, result in results.items() if result != "skipped"}
    is_reported = (event, last) == ("schedule", "failure")
    expected |= {"inputs.json"} if is_reported else set()
    assert {path.name for path in record.iterdir()} == expected, log
    if is_reported:
        inputs = json.loads((record / "inputs.json").read_text(encoding="utf-8"))
        seen = {
            job: need["result"] for job, need in json.loads(inputs["needs"]).items()
        }
        assert (inputs["lane"], seen) == (name, results), "the issue must name the job"


def _probe(condition: str, event: str, results: tuple[str, ...]) -> dict[str, typ.Any]:
    """Build a job that runs if *condition* holds for these values.

    Returns
    -------
    dict[str, Any]
        A job that leaves a file with its own name. The values stand in the
        condition itself, because act cannot make a job end as cancelled.
    """
    for context, value in (
        ("needs.*.result", f"fromJSON('{json.dumps(results)}')"),
        ("github.event_name", f"'{event}'"),
    ):
        condition = condition.replace(context, value)
    return {
        "runs-on": "ubuntu-latest",
        "if": condition,
        "steps": [{"run": 'touch "$RECORD/$GITHUB_JOB"'}],
    }


@pytest.mark.parametrize("name", sorted(SCHEDULED))
def test_the_condition_holds_for_exactly_the_failed_results(
    tmp_path: Path, name: str
) -> None:
    """Try every combination of results, for a schedule and a pull request."""
    jobs = dict(SCHEDULED[name])
    condition = jobs.pop("report-failure")["if"]
    is_limited = any("timeout-minutes" in job for job in jobs.values())
    unwanted = {"failure", "cancelled"} if is_limited else {"failure"}
    cases: dict[str, tuple[str, tuple[str, ...]]] = {
        "-".join((event, *results)): (event, results)
        for event in ("schedule", "pull_request")
        for results in itertools.product(RESULTS, repeat=len(jobs))
    }

    probes = {case: _probe(condition, *values) for case, values in cases.items()}
    record, log = _act(tmp_path, "push", probes, status=0)

    ran = {path.name for path in record.iterdir()}
    assert ran == {
        case
        for case, (event, results) in cases.items()
        if event == "schedule" and unwanted.intersection(results)
    }, log[-2000:]
